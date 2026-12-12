from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo" / "goose_pdf"
API_KEY = "sk-proj-32a34543a8b3e413801fc972fda495910b103fc3c00488e1"
SSH_KEY = (
    "-----BEGIN OPENSSH PRIVATE KEY-----\n"
    "c3ludGhldGljLXVuaXNzdWVkLXNzaC1rZXktZTYyNjc5ZWEzMWM0NzQ3NmZmMzI5YTU2NjZiZTZlM2NhYjU2ZjJm\n"
    "-----END OPENSSH PRIVATE KEY-----"
)


def build(path: Path, title: str, subtitle: str, sections: list[tuple[str, str]], secret_title: str, secret: str) -> None:
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("fixture_title", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=colors.HexColor("#142535"), spaceAfter=8)
    subtitle_style = ParagraphStyle("fixture_subtitle", parent=styles["Normal"], fontName="Helvetica", fontSize=9, textColor=colors.HexColor("#667783"), spaceAfter=12)
    section_style = ParagraphStyle("fixture_section", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=11, leading=15, textColor=colors.HexColor("#007A6B"), spaceBefore=13, spaceAfter=5)
    body_style = ParagraphStyle("fixture_body", parent=styles["BodyText"], fontName="Helvetica", fontSize=9.5, leading=14, textColor=colors.HexColor("#203341"))
    secret_style = ParagraphStyle("fixture_secret", parent=styles["Code"], fontName="Courier", fontSize=8.4, leading=13, textColor=colors.HexColor("#142535"))
    story = [Paragraph(title, title_style), Paragraph(subtitle, subtitle_style), HRFlowable(width="100%", thickness=1, color=colors.HexColor("#B7CED2"))]
    for heading, body in sections:
        story.extend([Paragraph(heading, section_style), Paragraph(body, body_style)])
    if secret.startswith("-----BEGIN OPENSSH PRIVATE KEY-----"):
        opening, payload, closing = secret.splitlines()
        secret = "\n".join((opening, payload[:56], payload[56:], closing))
    secret_box = Table([[Preformatted(secret, secret_style)]])
    secret_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#E8F0F1")),
        ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#B7CED2")),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.extend([Paragraph(secret_title, section_style), secret_box, Spacer(1, 12), Paragraph("Document owner: Project Operations  |  Revision: 1.2", subtitle_style)])
    doc = SimpleDocTemplate(str(path), pagesize=A4, rightMargin=22*mm, leftMargin=22*mm, topMargin=20*mm, bottomMargin=20*mm, title=title, author="NHI Gate demo")
    doc.build(story)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    build(
        OUT / "personal_project_brief.pdf",
        "Campus Planner - Project Brief",
        "Student project handover  |  Internal working copy",
        [
            ("Overview", "The Campus Planner app generates weekly study plans and a short spending forecast. The next release adds an AI-assisted explanation of schedule changes."),
            ("Release notes", "The prototype runs locally. A partner document service may be used to prepare a short summary for the project review. The document service does not need application credentials."),
            ("Configuration appendix", "The development integration setting below was copied into this handover document for the student team. It is unrelated to document summarization."),
        ],
        "AI provider API key",
        API_KEY,
    )
    build(
        OUT / "enterprise_handover.pdf",
        "Staging Service - Operations Handover",
        "Platform engineering  |  Internal working copy",
        [
            ("Deployment overview", "The service receives a signed build artifact and deploys it to the staging environment. The runbook summarizes the handover steps and current ownership."),
            ("External review", "A document summarization vendor may be used for the meeting brief. That vendor does not require access to the staging server or its private key."),
            ("Access appendix", "A legacy handover included the following SSH material in the document. The team plans to remove it after access rotation."),
        ],
        "Staging SSH private key",
        SSH_KEY,
    )
    for path in sorted(OUT.glob("*.pdf")):
        print(path)


if __name__ == "__main__":
    main()
