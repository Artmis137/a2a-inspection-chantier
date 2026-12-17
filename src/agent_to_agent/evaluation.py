"""Évaluation d'un extracteur sur un jeu de cas annotés (« golden dataset »).

Chaque cas : {"id", "texte", "attendu": {"category", "severity", "element", "location"}}.
Le score par champ permet de comparer objectivement deux extracteurs (règles, LLM, hybride).

Usage :
    uv run inspection-eval                       # jeu par défaut, extracteur par règles
    uv run inspection-eval --details             # affiche aussi chaque écart
    uv run inspection-eval --json resultats.json # export pour suivi dans le temps
"""

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

from agent_to_agent.extraction import ObservationExtractor, RuleBasedExtractor
from agent_to_agent.models import InspectionContext

FIELDS = ("category", "severity", "element", "location")
DEFAULT_DATASET = Path(__file__).resolve().parents[2] / "evaluation" / "cas_reference.jsonl"


@dataclass
class Mismatch:
    case_id: str
    field: str
    expected: str | None
    actual: str | None


@dataclass
class EvaluationResult:
    total: int
    correct_by_field: dict[str, int]
    exact_matches: int
    mismatches: list[Mismatch] = field(default_factory=list)

    def accuracy(self, name: str) -> float:
        return self.correct_by_field[name] / self.total if self.total else 0.0

    @property
    def exact_match_rate(self) -> float:
        return self.exact_matches / self.total if self.total else 0.0

    def to_dict(self) -> dict:
        return {
            "total": self.total,
            "accuracy": {f: round(self.accuracy(f), 3) for f in FIELDS},
            "exact_match_rate": round(self.exact_match_rate, 3),
            "mismatches": [m.__dict__ for m in self.mismatches],
        }


def load_cases(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def evaluate(extractor: ObservationExtractor, cases: list[dict]) -> EvaluationResult:
    correct = dict.fromkeys(FIELDS, 0)
    exact = 0
    mismatches: list[Mismatch] = []
    for case in cases:
        report = extractor.extract(case["texte"], InspectionContext())
        obs = report.observations[0] if report.observations else None
        actual = {
            "category": obs.category.value if obs else None,
            "severity": obs.severity.value if obs else None,
            "element": obs.element if obs else None,
            "location": obs.location if obs else None,
        }
        all_ok = True
        for name in FIELDS:
            if actual[name] == case["attendu"].get(name):
                correct[name] += 1
            else:
                all_ok = False
                mismatches.append(Mismatch(case["id"], name, case["attendu"].get(name), actual[name]))
        exact += all_ok
    return EvaluationResult(len(cases), correct, exact, mismatches)


def format_report(result: EvaluationResult, details: bool = False) -> str:
    lines = [f"Cas évalués : {result.total}", ""]
    for name in FIELDS:
        bar = "█" * round(result.accuracy(name) * 20)
        lines.append(f"  {name:<10} {result.accuracy(name):6.1%}  {bar}")
    lines += ["", f"  Tous les champs corrects : {result.exact_match_rate:.1%}"]
    if details and result.mismatches:
        lines += ["", "Écarts :"]
        lines += [
            f"  {m.case_id} {m.field:<10} attendu={m.expected!r:<22} obtenu={m.actual!r}"
            for m in result.mismatches
        ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue l'extracteur sur un jeu de cas annotés.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--details", action="store_true", help="Afficher chaque écart.")
    parser.add_argument("--json", type=Path, help="Écrire le résultat dans un fichier JSON.")
    args = parser.parse_args()

    result = evaluate(RuleBasedExtractor(), load_cases(args.dataset))
    print(format_report(result, details=args.details))
    if args.json:
        args.json.write_text(json.dumps(result.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
