"""PDF reports (reportlab).

Detailed:
    Every page carries the barangay and report title at the top, and at the
    bottom a Data Privacy Act notice, who generated the report and when, and
    "Page x of y". Text is drawn with DejaVu Sans (shipped with matplotlib), so
    names with accents or other letters print correctly. Every value that came
    from the database is escaped before it is placed in a Paragraph, so a name
    such as "A&B <i>" cannot change the layout.
"""

from collections.abc import Sequence
from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate, CondPageBreak, Frame, Image, KeepTogether, PageBreak, PageTemplate, Paragraph, Spacer,
    Table, TableStyle,
)

from app.exports.common import PRIVACY_LINES, ReportHeader
from app.models.reports import NO_ZONE, DashboardKpis, ResidentRecord, ZoneCount

FONT, FONT_BOLD = "DejaVu", "DejaVu-Bold"
CHUNK_ROWS = 280   # rows per table; reportlab slows down sharply on one huge table
ACCENT = colors.HexColor("#0e7c86")
SOFT = colors.HexColor("#e3f4f5")
INK = colors.HexColor("#06222e")
MUTED = colors.HexColor("#52707d")
LINE = colors.HexColor("#cddfe5")
_fonts_ready = False


def _register_fonts() -> None:
    global _fonts_ready
    if _fonts_ready:
        return
    folder = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    pdfmetrics.registerFont(TTFont(FONT, str(folder / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont(FONT_BOLD, str(folder / "DejaVuSans-Bold.ttf")))
    pdfmetrics.registerFontFamily(
        FONT, normal=FONT, bold=FONT_BOLD, italic=FONT, boldItalic=FONT_BOLD)
    _fonts_ready = True


def _styles() -> dict[str, ParagraphStyle]:
    _register_fonts()  # Paragraphs read their font as soon as they are made
    base = dict(fontName=FONT, textColor=INK, leading=11)
    return {
        "title": ParagraphStyle("title", fontName=FONT_BOLD, fontSize=15, leading=19,
                                textColor=INK, spaceAfter=4),
        "heading": ParagraphStyle("heading", fontName=FONT_BOLD, fontSize=10.5, leading=14,
                                  textColor=ACCENT, spaceBefore=10, spaceAfter=4),
        "body": ParagraphStyle("body", fontSize=8.5, **base),
        "small": ParagraphStyle("small", fontSize=7.5, **base),
        "smallbold": ParagraphStyle("smallbold", fontSize=7.5, fontName=FONT_BOLD,
                                    textColor=INK, leading=10),
        "head": ParagraphStyle("head", fontSize=7.5, fontName=FONT_BOLD,
                               textColor=colors.white, leading=10),
        "group": ParagraphStyle("group", fontSize=8, fontName=FONT_BOLD, textColor=INK,
                                leading=11),
        "muted": ParagraphStyle("muted", fontSize=8, fontName=FONT, textColor=MUTED, leading=11),
    }


def text(value: object, style: ParagraphStyle) -> Paragraph:
    """Summary: A Paragraph of plain text (markup characters are escaped)."""
    if value is None or value == "":
        value = "—"
    return Paragraph(escape(str(value)), style)


class _NumberedCanvas(Canvas):
    """Adds the header and footer, with "Page x of y", once the page count is known."""

    header: ReportHeader

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._saved_pages: list[dict] = []

    def showPage(self) -> None:  # noqa: N802 (reportlab's name)
        self._saved_pages.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total = len(self._saved_pages)
        for state in self._saved_pages:
            self.__dict__.update(state)
            self._decorate(total)
            super().showPage()
        super().save()

    def _decorate(self, total: int) -> None:
        width, height = self._pagesize
        left, right = 15 * mm, width - 15 * mm
        header = self.header
        self.setStrokeColor(ACCENT)
        self.setLineWidth(1.2)
        self.line(left, height - 15 * mm, right, height - 15 * mm)
        self.setFillColor(INK)
        self.setFont(FONT_BOLD, 9)
        self.drawString(left, height - 12 * mm, header.location)
        self.setFont(FONT, 9)
        self.drawRightString(right, height - 12 * mm, header.title)
        self.setStrokeColor(LINE)
        self.setLineWidth(0.5)
        self.line(left, 15 * mm, right, 15 * mm)
        self.setFillColor(MUTED)
        self.setFont(FONT, 6.5)
        self.drawString(left, 11.5 * mm, PRIVACY_LINES[0])
        self.drawString(left, 8.5 * mm, PRIVACY_LINES[1])
        self.drawString(
            left, 5.5 * mm,
            f"Generated by {header.generated_by} on {header.generated_at:%Y-%m-%d %H:%M}")
        self.setFont(FONT, 8)
        self.drawRightString(right, 5.5 * mm, f"Page {self._pageNumber} of {total}")


def _canvas_class(header: ReportHeader):
    return type("Canvas", (_NumberedCanvas,), {"header": header})


def _build(path: Path, header: ReportHeader, story: list, *, wide: bool = False) -> None:
    """Summary: Lay the story out on A4 pages and write the file."""
    _register_fonts()
    size = landscape(A4) if wide else A4
    document = BaseDocTemplate(
        str(path), pagesize=size, title=header.title, author="RBI System",
        subject=header.location, leftMargin=15 * mm, rightMargin=15 * mm,
        topMargin=20 * mm, bottomMargin=20 * mm)
    frame = Frame(document.leftMargin, document.bottomMargin, document.width, document.height,
                  id="body", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    document.addPageTemplates([PageTemplate(id="page", frames=[frame])])
    document.build(story, canvasmaker=_canvas_class(header))


def _table_style(extra: Sequence[tuple] = ()) -> TableStyle:
    return TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.25, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("FONTNAME", (0, 1), (-1, -1), FONT), ("FONTSIZE", (0, 1), (-1, -1), 7.5),
        ("LEADING", (0, 1), (-1, -1), 10), ("TEXTCOLOR", (0, 1), (-1, -1), INK),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        *extra,
    ])


def fit(value: object, style: ParagraphStyle, width: float):
    """Summary: A plain string when it fits the column, a wrapping Paragraph when it does not.

    Detailed:
        Plain strings are drawn literally (no markup to escape) and are much
        faster to lay out than Paragraphs, which matters in a 20,000 row list.
    """
    shown = "—" if value is None or value == "" else str(value)
    if pdfmetrics.stringWidth(shown, style.fontName, style.fontSize) <= width - 7:
        return shown
    return text(shown, style)


def _date(value: date | None) -> str:
    return "" if value is None else f"{value:%Y-%m-%d}"


# ------------------------------------------------------------
# Masterlist: residents grouped by household
# ------------------------------------------------------------
def masterlist(path: Path, header: ReportHeader, residents: Sequence[ResidentRecord]) -> int:
    """Summary: Every active resident, grouped by household, in address order.

    Args:
        path: File to write.
        header: Page header and footer facts.
        residents: Residents already in address order (zone, sitio, street, household, member).

    Returns:
        Number of residents printed.
    """
    styles = _styles()
    story = [text(header.title, styles["title"]),
             text(f"{len(residents):,} residents, grouped by household and listed by address.",
                  styles["muted"]), Spacer(1, 6)]
    widths = [10, 58, 24, 12, 20, 10, 20, 30]
    scale = (297 - 30) / sum(widths)
    columns = [width * scale * mm for width in widths]
    labels = ("No.", "Name", "Relationship", "Sex", "Born", "Age", "Civil status", "Occupation")
    rows = [[text(label, styles["head"]) for label in labels]]
    extra = []
    current = None
    for person in residents:
        if person.household_number != current:
            current = person.household_number
            if len(rows) >= CHUNK_ROWS:
                # A new table (and page) at a household boundary keeps layout time linear.
                story += [Table(rows, colWidths=columns, repeatRows=1, style=_table_style(extra)),
                          PageBreak()]
                rows, extra = [[text(label, styles["head"]) for label in labels]], []
            where = ", ".join(part for part in (
                f"{person.house_no} {person.street_name}", person.sitio_name, person.zone_name)
                if part)
            rows.append([text(f"Household {person.household_number}  ·  {where}",
                              styles["group"])] + [""] * 7)
            index = len(rows) - 1
            # NOSPLIT keeps a household heading together with its first member.
            extra += [("SPAN", (0, index), (-1, index)),
                      ("BACKGROUND", (0, index), (-1, index), SOFT),
                      ("NOSPLIT", (0, index), (-1, index + 1))]
        small = styles["small"]
        rows.append([
            fit(value, small, width) for value, width in zip((
                person.member_number, person.full_name, person.relationship_to_head, person.sex,
                _date(person.date_of_birth), person.age, person.marital_status,
                person.occupation), columns)])
    if len(rows) == 1:
        story.append(text("There are no residents to list.", styles["body"]))
    else:
        story.append(Table(rows, colWidths=columns, repeatRows=1, style=_table_style(extra)))
    _build(path, header, story, wide=True)
    return len(residents)


# ------------------------------------------------------------
# Residents by zone
# ------------------------------------------------------------
def by_zone(path: Path, header: ReportHeader, residents: Sequence[ResidentRecord],
            zones: Sequence[ZoneCount]) -> int:
    """Summary: One section per zone: a count line and the residents of that zone.

    Args:
        residents: Residents ordered by zone name, then address.
        zones: Zone totals (households and residents).
    """
    styles = _styles()
    story = [text(header.title, styles["title"]),
             text(f"{len(residents):,} residents in {sum(1 for z in zones if z.zone_name)} zones.", styles["muted"])]
    totals = {zone.zone_name: zone for zone in zones}
    widths = [22, 62, 12, 10, 20, 54]
    scale = (210 - 30) / sum(widths)
    columns = [width * scale * mm for width in widths]
    labels = ("Household", "Name", "Sex", "Age", "Born", "Address")
    start = 0
    while start < len(residents):
        zone_name = residents[start].zone_name
        end = start
        while end < len(residents) and residents[end].zone_name == zone_name:
            end += 1
        zone = totals.get(zone_name)
        story.append(CondPageBreak(60 * mm))
        households = f", {zone.household_count:,} households" if zone else ""
        story.append(text(f"{zone_name or NO_ZONE}: {end - start:,} residents{households}",
                          styles["heading"]))
        rows = [[text(label, styles["head"]) for label in labels]]
        for person in residents[start:end]:
            if len(rows) > CHUNK_ROWS:
                story += [Table(rows, colWidths=columns, repeatRows=1, style=_table_style()),
                          PageBreak()]
                rows = [[text(label, styles["head"]) for label in labels]]
            small = styles["small"]
            rows.append([
                fit(value, small, width) for value, width in zip((
                    person.household_number, person.full_name, person.sex, person.age,
                    _date(person.date_of_birth), ", ".join(part for part in (
                        f"{person.house_no} {person.street_name}", person.sitio_name) if part)),
                    columns)])
        story.append(Table(rows, colWidths=columns, repeatRows=1, style=_table_style()))
        start = end
    if not residents:
        story.append(text("There are no residents to list.", styles["body"]))
    _build(path, header, story)
    return len(residents)


# ------------------------------------------------------------
# Demographic summary with charts
# ------------------------------------------------------------
def summary(path: Path, header: ReportHeader, kpis: DashboardKpis, zones: Sequence[ZoneCount],
            civil: Sequence, charts: dict[str, bytes]) -> int:
    """Summary: KPI table, the four charts with their numbers, and a zone table.

    Args:
        charts: PNG bytes by key: "pyramid", "zones", "civil", "months".
    """
    styles = _styles()
    story = [text(header.title, styles["title"]),
             text(f"Situation on {header.generated_at:%B %d, %Y}.", styles["muted"]),
             Spacer(1, 6)]
    figures = [
        ("Residents", kpis.total_residents), ("Households", kpis.total_households),
        ("Average household size", f"{kpis.average_household_size:.2f}"),
        ("Male", kpis.male_count), ("Female", kpis.female_count),
        ("Minors (under 18)", kpis.minor_count), ("Aged 18 and over", kpis.voting_age_count),
        ("Seniors (60 and over)", kpis.senior_count),
        ("Added this month", kpis.new_this_month),
        ("Registrations waiting", kpis.pending_registrations),
    ]
    cells = [[text(label, styles["muted"]),
              text(f"{value:,}" if isinstance(value, int) else value, styles["smallbold"])]
             for label, value in figures]
    half = (len(cells) + 1) // 2
    grid = [cells[i] + cells[i + half] for i in range(half)]
    story.append(Table(grid, colWidths=[48 * mm, 28 * mm, 48 * mm, 28 * mm], style=TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, LINE), ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3)])))

    for key, title in (("pyramid", "Population by age and sex"),
                       ("zones", "Residents per zone"),
                       ("civil", "Civil status"),
                       ("months", "Residents registered per month (last 12 months)")):
        picture = Image(BytesIO(charts[key]), width=150 * mm, height=150 * mm * 3.6 / 6.4)
        story.append(KeepTogether([text(title, styles["heading"]), picture]))

    story.append(CondPageBreak(60 * mm))
    story.append(text("Zones", styles["heading"]))
    rows = [[text(label, styles["head"]) for label in
             ("Zone", "Households", "Residents", "Male", "Female")]]
    for zone in zones:
        rows.append([text(zone.label, styles["small"])] + [
            text(f"{value:,}", styles["small"]) for value in (
                zone.household_count, zone.inhabitant_count, zone.male_count, zone.female_count)])
    story.append(Table(rows, colWidths=[70 * mm] + [27.5 * mm] * 4, repeatRows=1,
                       style=_table_style()))
    story.append(text("Civil status", styles["heading"]))
    rows = [[text("Civil status", styles["head"]), text("Residents", styles["head"])]]
    rows += [[text(row.marital_status, styles["small"]),
              text(f"{row.inhabitant_count:,}", styles["small"])] for row in civil]
    story.append(Table(rows, colWidths=[70 * mm, 40 * mm], style=_table_style()))
    _build(path, header, story)
    return kpis.total_residents


# ------------------------------------------------------------
# One resident
# ------------------------------------------------------------
def resident_record(path: Path, header: ReportHeader, person: ResidentRecord,
                    members: Sequence[ResidentRecord]) -> int:
    """Summary: A resident's details and the other members of the household."""
    styles = _styles()
    story = [text(header.title, styles["title"]), text(person.full_name, styles["heading"])]
    details = [
        ("Date of birth", f"{_date(person.date_of_birth)} (age {person.age})"),
        ("Place of birth", person.place_of_birth), ("Sex", person.sex),
        ("Civil status", person.marital_status), ("Citizenship", person.citizenship),
        ("Occupation", person.occupation), ("Relationship to household head",
                                            person.relationship_to_head),
        ("Household", f"{person.household_number} (member {person.member_number})"),
        ("Address", person.full_address),
        ("Recorded on", f"{person.created_at:%Y-%m-%d}"),
    ]
    rows = [[text(label, styles["muted"]), text(value, styles["body"])] for label, value in details]
    story.append(Table(rows, colWidths=[55 * mm, 125 * mm], style=TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)])))
    story.append(text("Members of this household", styles["heading"]))
    rows = [[text(label, styles["head"]) for label in
             ("No.", "Name", "Relationship", "Sex", "Born", "Age")]]
    for member in members:
        rows.append([text(member.member_number, styles["small"]),
                     text(member.full_name, styles["small"]),
                     text(member.relationship_to_head, styles["small"]),
                     text(member.sex, styles["small"]),
                     text(_date(member.date_of_birth), styles["small"]),
                     text(member.age, styles["small"])])
    story.append(Table(rows, colWidths=[12 * mm, 70 * mm, 34 * mm, 18 * mm, 28 * mm, 18 * mm],
                       repeatRows=1, style=_table_style()))
    _build(path, header, story)
    return 1
