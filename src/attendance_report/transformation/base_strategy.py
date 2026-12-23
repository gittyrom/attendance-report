"""Strategy interface: one class per report type.

The service owns the loop, the seed and the validation; a strategy only knows how to
transform ONE row of its type and how to rebuild the summary from the new rows.
Adding report type C = a new strategy class + one line in the registry built in main.py.
"""
import random
from abc import ABC, abstractmethod
from typing import Sequence

from ..domain.models import AttendanceRow, ReportSummary


class BaseTransformationStrategy(ABC):
    @abstractmethod
    def transform_row(self, row: AttendanceRow, rng: random.Random) -> AttendanceRow:
        """A NEW row (rows are frozen). Everything derived from the times is recomputed.
        A row without hours (Shabbat, holiday) is returned as it is: no hours are invented."""

    @abstractmethod
    def rebuild_summary(
        self, old_summary: ReportSummary, new_rows: Sequence[AttendanceRow]
    ) -> ReportSummary:
        """A NEW summary computed from the new rows. Values that do not depend on the
        times (hourly rate, bonus, travel...) are copied from the old summary."""
