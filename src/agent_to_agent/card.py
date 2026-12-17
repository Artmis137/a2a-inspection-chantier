"""Agent Card : la « carte de visite » publiée sur /.well-known/agent-card.json.

C'est ce document que lit un client (autre agent, application métier, orchestrateur)
pour découvrir ce que sait faire l'agent, où le joindre et dans quels formats.
"""

from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentProvider, AgentSkill
from a2a.utils.constants import PROTOCOL_VERSION_CURRENT, TransportProtocol

from agent_to_agent import __version__
from agent_to_agent.reports import XLSX_MEDIA_TYPE

JSONRPC_PATH = "/jsonrpc"
REST_PATH = "/rest"

INSPECTION_SKILL = AgentSkill(
    id="site-inspection-report",
    name="Rapport d'inspection de chantier",
    description=(
        "Transforme des notes de terrain brutes (dictée, saisie rapide) en observations "
        "structurées : catégorie, gravité, élément d'ouvrage, localisation, mesures et action "
        "recommandée. Produit un JSON exploitable par d'autres systèmes, un rapport Markdown "
        "et un fichier Excel. Métadonnées optionnelles via un DataPart : project, site, "
        "inspector, inspection_date (AAAA-MM-JJ), weather."
    ),
    tags=["btp", "genie-civil", "inspection", "chantier", "rapport", "excel"],
    examples=[
        "Fissure verticale sur poteau P3 niveau R+1 axe B, ouverture 0,4 mm",
        "Garde-corps manquant en rive de dalle R+2, risque de chute",
        "Armatures apparentes et corrodées en sous-face de balcon B2",
    ],
    input_modes=["text/plain", "application/json"],
    output_modes=["application/json", "text/markdown", XLSX_MEDIA_TYPE],
)


def build_agent_card(base_url: str) -> AgentCard:
    return AgentCard(
        name="Agent Inspection Chantier",
        description=(
            "Assiste les ingénieurs et conducteurs de travaux sur le terrain : structuration "
            "des constats d'inspection et génération des livrables (rapport, tableau Excel)."
        ),
        version=__version__,
        provider=AgentProvider(organization="A2A Starter", url=base_url),
        supported_interfaces=[
            AgentInterface(
                url=f"{base_url}{JSONRPC_PATH}",
                protocol_binding=TransportProtocol.JSONRPC.value,
                protocol_version=PROTOCOL_VERSION_CURRENT,
            ),
            AgentInterface(
                url=f"{base_url}{REST_PATH}",
                protocol_binding=TransportProtocol.HTTP_JSON.value,
                protocol_version=PROTOCOL_VERSION_CURRENT,
            ),
        ],
        capabilities=AgentCapabilities(streaming=True, push_notifications=False),
        default_input_modes=["text/plain", "application/json"],
        default_output_modes=["application/json", "text/markdown", XLSX_MEDIA_TYPE],
        skills=[INSPECTION_SKILL],
    )
