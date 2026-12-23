"""בדיקות לשלב הניקוי. הקלט הוא טקסט OCR גולמי מ-tests/fixtures (בלי להריץ OCR)."""
import re
from pathlib import Path

import pytest

from attendance_report.parsing.text_cleaning import clean

FIXTURES = Path(__file__).parent / "fixtures"
ALL = ["a_r_9", "a_r_25", "n_r_5_n", "n_r_10_n"]
DATE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})\b")


def load(name: str) -> str:
    return (FIXTURES / f"{name}.pdf.txt").read_text(encoding="utf-8")


def rows_of(text: str):
    return [ln for ln in text.splitlines() if DATE.match(ln)]


# ---------- בדיקות יחידה: כל שגיאת OCR שנצפתה ----------

def test_removes_invisible_direction_marks():
    assert clean("01/02/2023 \u200fרביעי 08:00 16:00 00:30 7.50") == clean("01/02/2023 רביעי 08:00 16:00 00:30 7.50")


def test_decimal_point_restored_in_row():
    out = clean("05/02/2023 ראשון גונן 08:00 16:00 00:30 750 750 000 000 000")
    assert out.endswith("7.50 7.50 0.00 0.00 0.00")


def test_extra_trailing_zero_removed():
    assert "0.00" in clean("05/02/2023 ראשון גונן 08:00 16:00 00:30 7.50 7.50 0.000 0.00 0.00")


def test_comma_decimal_becomes_dot():
    out = clean("22/1/23 | ראשון | 8:02 | 11:03 | 3,02 |")
    assert "3.02" in out


def test_digit_confusion_fixed_by_total_invariant():
    # 14:12 -> 11:12 (1/4), 3:02 -> 8:02 (3/8)
    out = clean("23/1/23 | שני | 8:10 | 14:12 | 3.03 |\n26/1/23 | חמישי | 3:02 | 11:00 | 2.97 |")
    assert "8:10 | 11:12 | 3.03" in out
    assert "8:02 | 11:00 | 2.97" in out


def test_correct_row_is_never_changed():
    line = "1/1/23 | ראשון | 8:01 | 11:05 | 3.07 |"
    assert line in clean(line)


def test_ambiguous_repair_is_left_alone():
    # אין פתרון בעריכת ספרה אחת או שתיים: לא ממציאים
    line = "1/1/23 | ראשון | 8:01 | 12:30 | 3.07 |"
    assert "8:01 | 12:30 | 3.07" in clean(line)


def test_broken_date_repaired_from_sequence():
    text = "\n".join([
        "1/9/22 | חמישי | 8:30 | 12:00 | 3.50 |",
        "219/22 | שישי | 8:30 | 12:00 | 3.50 |",
        "3/9/22 | שבת |  |  |  |",
    ])
    assert rows_of(clean(text))[1].startswith("2/9/22")


def test_date_that_breaks_the_sequence_is_replaced():
    text = "\n".join([f"{d}/9/22 | x | 8:30 | 12:00 | 3.50 |" for d in (8, 9, 1, 11, 12)])
    assert [r.split(" | ")[0] for r in rows_of(clean(text))] == ["8/9/22", "9/9/22", "10/9/22", "11/9/22", "12/9/22"]


def test_weekday_computed_from_date():
    # 8.10.2022 חל בשבת; ה-OCR איבד את היום (רקע אפור)
    out = clean("08/10/2022 גליליון 08:00 15:00 00:30 6.50 0.00 0.00 0.00 6.50")
    assert out.startswith("08/10/2022 שבת גליליון")


def test_missing_entry_completed_from_exit_and_total():
    out = clean("1/9/22 | חמישי | 8:30 | 12:00 | 3.50 |\n25/9/22 | ראשון |  | 12:00 | 3.50 |\n26/9/22 | שני |  |  |  |")
    assert "25/9/22 | ראשון | 8:30 | 12:00 | 3.50" in out


def test_summary_label_fixed():
    assert 'סה"כ לתשלום' in clean('סה:"י לתשלום | 2,038.59')


def test_junk_lines_dropped():
    assert clean(".\nע\n:\n43") == ""


def test_empty_input():
    assert clean("") == ""


# ---------- שלוש תכונות כלליות על כל קבצי הדוגמה ----------

@pytest.mark.parametrize("name", ALL)
def test_idempotent(name):
    once = clean(load(name))
    assert clean(once) == once


@pytest.mark.parametrize("name", ALL)
def test_deterministic(name):
    assert clean(load(name)) == clean(load(name))


def _minutes(t):
    h, m = t.split(":")
    return int(h) * 60 + int(m)


@pytest.mark.parametrize("name", ALL)
def test_total_invariant_holds_on_every_row(name):
    """סה"כ = יציאה - כניסה - הפסקה, בכל שורה שיש בה שעות."""
    for ln in rows_of(clean(load(name))):
        times = re.findall(r"\b\d{1,2}:\d{2}\b", ln)
        decimals = re.findall(r"\b\d{1,2}\.\d{2}\b", ln)
        if len(times) < 2:
            continue
        brk = _minutes(times[2]) if len(times) >= 3 else 0
        computed = (_minutes(times[1]) - _minutes(times[0]) - brk) / 60
        assert abs(computed - float(decimals[0])) <= 0.006, ln


@pytest.mark.parametrize("name,expected_rows", [
    ("a_r_9", 22), ("a_r_25", 15), ("n_r_5_n", 31), ("n_r_10_n", 31),
])
def test_dates_complete_and_strictly_increasing(name, expected_rows):
    """כל התאריכים נקראו, ולפי הסדר. (n_r_5_n מסתיים ב-1.10, כלומר בחודש הבא.)"""
    dates = []
    for ln in rows_of(clean(load(name))):
        d, m, y = (int(x) for x in DATE.match(ln).groups())
        dates.append((y % 100, m, d))
    assert len(dates) == expected_rows
    assert dates == sorted(set(dates))


# ---------- תוצאה מול הערכים הנכונים (נקראו מהתמונה) ----------

N10_EXPECTED = {
    1: ("8:01", "11:05", "3.07"), 2: ("8:03", "11:03", "3.00"), 3: ("8:04", "10:57", "2.88"),
    4: ("8:01", "10:59", "2.97"), 8: ("8:02", "11:03", "3.02"), 9: ("8:00", "10:57", "2.95"),
    10: ("8:03", "11:01", "2.97"), 11: ("8:00", "11:02", "3.03"), 15: ("8:04", "11:01", "2.95"),
    16: ("8:02", "11:03", "3.02"), 17: ("8:00", "11:01", "3.02"), 18: ("8:01", "11:02", "3.02"),
    19: ("8:06", "11:02", "2.93"), 22: ("8:02", "11:03", "3.02"), 23: ("8:10", "11:12", "3.03"),
    24: ("8:01", "11:04", "3.05"), 25: ("8:06", "11:03", "2.95"), 26: ("8:02", "11:00", "2.97"),
    29: ("8:01", "11:03", "3.03"), 30: ("8:02", "11:01", "2.98"), 31: ("8:00", "11:10", "3.17"),
}


def test_n_r_10_n_matches_the_scan():
    got = {}
    for ln in rows_of(clean(load("n_r_10_n"))):
        parts = [p.strip() for p in ln.split("|")]
        got[int(parts[0].split("/")[0])] = tuple(parts[2:5])
    for day, values in N10_EXPECTED.items():
        assert got[day] == values, day


def test_a_r_9_saturday_rows_and_special_shift():
    out = clean(load("a_r_9"))
    for d in ("08/10/2022", "15/10/2022", "22/10/2022"):
        assert re.search(rf"^{d} שבת ", out, re.M)
    assert "22/10/2022 שבת גליליון 09:00 16:00 00:30 6.50" in out


def test_summary_values_survive():
    assert "2,038.59" in clean(load("n_r_10_n"))
    assert "2,574.60" in clean(load("n_r_5_n"))