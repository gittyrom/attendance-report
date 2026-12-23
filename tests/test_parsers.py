"""Parse raw OCR text from tests/fixtures/ directly - no OCR is run in these tests."""
import dataclasses
import datetime as dt
from decimal import Decimal as D
from pathlib import Path

import pytest

from attendance_report.transformation.validation import check_report
from attendance_report.domain.models import VALUE_RECOVERED, WORKPLACE_MISSING
from attendance_report.domain.report_type import ReportType
from attendance_report.domain.exceptions import ParseError, RowParseError, TransformationError
from attendance_report.main import build_service, read_report
from attendance_report.parsing.parser_factory import ParserFactory
from attendance_report.parsing.type_b_parser import TypeBParser
from attendance_report.parsing.type_a_parser import TypeAParser
from attendance_report.parsing import value_parsers as vp
from tests.test_invariants import original_a_9, original_n_10, original_n_5

FIXTURES = Path(__file__).parent / "fixtures"
ALL = ["a_r_9", "a_r_25", "n_r_5_n", "n_r_10_n"]


def raw(name: str) -> str:
    return (FIXTURES / "{}.pdf.txt".format(name)).read_text(encoding="utf-8")


# ---------- every sample goes through the pipeline and is a valid report ----------

@pytest.mark.parametrize("name", ALL)
def test_parsed_original_passes_all_invariants(name):
    assert check_report(read_report(raw(name))) == []


@pytest.mark.parametrize("name, expected", [("a_r_9", 22), ("a_r_25", 15), ("n_r_5_n", 31), ("n_r_10_n", 31)])
def test_row_count(name, expected):
    assert len(read_report(raw(name)).rows) == expected


# ---------- the parsed values equal the originals read by eye from the scans ----------

def test_type_b_matches_original():
    parsed, expected = read_report(raw("a_r_9")), original_a_9()
    assert parsed.report_type == ReportType.TYPE_B
    assert parsed.header.company == expected.header.company
    assert dataclasses.replace(parsed.summary) == expected.summary or (
        # bonus/travel are labels without a value in the OCR text
        dataclasses.replace(parsed.summary, bonus=D(0), travel=D(0)) == expected.summary
    )
    for got, want in zip(parsed.rows, expected.rows):
        # workplace is compared separately: OCR loses it on one row (see below)
        assert dataclasses.replace(got, workplace=None, flags=()) == dataclasses.replace(
            want, workplace=None, flags=()
        )


@pytest.mark.parametrize("name, original", [("n_r_10_n", original_n_10), ("n_r_5_n", original_n_5)])
def test_type_a_matches_original(name, original):
    parsed, expected = read_report(raw(name)), original()
    assert parsed.header.period_label == expected.header.period_label
    assert parsed.summary == expected.summary
    worked = [(r.date, r.entry_time, r.exit_time, r.total_hours) for r in parsed.rows if r.entry_time]
    want = [(r.date, r.entry_time, r.exit_time, r.total_hours) for r in expected.rows if r.entry_time]
    assert worked == want


# ---------- uncertain values are marked, never invented ----------

def test_lost_workplace_and_shabbat_column_are_flagged():
    report = read_report(raw("a_r_9"))
    row = next(r for r in report.rows if r.date == dt.date(2022, 10, 15))
    assert row.workplace is None
    assert set(row.flags) == {WORKPLACE_MISSING, VALUE_RECOVERED}
    assert row.shabbat == D("6.50")                      # total - (100% + 125% + 150%)
    assert all(not r.flags for r in report.rows if r is not row)


def test_empty_type_a_row_has_no_times():
    report = read_report(raw("n_r_10_n"))
    saturday = next(r for r in report.rows if r.date == dt.date(2023, 1, 7))
    assert (saturday.entry_time, saturday.exit_time, saturday.total_hours) == (None, None, None)


def test_type_a_notes_are_kept():
    report = read_report(raw("n_r_5_n"))
    assert next(r for r in report.rows if r.date == dt.date(2022, 9, 26)).notes == "ראש השנה"


# a REGULAR day (Sunday) whose 100% column was lost by OCR: it looks like a lost shabbat column
LOST_100 = "02/10/2022 ראשון גליליון 08:00 15:00 00:30 6.50 0.00 0.00 0.00\n"


def test_lost_column_without_a_totals_line_is_rejected():
    with pytest.raises(ParseError, match="2022-10-02"):
        TypeBParser().parse(LOST_100)


def test_wrongly_recovered_column_is_caught_by_the_totals_line():
    report = TypeBParser().parse(LOST_100 + "1 00:30 6.50 6.50 0.00 0.00 0.00\n")
    with pytest.raises(TransformationError, match="source report.*hours_100"):
        build_service().transform(report, 1)


# ---------- a broken row fails loudly instead of disappearing ----------

def test_unreadable_type_b_row_raises():
    bad = "תאריך שבת\n02/10/2022 ראשון גליליון 08:00 15:00\n"
    with pytest.raises(RowParseError):
        TypeBParser().parse(bad)


def test_type_a_row_with_only_entry_raises():
    # entry without exit and without total: clean() cannot repair it (with a total it could)
    bad = "תאריך | בשבוע | | שעת יציאה | | הערות\n1/9/22 | חמישי | 8:30 |  |  |\n"
    with pytest.raises(RowParseError):
        TypeAParser().parse(bad)


def test_text_without_rows_raises():
    with pytest.raises(ParseError):
        TypeBParser().parse("just a title\n")


# ---------- factory and value helpers ----------

def test_factory_returns_the_right_parser():
    assert isinstance(ParserFactory.create(ReportType.TYPE_B), TypeBParser)
    assert isinstance(ParserFactory.create(ReportType.TYPE_A), TypeAParser)


def test_value_parsers():
    assert vp.parse_date("1/9/22") == dt.date(2022, 9, 1)
    assert vp.parse_date("02/10/2022") == dt.date(2022, 10, 2)
    assert vp.parse_time("8:30") == dt.time(8, 30)
    assert vp.parse_duration("00:30") == dt.timedelta(minutes=30)
    assert vp.parse_duration("25:00") == dt.timedelta(hours=25)
    assert vp.parse_decimal("2,038.59") == D("2038.59")
    for bad, fn in [("31/02/2023", vp.parse_date), ("24:00", vp.parse_time), ("abc", vp.parse_decimal)]:
        with pytest.raises(ValueError):
            fn(bad)
