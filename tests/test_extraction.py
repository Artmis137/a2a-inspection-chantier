import pytest

from agent_to_agent.extraction import RuleBasedExtractor, split_notes
from agent_to_agent.models import Category, InspectionContext, Severity

extractor = RuleBasedExtractor()


def extract_one(line: str):
    report = extractor.extract(line, InspectionContext())
    assert len(report.observations) == 1
    return report.observations[0]


def test_split_notes_strips_bullets_and_blank_lines():
    assert split_notes("- a\n\n* b\n1) c\n") == ["a", "b", "c"]


def test_single_line_is_split_by_sentence():
    assert split_notes("Fissure poteau P1. Fuite en toiture.") == ["Fissure poteau P1", "Fuite en toiture"]


def test_crack_wider_than_threshold_is_major():
    obs = extract_one("Fissure verticale sur poteau P3 niveau R+1 axe B, ouverture 0,4 mm")
    assert obs.category is Category.FISSURE
    assert obs.severity is Severity.MAJEUR
    assert obs.element == "poteau P3"
    assert obs.location == "R+1, axe B"
    assert obs.measures[0].value == 0.4 and obs.measures[0].unit == "mm"


def test_thin_crack_is_minor():
    assert extract_one("Fissure dalle D2, 0,1 mm").severity is Severity.MINEUR


@pytest.mark.parametrize(
    ("line", "category", "severity"),
    [
        ("Garde-corps manquant en rive de dalle R+2", Category.SECURITE, Severity.CRITIQUE),
        ("Armatures apparentes et corrodées sous balcon B2", Category.CORROSION, Severity.MAJEUR),
        ("Traces d'humidité en pied de voile V4", Category.HUMIDITE, Severity.MINEUR),
        ("Léger nid de cailloux sur voile V7", Category.BETON, Severity.MINEUR),
        ("Réservations conformes au plan", Category.AUTRE, Severity.INFO),
    ],
)
def test_category_and_severity(line, category, severity):
    obs = extract_one(line)
    assert (obs.category, obs.severity) == (category, severity)


def test_summary_counts_every_severity():
    report = extractor.extract("Garde-corps absent\nFissure 0,1 mm", InspectionContext())
    assert report.summary == {"critique": 1, "majeur": 0, "mineur": 1, "info": 0}
