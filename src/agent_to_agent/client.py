"""Client en ligne de commande : envoie des notes de terrain à l'agent et enregistre les livrables.

Exemples :
    uv run inspection-client examples/notes_chantier.txt --project "Résidence Les Tilleuls" \
        --site "Bât. A" --inspector "M. Diallo" --out livrables/
    echo "Fissure poteau P3 R+1 0,4 mm" | uv run inspection-client -
"""

import argparse
import asyncio
import json
import sys
import uuid
from pathlib import Path

import httpx
from a2a.client import A2AClientError, ClientConfig, create_client
from a2a.helpers import get_data_parts, get_message_text, new_data_part, new_text_part
from a2a.types import Artifact, Message, Part, Role, SendMessageRequest, TaskState


def build_request(notes: str, metadata: dict) -> SendMessageRequest:
    parts: list[Part] = [new_text_part(notes, media_type="text/plain")]
    if metadata:
        parts.append(new_data_part(metadata, media_type="application/json"))
    return SendMessageRequest(message=Message(role=Role.ROLE_USER, message_id=str(uuid.uuid4()), parts=parts))


def restore_ints(value):
    """Les DataParts (protobuf `Value`) renvoient tous les nombres en float : 1 -> 1.0.
    On rétablit les entiers pour produire un JSON propre (compteurs, etc.)."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {k: restore_ints(v) for k, v in value.items()}
    if isinstance(value, list):
        return [restore_ints(v) for v in value]
    return value


def save_artifact(artifact: Artifact, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / (artifact.name or artifact.artifact_id)
    part = artifact.parts[0]
    if part.HasField("raw"):
        path.write_bytes(part.raw)
    elif part.HasField("data"):
        path.write_text(
            json.dumps(restore_ints(get_data_parts([part])[0]), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    else:
        path.write_text(part.text, encoding="utf-8")
    return path


async def run(agent_url: str, notes: str, metadata: dict, out_dir: Path) -> int:
    async with httpx.AsyncClient(timeout=60) as http:
        client = await create_client(agent_url, client_config=ClientConfig(httpx_client=http))
        final_state = TaskState.TASK_STATE_UNSPECIFIED
        async for event in client.send_message(build_request(notes, metadata)):
            if event.HasField("status_update"):
                status = event.status_update.status
                final_state = status.state
                text = get_message_text(status.message) if status.HasField("message") else ""
                print(f"[{TaskState.Name(status.state).removeprefix('TASK_STATE_').lower()}] {text}")
            elif event.HasField("artifact_update"):
                print(f"  -> {save_artifact(event.artifact_update.artifact, out_dir)}")
            elif event.HasField("task"):
                final_state = event.task.status.state
            elif event.HasField("message"):
                print(get_message_text(event.message))
        await client.close()
    return 0 if final_state == TaskState.TASK_STATE_COMPLETED else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Client de l'agent d'inspection de chantier.")
    parser.add_argument("notes", help="Fichier de notes de terrain, ou '-' pour l'entrée standard.")
    parser.add_argument("--agent-url", default="http://127.0.0.1:8000")
    parser.add_argument("--project")
    parser.add_argument("--site")
    parser.add_argument("--inspector")
    parser.add_argument("--date", dest="inspection_date", help="AAAA-MM-JJ")
    parser.add_argument("--weather")
    parser.add_argument("--out", type=Path, default=Path("livrables"))
    args = parser.parse_args()

    notes = sys.stdin.read() if args.notes == "-" else Path(args.notes).read_text(encoding="utf-8")
    metadata = {
        k: v
        for k in ("project", "site", "inspector", "inspection_date", "weather")
        if (v := getattr(args, k))
    }
    try:
        sys.exit(asyncio.run(run(args.agent_url, notes, metadata, args.out)))
    except A2AClientError as exc:
        sys.exit(f"Erreur : agent injoignable ou réponse invalide ({args.agent_url}) : {exc}")


if __name__ == "__main__":
    main()
