"""Every number of the transformation and of the validation, in ONE place, with a name.

To change a rule (a shift range, a threshold) change a line here and nothing else.
Each constant is also a decision: it is explained in DECISIONS.md.
"""
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict

from ..domain.report_type import ReportType


@dataclass(frozen=True)
class TransformRules:
    """How far, and in which steps, the times of one report type may move."""

    max_shift_minutes: int      # entry and exit move by up to +/- this many minutes
    step_minutes: int           # ...in multiples of this (so the output looks like the source)


# Type A (simple card): every sample uses single minutes (8:01, 11:05, 10:57 ...).
# Type B (detailed report): every sample uses :00 / :30 (08:00, 08:30, 16:30 ...).
RULES: Dict[ReportType, TransformRules] = {
    ReportType.TYPE_A: TransformRules(max_shift_minutes=30, step_minutes=1),
    ReportType.TYPE_B: TransformRules(max_shift_minutes=30, step_minutes=30),
}

# A regular working day. The transformation must not create overtime: a day that was
# at most 8 hours stays at most 8 hours (see transformation/time_shift.py).
# The samples never exceed 7.67 hours, so there is no overtime rule to copy.
REGULAR_DAY_MINUTES = 8 * 60

# Times stay inside the same calendar day: the last minute is 23:59.
LAST_MINUTE_OF_DAY = 23 * 60 + 59

# Same seed -> same output. Used when the user does not pass --seed.
DEFAULT_SEED = 42

# ---------- limits checked by domain/invariants.py ----------
MAX_DAILY_HOURS = Decimal("12")       # wide safety limit; the samples reach 7.67
MAX_MONTHLY_HOURS = Decimal("300")    # wide safety limit; the samples reach 143

# A row total is rounded to 2 decimals, so it can differ from the exact value by 0.005.
ROW_TOLERANCE = Decimal("0.006")
# A summary against the sum of rounded rows.
SUMMARY_TOLERANCE = Decimal("0.01")
