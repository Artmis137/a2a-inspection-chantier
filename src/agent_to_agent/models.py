"""Modèle de données d'une inspection de chantier.

C'est le contrat public de l'agent : le JSON renvoyé dans l'artefact `inspection.json`
suit exactement ces schémas. Toute modification incompatible impose d'incrémenter
`SCHEMA_VERSION` (les systèmes consommateurs s'appuient dessus).
"""

from datetime import UTC, date, datetime
from enum import StrEnum

from pydantic import BaseModel, Field, computed_field

SCHEMA_VERSION = "1.0"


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
    AUTRE = "autre"


RECOMMENDED_ACTIONS: dict[Severity, str] = {
    Severity.CRITIQUE: "Mise en sécurité immédiate de la zone, avis du BET structure sous 24 h.",
    Severity.MAJEUR: "Reprise à programmer sous 15 jours, validation par l'ingénieur responsable.",
    Severity.MINEUR: "À surveiller, reprise lors des finitions.",
    Severity.INFO: "Aucune action requise.",
}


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
