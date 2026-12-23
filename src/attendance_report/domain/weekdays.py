"""שמות ימי השבוע בעברית, לפי התאריך. נגזר מהתאריך ולכן לא נשמר בשורה."""
import datetime as dt

# date.weekday(): שני = 0 ... ראשון = 6
_NAMES = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]


def hebrew_weekday(day: dt.date) -> str:
    return _NAMES[day.weekday()]