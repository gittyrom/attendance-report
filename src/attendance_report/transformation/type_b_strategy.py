"""Type B: workplace, break, and the 100% / 125% / 150% / shabbat split."""
import dataclasses
import datetime as dt
import random
from decimal import Decimal, ROUND_DOWN
from typing import List, Sequence

from ..config.rules import RULES, TransformRules
from ..domain.models import AttendanceRow, ReportSummary, round_hours
from ..domain.report_type import ReportType
from .base_strategy import BaseTransformationStrategy
from .time_shift import pick_shifted_times

_CENT = Decimal("0.01")


def split_proportionally(weights: Sequence[Decimal], total: Decimal) -> List[Decimal]:
    """Split `total` into parts with the same proportions as `weights`, exactly to the cent.

    Used to keep every row in the same columns as in the source: a shabbat row stays a
    shabbat row, a 150% row stays 150%. In all samples one column holds the whole total.
    """
    weight_sum = sum(weights, Decimal("0"))
    if weight_sum == 0:
        weights, weight_sum = [Decimal(1)] + [Decimal(0)] * (len(weights) - 1), Decimal(1)

    exact = [total * w / weight_sum for w in weights]
    parts = [value.quantize(_CENT, rounding=ROUND_DOWN) for value in exact]

    # Rounding down loses a few cents: give them back to the parts that lost the most.
    missing_cents = int((total - sum(parts, Decimal("0"))) / _CENT)
    by_loss = sorted(range(len(parts)), key=lambda i: exact[i] - parts[i], reverse=True)
    for index in by_loss[:missing_cents]:
        parts[index] += _CENT
    return parts


class TypeBTransformationStrategy(BaseTransformationStrategy):
    def __init__(self, rules: TransformRules = RULES[ReportType.TYPE_B]) -> None:
        self._rules = rules

    def transform_row(self, row: AttendanceRow, rng: random.Random) -> AttendanceRow:
        if not row.is_work_day:
            return row  # nothing worked that day: nothing to move

        entry, exit_ = pick_shifted_times(
            row.entry_time, row.exit_time, row.break_minutes, rng,
            self._rules.step_minutes, self._rules.max_shift_minutes,
        )
        moved = dataclasses.replace(row, entry_time=entry, exit_time=exit_)

        total = round_hours(Decimal(moved.worked_minutes) / Decimal(60))
        old_parts = [row.hours_100, row.hours_125, row.hours_150, row.shabbat]
        hours_100, hours_125, hours_150, shabbat = split_proportionally(
            [Decimal("0") if part is None else part for part in old_parts], total
        )
        return dataclasses.replace(
            moved,
            total_hours=total,
            hours_100=hours_100,
            hours_125=hours_125,
            hours_150=hours_150,
            shabbat=shabbat,
        )

    def rebuild_summary(
        self, old_summary: ReportSummary, new_rows: Sequence[AttendanceRow]
    ) -> ReportSummary:
        def column_sum(name: str) -> Decimal:
            values = (getattr(r, name) for r in new_rows)
            return sum((v for v in values if v is not None), Decimal("0"))

        return dataclasses.replace(
            old_summary,                  # rate, bonus and travel are not derived from the times
            total_days=len(new_rows),
            total_hours=column_sum("total_hours"),
            total_break=dt.timedelta(minutes=sum(r.break_minutes for r in new_rows)),
            hours_100=column_sum("hours_100"),
            hours_125=column_sum("hours_125"),
            hours_150=column_sum("hours_150"),
            shabbat_150=column_sum("shabbat"),
        )
