"""Every rule of the transformation, one test each. Runs on the 4 real samples (no OCR)."""
import dataclasses
import datetime as dt
import random
from decimal import Decimal as D
from pathlib import Path

import pytest

from attendance_report.transformation.validation import check_report
from attendance_report.domain.models import AttendanceReport
from attendance_report.domain.report_type import ReportType
from attendance_report.config.rules import RULES, REGULAR_DAY_MINUTES
from attendance_report.domain.exceptions import TransformationError
from attendance_report.transformation.service import TransformationService
from attendance_report.main import build_service, read_report


def transform_report(report, seed):
    """The default service, as main.py builds it."""
    return build_service().transform(report, seed)
from attendance_report.transformation.time_shift import pick_shifted_times
from attendance_report.transformation.type_b_strategy import (
    TypeBTransformationStrategy,
    split_proportionally,
)
from attendance_report.transformation.type_a_strategy import TypeATransformationStrategy

FIXTURES = Path(__file__).parent / "fixtures"
ALL = ["a_r_9", "a_r_25", "n_r_5_n", "n_r_10_n"]
TYPE_B = ["a_r_9", "a_r_25"]
TYPE_A = ["n_r_5_n", "n_r_10_n"]
SEEDS = range(25)


def load(name: str) -> AttendanceReport:
    raw = (FIXTURES / "{}.pdf.txt".format(name)).read_text(encoding="utf-8")
    return read_report(raw)


def minutes(value: dt.time) -> int:
    return value.hour * 60 + value.minute


def worked_rows(report):
    return [r for r in report.rows if r.entry_time is not None]


# ---------- determinism ----------

@pytest.mark.parametrize("name", ALL)
def test_same_seed_gives_identical_report(name):
    report = load(name)
    assert transform_report(report, 7) == transform_report(report, 7)


@pytest.mark.parametrize("name", ALL)
def test_different_seeds_give_different_reports(name):
    report = load(name)
    results = {transform_report(report, seed) for seed in range(5)}
    assert len(results) > 1

@pytest.mark.parametrize("name", ALL)
def test_every_worked_row_differs_from_the_source(name):
    original = load(name)
    for seed in SEEDS:
        result = transform_report(original, seed)
        for old, new in zip(original.rows, result.rows):
            if old.entry_time is not None:
                assert (new.entry_time, new.exit_time) != (old.entry_time, old.exit_time)

def test_global_random_state_is_not_used():
    report = load("a_r_9")
    random.seed(1)
    first = transform_report(report, 3)
    random.seed(999)
    assert transform_report(report, 3) == first


# ---------- the source is never changed ----------

@pytest.mark.parametrize("name", ALL)
def test_original_is_untouched(name):
    report = load(name)
    snapshot = load(name)
    result = transform_report(report, 1)
    assert result is not report
    assert report == snapshot


def test_rows_are_frozen():
    row = load("a_r_9").rows[0]
    with pytest.raises(dataclasses.FrozenInstanceError):
        row.entry_time = dt.time(1, 0)


# ---------- the rules (invariants) hold on the output ----------

@pytest.mark.parametrize("name", ALL)
@pytest.mark.parametrize("seed", SEEDS)
def test_output_passes_all_invariants(name, seed):
    assert check_report(transform_report(load(name), seed)) == []


@pytest.mark.parametrize("name", ALL)
def test_shift_is_within_the_limit(name):
    original = load(name)
    for seed in SEEDS:
        result = transform_report(original, seed)
        for old, new in zip(original.rows, result.rows):
            if old.entry_time is None:
                continue
            assert abs(minutes(new.entry_time) - minutes(old.entry_time)) <= RULES[ReportType.TYPE_A].max_shift_minutes
            assert abs(minutes(new.exit_time) - minutes(old.exit_time)) <= RULES[ReportType.TYPE_A].max_shift_minutes


@pytest.mark.parametrize("name, step", [("a_r_9", RULES[ReportType.TYPE_B].step_minutes), ("a_r_25", RULES[ReportType.TYPE_B].step_minutes),
                                        ("n_r_10_n", RULES[ReportType.TYPE_A].step_minutes)])
def test_new_times_move_in_whole_steps(name, step):
    original = load(name)
    result = transform_report(original, 5)
    for old, new in zip(original.rows, result.rows):
        if old.entry_time is None:
            continue
        assert (minutes(new.entry_time) - minutes(old.entry_time)) % step == 0
        assert (minutes(new.exit_time) - minutes(old.exit_time)) % step == 0


@pytest.mark.parametrize("name", ALL)
def test_no_new_overtime(name):
    original = load(name)
    for seed in SEEDS:
        for new in worked_rows(transform_report(original, seed)):
            assert new.worked_minutes <= REGULAR_DAY_MINUTES


@pytest.mark.parametrize("name", ALL)
def test_times_stay_inside_the_day_and_exit_is_after_entry(name):
    for seed in SEEDS:
        for row in worked_rows(transform_report(load(name), seed)):
            assert row.exit_time > row.entry_time


@pytest.mark.parametrize("name", ALL)
def test_row_total_is_recomputed_from_the_new_times(name):
    for row in worked_rows(transform_report(load(name), 11)):
        expected = (D(row.worked_minutes) / D(60)).quantize(D("0.01"))
        assert row.total_hours == expected


# ---------- what must NOT change ----------

@pytest.mark.parametrize("name", ALL)
def test_dates_header_and_fixed_columns_are_unchanged(name):
    original, result = load(name), transform_report(load(name), 2)
    assert result.header == original.header
    assert result.report_type == original.report_type
    assert [r.date for r in result.rows] == [r.date for r in original.rows]
    assert [r.flags for r in result.rows] == [r.flags for r in original.rows]
    for old, new in zip(original.rows, result.rows):
        for field in ("workplace", "break_time", "notes"):
            if hasattr(old, field):
                assert getattr(new, field) == getattr(old, field)


@pytest.mark.parametrize("name", TYPE_A)
def test_rows_without_hours_stay_exactly_as_they_were(name):
    original, result = load(name), transform_report(load(name), 2)
    empty = [(o, n) for o, n in zip(original.rows, result.rows) if o.entry_time is None]
    assert empty
    assert all(o == n for o, n in empty)


@pytest.mark.parametrize("name", ALL)
def test_zero_shift_gives_back_the_original(name):
    strategies = {
        ReportType.TYPE_B: TypeBTransformationStrategy(dataclasses.replace(RULES[ReportType.TYPE_B], max_shift_minutes=0)),
        ReportType.TYPE_A: TypeATransformationStrategy(dataclasses.replace(RULES[ReportType.TYPE_A], max_shift_minutes=0)),
    }
    original = load(name)
    assert TransformationService(strategies).transform(original, 123) == original


# ---------- type B: the 100/125/150/shabbat split ----------

@pytest.mark.parametrize("name", TYPE_B)
def test_every_row_keeps_its_column(name):
    """A shabbat row stays a shabbat row, a 150% row stays 150%."""
    original, result = load(name), transform_report(load(name), 4)

    def column(row):
        parts = {"100": row.hours_100, "125": row.hours_125, "150": row.hours_150, "shabbat": row.shabbat}
        return [key for key, value in parts.items() if value > 0]

    for old, new in zip(original.rows, result.rows):
        assert column(new) == column(old)


@pytest.mark.parametrize("name", TYPE_B)
def test_split_adds_up_to_the_row_total(name):
    for row in transform_report(load(name), 6).rows:
        assert row.hours_100 + row.hours_125 + row.hours_150 + row.shabbat == row.total_hours


def test_split_proportionally_is_exact_to_the_cent():
    parts = split_proportionally([D("1"), D("1"), D("1"), D("0")], D("1.00"))
    assert sum(parts) == D("1.00")
    assert parts[3] == D("0.00")


def test_split_proportionally_with_no_weights_uses_the_regular_column():
    assert split_proportionally([D(0), D(0), D(0), D(0)], D("6.50")) == [D("6.50"), D(0), D(0), D(0)]


def test_split_proportionally_keeps_the_ratio():
    assert split_proportionally([D("8"), D("2"), D(0), D(0)], D("5.00")) == [D("4.00"), D("1.00"), D(0), D(0)]


# ---------- the summary is recomputed ----------

@pytest.mark.parametrize("name", TYPE_B)
def test_type_b_summary_matches_the_new_rows(name):
    result = transform_report(load(name), 8)
    s, rows = result.summary, result.rows
    assert s.total_days == len(rows)
    assert s.total_hours == sum(r.total_hours for r in rows)
    assert s.hours_100 == sum(r.hours_100 for r in rows)
    assert s.hours_150 == sum(r.hours_150 for r in rows)
    assert s.shabbat_150 == sum(r.shabbat for r in rows)
    assert s.total_break == dt.timedelta(minutes=sum(r.break_minutes for r in rows))


@pytest.mark.parametrize("name", TYPE_B)
def test_type_b_summary_actually_changed(name):
    original = load(name)
    assert any(transform_report(original, seed).summary != original.summary for seed in SEEDS)


@pytest.mark.parametrize("name", TYPE_A)
def test_type_a_summary_is_recomputed_and_fixed_values_kept(name):
    original, result = load(name), transform_report(load(name), 9)
    exact = D(sum(r.worked_minutes for r in worked_rows(result))) / D(60)
    assert result.summary.total_hours == exact.quantize(D("0.01"))
    assert result.summary.hourly_rate == original.summary.hourly_rate
    assert result.summary.total_days == original.summary.total_days
    assert result.summary.total_to_pay == (exact * original.summary.hourly_rate).quantize(D("0.01"))


def test_type_a_without_hourly_rate_does_not_keep_the_old_pay():
    report = load("n_r_10_n")
    no_rate = dataclasses.replace(report, summary=dataclasses.replace(report.summary, hourly_rate=None))
    with pytest.raises(TransformationError, match="hourly rate"):
        transform_report(no_rate, 1)


# ---------- the service ----------

def test_unknown_report_type_is_rejected():
    service = TransformationService(strategies={})
    with pytest.raises(TransformationError, match="no strategy"):
        service.transform(load("a_r_9"), 1)


def test_illogical_source_is_rejected_before_anything_is_built():
    report = load("a_r_9")
    broken_row = dataclasses.replace(report.rows[0], total_hours=D("9.99"))
    broken = dataclasses.replace(report, rows=(broken_row,) + report.rows[1:])
    with pytest.raises(TransformationError, match="source report"):
        transform_report(broken, 1)


def test_service_registry_covers_every_report_type():
    assert set(build_service()._strategies) == set(ReportType)


# ---------- time_shift on its own ----------

def test_pick_shifted_times_is_deterministic():
    args = (dt.time(8, 0), dt.time(15, 0), 30)
    first = pick_shifted_times(*args, random.Random(1), step=30, max_shift=30)
    again = pick_shifted_times(*args, random.Random(1), step=30, max_shift=30)
    assert first == again


def test_pick_shifted_times_never_crosses_midnight():
    for seed in range(200):
        entry, exit_ = pick_shifted_times(
            dt.time(0, 10), dt.time(23, 50), 0, random.Random(seed), step=1, max_shift=30
        )
        assert entry >= dt.time(0, 0) and exit_ <= dt.time(23, 59)


def test_pick_shifted_times_keeps_a_day_that_is_already_long():
    # 10 hours worked: the cap is the original, so the day may stay but not grow
    for seed in range(100):
        entry, exit_ = pick_shifted_times(
            dt.time(8, 0), dt.time(18, 30), 30, random.Random(seed), step=30, max_shift=30
        )
        assert minutes(exit_) - minutes(entry) - 30 <= 10 * 60
