from abc import ABC, abstractmethod
from difflib import SequenceMatcher
from typing import List, Optional, Tuple

from attendance_report.domain.exceptions import ParseError
from attendance_report.domain.models import (
    AttendanceReport,
    AttendanceRow,
    ReportHeader,
    ReportSummary,
)
from attendance_report.domain.report_type import ReportType
from attendance_report.parsing.text_cleaning import clean


def is_label(text: str, label: str, threshold: float = 0.7) -> bool:
    """Fuzzy label match: OCR may turn 'תאריך' into 'תאריר'."""
    return bool(text) and SequenceMatcher(None, text, label).ratio() >= threshold


class BaseParser(ABC):
    """Template Method: parse() fixes the order of the steps, subclasses fill in the details."""

    def __init__(self, report_type: ReportType) -> None:
        self.report_type = report_type

    def parse(self, raw_text: str) -> AttendanceReport:
        # clean() is idempotent, so it is safe to pass already-cleaned text as well.
        lines = [line.strip() for line in clean(raw_text).splitlines() if line.strip()]

        rows: List[AttendanceRow] = []
        for line in lines:
            if self._is_header_line(line):
                continue
            row = self._parse_row(line)
            if row is not None:
                rows.append(row)

        if not rows:
            raise ParseError("no attendance rows found in the text ({})".format(self.report_type.value))

        rows_tuple = tuple(rows)
        return AttendanceReport(
            report_type=self.report_type,
            header=self._parse_header(lines, rows_tuple),
            rows=rows_tuple,
            summary=self._parse_summary(lines, rows_tuple),
        )

    @abstractmethod
    def _is_header_line(self, line: str) -> bool:
        """True for the table's column-title line, so it is not read as a row."""

    @abstractmethod
    def _parse_row(self, line: str) -> Optional[AttendanceRow]:
        """One data row, or None if the line is not a data row at all."""

    @abstractmethod
    def _parse_header(
        self, lines: List[str], rows: Tuple[AttendanceRow, ...]
    ) -> ReportHeader:
        """Details above the table (company, employee, month)."""

    @abstractmethod
    def _parse_summary(
        self, lines: List[str], rows: Tuple[AttendanceRow, ...]
    ) -> ReportSummary:
        """Totals as printed in the report (not recomputed)."""
