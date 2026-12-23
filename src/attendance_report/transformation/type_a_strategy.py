"""Type A (simple employee card): entry, exit, total, notes. No break, no 100/125/150 split."""
import dataclasses
import random
from decimal import Decimal
from typing import Sequence

from ..config.rules import RULES, TransformRules
from ..domain.exceptions import TransformationError
from ..domain.models import AttendanceRow, ReportSummary, round_hours
from ..domain.report_type import ReportType
from .base_strategy import BaseTransformationStrategy
from .time_shift import pick_shifted_times


class TypeATransformationStrategy(BaseTransformationStrategy):
    def __init__(self, rules: TransformRules = RULES[ReportType.TYPE_A]) -> None:
        self._rules = rules

    def transform_row(self, row: AttendanceRow, rng: random.Random) -> AttendanceRow:
        if not row.is_work_day:
            return row  # Shabbat / holiday rows stay empty, notes stay as they are

        entry, exit_ = pick_shifted_times(
            row.entry_time, row.exit_time, row.break_minutes, rng,
            self._rules.step_minutes, self._rules.max_shift_minutes,
        )
        moved = dataclasses.replace(row, entry_time=entry, exit_time=exit_)
        total = round_hours(Decimal(moved.worked_minutes) / Decimal(60))
        return dataclasses.replace(moved, total_hours=total)

    def rebuild_summary(
        self, old_summary: ReportSummary, new_rows: Sequence[AttendanceRow]
    ) -> ReportSummary:
        # The source computes its summary from exact minutes, not from the rounded
        # row totals (see validation.check_summary), so we do the same.
        minutes = sum(r.worked_minutes for r in new_rows if r.worked_minutes is not None)
        exact_hours = Decimal(minutes) / Decimal(60)

        total_to_pay = None
        if old_summary.hourly_rate is None:
            # Copying the old pay next to the new hours would look valid and be wrong.
            if old_summary.total_to_pay is not None:
                raise TransformationError(
                    "the hourly rate was not read, so the total to pay cannot be recomputed"
                )
        else:
            total_to_pay = round_hours(exact_hours * old_summary.hourly_rate)

        return dataclasses.replace(
            old_summary,                      # total_days and hourly_rate are copied:
            total_hours=round_hours(exact_hours),   # no day is added or removed
            total_to_pay=total_to_pay,
        )
