"""All sample files (raw OCR text from tests/fixtures/) must be classified correctly."""
from pathlib import Path

import pytest

from attendance_report.domain.exceptions import UnknownReportTypeError
from attendance_report.domain.report_type import ReportType
from attendance_report.parsing.classifier import ReportClassifier

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize(
    "name, expected",
    [
        ("a_r_9", ReportType.TYPE_B),
        ("a_r_25", ReportType.TYPE_B),
        ("n_r_5_n", ReportType.TYPE_A),   # the raw header is garbled: only works after cleaning
        ("n_r_10_n", ReportType.TYPE_A),
    ],
)
def test_sample_is_classified(name, expected):
    raw = (FIXTURES / "{}.pdf.txt".format(name)).read_text(encoding="utf-8")
    assert ReportClassifier.classify(raw) == expected


def test_unknown_text_is_rejected():
    with pytest.raises(UnknownReportTypeError):
        ReportClassifier.classify("hello world\nnothing here")
