"""The contract (one model for both types) and the transformation service on its own."""
import dataclasses
import datetime as dt
import random
from decimal import Decimal as D
from pathlib import Path

import pytest

from attendance_report.domain import exceptions
from attendance_report.domain.models import AttendanceReport, AttendanceRow, ReportHeader, ReportSummary
from attendance_report.domain.report_type import ReportType
from attendance_report.main import read_report
from attendance_report.transformation.base_strategy import BaseTransformationStrategy
from attendance_report.transformation.service import TransformationService

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return read_report((FIXTURES / "{}.pdf.txt".format(name)).read_text(encoding="utf-8"))


# ---------- one model for both report types ----------

@pytest.mark.parametrize("name", ["a_r_9", "n_r_10_n"])
def test_both_types_use_the_same_classes(name):
    report = load(name)
    assert type(report) is AttendanceReport
    assert all(type(row) is AttendanceRow for row in report.rows)
    assert type(report.summary) is ReportSummary


def test_type_names_match_the_agreed_convention():
    # A = simple employee card (n_r_*), B = detailed company report (a_r_*)
    assert load("n_r_5_n").report_type == ReportType.TYPE_A
    assert load("a_r_9").report_type == ReportType.TYPE_B


def test_type_b_only_fields_stay_empty_in_type_a():
    row = load("n_r_10_n").rows[0]
    assert (row.workplace, row.break_time, row.hours_100, row.shabbat) == (None, None, None, None)


def test_models_are_frozen_and_rows_are_a_tuple():
    report = load("a_r_25")
    assert isinstance(report.rows, tuple)
    with pytest.raises(dataclasses.FrozenInstanceError):
        report.rows[0].total_hours = D("1")
    with pytest.raises(dataclasses.FrozenInstanceError):
        report.summary.total_hours = D("1")
    with pytest.raises(dataclasses.FrozenInstanceError):
        report.report_type = ReportType.TYPE_A


def test_a_list_of_rows_is_turned_into_a_tuple():
    rows = [AttendanceRow(date=dt.date(2023, 1, 1))]
    assert isinstance(AttendanceReport(ReportType.TYPE_A, ReportHeader(), rows, ReportSummary()).rows, tuple)


def test_shabbat_rows_are_kept_without_hours():
    row = next(r for r in load("n_r_10_n").rows if r.date == dt.date(2023, 1, 7))
    assert row.day_name == "שבת" and not row.is_work_day and row.total_hours is None


# ---------- one error hierarchy ----------

def test_every_project_error_has_the_same_base():
    for name in ("OcrError", "UnknownReportTypeError", "ParseError", "RowParseError",
                 "TransformationError", "RenderError"):
        assert issubclass(getattr(exceptions, name), exceptions.AttendanceReportError)


# ---------- the service gets its strategies from outside ----------

class FakeStrategy(BaseTransformationStrategy):
    """Does not change times: proves the service only runs the loop and the checks."""

    def __init__(self):
        self.seeds = []

    def transform_row(self, row, rng):
        self.seeds.append(rng.random())
        return row

    def rebuild_summary(self, old_summary, new_rows):
        return old_summary


def test_service_runs_the_strategy_it_was_given_for_every_row():
    report = load("n_r_10_n")
    fake = FakeStrategy()
    result = TransformationService({ReportType.TYPE_A: fake}).transform(report, 1)
    assert len(fake.seeds) == len(report.rows)
    assert result == report                      # nothing changed, and nothing else was done


def test_a_rows_seed_depends_only_on_its_own_date():
    """Removing a row does not change the shift of the other rows."""
    report = dataclasses.replace(load("n_r_10_n"), summary=ReportSummary())   # no totals to disagree
    fewer = dataclasses.replace(report, rows=report.rows[5:])
    first, second = FakeStrategy(), FakeStrategy()
    TransformationService({ReportType.TYPE_A: first}).transform(report, 3)
    TransformationService({ReportType.TYPE_A: second}).transform(fewer, 3)
    assert first.seeds[5:] == second.seeds


def test_string_seed_is_the_same_in_every_python_process():
    """hash() of a string changes between runs; random.Random(str) must not."""
    import subprocess
    import sys
    code = "import random; print(random.Random('3:738000').random())"
    outputs = {
        subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                       env={"PYTHONHASHSEED": str(seed)}).stdout
        for seed in (1, 2, 3)
    }
    assert len(outputs) == 1 and outputs != {""}


# ---------- the flexibility test: a new type needs registrations, not new `if`s ----------

def test_a_new_type_is_one_strategy_in_the_registry():
    class TypeCStrategy(FakeStrategy):
        pass

    report = dataclasses.replace(load("n_r_10_n"), report_type="TYPE_C")
    result = TransformationService({"TYPE_C": TypeCStrategy()}).transform(report, 1)
    assert result.report_type == "TYPE_C"
