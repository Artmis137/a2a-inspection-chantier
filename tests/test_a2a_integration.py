"""Test de bout en bout : vrai client A2A contre l'application ASGI, sans réseau."""

import httpx
from a2a.client import ClientConfig, create_client
from a2a.helpers import get_data_parts
from a2a.types import TaskState

from agent_to_agent.client import build_request
from agent_to_agent.config import Settings
from agent_to_agent.server import create_app

BASE_URL = "http://testserver"


def make_http() -> httpx.AsyncClient:
    app = create_app(Settings(public_url=BASE_URL))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE_URL)


async def send(notes: str, metadata: dict | None = None):
    async with make_http() as http:
        client = await create_client(BASE_URL, client_config=ClientConfig(httpx_client=http))
        return [event async for event in client.send_message(build_request(notes, metadata or {}))]


async def test_agent_card_is_discoverable():
    async with make_http() as http:
        card = (await http.get("/.well-known/agent-card.json")).json()
    assert card["skills"][0]["id"] == "site-inspection-report"
    assert {i["protocolBinding"] for i in card["supportedInterfaces"]} == {"JSONRPC", "HTTP+JSON"}


async def test_notes_produce_three_artifacts_and_complete():
    events = await send("Garde-corps manquant R+2\nFissure poteau P3 0,4 mm", {"project": "Projet X"})

    artifacts = [e.artifact_update.artifact for e in events if e.HasField("artifact_update")]
    assert [a.name for a in artifacts] == ["inspection.json", "rapport.md", "inspection.xlsx"]
    payload = get_data_parts(artifacts[0].parts)[0]
    assert payload["context"]["project"] == "Projet X"
    assert payload["summary"]["critique"] == 1
    assert artifacts[2].parts[0].raw[:2] == b"PK"  # signature zip d'un .xlsx

    states = [e.status_update.status.state for e in events if e.HasField("status_update")]
    assert states[-1] == TaskState.TASK_STATE_COMPLETED


async def test_invalid_metadata_is_rejected():
    events = await send("Fissure P1", {"inspection_date": "pas-une-date"})
    states = [e.status_update.status.state for e in events if e.HasField("status_update")]
    assert states[-1] == TaskState.TASK_STATE_REJECTED


async def test_demo_page_is_served():
    async with make_http() as http:
        response = await http.get("/demo")
    assert response.status_code == 200
    assert "rest/message:send" in response.text
