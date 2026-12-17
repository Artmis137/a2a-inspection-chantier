"""Application ASGI exposant l'agent en JSON-RPC et en REST (HTTP+JSON)."""

import logging
from importlib.resources import files

import uvicorn
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes, create_rest_routes
from a2a.server.tasks import InMemoryTaskStore
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route

from agent_to_agent.card import JSONRPC_PATH, REST_PATH, build_agent_card
from agent_to_agent.config import Settings
from agent_to_agent.executor import InspectionAgentExecutor


async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


DEMO_HTML = files("agent_to_agent").joinpath("static/demo.html").read_text(encoding="utf-8")


async def demo(_: Request) -> HTMLResponse:
    """Page de démonstration : appelle l'agent via l'API REST A2A depuis le navigateur."""
    return HTMLResponse(DEMO_HTML)


def create_app(settings: Settings | None = None) -> Starlette:
    settings = settings or Settings.from_env()
    card = build_agent_card(settings.base_url)
    handler = DefaultRequestHandler(
        agent_executor=InspectionAgentExecutor(),
        # En mémoire : les tâches sont perdues au redémarrage. En production,
        # utiliser DatabaseTaskStore (a2a-sdk[postgresql] ou [sqlite]).
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )
    # L'ordre compte : les routes REST montent un préfixe /{tenant} générique en dernier.
    routes = [
        Route("/health", health, methods=["GET"]),
        Route("/demo", demo, methods=["GET"]),
        *create_agent_card_routes(card),
        *create_jsonrpc_routes(handler, rpc_url=JSONRPC_PATH),
        *create_rest_routes(handler, path_prefix=REST_PATH),
    ]
    return Starlette(routes=routes)


def run() -> None:
    settings = Settings.from_env()
    logging.basicConfig(
        level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level=settings.log_level)


if __name__ == "__main__":
    run()
