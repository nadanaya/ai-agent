from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


FONT_NAME = "KoreanFont"
FONT_CANDIDATES = (
    Path.cwd() / "NanumGothic.ttf",
    Path(__file__).resolve().parents[3] / "NanumGothic.ttf",
    Path(__file__).resolve().parents[2] / "NanumGothic.ttf",
    Path("C:/Windows/Fonts/malgun.ttf"),
)


def _resolve_font_path() -> Path | None:
    for font_path in FONT_CANDIDATES:
        if font_path.exists():
            return font_path
    return None


FONT_PATH = _resolve_font_path()

if FONT_PATH is not None:
    pdfmetrics.registerFont(TTFont(FONT_NAME, str(FONT_PATH)))
else:
    print("[warning] Korean font was not found. Korean text may not render correctly in PDFs.")


def _flush_table(story: list, table_data: list[list[Paragraph]]) -> None:
    if not table_data:
        return

    col_count = len(table_data[0])
    col_width = 532 / col_count if col_count else None
    table = Table(table_data, colWidths=[col_width] * col_count)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F7FAFC")),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#1A1F2C")),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 10))


def generate_pdf(report: str, metadata: dict, filename: str) -> None:
    styles = getSampleStyleSheet()
    chosen_font = FONT_NAME if FONT_PATH is not None else "Helvetica"

    title_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Heading1"],
        fontName=chosen_font,
        fontSize=22,
        leading=28,
        textColor=colors.HexColor("#1A1F2C"),
        spaceAfter=15,
    )
    subtitle_style = ParagraphStyle(
        "DocSubtitle",
        parent=styles["Heading2"],
        fontName=chosen_font,
        fontSize=13,
        leading=18,
        textColor=colors.HexColor("#2D3748"),
        spaceBefore=14,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "DocBody",
        parent=styles["Normal"],
        fontName=chosen_font,
        fontSize=10,
        leading=17,
        textColor=colors.HexColor("#2D3748"),
        spaceAfter=5,
    )
    table_text_style = ParagraphStyle(
        "DocTableText",
        parent=styles["Normal"],
        fontName=chosen_font,
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#2D3748"),
    )

    story = []
    table_data: list[list[Paragraph]] = []

    for line in report.splitlines():
        clean_line = line.strip()

        if clean_line.startswith("|"):
            if "---" in clean_line:
                continue
            cells = [cell.strip() for cell in clean_line.split("|")][1:-1]
            table_data.append([Paragraph(cell.replace("**", ""), table_text_style) for cell in cells])
            continue

        _flush_table(story, table_data)
        table_data = []

        if not clean_line:
            story.append(Spacer(1, 5))
            continue
        if clean_line.startswith("---"):
            continue

        text = clean_line.replace("**", "")
        if text.startswith("# "):
            story.append(Paragraph(text[2:].strip(), title_style))
        elif text.startswith("##") or text.startswith("###"):
            story.append(Paragraph(text.replace("#", "").strip(), subtitle_style))
        elif text.startswith("- "):
            story.append(Paragraph(f"• {text[2:].strip()}", body_style))
        else:
            story.append(Paragraph(text.strip(), body_style))

    _flush_table(story, table_data)

    doc = SimpleDocTemplate(
        filename,
        pagesize=letter,
        leftMargin=40,
        rightMargin=40,
        topMargin=40,
        bottomMargin=40,
    )
    doc.build(story)
