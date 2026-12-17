"""Modèle de données d'une inspection de chantier.

C'est le contrat public de l'agent : le JSON renvoyé dans l'artefact `inspection.json`
suit exactement ces schémas. Toute modification incompatible impose d'incrémenter
`SCHEMA_VERSION` (les systèmes consommateurs s'appuient dessus).
"""

from datetime import UTC, date, datetime
from enum import StrEnum

from pydantic import BaseModel, Field, computed_field

SCHEMA_VERSION = "1.1"  # 1.1 : ajout des catégories chaussee et hydraulique (compatible)


class Severity(StrEnum):
    CRITIQUE = "critique"
    MAJEUR = "majeur"
    MINEUR = "mineur"
    INFO = "info"


class Category(StrEnum):
    SECURITE = "securite"
    STRUCTURE = "structure"  # désordres structurels hors fissures (flèche, tassement…)
    FISSURE = "fissure"
    CORROSION = "corrosion"
    BETON = "beton"  # éclatement, nid de cailloux, ségrégation
    HUMIDITE = "humidite"
    GEOMETRIE = "geometrie"  # aplomb, planéité, tolérances
    CHAUSSEE = "chaussee"  # pistes et routes : nid-de-poule, ornière, ravinement, tôle ondulée
    HYDRAULIQUE = "hydraulique"  # ouvrages hydrauliques : affouillement, ensablement, obstruction
    AUTRE = "autre"


RECOMMENDED_ACTIONS: dict[Severity, str] = {
    Severity.CRITIQUE: "Mise en sécurité immédiate de la zone, avis du BET structure sous 24 h.",
    Severity.MAJEUR: "Reprise à programmer sous 15 jours, validation par l'ingénieur responsable.",
    Severity.MINEUR: "À surveiller, reprise lors des finitions.",
    Severity.INFO: "Aucune action requise.",
}

# Actions spécifiques qui remplacent l'action générique pour un couple (catégorie, gravité).
CATEGORY_ACTIONS: dict[tuple[Category, Severity], str] = {
    (Category.SECURITE, Severity.CRITIQUE): (
        "Arrêt du poste et mise en sécurité immédiate (balisage, protection collective), "
        "information du coordonnateur SPS."
    ),
    (
        Category.SECURITE,
        Severity.MAJEUR,
    ): "Mise en conformité avant reprise du poste, contrôle par le chef de chantier.",
    (Category.CORROSION, Severity.MAJEUR): (
        "Purge du béton, traitement des aciers et ragréage sous 15 jours, avis du BET structure."
    ),
    (Category.HUMIDITE, Severity.MINEUR): "Rechercher l'origine de l'eau et surveiller l'évolution.",
    (Category.HYDRAULIQUE, Severity.MAJEUR): (
        "Curage ou protection anti-affouillement à programmer avant la saison des pluies."
    ),
    (Category.CHAUSSEE, Severity.CRITIQUE): (
        "Signalisation immédiate de la coupure, itinéraire de déviation, intervention d'urgence."
    ),
    (Category.CHAUSSEE, Severity.MINEUR): "Reprofilage ou rechargement lors de l'entretien courant.",
}


def recommended_action(category: Category, severity: Severity) -> str:
    return CATEGORY_ACTIONS.get((category, severity), RECOMMENDED_ACTIONS[severity])


class Measure(BaseModel):
    value: float
    unit: str
    raw: str = Field(description="Texte d'origine, pour traçabilité.")


class InspectionContext(BaseModel):
    """Métadonnées optionnelles envoyées par l'application cliente (DataPart)."""

    project: str | None = None
    site: str | None = None
    inspector: str | None = None
    inspection_date: date = Field(default_factory=date.today)
    weather: str | None = None


class Observation(BaseModel):
    id: str
    description: str
    category: Category
    severity: Severity
    element: str | None = Field(None, description="Élément d'ouvrage, ex. 'poteau P3'.")
    location: str | None = Field(None, description="Niveau / axe, ex. 'R+1, axe B'.")
    measures: list[Measure] = Field(default_factory=list)
    recommended_action: str


class InspectionReport(BaseModel):
    schema_version: str = SCHEMA_VERSION
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    context: InspectionContext
    observations: list[Observation]

    @computed_field
    @property
    def summary(self) -> dict[str, int]:
        counts = {s.value: 0 for s in Severity}
        for obs in self.observations:
            counts[obs.severity.value] += 1
        return counts

    @property
    def has_critical(self) -> bool:
        return any(o.severity is Severity.CRITIQUE for o in self.observations)
