"""Transformation de notes de terrain brutes en observations structurées.

`ObservationExtractor` est le point d'extension : l'implémentation fournie ici est
déterministe (règles + expressions régulières), sans dépendance à un LLM. Elle sert
de référence testable ; une implémentation LLM respectera la même interface et
pourra être comparée à celle-ci sur le même jeu de notes.

Les seuils et mots-clés sont indicatifs : ils doivent être validés par l'équipe
technique avant tout usage contractuel.
"""

import re
import unicodedata
from typing import Protocol

from agent_to_agent.models import (
    Category,
    InspectionContext,
    InspectionReport,
    Measure,
    Observation,
    Severity,
    recommended_action,
)


class ObservationExtractor(Protocol):
    def extract(self, notes: str, context: InspectionContext) -> InspectionReport: ...


# Ordre = priorité : la première catégorie reconnue l'emporte.
# Les mots-clés sont comparés sur un texte sans accents et en minuscules.
CATEGORY_KEYWORDS: list[tuple[Category, tuple[str, ...]]] = [
    (
        Category.SECURITE,
        (
            "garde-corps",
            "garde corps",
            "epi",
            "casque",
            "harnais",
            "tremie",
            "balisage",
            "echafaud",
            "risque de chute",
            "non protege",
        ),
    ),
    (
        Category.CORROSION,
        (
            "corros",
            "rouill",
            "oxyd",
            "armature apparente",
            "armatures apparentes",
            "acier apparent",
            "aciers apparents",
        ),
    ),
    (Category.FISSURE, ("fissur", "lezard")),
    (Category.STRUCTURE, ("fleche", "tassement", "deversement", "flambement", "effondr")),
    (
        Category.HYDRAULIQUE,
        (
            "affouill",
            "ensabl",
            "envas",
            "obstru",
            "colmat",
            "bouche",
            "erosion",
            "submersion",
            "debordement",
            "exutoire",
        ),
    ),
    (
        Category.CHAUSSEE,
        (
            "nid de poule",
            "nids de poule",
            "nid-de-poule",
            "nids-de-poule",
            "orniere",
            "ravin",
            "tole ondulee",
            "bourbier",
            "perte de materiaux",
            "coupure",
            "impraticable",
        ),
    ),
    (
        Category.HUMIDITE,
        ("humid", "infiltr", "fuite", "condensation", "moisiss", "capillaire", "venue d'eau", "venues d'eau"),
    ),
    (
        Category.BETON,
        (
            "eclat",
            "epaufr",
            "nid de cailloux",
            "nids de cailloux",
            "segregation",
            "desagreg",
            "bullage",
            "reprise de betonnage",
        ),
    ),
    (
        Category.GEOMETRIE,
        ("aplomb", "planeit", "desaffleur", "tolerance", "alignement", "niveau bas", "niveau haut"),
    ),
]

SEVERITY_KEYWORDS: list[tuple[Severity, tuple[str, ...]]] = [
    (
        Severity.CRITIQUE,
        (
            "critique",
            "urgent",
            "danger",
            "grave",
            "effondr",
            "instable",
            "manquant",
            "absent",
            "non protege",
            "coupure",
            "coupee",
            "impraticable",
        ),
    ),
    (Severity.MAJEUR, ("majeur", "important", "significati", "traversant", "evolutive", "actif")),
    (Severity.MINEUR, ("mineur", "leger", "legere", "superficiel", "faible", "ponctuel")),
]

DEFAULT_SEVERITY: dict[Category, Severity] = {
    Category.SECURITE: Severity.MAJEUR,
    Category.STRUCTURE: Severity.MAJEUR,
    Category.CORROSION: Severity.MAJEUR,
    Category.FISSURE: Severity.MINEUR,
    Category.BETON: Severity.MINEUR,
    Category.HUMIDITE: Severity.MINEUR,
    Category.GEOMETRIE: Severity.MINEUR,
    Category.HYDRAULIQUE: Severity.MAJEUR,
    Category.CHAUSSEE: Severity.MINEUR,
    Category.AUTRE: Severity.INFO,
}

# Ouverture de fissure au-delà de laquelle on passe en "majeur" (valeur courante
# wmax = 0,3 mm de l'EC2 pour les classes d'exposition usuelles ; à adapter au projet).
CRACK_WIDTH_MAJOR_MM = 0.3

# Éléments d'ouvrage, écrits sans accents. Les plus longs d'abord ("mur de tete" avant "mur").
ELEMENTS = (
    "mur de tete",
    "poteau",
    "poutre",
    "voile",
    "dalle",
    "plancher",
    "mur",
    "linteau",
    "semelle",
    "longrine",
    "radier",
    "escalier",
    "balcon",
    "acrotere",
    "corniche",
    "pieu",
    "chevetre",
    "pile",
    "culee",
    "tablier",
    "facade",
    "toiture",
    "menuiserie",
    "dalot",
    "buse",
    "ponceau",
    "pont",
    "piste",
    "chaussee",
    "fosse",
    "exutoire",
    "perre",
    "gabion",
)

_ELEMENT_RE = re.compile(
    r"\b(?P<kind>" + "|".join(ELEMENTS) + r")s?\b(?:\s+(?P<ref>[A-Z]{1,3}\d+[a-z]?))?",
    re.IGNORECASE,
)
_LEVEL_RE = re.compile(
    r"\b(?:niveau\s+)?(?P<level>R\s?[+-]\s?\d+|RDC|rez-de-chauss[ée]e|sous-sol(?:\s*\d+)?|SS\d)\b",
    re.IGNORECASE,
)
_PK_RE = re.compile(r"\bPK\s?(?P<km>\d+)\s?\+\s?(?P<m>\d{1,3})\b", re.IGNORECASE)
_AXIS_RE = re.compile(r"\baxes?\s+(?P<axis>[A-Z0-9]{1,3}(?:\s*[-/]\s*[A-Z0-9]{1,3})?)\b")
_MEASURE_RE = re.compile(r"(?<![\w.,])(?P<value>\d+(?:[.,]\d+)?)\s?(?P<unit>mm|cm|m²|m2|ml|m|%)(?![\w²])")
_BULLET_RE = re.compile(r"^\s*(?:[-*•\u2013]|\d+[.)])\s*")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.;!?])\s+(?=[A-ZÀ-Ý])")


def normalize(text: str) -> str:
    """Minuscules sans accents, pour une détection de mots-clés robuste."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def strip_accents(text: str) -> str:
    """Retire les accents en conservant la casse (les références comme 'P3' restent intactes)."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def split_notes(notes: str) -> list[str]:
    """Une ligne = une observation ; un bloc d'une seule ligne est découpé par phrase."""
    lines = [_BULLET_RE.sub("", line).strip() for line in notes.splitlines()]
    lines = [line for line in lines if line]
    if len(lines) == 1:
        lines = [s.strip() for s in _SENTENCE_SPLIT_RE.split(lines[0]) if s.strip()]
    return [line.rstrip(" .;") for line in lines]


def detect_category(norm: str) -> Category:
    for category, keywords in CATEGORY_KEYWORDS:
        if any(k in norm for k in keywords):
            return category
    return Category.AUTRE


def parse_measures(text: str) -> list[Measure]:
    return [
        Measure(value=float(m["value"].replace(",", ".")), unit=m["unit"].replace("m2", "m²"), raw=m.group(0))
        for m in _MEASURE_RE.finditer(text)
    ]


def detect_severity(norm: str, category: Category, measures: list[Measure]) -> Severity:
    for severity, keywords in SEVERITY_KEYWORDS:
        if any(k in norm for k in keywords):
            return severity
    if category is Category.FISSURE:
        widths_mm = [m.value * (10 if m.unit == "cm" else 1) for m in measures if m.unit in ("mm", "cm")]
        if widths_mm and max(widths_mm) >= CRACK_WIDTH_MAJOR_MM:
            return Severity.MAJEUR
    return DEFAULT_SEVERITY[category]


def detect_element(text: str) -> str | None:
    match = _ELEMENT_RE.search(strip_accents(text))
    if not match:
        return None
    kind = normalize(match["kind"])
    return f"{kind} {match['ref']}" if match["ref"] else kind


def detect_location(text: str) -> str | None:
    parts: list[str] = []
    if level := _LEVEL_RE.search(text):
        parts.append(
            re.sub(r"\s+", "", level["level"]).upper()
            if level["level"].upper().startswith(("R", "SS"))
            else level["level"]
        )
    if pk := _PK_RE.search(text):
        parts.append(f"PK {int(pk['km'])}+{int(pk['m']):03d}")
    if axis := _AXIS_RE.search(text):
        parts.append(f"axe {axis['axis']}")
    return ", ".join(parts) or None


class RuleBasedExtractor:
    """Extracteur de référence, déterministe et sans appel réseau."""

    def extract(self, notes: str, context: InspectionContext) -> InspectionReport:
        observations: list[Observation] = []
        for index, line in enumerate(split_notes(notes), start=1):
            norm = normalize(line)
            category = detect_category(norm)
            measures = parse_measures(line)
            severity = detect_severity(norm, category, measures)
            observations.append(
                Observation(
                    id=f"OBS-{index:03d}",
                    description=line,
                    category=category,
                    severity=severity,
                    element=detect_element(line),
                    location=detect_location(line),
                    measures=measures,
                    recommended_action=recommended_action(category, severity),
                )
            )
        return InspectionReport(context=context, observations=observations)
