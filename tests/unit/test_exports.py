"""Charts, PDF and Excel files, built from plain rows (no database)."""

import re
from datetime import date, datetime
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from app.exports import chart_renderer, excel_exporter, pdf_exporter
from app.exports.common import ReportHeader
from app.exports.excel_exporter import SheetData, safe_text
from app.models.reports import (
    CivilCount, DashboardKpis, MonthCount, PyramidRow, ResidentRecord, ZoneCount,
)
from app.services.dashboard_service import last_twelve_months
from app.services.report_service import address_order

PNG = b"\x89PNG\r\n\x1a\n"
HEADER = ReportHeader(
    "Test report", "Sample Barangay, Sample City, Sample Province", "Ana Admin (ana)",
    datetime(2026, 12, 2, 9, 30))


def person(number=1, household="HH-0001", zone="Zone 1", street="Rizal Street", sitio=None,
           last="Santos", first="Ana", **overrides) -> ResidentRecord:
    values = dict(
        inhabitant_id=number, household_number=household, member_number=number,
        relationship_to_head="Head", last_name=last, first_name=first,
        full_name=f"{last}, {first}", date_of_birth=date(1990, 5, 17), age=36,
        age_group="Adult (18-59)", place_of_birth="Sample City", sex="Female",
        marital_status="Single", citizenship="Filipino", occupation=None, house_no="12",
        street_name=street, zone_name=zone, sitio_name=sitio,
        full_address=f"12 {street}, {zone}", created_at=datetime(2026, 12, 1, 8, 0))
    values.update(overrides)
    return ResidentRecord(**values)


KPIS = DashboardKpis(
    total_residents=3, total_households=2, average_household_size=1.5, male_count=1,
    female_count=2, minor_count=1, voting_age_count=2, senior_count=0, new_this_month=3,
    pending_registrations=0)


# ------------------------------------------------------------
# Charts
# ------------------------------------------------------------
PYRAMID = [PyramidRow(0, "0-4", "Male", 4), PyramidRow(0, "0-4", "Female", 5),
           PyramidRow(20, "20-24", "Female", 9), PyramidRow(80, "80+", "Male", 1)]
ZONES = [ZoneCount(1, "Zone 1", 2, 10, 4, 6), ZoneCount(2, "Zone 2", 1, 3, 1, 2)]
CIVIL = [CivilCount("Single", 8), CivilCount("Married", 5)]
MONTHS = [MonthCount("2026-11", 4), MonthCount("2026-12", 9)]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_every_chart_draws_in_both_themes(theme):
    for picture in (
        chart_renderer.pyramid_chart(PYRAMID, theme), chart_renderer.zone_chart(ZONES, theme),
        chart_renderer.civil_status_chart(CIVIL, theme),
        chart_renderer.monthly_chart(MONTHS, theme),
    ):
        assert picture.startswith(PNG) and len(picture) > 3000


def test_charts_follow_the_theme():
    assert chart_renderer.zone_chart(ZONES, "light") != chart_renderer.zone_chart(ZONES, "dark")
    assert chart_renderer.zone_chart(ZONES, "nonsense") == chart_renderer.zone_chart(ZONES, "light")


def test_empty_data_draws_a_message_not_an_error():
    for picture in (
        chart_renderer.pyramid_chart([]), chart_renderer.zone_chart([]),
        chart_renderer.civil_status_chart([]), chart_renderer.monthly_chart([]),
        chart_renderer.zone_chart([ZoneCount(1, "Zone 1", 0, 0, 0, 0)]),
        chart_renderer.monthly_chart([MonthCount("2026-12", 0)]),
    ):
        assert picture.startswith(PNG)


def test_many_zones_fold_into_other():
    zones = [ZoneCount(i, f"Zone {i}", 1, i, 0, i) for i in range(1, 30)]
    assert chart_renderer.zone_chart(zones).startswith(PNG)


def test_month_labels():
    assert chart_renderer.month_label("2026-12") == "Dec 2026"
    assert chart_renderer.month_label("2027-01") == "Jan 2027"


def test_last_twelve_months_fills_gaps_and_crosses_the_year():
    months = last_twelve_months((MonthCount("2026-12", 9), MonthCount("2026-03", 2)),
                                date(2026, 12, 2))
    assert [m.month_label for m in months][0] == "2026-01"
    assert [m.month_label for m in months][-1] == "2026-12"
    assert len(months) == 12 and {m.month_label: m.registered_count for m in months}[
        "2026-03"] == 2
    early = last_twelve_months((), date(2027, 2, 10))
    assert early[0].month_label == "2026-03" and early[-1].month_label == "2027-02"
    assert all(m.registered_count == 0 for m in early)


# ------------------------------------------------------------
# Address order
# ------------------------------------------------------------
def test_address_order_groups_by_zone_street_household_and_member():
    people = [
        person(2, "HH-0002", zone="Zone 2", street="Luna Street"),
        person(2, "HH-0001", zone="Zone 1", street="Rizal Street"),
        person(1, "HH-0001", zone="Zone 1", street="Rizal Street"),
        person(1, "HH-0009", zone="zone 1", street="Aguinaldo Street"),
    ]
    ordered = address_order(people)
    assert [(p.zone_name, p.street_name, p.household_number, p.member_number)
            for p in ordered] == [
        ("zone 1", "Aguinaldo Street", "HH-0009", 1), ("Zone 1", "Rizal Street", "HH-0001", 1),
        ("Zone 1", "Rizal Street", "HH-0001", 2), ("Zone 2", "Luna Street", "HH-0002", 2)]


# ------------------------------------------------------------
# Excel
# ------------------------------------------------------------
@pytest.mark.parametrize("text, expected", [
    ("=1+1", "'=1+1"), ("+cmd", "'+cmd"), ("-5", "'-5"), ("@SUM(A1)", "'@SUM(A1)"),
    ("\tTab", "'\tTab"), ("Santos", "Santos"), ("A-B", "A-B"), ("", ""),
])
def test_formulas_cannot_be_smuggled_into_excel(text, expected):
    assert safe_text(text) == expected


def test_workbook_layout_and_values(tmp_path):
    path = tmp_path / "book.xlsx"
    sheets = [
        SheetData("Residents", ("Name", "Born", "Seen", "Size"), [
            ("=HYPERLINK(\"http://x\")", date(1990, 5, 17), datetime(2026, 12, 1, 8, 5),
             Decimal("3.5")),
            (None, None, None, 2)]),
        SheetData("x" * 50, ("A",), []),
    ]
    rows = excel_exporter.write_workbook(path, HEADER, sheets, [("Residents", "2")])
    assert rows == 2

    book = load_workbook(path)
    assert book.sheetnames[0] == "About" and len(book.sheetnames[2]) == 31
    about = {row[0].value: row[1].value for row in book["About"].iter_rows()}
    assert about["Report"] == "Test report" and about["Generated by"] == "Ana Admin (ana)"
    assert about["Generated on"] == "2026-12-02 09:30" and "Data Privacy Act" in about["Notice"]
    sheet = book["Residents"]
    assert sheet.freeze_panes == "A2" and sheet.auto_filter.ref == "A1:D3"
    assert sheet["A2"].value == "'=HYPERLINK(\"http://x\")"      # shown as text, never run
    assert sheet["B2"].number_format == "yyyy-mm-dd" and sheet["B2"].value.date() == date(1990, 5, 17)
    assert sheet["C2"].number_format == "yyyy-mm-dd hh:mm"
    assert sheet["D2"].value == 3.5 and sheet["A3"].value is None
    assert book[book.sheetnames[2]].auto_filter.ref is None     # no rows, no filter


# ------------------------------------------------------------
# PDF
# ------------------------------------------------------------
def pages(path) -> int:
    return len(re.findall(rb"/Type\s*/Page[^s]", path.read_bytes()))


def test_masterlist_pdf_survives_hostile_names_and_paginates(tmp_path):
    people = [person(1, "HH-0001", last="A&B <b>bold</b>", first="Zoë"),
              person(2, "HH-0001", last="=cmd", first="Ñandú", occupation="<script>")]
    for number in range(3, 200):
        people.append(person(number, f"HH-{number:04d}", last=f"Name{number}"))
    path = tmp_path / "masterlist.pdf"
    assert pdf_exporter.masterlist(path, HEADER, people) == len(people)
    data = path.read_bytes()
    assert data.startswith(b"%PDF") and b"DejaVu" in data
    assert pages(path) > 3


def test_masterlist_pdf_with_no_residents(tmp_path):
    path = tmp_path / "empty.pdf"
    assert pdf_exporter.masterlist(path, HEADER, []) == 0
    assert pages(path) == 1


def test_other_pdfs_build(tmp_path):
    people = address_order([person(1, "HH-0001"), person(2, "HH-0001", zone="Zone 2"),
                            person(1, "HH-0002", zone="Zone 2", first="O'Neil <x>")])
    assert pdf_exporter.by_zone(tmp_path / "zone.pdf", HEADER, people, ZONES) == 3
    charts = {"pyramid": chart_renderer.pyramid_chart(PYRAMID),
              "zones": chart_renderer.zone_chart(ZONES),
              "civil": chart_renderer.civil_status_chart(CIVIL),
              "months": chart_renderer.monthly_chart(MONTHS)}
    assert pdf_exporter.summary(tmp_path / "summary.pdf", HEADER, KPIS, ZONES, CIVIL, charts) == 3
    assert pdf_exporter.resident_record(
        tmp_path / "one.pdf", HEADER, people[0], people[:2]) == 1
    for name in ("zone", "summary", "one"):
        assert (tmp_path / f"{name}.pdf").read_bytes().startswith(b"%PDF")
