"""The rules of a logical attendance report, as code (the "invariants").

One set of rules for every report type: no `if report_type` here. A rule that only makes
sense for some reports looks at the DATA (for example "this row has a 100/125/150 split"),
not at the type.

`check_*` functions return a list of violations (empty = valid) instead of raising, so each
rule is easy to test. `validate_report` raises TransformationError and is what the service
calls: once on the source (a broken source is usually a parsing mistake) and once on the result.
"""
from decimal import Decimal
from typing import List

from ..config.rules import (
    MAX_DAILY_HOURS,
    MAX_MONTHLY_HOURS,
    ROW_TOLERANCE,
    SUMMARY_TOLERANCE,
)
from ..domain.exceptions import TransformationError
from ..domain.models import AttendanceReport, AttendanceRow, round_hours

_ZERO = Decimal("0")


def _sum(values) -> Decimal:
    return sum((v for v in values if v is not None), _ZERO)


def _compare(label: str, reported, computed, tolerance: Decimal = SUMMARY_TOLERANCE) -> List[str]:
    """A printed value against a recomputed one. If either is missing there is nothing to compare."""
    if reported is None or computed is None:
        return []
    if abs(reported - computed) > tolerance:
        return ["{}: reported {}, recomputed {}".format(label, reported, computed)]
    return []


def check_row(row: AttendanceRow) -> List[str]:
    """Row rules: exit after entry, total = exit - entry - break, sane range, split adds up."""
    violations: List[str] = []

    if row.is_work_day and row.exit_time <= row.entry_time:
        violations.append("exit {} is not after entry {}".format(row.exit_time, row.entry_time))

    worked = row.worked_minutes
    if worked is not None and row.total_hours is not None:
        expected = Decimal(worked) / Decimal(60)
        if abs(expected - row.total_hours) > ROW_TOLERANCE:
            violations.append(
                "total {} does not match exit - entry - break ({:.2f})".format(row.total_hours, expected)
            )

    if row.total_hours is not None and not (_ZERO <= row.total_hours <= MAX_DAILY_HOURS):
        violations.append("daily total {} is out of range".format(row.total_hours))

    # Only rows that have the 100/125/150/shabbat columns (the detailed report).
    if row.total_hours is not None and all(part is not None for part in row.split):
        violations += _compare("100/125/150/shabbat split vs total", _sum(row.split), row.total_hours, ROW_TOLERANCE)
    return violations


def check_summary(report: AttendanceReport) -> List[str]:
    """The summary must match the rows. Which checks run depends on which fields it has."""
    s, rows = report.summary, report.rows
    exact_hours = Decimal(sum(r.worked_minutes for r in rows if r.worked_minutes is not None)) / Decimal(60)
    violations: List[str] = []

    # The printed total is either the exact minutes (simple card) or the sum of the rounded rows.
    if s.total_hours is not None:
        by_minutes = _compare("total_hours", s.total_hours, round_hours(exact_hours))
        by_rows = _compare("total_hours", s.total_hours, _sum(r.total_hours for r in rows))
        if by_minutes and by_rows:
            violations += by_minutes

    # The pay is computed from exact minutes in the source.
    if s.hourly_rate is not None:
        violations += _compare("total_to_pay", s.total_to_pay, round_hours(exact_hours * s.hourly_rate))

    # Column totals exist only in the detailed report. There "days" is the number of rows.
    # (In the simple card the source's definition of "days" is unknown: n_r_5_n prints 20
    # and has 24 rows with hours, so it is not checked there.)
    if s.hours_100 is not None and s.total_days is not None and s.total_days != len(rows):
        violations.append("total_days: reported {}, rows {}".format(s.total_days, len(rows)))
    violations += _compare("hours_100", s.hours_100, _sum(r.hours_100 for r in rows))
    violations += _compare("hours_125", s.hours_125, _sum(r.hours_125 for r in rows))
    violations += _compare("hours_150", s.hours_150, _sum(r.hours_150 for r in rows))
    violations += _compare("shabbat_150", s.shabbat_150, _sum(r.shabbat for r in rows))
    if s.total_break is not None:
        reported = int(s.total_break.total_seconds() // 60)
        actual = sum(r.break_minutes for r in rows)
        if reported != actual:
            violations.append("total_break: reported {} min, rows {} min".format(reported, actual))
    return violations


def check_report(report: AttendanceReport) -> List[str]:
    """Report rules: every row, increasing dates, one month, sane monthly total, summary matches."""
    violations: List[str] = []

    for row in report.rows:
        for message in check_row(row):
            violations.append("{}: {}".format(row.date.isoformat(), message))

    dates = [row.date for row in report.rows]
    if any(later <= earlier for earlier, later in zip(dates, dates[1:])):
        violations.append("dates are not strictly increasing")

    # A row without hours (Shabbat, holiday) may fall in the next month (1.10 in n_r_5_n).
    worked_months = {(row.date.year, row.date.month) for row in report.rows if row.is_work_day}
    if len(worked_months) > 1:
        violations.append("rows with hours span more than one month")

    monthly = _sum(row.total_hours for row in report.rows)
    if monthly > MAX_MONTHLY_HOURS:
        violations.append("monthly total {} is out of range".format(monthly))

    violations += check_summary(report)
    return violations


def validate_report(report: AttendanceReport, label: str) -> None:
    violations = check_report(report)
    if violations:
        raise TransformationError("{} breaks the rules: {}".format(label, "; ".join(violations)))
