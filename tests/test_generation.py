"""The renderers get ONLY an AttendanceReport. HTML is checked exactly; the PDF is checked
only if a browser is available (the HTML tests do not need one)."""
import dataclasses
import datetime as dt
from markupsafe import escape as html_escape
from decimal import Decimal as D
from pathlib import Path

import pytest

from attendance_report.domain.exceptions import RenderError
from attendance_report.domain.models import AttendanceReport, ReportHeader, ReportSummary
from attendance_report.domain.report_type import ReportType
from attendance_report.generation import formatting as fmt
from attendance_report.generation.html_renderer import HtmlRenderer
from attendance_report.generation.pdf_renderer import PdfEngineError, PdfRenderer
from attendance_report.main import build_service, read_report


def transform_report(report, seed):
    """The default service, as main.py builds it."""
    return build_service().transform(report, seed)

FIXTURES = Path(__file__).parent / "fixtures"
ALL = ["a_r_9", "a_r_25", "n_r_5_n", "n_r_10_n"]


def new_report(name: str, seed: int = 42) -> AttendanceReport:
    raw = (FIXTURES / "{}.pdf.txt".format(name)).read_text(encoding="utf-8")
    return transform_report(read_report(raw), seed)


# ---------- formatting: text exactly as the originals print it ----------

def test_formatting_matches_the_originals():
    assert fmt.time_padded(dt.time(8, 0)) == "08:00"
    assert fmt.time_short(dt.time(8, 1)) == "8:01"
    assert fmt.date_long(dt.date(2022, 10, 2)) == "02/10/2022"
    assert fmt.date_short(dt.date(2023, 1, 1)) == "1/1/23"
    assert fmt.hours_2(D("6.5")) == "6.50"
    assert fmt.hours_trim(D("143.00")) == "143"
    assert fmt.hours_trim(D("6.50")) == "6.5"
    assert fmt.hours_trim(D("0.00")) == "0"
    assert fmt.hours_trim(D("100.00")) == "100"
    assert fmt.money(D("2038.59")) == "2,038.59"
    assert fmt.duration_hhmm(dt.timedelta(minutes=30)) == "00:30"
    assert fmt.duration_hhmm(dt.timedelta(hours=11)) == "11:00"
    assert fmt.day_long("ראשון") == "יום ראשון"
    assert fmt.day_long("שבת") == "שבת"


def test_formatting_of_missing_values_is_an_empty_cell():
    for function in (fmt.time_padded, fmt.time_short, fmt.date_long, fmt.date_short,
                     fmt.hours_2, fmt.hours_trim, fmt.money, fmt.duration_hhmm):
        assert function(None) == ""


# ---------- HTML ----------

@pytest.mark.parametrize("name", ALL)
def test_html_is_hebrew_rtl_with_a_hebrew_capable_font(name):
    html = HtmlRenderer().render_to_string(new_report(name))
    assert 'dir="rtl"' in html and 'lang="he"' in html
    assert '<meta charset="utf-8">' in html
    assert "Arial" in html and "DejaVu Sans" in html and "sans-serif" in html
    assert "border" in html


@pytest.mark.parametrize("name", ALL)
def test_html_has_a_line_for_every_row_and_shades_shabbat(name):
    report = new_report(name)
    html = HtmlRenderer().render_to_string(report)
    data_rows = html.count("<tr class=") - html.count('<tr class="totals">')   # type B also has a totals line
    assert data_rows == len(report.rows)
    assert html.count('<tr class="shabbat">') == sum(r.day_name == "שבת" for r in report.rows)


def test_type_b_values_are_printed_as_in_the_original():
    report = new_report("a_r_9")
    html = HtmlRenderer().render_to_string(report)
    row = report.rows[0]
    assert "02/10/2022" in html and "יום ראשון" in html and str(html_escape(report.header.company)) in html
    assert fmt.time_padded(row.entry_time) in html
    assert "מקום ע'</th>" in html
    # the totals line under the table and the side box
    assert fmt.hours_2(report.summary.total_hours) in html
    assert fmt.duration_hhmm(report.summary.total_break) in html
    assert ">{}</td>".format(fmt.hours_trim(report.summary.total_hours)) in html


def test_type_a_values_are_printed_as_in_the_original():
    report = new_report("n_r_10_n")
    html = HtmlRenderer().render_to_string(report)
    assert "1/1/23" in html and report.header.period_label in html
    assert fmt.money(report.summary.total_to_pay) in html
    assert fmt.money(report.summary.hourly_rate) in html
    assert "<span>שעת יציאה</span>" in html


def test_type_a_has_no_break_or_percent_columns():
    html = HtmlRenderer().render_to_string(new_report("n_r_10_n"))
    assert "הפסקה" not in html and "125%" not in html


@pytest.mark.parametrize("name", ALL)
def test_html_is_identical_on_two_runs(name):
    assert HtmlRenderer().render_to_string(new_report(name)) == HtmlRenderer().render_to_string(new_report(name))


def test_html_text_is_escaped():
    report = new_report("n_r_10_n")
    row = dataclasses.replace(report.rows[0], notes="<script>alert(1)</script>")
    hostile = dataclasses.replace(report, rows=(row,) + report.rows[1:])
    html = HtmlRenderer().render_to_string(hostile)
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_render_writes_a_new_file_and_creates_the_folder(tmp_path):
    target = tmp_path / "deep" / "folder" / "out.html"
    HtmlRenderer().render(new_report("a_r_25"), target)
    assert target.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")


def test_unknown_report_type_has_no_template():
    renderer = HtmlRenderer(templates={ReportType.TYPE_B: "type_b.html.j2"})
    with pytest.raises(RenderError, match="no HTML template"):
        renderer.render_to_string(new_report("n_r_10_n"))


def test_missing_summary_fields_do_not_crash_the_template():
    report = AttendanceReport(
        report_type=ReportType.TYPE_B,
        header=ReportHeader(),
        rows=new_report("a_r_25").rows[:2],
        summary=ReportSummary(),
    )
    assert "<table" in HtmlRenderer().render_to_string(report)


# ---------- PDF (needs Chromium: skipped where it is not installed) ----------

def test_pdf_is_written_from_the_same_report(tmp_path):
    target = tmp_path / "out" / "report.pdf"
    try:
        PdfRenderer().render(new_report("a_r_9"), target)
    except PdfEngineError as error:
        pytest.skip("no PDF engine here: {}".format(error))
    data = target.read_bytes()
    assert data.startswith(b"%PDF") and len(data) > 5_000


# ---------- the layout copies the scanned originals ----------

def test_type_b_side_box_has_all_eight_lines_of_the_original():
    html = HtmlRenderer().render_to_string(new_report("a_r_9"))
    for label in ("ימים", 'סה"כ שעות', "שעות 100%", "שעות 125%", "שעות 150%", "שבת 150%", "בונוס", "נסיעות"):
        assert "<td>{}</td>".format(label) in html


def test_type_b_totals_row_starts_with_the_number_of_days():
    report = new_report("a_r_9")
    html = HtmlRenderer().render_to_string(report)
    totals = html.split('<tr class="totals">')[1].split("</tr>")[0]
    assert '<td class="date">{}</td>'.format(report.summary.total_days) in totals


def test_page_is_a_plain_white_a4_without_margins():
    html = HtmlRenderer().render_to_string(new_report("n_r_10_n"))
    assert "size: A4; margin: 0" in html and "background: #fff" in html


def test_type_b_bonus_and_travel_are_empty_when_not_read_and_printed_when_known():
    report = new_report("a_r_9")
    assert report.summary.bonus is None and report.summary.travel is None
    html = HtmlRenderer().render_to_string(report)
    for label in ("בונוס", "נסיעות"):
        assert '<td>{}</td><td class="value"></td>'.format(label) in html

    known = dataclasses.replace(report, summary=dataclasses.replace(report.summary, bonus=D("0"), travel=D("26.50")))
    html = HtmlRenderer().render_to_string(known)
    assert '<td>בונוס</td><td class="value">0</td>' in html
    assert '<td>נסיעות</td><td class="value">26.5</td>' in html
