import re
from collections import Counter
from typing import List, Optional, Tuple

from attendance_report.domain.exceptions import RowParseError
from attendance_report.domain.models import AttendanceRow, ReportHeader, ReportSummary
from attendance_report.domain.report_type import ReportType
from attendance_report.parsing.base_parser import BaseParser, is_label
from attendance_report.parsing.value_parsers import (
    looks_like_date,
    looks_like_decimal,
    parse_date,
    parse_decimal,
    parse_time,
)

# Row layout (cells separated by '|'):  date | weekday | entry | exit | total | notes
_MIN_CELLS = 5

_HEBREW_NAME = re.compile(r"[א-ת'\" -]{2,}")

# Month abbreviations as printed in the report header (e.g. "ספט-22").
_MONTH_ABBREVIATIONS = {
    1: "ינו", 2: "פבר", 3: "מרץ", 4: "אפר", 5: "מאי", 6: "יוני",
    7: "יולי", 8: "אוג", 9: "ספט", 10: "אוק", 11: "נוב", 12: "דצמ",
}


def _cells(line: str) -> List[str]:
    return [cell.strip() for cell in line.split("|")]


class TypeAParser(BaseParser):
    """Parser for attendance reports of type A (employee card)."""

    def __init__(self) -> None:
        super().__init__(report_type=ReportType.TYPE_A)

    def _is_header_line(self, line: str) -> bool:
        return is_label(_cells(line)[0], "תאריך")

    def _parse_row(self, line: str) -> Optional[AttendanceRow]:
        cells = _cells(line)
        if not looks_like_date(cells[0]):
            return None
        try:
            return self._build_row(cells)
        except ValueError as error:
            raise RowParseError(line, str(error)) from error

    @staticmethod
    def _build_row(cells: List[str]) -> AttendanceRow:
        if len(cells) < _MIN_CELLS:
            raise ValueError("expected at least {} cells, got {}".format(_MIN_CELLS, len(cells)))
        padded = cells + [""] * (_MIN_CELLS + 1 - len(cells))

        # cells[1] is the weekday: derived from the date by the model, so not stored.
        entry, exit_, total = padded[2], padded[3], padded[4]
        notes = " | ".join(c for c in padded[5:] if c) or None

        if bool(entry) != bool(exit_):
            raise ValueError("entry and exit must both be present or both be empty")

        return AttendanceRow(
            date=parse_date(cells[0]),
            entry_time=parse_time(entry) if entry else None,
            exit_time=parse_time(exit_) if exit_ else None,
            total_hours=parse_decimal(total) if total else None,
            notes=notes,
        )

    def _parse_header(self, lines: List[str], rows: Tuple[AttendanceRow, ...]) -> ReportHeader:
        return ReportHeader(
            employee_name=self._find_employee_name(lines),
            period_label=self._period_label_from_rows(rows),
        )

    @staticmethod
    def _find_employee_name(lines: List[str]) -> Optional[str]:
        for line in lines:
            cells = _cells(line)
            if is_label(cells[0], "שם העובד"):
                candidate = " ".join(c for c in cells[1:] if c)
                # OCR often garbles this line: accept only something that looks like a name.
                return candidate if _HEBREW_NAME.fullmatch(candidate) else None
        return None

    @staticmethod
    def _period_label_from_rows(rows: Tuple[AttendanceRow, ...]) -> Optional[str]:
        """The month label (e.g. 'ספט-22') derived from the dates of the worked days.

        It is derived and not read from the page: OCR of that line is unreliable
        (garbled in n_r_5_n, missing in n_r_10_n). Check the format against the PDF.
        """
        months = Counter(
            (row.date.year, row.date.month) for row in rows if row.entry_time is not None
        )
        if not months:
            return None
        (year, month), _ = months.most_common(1)[0]
        return "{}-{:02d}".format(_MONTH_ABBREVIATIONS[month], year % 100)

    def _parse_summary(self, lines: List[str], rows: Tuple[AttendanceRow, ...]) -> ReportSummary:
        values = {}
        for line in lines:
            cells = _cells(line)
            if looks_like_date(cells[0]) or self._is_header_line(line):
                continue
            number = next((c for c in reversed(cells) if looks_like_decimal(c)), None)
            if number is None:
                continue
            text = " ".join(cells)
            if "ימי עבודה" in text:
                values["total_days"] = int(parse_decimal(number))
            elif "מחיר" in text:
                values["hourly_rate"] = parse_decimal(number)
            elif "לתשלום" in text:
                values["total_to_pay"] = parse_decimal(number)
            elif "שעות" in text:
                values["total_hours"] = parse_decimal(number)
        return ReportSummary(**values)
