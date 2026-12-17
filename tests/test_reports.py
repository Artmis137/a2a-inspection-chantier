from io import BytesIO

from openpyxl import load_workbook

from agent_to_agent.extraction import RuleBasedExtractor
from agent_to_agent.models import InspectionContext
from agent_to_agent.reports import render_markdown, render_xlsx

NOTES = "Garde-corps manquant R+2\nFissure poteau P3 0,4 mm\nRéservations conformes"
REPORT = RuleBasedExtractor().extract(NOTES, InspectionContext(project="Projet X"))


def test_markdown_flags_critical_and_lists_every_observation():
    md = render_markdown(REPORT)
    assert "Projet X" in md
    assert "Attention" in md
    assert md.count("| OBS-") == 3


def test_xlsx_has_one_row_per_observation():
    wb = load_workbook(BytesIO(render_xlsx(REPORT)))
    assert wb.sheetnames == ["Synthèse", "Observations"]
    rows = list(wb["Observations"].iter_rows(min_row=2, values_only=True))
    assert [r[0] for r in rows] == ["OBS-001", "OBS-002", "OBS-003"]
    assert rows[0][1] == "Critique"
