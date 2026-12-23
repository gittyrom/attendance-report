"""Errors of the project: one base class, and one class per pipeline station.

`cli.py` catches AttendanceReportError (and only it) and prints one clear message per file.
Tests can check that exactly the right station failed. Every message says which file,
date or line is the problem.
"""


class AttendanceReportError(Exception):
    """Base class: catch this one to catch every error of the project."""


class OcrError(AttendanceReportError):
    """Station 1: the PDF is missing, unreadable, or Tesseract / Poppler is not installed."""


class UnknownReportTypeError(AttendanceReportError):
    """Station 2: not enough evidence to say which report type this is."""


class ParseError(AttendanceReportError):
    """Station 3: a row or the whole text cannot be read."""

    def __init__(self, message: str, line: str = "") -> None:
        super().__init__(message)
        self.line = line


class RowParseError(ParseError):
    """A line that looks like a data row (starts with a date) but could not be read.

    Failing loudly is deliberate: silently dropping the row would produce a
    report with missing days that still looks valid.
    """

    def __init__(self, line: str, reason: str) -> None:
        super().__init__("cannot parse row {!r}: {}".format(line, reason), line)
        self.reason = reason


class TransformationError(AttendanceReportError):
    """Station 4: the source report is illogical, or the result would be."""


class RenderError(AttendanceReportError):
    """Station 5: the output file could not be written (for example no PDF engine)."""
