"""Generate crisp starter cover images (PNG) and real multi-page PDF manuals for seeding."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def generate_cover_image(
    output_path: Path,
    title: str,
    category: str,
    level: str,
    accent_hex: str = "#2563EB",
) -> None:
    """Create a clean, light-themed educational manual cover PNG (640x400)."""
    width, height = 640, 400
    img = Image.new("RGB", (width, height), "#FFFFFF")
    draw = ImageDraw.Draw(img)

    accent = tuple(int(accent_hex.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
    navy = (20, 33, 61)
    muted = (90, 106, 133)
    light_bg = (245, 247, 250)

    # Subtle light gradient band background
    draw.rectangle([0, 0, width, height], fill=light_bg)
    draw.rectangle([0, 0, width, 12], fill=accent)

    # Soft decorative geometric circles
    soft_accent = tuple(min(255, int(c * 0.14 + 255 * 0.86)) for c in accent)
    draw.ellipse([430, -90, 740, 220], fill=soft_accent)
    draw.ellipse([490, 210, 760, 480], fill=(232, 238, 250))

    # Crisp diagonal accent bars
    draw.rounded_rectangle([38, 42, 210, 72], radius=15, fill=accent)
    cat_font = _load_font(14, bold=True)
    badge_text = category[:22].upper()
    draw.text((52, 49), badge_text, fill=(255, 255, 255), font=cat_font)

    # Brand mark top right
    brand_font = _load_font(13, bold=True)
    draw.text((402, 49), "NEURAL NEXUS AI", fill=navy, font=brand_font)

    # Wrap title cleanly
    title_font = _load_font(30, bold=True)
    words = title.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if len(trial) <= 24:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)

    y = 118
    for line in lines[:3]:
        draw.text((40, y), line, fill=navy, font=title_font)
        y += 40

    # Subtitle line
    sub_font = _load_font(16, bold=False)
    draw.text((40, height - 102), "Official Training Manual • Practical Edition", fill=muted, font=sub_font)

    # Footer bar
    draw.line([(40, height - 66), (width - 40, height - 66)], fill=(218, 225, 238), width=2)
    meta_font = _load_font(15, bold=True)
    draw.text((40, height - 48), f"LEVEL: {level.upper()}", fill=accent, font=meta_font)
    draw.text((width - 170, height - 48), "PDF EDITION", fill=navy, font=meta_font)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="PNG")


def generate_sample_pdf(
    output_path: Path,
    title: str,
    category: str,
    level: str,
    short_description: str,
    modules: list[tuple[str, str]],
) -> int:
    """Create a real, valid, downloadable educational PDF manual and return its byte size."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=title,
        author="Neural Nexus AI Institute",
    )

    styles = getSampleStyleSheet()
    navy = colors.HexColor("#14213D")
    blue = colors.HexColor("#2563EB")
    light_bg = colors.HexColor("#F5F7FA")
    slate = colors.HexColor("#475569")

    s_brand = ParagraphStyle("Brand", parent=styles["Normal"], fontSize=10, textColor=blue, spaceAfter=6)
    s_title = ParagraphStyle("Title", parent=styles["Title"], fontSize=24, leading=30, textColor=navy, alignment=0, spaceAfter=10)
    s_sub = ParagraphStyle("Sub", parent=styles["Normal"], fontSize=12, leading=18, textColor=slate, spaceAfter=18)
    s_h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=14, textColor=navy, spaceBefore=14, spaceAfter=6)
    s_body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=10.5, leading=16, textColor=colors.HexColor("#1E293B"), spaceAfter=8)

    story = [
        Paragraph("NEURAL NEXUS AI INSTITUTE  •  TRAINING MANUAL", s_brand),
        Paragraph(title, s_title),
        Paragraph(short_description, s_sub),
    ]

    meta_table = Table(
        [
            ["Category", "Difficulty Level", "Publisher", "Contact"],
            [category, level, "Neural Nexus AI Institute", "9717466928"],
        ],
        colWidths=[50 * mm, 38 * mm, 50 * mm, 32 * mm],
    )
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), navy),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("BACKGROUND", (0, 1), (-1, 1), light_bg),
                ("TEXTCOLOR", (0, 1), (-1, 1), navy),
                ("PADDING", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 14))

    story.append(Paragraph("Curriculum Overview & Core Modules", s_h2))
    for idx, (m_title, m_desc) in enumerate(modules, start=1):
        story.append(Paragraph(f"<b>Module {idx}: {m_title}</b>", s_body))
        story.append(Paragraph(m_desc, s_body))

    story.append(Spacer(1, 18))
    story.append(
        Paragraph(
            "<b>About This Manual:</b> Prepared by Neural Nexus AI Institute — "
            "Empowering the Future with Artificial Intelligence. For live cohorts, mentoring, "
            "and industry-ready projects, reach us at 9717466928.",
            ParagraphStyle("FooterNote", parent=s_body, fontSize=9.5, textColor=slate),
        )
    )

    doc.build(story)
    return output_path.stat().st_size
