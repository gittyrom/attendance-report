"""בדיקות לכללי ההגיון (domain/invariants.py) ולמודלים. כל כלל נבדק בנפרד,
והדו"חות המקוריים (כפי שנקראו מהסריקות) חייבים לעבור את כולם."""
import dataclasses
import datetime as dt
from decimal import Decimal as D

from attendance_report.transformation.validation import check_report, check_row
from attendance_report.domain.models import AttendanceReport, AttendanceRow, ReportHeader, ReportSummary
from attendance_report.domain.report_type import ReportType


def t(text: str) -> dt.time:
    hours, minutes = text.split(":")
    return dt.time(int(hours), int(minutes))


# ---------- בניית דוחות מקוריים (הערכים נקראו מהסריקות) ----------

def a_row(day, entry, exit_, kind="100", total="6.50"):
    parts = {"100": D(0), "125": D(0), "150": D(0), "shabbat": D(0)}
    parts[kind] = D(total)
    return AttendanceRow(
        date=dt.date(2022, 10, day), entry_time=t(entry), exit_time=t(exit_),
        total_hours=D(total), workplace="גליליון", break_time=dt.timedelta(minutes=30),
        hours_100=parts["100"], hours_125=parts["125"], hours_150=parts["150"], shabbat=parts["shabbat"],
    )


def original_a_9() -> AttendanceReport:
    saturdays, monday_150 = {8, 15, 22}, 17
    days = [2, 7, 8, 9, 11, 12, 13, 14, 15, 16, 17, 18, 20, 21, 22, 23, 25, 26, 27, 28, 30, 31]
    rows = []
    for d in days:
        kind = "shabbat" if d in saturdays else "150" if d == monday_150 else "100"
        entry, exit_ = ("09:00", "16:00") if d == 22 else ("08:00", "15:00")
        rows.append(a_row(d, entry, exit_, kind))
    summary = ReportSummary(
        total_days=22, total_hours=D("143.00"), total_break=dt.timedelta(hours=11),
        hours_100=D("117.00"), hours_125=D("0"), hours_150=D("6.50"), shabbat_150=D("19.50"),
        bonus=D("0"), travel=D("0"),
    )
    return AttendanceReport(ReportType.TYPE_B, ReportHeader(company='נ.ע. הנשר כח אדם בע"מ'), rows, summary)


N10 = {
    1: ("8:01", "11:05", "3.07"), 2: ("8:03", "11:03", "3.00"), 3: ("8:04", "10:57", "2.88"),
    4: ("8:01", "10:59", "2.97"), 8: ("8:02", "11:03", "3.02"), 9: ("8:00", "10:57", "2.95"),
    10: ("8:03", "11:01", "2.97"), 11: ("8:00", "11:02", "3.03"), 15: ("8:04", "11:01", "2.95"),
    16: ("8:02", "11:03", "3.02"), 17: ("8:00", "11:01", "3.02"), 18: ("8:01", "11:02", "3.02"),
    19: ("8:06", "11:02", "2.93"), 22: ("8:02", "11:03", "3.02"), 23: ("8:10", "11:12", "3.03"),
    24: ("8:01", "11:04", "3.05"), 25: ("8:06", "11:03", "2.95"), 26: ("8:02", "11:00", "2.97"),
    29: ("8:01", "11:03", "3.03"), 30: ("8:02", "11:01", "2.98"), 31: ("8:00", "11:10", "3.17"),
}


def original_n_10() -> AttendanceReport:
    rows = [
        AttendanceRow(date=dt.date(2023, 1, d), entry_time=t(e), exit_time=t(x), total_hours=D(h))
        for d, (e, x, h) in N10.items()
    ]
    summary = ReportSummary(total_days=21, total_hours=D("63.02"), hourly_rate=D("32.35"), total_to_pay=D("2038.59"))
    return AttendanceReport(ReportType.TYPE_A, ReportHeader(period_label="ינו-23"), rows, summary)


def original_n_5() -> AttendanceReport:
    days = [1, 2] + list(range(4, 10)) + list(range(11, 17)) + list(range(18, 24)) + [25, 28, 29, 30]
    rows = [
        AttendanceRow(date=dt.date(2022, 9, d), entry_time=t("8:30"), exit_time=t("12:00"), total_hours=D("3.50"))
        for d in days
    ]
    rows.append(AttendanceRow(date=dt.date(2022, 10, 1)))          # שבת בלי נתונים, כבר בחודש הבא
    summary = ReportSummary(total_days=20, total_hours=D("84.00"), hourly_rate=D("30.65"), total_to_pay=D("2574.60"))
    return AttendanceReport(ReportType.TYPE_A, ReportHeader(period_label="ספט-22"), rows, summary)


# ---------- הדו"חות המקוריים תקינים ----------

def test_original_type_b_is_valid():
    assert check_report(original_a_9()) == []


def test_original_type_a_n10_is_valid():
    assert check_report(original_n_10()) == []


def test_original_type_a_n5_is_valid():
    # כולל שורת 1.10 ריקה, וימי עבודה 20 מול 24 שורות (לא נבדק בכוונה)
    assert check_report(original_n_5()) == []


# ---------- כלל אחד, בדיקה אחת ----------

def test_exit_must_be_after_entry():
    row = AttendanceRow(date=dt.date(2023, 1, 1), entry_time=t("12:00"), exit_time=t("08:00"))
    assert any("not after entry" in v for v in check_row(row))


def test_total_must_equal_exit_minus_entry_minus_break():
    row = a_row(2, "08:00", "15:00", total="7.50")             # צריך 6.50
    assert any("does not match" in v for v in check_row(row))


def test_type_a_has_no_break_deduction():
    row = AttendanceRow(date=dt.date(2022, 9, 1), entry_time=t("8:30"), exit_time=t("12:00"), total_hours=D("3.50"))
    assert check_row(row) == []


def test_daily_hours_in_range():
    row = AttendanceRow(date=dt.date(2023, 1, 1), entry_time=t("00:00"), exit_time=t("23:00"), total_hours=D("23.00"))
    assert any("out of range" in v for v in check_row(row))


def test_type_b_split_must_add_up_to_total():
    row = dataclasses.replace(a_row(2, "08:00", "15:00"), hours_100=D("5.00"))
    assert any("split" in v for v in check_row(row))


def test_dates_must_increase():
    report = original_n_10()
    swapped = dataclasses.replace(report, rows=tuple(reversed(report.rows)))
    assert any("strictly increasing" in v for v in check_report(swapped))


def test_duplicate_date_is_rejected():
    report = original_n_10()
    doubled = dataclasses.replace(report, rows=report.rows + (report.rows[-1],))
    assert any("strictly increasing" in v for v in check_report(doubled))


def test_rows_with_hours_must_share_a_month():
    report = original_n_5()
    extra = AttendanceRow(date=dt.date(2022, 10, 2), entry_time=t("8:30"), exit_time=t("12:00"), total_hours=D("3.50"))
    moved = dataclasses.replace(report, rows=report.rows + (extra,))
    assert any("more than one month" in v for v in check_report(moved))


def test_type_b_summary_must_match_rows():
    report = original_a_9()
    wrong = dataclasses.replace(report.summary, shabbat_150=D("13.00"))
    assert any("shabbat_150" in v for v in check_report(dataclasses.replace(report, summary=wrong)))


def test_type_a_summary_must_match_rows():
    report = original_n_10()
    wrong = dataclasses.replace(report.summary, total_to_pay=D("2100.00"))
    assert any("total_to_pay" in v for v in check_report(dataclasses.replace(report, summary=wrong)))


# ---------- חוזה המודל ----------

def test_rows_are_immutable():
    row = original_n_10().rows[0]
    try:
        row.total_hours = D("1.00")
    except dataclasses.FrozenInstanceError:
        return
    raise AssertionError("row should be frozen")


def test_weekday_is_derived_from_date():
    assert AttendanceRow(date=dt.date(2022, 10, 8)).day_name == "שבת"
    assert AttendanceRow(date=dt.date(2023, 1, 1)).day_name == "ראשון"