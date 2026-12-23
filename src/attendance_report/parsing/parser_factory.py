
from attendance_report.domain.report_type import ReportType
from attendance_report.domain.exceptions import UnknownReportTypeError
from attendance_report.parsing.base_parser import BaseParser
from attendance_report.parsing.type_b_parser import TypeBParser
from attendance_report.parsing.type_a_parser import TypeAParser


PARSER_REGISTRY = {
    ReportType.TYPE_B: TypeBParser,
    ReportType.TYPE_A: TypeAParser,
}


class ParserFactory:
    @staticmethod
    def create(report_type: ReportType) -> BaseParser:
        parser_class = PARSER_REGISTRY.get(report_type)

        if parser_class is None:
            raise UnknownReportTypeError(
                "No parser registered for report type {}".format(report_type)
            )

        return parser_class()
