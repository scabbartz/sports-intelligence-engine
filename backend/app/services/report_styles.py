"""
Shared PDF styling for assessment reports — fonts, palette, and paragraph styles.

Registers the Poppins font family (Regular/Medium/SemiBold/Bold) with ReportLab,
falling back to Helvetica if the TTF files are missing so report generation never
hard-fails on a missing asset.
"""
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

FONT_REGULAR = "Helvetica"
FONT_MEDIUM = "Helvetica"
FONT_SEMIBOLD = "Helvetica-Bold"
FONT_BOLD = "Helvetica-Bold"

try:
    pdfmetrics.registerFont(TTFont("Poppins", str(FONTS_DIR / "Poppins-Regular.ttf")))
    pdfmetrics.registerFont(TTFont("Poppins-Medium", str(FONTS_DIR / "Poppins-Medium.ttf")))
    pdfmetrics.registerFont(TTFont("Poppins-SemiBold", str(FONTS_DIR / "Poppins-SemiBold.ttf")))
    pdfmetrics.registerFont(TTFont("Poppins-Bold", str(FONTS_DIR / "Poppins-Bold.ttf")))
    pdfmetrics.registerFontFamily(
        "Poppins",
        normal="Poppins",
        bold="Poppins-Bold",
        italic="Poppins",
        boldItalic="Poppins-Bold",
    )
    FONT_REGULAR = "Poppins"
    FONT_MEDIUM = "Poppins-Medium"
    FONT_SEMIBOLD = "Poppins-SemiBold"
    FONT_BOLD = "Poppins-Bold"
except Exception:
    # Falls back to Helvetica — registered above as the default.
    pass


# ---------------------------------------------------------------------------
# Per-assessment accent palette
# ---------------------------------------------------------------------------
PALETTE: dict[str, dict[str, str]] = {
    "squat_assessment": {"accent": "#1a5276", "accent_light": "#eaf2f8"},
    "single_leg_squat": {"accent": "#117a65", "accent_light": "#e8f6f3"},
    "vertical_jump": {"accent": "#7d3c98", "accent_light": "#f4ecf7"},
    "sprint_analysis": {"accent": "#b9770e", "accent_light": "#fef5e7"},
    "balance_assessment": {"accent": "#1f618d", "accent_light": "#eaf2f8"},
    "canoe_v1": {"accent": "#148f77", "accent_light": "#e8f8f5"},
    "default": {"accent": "#1a5276", "accent_light": "#eaf2f8"},
}


def get_palette(assessment_type: str) -> dict[str, str]:
    return PALETTE.get(assessment_type, PALETTE["default"])


# ---------------------------------------------------------------------------
# Shared paragraph styles
# ---------------------------------------------------------------------------

def build_styles(accent: str) -> dict[str, ParagraphStyle]:
    """Build the shared set of paragraph styles for a given accent color."""
    base = getSampleStyleSheet()
    accent_color = colors.HexColor(accent)

    return {
        "title": ParagraphStyle(
            "SIETitle",
            parent=base["Heading1"],
            fontName=FONT_BOLD,
            fontSize=20,
            leading=24,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#1c2833"),
            spaceAfter=2 * mm,
        ),
        "subtitle": ParagraphStyle(
            "SIESubtitle",
            parent=base["Normal"],
            fontName=FONT_MEDIUM,
            fontSize=11,
            leading=14,
            alignment=TA_CENTER,
            textColor=accent_color,
            spaceAfter=5 * mm,
        ),
        "section_header": ParagraphStyle(
            "SIESectionHeader",
            parent=base["Heading2"],
            fontName=FONT_SEMIBOLD,
            fontSize=13,
            leading=16,
            spaceBefore=6 * mm,
            spaceAfter=3 * mm,
            textColor=accent_color,
        ),
        "info": ParagraphStyle(
            "SIEInfo",
            parent=base["Normal"],
            fontName=FONT_REGULAR,
            fontSize=10,
            leading=14,
        ),
        "narrative": ParagraphStyle(
            "SIENarrative",
            parent=base["Normal"],
            fontName=FONT_REGULAR,
            fontSize=10,
            leading=15,
            spaceBefore=2 * mm,
            spaceAfter=4 * mm,
        ),
        "footer": ParagraphStyle(
            "SIEFooter",
            parent=base["Normal"],
            fontName=FONT_REGULAR,
            fontSize=8,
            textColor=colors.grey,
            alignment=TA_CENTER,
        ),
        "cell": ParagraphStyle(
            "SIECell",
            parent=base["Normal"],
            fontName=FONT_REGULAR,
            fontSize=9,
            leading=12,
            alignment=TA_LEFT,
        ),
        "cell_header": ParagraphStyle(
            "SIECellHeader",
            parent=base["Normal"],
            fontName=FONT_SEMIBOLD,
            fontSize=9,
            leading=12,
            alignment=TA_LEFT,
            textColor=colors.white,
        ),
        "score_value": ParagraphStyle(
            "SIEScoreValue",
            parent=base["Normal"],
            fontName=FONT_BOLD,
            fontSize=22,
            leading=26,
            alignment=TA_CENTER,
            textColor=accent_color,
        ),
        "score_status": ParagraphStyle(
            "SIEScoreStatus",
            parent=base["Normal"],
            fontName=FONT_SEMIBOLD,
            fontSize=11,
            leading=14,
            alignment=TA_CENTER,
            textColor=accent_color,
        ),
        "score_label": ParagraphStyle(
            "SIEScoreLabel",
            parent=base["Normal"],
            fontName=FONT_MEDIUM,
            fontSize=9,
            leading=12,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#566573"),
        ),
    }
