"""Transformation service: owns the loop, the seed, the validation, and nothing about types.

It does not know HOW a row of a given type is changed: it holds a strategy per report type
(handed in from outside, see main.py) and calls the right one. So in a test it can get a
fake strategy and check only the loop.

Deterministic: one private `random.Random` per row, seeded from (seed, date) - never the
global `random`, never `hash()` (which changes between Python runs). A row's shift depends
only on its own date, so adding or removing a row does not change the others.
The input is never mutated: rows are frozen, strategies build new rows, and this service
builds a new AttendanceReport.
"""
import dataclasses
import random
from typing import Mapping

from ..domain.exceptions import TransformationError
from ..domain.models import AttendanceReport
from ..domain.report_type import ReportType
from .base_strategy import BaseTransformationStrategy
from .validation import validate_report


class TransformationService:
    def __init__(self, strategies: Mapping[ReportType, BaseTransformationStrategy]) -> None:
        self._strategies = dict(strategies)

    def transform(self, report: AttendanceReport, seed: int) -> AttendanceReport:
        strategy = self._strategies.get(report.report_type)      # choose once, no if on the type
        if strategy is None:
            raise TransformationError("no strategy for report type {}".format(report.report_type))

        # A source that already breaks the rules usually means a parsing mistake.
        # Stop before building anything on top of it.
        validate_report(report, "source report")

        new_rows = tuple(
            strategy.transform_row(row, random.Random("{}:{}".format(seed, row.date.toordinal())))
            for row in report.rows
        )
        new_report = dataclasses.replace(
            report, rows=new_rows, summary=strategy.rebuild_summary(report.summary, new_rows)
        )

        validate_report(new_report, "transformed report")
        return new_report
