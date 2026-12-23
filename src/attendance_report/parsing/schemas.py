
from attendance_report.domain.report_type import ReportType


REPORT_SCHEMAS = {
    ReportType.TYPE_B: {
        "columns": [
            "תאריך",
            "יום",
            "מקום",
            "כניסה",
            "יציאה",
            "הפסקה",
            'סה"כ',
            "100%",
            "125%",
            "150%",
            "שבת",
        ],
        "unique_columns": [
            "מקום",
            "הפסקה",
            "100%",
            "125%",
            "150%",
            "שבת",
        ],
    },

    ReportType.TYPE_A: {
        "columns": [
            "תאריך",
            "יום בשבוע",
            "כניסה",
            "יציאה",
            'סה"כ שעות',
            "הערות",
        ],
        "unique_columns": [
            "יום בשבוע",
            "סהכ שעות",
            "הערות",
        ],
    },
}
