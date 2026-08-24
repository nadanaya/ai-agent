from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


FONT_CANDIDATES = (
    ("NotoSansKR", Path("C:/Windows/Fonts/NotoSansKR-Regular.ttf")),
    ("MalgunGothic", Path("C:/Windows/Fonts/malgun.ttf")),
)


def export_markdown_pdf(markdown: str, output_dir: str, filename: str) -> str:
    path = Path(output_dir)
    path.mkdir(parents=True, exist_ok=True)
    pdf_path = path / filename
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    width, height = A4
    font_name = _register_korean_font()
    font_size = 10
    c.setFont(font_name, font_size)
    y = height - 50
    for line in markdown.splitlines():
        for wrapped in _wrap_line(line, font_name, font_size, width - 100):
            if y < 50:
                c.showPage()
                c.setFont(font_name, font_size)
                y = height - 50
            c.drawString(50, y, wrapped)
            y -= 16
    c.save()
    return str(pdf_path)


def _register_korean_font() -> str:
    for font_name, font_path in FONT_CANDIDATES:
        if font_path.exists():
            if font_name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(font_name, str(font_path)))
            return font_name
    return "Helvetica"


def _wrap_line(line: str, font_name: str, font_size: int, max_width: float) -> list[str]:
    if not line:
        return [""]
    chunks: list[str] = []
    current = ""
    for char in line:
        candidate = current + char
        if current and pdfmetrics.stringWidth(candidate, font_name, font_size) > max_width:
            chunks.append(current)
            current = char
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks
