from typing import List, Optional, Tuple

from attendance_report.domain.exceptions import ParseError, RowParseError
from attendance_report.domain.models import (
    AttendanceRow,
    ReportHeader,
    ReportSummary,
    VALUE_RECOVERED,
    WORKPLACE_MISSING,
)
from attendance_report.domain.report_type import ReportType
from attendance_report.parsing.base_parser import BaseParser, is_label
from attendance_report.parsing.value_parsers import (
    looks_like_date,
    looks_like_decimal,
    looks_like_time,
    parse_date,
    parse_decimal,
    parse_duration,
    parse_time,
)

# Row layout (tokens, left to right in the cleaned text):
#   date  weekday  [workplace ...]  entry  exit  break  total  100%  125%  150%  shabbat
_NUMBERS_PER_ROW = 5  # total, 100%, 125%, 150%, shabbat

# Summary layout: days  total-break  total  100%  125%  150%  shabbat-150%
_SUMMARY_TOKENS = 7


class TypeBParser(BaseParser):
    """Parser for attendance reports of type B."""

    def __init__(self) -> None:
        super().__init__(report_type=ReportType.TYPE_B)

    def _is_header_line(self, line: str) -> bool:
        return is_label(line.split()[0], "תאריך")

    def _parse_row(self, line: str) -> Optional[AttendanceRow]:
        tokens = line.split()
        if not looks_like_date(tokens[0]):
            return None
        try:
            return self._build_row(tokens)
        except ValueError as error:
            raise RowParseError(line, str(error)) from error

    @staticmethod
    def _build_row(tokens: List[str]) -> AttendanceRow:
        # tokens[1] is the weekday. The model derives it from the date, so it is not stored.
        first_time = next((i for i, tok in enumerate(tokens) if looks_like_time(tok)), None)
        if first_time is None:
            raise ValueError("no entry time found")

        workplace_tokens = tokens[2:first_time]
        entry, exit_, break_ = tokens[first_time:first_time + 3]
        numbers = tokens[first_time + 3:]

        if not looks_like_time(exit_) or not looks_like_time(break_):
            raise ValueError("expected entry, exit and break times")
        if not all(looks_like_decimal(n) for n in numbers):
            raise ValueError("expected numbers after the break time, got {}".format(numbers))

        flags: List[str] = []
        workplace = " ".join(workplace_tokens) or None
        if workplace is None:
            # The workplace is sometimes lost by OCR: mark it, don't invent it.
            flags.append(WORKPLACE_MISSING)

        if len(numbers) == _NUMBERS_PER_ROW:
            total, hours_100, hours_125, hours_150, shabbat = (parse_decimal(n) for n in numbers)
        elif len(numbers) == _NUMBERS_PER_ROW - 1:
            # OCR lost one column. We assume it is the last one (shabbat): the four columns
            # must add up to the total, so shabbat = total - (100% + 125% + 150%).
            # The row alone cannot prove WHICH column was lost, so the row is flagged and
            # accepted only if there is a totals line to check it against (_parse_summary).
            total, hours_100, hours_125, hours_150 = (parse_decimal(n) for n in numbers)
            shabbat = total - (hours_100 + hours_125 + hours_150)
            if shabbat < 0:
                raise ValueError("cannot recover the shabbat column from {}".format(numbers))
            flags.append(VALUE_RECOVERED)
        else:
            raise ValueError(
                "expected {} numbers (total, 100%, 125%, 150%, shabbat), got {}".format(
                    _NUMBERS_PER_ROW, numbers
                )
            )

        return AttendanceRow(
            date=parse_date(tokens[0]),
            entry_time=parse_time(entry),
            exit_time=parse_time(exit_),
            total_hours=total,
            flags=tuple(flags),
            workplace=workplace,
            break_time=parse_duration(break_),
            hours_100=hours_100,
            hours_125=hours_125,
            hours_150=hours_150,
            shabbat=shabbat,
        )

    def _parse_header(self, lines: List[str], rows: Tuple[AttendanceRow, ...]) -> ReportHeader:
        # The company name is the first line of the page, above the table.
        first = lines[0]
        is_company = not looks_like_date(first.split()[0]) and not self._is_header_line(first)
        return ReportHeader(company=first if is_company else None)

    def _parse_summary(self, lines: List[str], rows: Tuple[AttendanceRow, ...]) -> ReportSummary:
        for line in lines:
            tokens = line.split()
            if (
                len(tokens) == _SUMMARY_TOKENS
                and tokens[0].isdigit()
                and looks_like_time(tokens[1])
                and all(looks_like_decimal(tok) for tok in tokens[2:])
            ):
                days, total_break, total, h100, h125, h150, shabbat = tokens
                return ReportSummary(
                    total_days=int(days),
                    total_hours=parse_decimal(total),
                    total_break=parse_duration(total_break),
                    hours_100=parse_decimal(h100),
                    hours_125=parse_decimal(h125),
                    hours_150=parse_decimal(h150),
                    shabbat_150=parse_decimal(shabbat),
                )
        # No totals line was read. A recovered column is then an unconfirmed guess: stop.
        # (With a totals line, transformation/validation.py compares every column with it.)
        recovered = [row.date.isoformat() for row in rows if VALUE_RECOVERED in row.flags]
        if recovered:
            raise ParseError(
                "a column was lost on {} and there is no totals line to confirm which one".format(
                    ", ".join(recovered)
                )
            )
        # Otherwise leave the summary empty: the transformation recomputes it anyway.
        return ReportSummary()
