
import re
from typing import List, Optional, Tuple

from attendance_report.domain.exceptions import UnknownReportTypeError
from attendance_report.domain.report_type import ReportType
from attendance_report.parsing.schemas import REPORT_SCHEMAS
from attendance_report.parsing.text_cleaning import clean


class ReportClassifier:

    @staticmethod
    def _normalize(text: str) -> str:
        text = text.replace("\u200f", "").replace("\u200e", "")
        text = re.sub(r"\s+", " ", text)
        return text.strip().lower()

    @classmethod
    def identify_and_extract(
        cls,
        extracted_lines: List[str],
    ) -> Tuple[Optional[ReportType], List[str]]:

        if not extracted_lines:
            return None, []

        header_text = cls._normalize(" ".join(extracted_lines[:8]))

        scores = {}
        matched_columns_by_type = {}

        for report_type, schema in REPORT_SCHEMAS.items():

            matched_columns = []

            for column in schema["columns"]:
                normalized_column = cls._normalize(column)

                if normalized_column in header_text:
                    matched_columns.append(column)

            unique_matches = [
                column
                for column in schema["unique_columns"]
                if cls._normalize(column) in header_text
            ]

            score = len(matched_columns) + (2 * len(unique_matches))

            scores[report_type] = score
            matched_columns_by_type[report_type] = matched_columns

        ranked_types = sorted(
            scores.items(),
            key=lambda item: item[1],
            reverse=True,
        )

        best_type, best_score = ranked_types[0]

        if best_score < 2:
            return None, []

        if len(ranked_types) > 1:
            if ranked_types[0][1] == ranked_types[1][1]:
                return None, []

        unique_match_count = sum(
            1
            for column in REPORT_SCHEMAS[best_type]["unique_columns"]
            if cls._normalize(column) in header_text
        )

        if unique_match_count == 0:
            return None, []

        detected_columns = matched_columns_by_type[best_type]

        return best_type, detected_columns

    @classmethod
    def classify(cls, raw_text: str) -> ReportType:
        """Raw OCR text -> report type. Cleans first: on the raw text the header is too noisy."""
        lines = [line.strip() for line in clean(raw_text).splitlines() if line.strip()]
        report_type, _ = cls.identify_and_extract(lines)
        if report_type is None:
            raise UnknownReportTypeError(
                "Could not identify the report type: not enough matching column titles in the header"
            )
        return report_type
