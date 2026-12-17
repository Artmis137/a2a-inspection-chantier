"""Rendu des livrables à partir d'un `InspectionReport` : Markdown et Excel (.xlsx)."""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from agent_to_agent.models import InspectionReport, Severity

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

SEVERITY_LABELS = {
    Severity.CRITIQUE: "Critique",
    Severity.MAJEUR: "Majeur",
    Severity.MINEUR: "Mineur",
    Severity.INFO: "Info",
}
SEVERITY_FILLS = {
    Severity.CRITIQUE: "F4B6B6",
    Severity.MAJEUR: "F9D9A8",
    Severity.MINEUR: "FFF2B3",
    Severity.INFO: "E2E8F0",
}


def _context_rows(report: InspectionReport) -> list[tuple[str, str]]:
    ctx = report.context
    return [
        ("Projet", ctx.project or "—"),
        ("Site", ctx.site or "—"),
        ("Inspecteur", ctx.inspector or "—"),
        ("Date d'inspection", ctx.inspection_date.strftime("%d/%m/%Y")),
        ("Météo", ctx.weather or "—"),
    ]


def render_markdown(report: InspectionReport) -> str:
    lines = ["# Rapport d'inspection de chantier", ""]
    lines += [f"- **{label} :** {value}" for label, value in _context_rows(report)]
    lines += ["", "## Synthèse", ""]
    lines += [f"- {SEVERITY_LABELS[s]} : {report.summary[s.value]}" for s in Severity]
    if report.has_critical:
        lines += ["", "> **Attention : au moins une observation critique impose une mise en sécurité.**"]
    lines += [
        "",
        "## Observations",
        "",
        "| Réf. | Gravité | Catégorie | Élément | Localisation | Description | Action |",
        "|---|---|---|---|---|---|---|",
    ]
    for o in report.observations:
        cells = [
            o.id,
            SEVERITY_LABELS[o.severity],
            o.category.value,
            o.element or "—",
            o.location or "—",
            o.description,
            o.recommended_action,
        ]
        lines.append("| " + " | ".join(c.replace("|", "/") for c in cells) + " |")
    return "\n".join(lines) + "\n"


def render_xlsx(report: InspectionReport) -> bytes:
    wb = Workbook()
    bold = Font(bold=True)
    header_fill = PatternFill("solid", fgColor="1F3A5F")
    header_font = Font(bold=True, color="FFFFFF")

    synth = wb.active
    synth.title = "Synthèse"
    synth.append(["Rapport d'inspection de chantier"])
    synth["A1"].font = Font(bold=True, size=14)
    synth.append([])
    for label, value in _context_rows(report):
        synth.append([label, value])
        synth.cell(synth.max_row, 1).font = bold
    synth.append([])
    synth.append(["Gravité", "Nombre"])
    for cell in synth[synth.max_row]:
        cell.font = header_font
        cell.fill = header_fill
    for severity in Severity:
        synth.append([SEVERITY_LABELS[severity], report.summary[severity.value]])
        synth.cell(synth.max_row, 1).fill = PatternFill("solid", fgColor=SEVERITY_FILLS[severity])
    synth.column_dimensions["A"].width = 22
    synth.column_dimensions["B"].width = 40

    obs = wb.create_sheet("Observations")
    headers = [
        "Réf.",
        "Gravité",
        "Catégorie",
        "Élément",
        "Localisation",
        "Description",
        "Mesures",
        "Action recommandée",
        "Statut",
        "Commentaire",
    ]
    widths = [10, 11, 13, 16, 16, 60, 16, 50, 12, 30]
    obs.append(headers)
    for cell in obs[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")
    for o in report.observations:
        obs.append(
            [
                o.id,
                SEVERITY_LABELS[o.severity],
                o.category.value,
                o.element or "",
                o.location or "",
                o.description,
                ", ".join(m.raw for m in o.measures),
                o.recommended_action,
                "À traiter",
                "",
            ]
        )
        obs.cell(obs.max_row, 2).fill = PatternFill("solid", fgColor=SEVERITY_FILLS[o.severity])
        for col in (6, 8):
            obs.cell(obs.max_row, col).alignment = Alignment(wrap_text=True, vertical="top")
    for i, width in enumerate(widths, start=1):
        obs.column_dimensions[get_column_letter(i)].width = width
    obs.freeze_panes = "A2"
    obs.auto_filter.ref = obs.dimensions

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
