"""Simulation de charge : des campagnes d'inspection réalistes envoyées à l'agent via A2A.

Sans `--agent-url`, l'agent est démarré en mémoire (aucun serveur à lancer) : pratique pour
une démonstration ou un test rapide. Avec `--agent-url`, on cible un agent déployé.

Exemples :
    uv run inspection-simulate                                  # 20 campagnes, en mémoire
    uv run inspection-simulate --campagnes 200 --concurrence 20
    uv run inspection-simulate --agent-url http://127.0.0.1:8000 --sortie simulation/
"""

import argparse
import asyncio
import json
import random
import statistics
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import httpx
from a2a.client import ClientConfig, create_client
from a2a.helpers import get_data_parts
from a2a.types import TaskState

from agent_to_agent.client import build_request, restore_ints, save_artifact
from agent_to_agent.config import Settings

# --- Générateur de notes de terrain -------------------------------------------------------

LEVELS = ["RDC", "R+1", "R+2", "R+3", "sous-sol 1"]
AXES = ["A", "B", "C", "D", "E"]
WEATHER = ["Ensoleillé, 32 °C", "Couvert", "Pluie fine", "Après forte pluie", "Vent fort"]

BUILDING_TEMPLATES = [
    lambda r: (
        f"Fissure sur poteau P{r.randint(1, 30)} {r.choice(LEVELS)} axe {r.choice(AXES)}, "
        f"ouverture {r.choice(['0,1', '0,2', '0,3', '0,5', '0,8'])} mm"
    ),
    lambda r: f"Garde-corps manquant en rive de dalle {r.choice(LEVELS[1:])}",
    lambda r: f"Armatures apparentes et corrodées sous balcon B{r.randint(1, 12)}",
    lambda r: f"Traces d'humidité en pied de voile V{r.randint(1, 20)} au {r.choice(LEVELS)}",
    lambda r: (
        f"Nid de cailloux sur voile V{r.randint(1, 20)} {r.choice(LEVELS)}, environ {r.randint(10, 40)} cm"
    ),
    lambda r: f"Défaut d'aplomb poteau P{r.randint(1, 30)} {r.choice(LEVELS)} : {r.randint(5, 25)} mm",
    lambda r: f"Trémie non protégée au {r.choice(LEVELS[1:])} axe {r.choice(AXES)}",
    lambda r: f"Épaufrure en angle de poutre PO{r.randint(1, 40)} {r.choice(LEVELS)}",
    lambda r: "Réservations conformes au plan",
]

ROAD_TEMPLATES = [
    lambda r: (
        f"Dalot D{r.randint(1, 20)} au PK {r.randint(0, 40)}+{r.randint(0, 999):03d} "
        f"{r.choice(['ensablé', 'obstrué par des branchages', 'en bon état'])}"
    ),
    lambda r: f"Buse B{r.randint(1, 30)} obstruée au PK {r.randint(0, 40)}+{r.randint(0, 999):03d}",
    lambda r: f"Affouillement en pied de culée C{r.randint(1, 2)} du pont",
    lambda r: (
        f"Nids de poule sur la piste PK {r.randint(0, 40)}+{r.randint(0, 999):03d}, "
        f"{r.choice(['légers', 'nombreux', 'profonds de 15 cm'])}"
    ),
    lambda r: (
        f"Ravinement de la chaussée sur {r.randint(20, 300)} m au PK {r.randint(0, 40)}+"
        f"{r.randint(0, 999):03d}"
    ),
    lambda r: f"Coupure de la piste au PK {r.randint(0, 40)}+{r.randint(0, 999):03d} après les pluies",
    lambda r: f"Radier R{r.randint(1, 5)} submergé, érosion des remblais d'accès",
]


@dataclass(frozen=True)
class Campaign:
    notes: str
    metadata: dict


def generate_campaign(rng: random.Random, index: int) -> Campaign:
    road = rng.random() < 0.5
    templates = ROAD_TEMPLATES if road else BUILDING_TEMPLATES
    lines = [rng.choice(templates)(rng) for _ in range(rng.randint(3, 12))]
    metadata = {
        "project": f"{'Piste rurale' if road else 'Bâtiment'} n°{index + 1:03d}",
        "site": f"Lot {rng.randint(1, 9)}",
        "inspector": f"Inspecteur {rng.randint(1, 15):02d}",
        "inspection_date": (date.today() - timedelta(days=rng.randint(0, 60))).isoformat(),
        "weather": rng.choice(WEATHER),
    }
    return Campaign("\n".join(f"- {line}" for line in lines), metadata)


# --- Exécution ------------------------------------------------------------------------------


@dataclass
class RunResult:
    ok: bool
    seconds: float
    observations: int = 0
    summary: dict | None = None
    error: str | None = None


async def run_one(client, campaign: Campaign, out_dir: Path | None) -> RunResult:
    start = time.perf_counter()
    try:
        state, payload = TaskState.TASK_STATE_UNSPECIFIED, None
        async for event in client.send_message(build_request(campaign.notes, campaign.metadata)):
            if event.HasField("status_update"):
                state = event.status_update.status.state
            elif event.HasField("artifact_update"):
                artifact = event.artifact_update.artifact
                if artifact.name == "inspection.json":
                    payload = restore_ints(get_data_parts(artifact.parts)[0])
                if out_dir is not None:
                    save_artifact(artifact, out_dir)
        elapsed = time.perf_counter() - start
        if state != TaskState.TASK_STATE_COMPLETED or payload is None:
            return RunResult(False, elapsed, error=TaskState.Name(state))
        return RunResult(True, elapsed, len(payload["observations"]), payload["summary"])
    except Exception as exc:  # une campagne en échec ne doit pas arrêter la simulation
        return RunResult(False, time.perf_counter() - start, error=type(exc).__name__)


async def simulate(
    campaigns: list[Campaign], concurrency: int, agent_url: str | None, out_dir: Path | None
) -> tuple[list[RunResult], float]:
    if agent_url:
        http = httpx.AsyncClient(timeout=120)
        base_url = agent_url
    else:
        from agent_to_agent.server import create_app

        base_url = "http://simulation.local"
        app = create_app(Settings(public_url=base_url))
        http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=base_url, timeout=120)

    semaphore = asyncio.Semaphore(concurrency)
    async with http:
        client = await create_client(base_url, client_config=ClientConfig(httpx_client=http))

        async def guarded(i: int, campaign: Campaign) -> RunResult:
            async with semaphore:
                # On ne sauvegarde que la première campagne : un exemple suffit.
                return await run_one(client, campaign, out_dir if i == 0 else None)

        start = time.perf_counter()
        results = await asyncio.gather(*(guarded(i, c) for i, c in enumerate(campaigns)))
        total = time.perf_counter() - start
        await client.close()
    return list(results), total


def summarize(results: list[RunResult], total_seconds: float) -> dict:
    ok = [r for r in results if r.ok]
    latencies = sorted(r.seconds for r in ok)
    severities: Counter[str] = Counter()
    for r in ok:
        severities.update(r.summary or {})

    def pct(p: float) -> float:
        return (
            round(latencies[min(len(latencies) - 1, int(p * len(latencies)))] * 1000, 1) if latencies else 0
        )

    return {
        "campagnes": len(results),
        "reussies": len(ok),
        "echecs": dict(Counter(r.error for r in results if not r.ok)),
        "duree_totale_s": round(total_seconds, 2),
        "debit_campagnes_par_s": round(len(ok) / total_seconds, 1) if total_seconds else 0,
        "latence_ms": {
            "p50": pct(0.50),
            "p95": pct(0.95),
            "max": pct(1.0),
            "moyenne": round(statistics.mean(latencies) * 1000, 1) if latencies else 0,
        },
        "observations_total": sum(r.observations for r in ok),
        "repartition_gravite": dict(severities),
    }


def format_summary(s: dict) -> str:
    total_obs = s["observations_total"] or 1
    lines = [
        f"Campagnes : {s['reussies']}/{s['campagnes']} réussies en {s['duree_totale_s']} s "
        f"({s['debit_campagnes_par_s']} campagnes/s)",
        f"Latence   : p50 {s['latence_ms']['p50']} ms · p95 {s['latence_ms']['p95']} ms · "
        f"max {s['latence_ms']['max']} ms",
        f"Observations structurées : {s['observations_total']}",
        "",
    ]
    for severity in ("critique", "majeur", "mineur", "info"):
        n = s["repartition_gravite"].get(severity, 0)
        lines.append(f"  {severity:<9} {n:>5}  {'█' * round(40 * n / total_obs)}")
    if s["echecs"]:
        lines += ["", f"Échecs : {s['echecs']}"]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Simule des campagnes d'inspection envoyées à l'agent.")
    parser.add_argument("--campagnes", type=int, default=20)
    parser.add_argument("--concurrence", type=int, default=5)
    parser.add_argument("--graine", type=int, default=42, help="Même graine = mêmes campagnes.")
    parser.add_argument("--agent-url", help="Agent à cibler. Par défaut : agent démarré en mémoire.")
    parser.add_argument("--sortie", type=Path, help="Dossier : résumé JSON + livrables d'une campagne.")
    args = parser.parse_args()

    rng = random.Random(args.graine)
    campaigns = [generate_campaign(rng, i) for i in range(args.campagnes)]
    results, total = asyncio.run(simulate(campaigns, args.concurrence, args.agent_url, args.sortie))
    summary = summarize(results, total)
    print(format_summary(summary))
    if args.sortie:
        args.sortie.mkdir(parents=True, exist_ok=True)
        (args.sortie / "resume.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"\nRésumé et exemple de livrables : {args.sortie}/")


if __name__ == "__main__":
    main()
