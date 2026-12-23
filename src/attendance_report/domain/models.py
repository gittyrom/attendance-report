"""The shared language of the project: ONE model for both report types.

Everything after the parser (transformation, generation, tests) works with these
classes only. They hold data, nothing else: no OCR, no HTML, no rules of any report type.

Decision (see DECISIONS.md): share the data, split the behaviour.
  * Fields that exist in both reports are required.
  * Fields that exist only in the detailed report (type B) are Optional, default None.
    The type A parser simply does not fill them.
  * What differs between the types is HOW things are done (parse a row, recompute hours,
    lay out columns). That lives in parser / strategy / layout classes, not here.

Time of day is `datetime.time`, a date is `datetime.date`, a break is `timedelta`, hours are
`Decimal`. Strings exist only at the two edges of the pipeline (parser in, renderer out).
Every class is frozen and `rows` is a tuple, so a transformation cannot change its input.
"""
import datetime as dt
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, Tuple

from .report_type import ReportType
from .weekdays import hebrew_weekday

# Markers for uncertain values: they are flagged for a human, never invented.
WORKPLACE_MISSING = "workplace_missing"   # the workplace could not be read by OCR
VALUE_RECOVERED = "value_recovered"       # a value restored deterministically from an invariant


def round_hours(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class ReportHeader:
    """Details above the table. Values are kept exactly as the report shows them."""

    employee_name: Optional[str] = None
    company: Optional[str] = None           # type B: the company line above the table
    period_label: Optional[str] = None      # type A: e.g. "ספט-22"


@dataclass(frozen=True)
class AttendanceRow:
    """One line of the table: one day. Shabbat / holiday rows have no times."""

    # --- common to both types ---
    date: dt.date
    entry_time: Optional[dt.time] = None    # None on Shabbat / holiday
    exit_time: Optional[dt.time] = None
    total_hours: Optional[Decimal] = None
    flags: Tuple[str, ...] = ()
    # --- type A only (stay None in type B) ---
    notes: Optional[str] = None
    # --- type B only (stay None in type A) ---
    workplace: Optional[str] = None
    break_time: Optional[dt.timedelta] = None
    hours_100: Optional[Decimal] = None
    hours_125: Optional[Decimal] = None
    hours_150: Optional[Decimal] = None
    shabbat: Optional[Decimal] = None

    @property
    def day_name(self) -> str:
        """Derived from the date, so it can never disagree with it."""
        return hebrew_weekday(self.date)

    @property
    def is_work_day(self) -> bool:
        return self.entry_time is not None and self.exit_time is not None

    @property
    def break_minutes(self) -> int:
        if self.break_time is None:
            return 0
        return int(self.break_time.total_seconds() // 60)

    @property
    def worked_minutes(self) -> Optional[int]:
        """exit - entry - break, in minutes. None when the row has no times."""
        if self.entry_time is None or self.exit_time is None:
            return None
        entry = self.entry_time.hour * 60 + self.entry_time.minute
        exit_ = self.exit_time.hour * 60 + self.exit_time.minute
        return exit_ - entry - self.break_minutes

    @property
    def split(self) -> Tuple[Optional[Decimal], ...]:
        """The 100 / 125 / 150 / shabbat columns (all None when the report has none)."""
        return (self.hours_100, self.hours_125, self.hours_150, self.shabbat)


@dataclass(frozen=True)
class ReportSummary:
    """Totals as printed in the report. Computed values must be recomputed after a change."""

    # --- common to both types ---
    total_days: Optional[int] = None
    total_hours: Optional[Decimal] = None
    # --- type A only: pay (inputs: hourly_rate; computed: total_to_pay) ---
    hourly_rate: Optional[Decimal] = None
    total_to_pay: Optional[Decimal] = None
    # --- type B only: column totals and the side box ---
    total_break: Optional[dt.timedelta] = None
    hours_100: Optional[Decimal] = None
    hours_125: Optional[Decimal] = None
    hours_150: Optional[Decimal] = None
    shabbat_150: Optional[Decimal] = None
    bonus: Optional[Decimal] = None         # copied, not derived from the times
    travel: Optional[Decimal] = None


@dataclass(frozen=True)
class AttendanceReport:
    """The contract between the stations: what the parser returns and everyone else uses."""

    report_type: ReportType
    header: ReportHeader
    rows: Tuple[AttendanceRow, ...]
    summary: ReportSummary

    def __post_init__(self) -> None:
        # a list would let `report.rows.append(...)` change a "frozen" report
        object.__setattr__(self, "rows", tuple(self.rows))
