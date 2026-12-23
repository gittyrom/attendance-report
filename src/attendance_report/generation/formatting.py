"""Domain value -> text exactly as the original reports print it.

Used as Jinja filters. None becomes an empty cell. No parsing, no OCR.
"""
import datetime as dt
from decimal import Decimal
from typing import Optional

_TWO_PLACES = Decimal("0.01")


def time_padded(value: Optional[dt.time]) -> str:
    """08:00 (type B)"""
    return "" if value is None else value.strftime("%H:%M")


def time_short(value: Optional[dt.time]) -> str:
    """8:01 (type A, no leading zero)"""
    return "" if value is None else "{}:{:02d}".format(value.hour, value.minute)


def date_long(value: Optional[dt.date]) -> str:
    """02/10/2022 (type B)"""
    return "" if value is None else value.strftime("%d/%m/%Y")


def date_short(value: Optional[dt.date]) -> str:
    """1/1/23 (type A: no leading zeros, two-digit year)"""
    return "" if value is None else "{}/{}/{:02d}".format(value.day, value.month, value.year % 100)


def hours_2(value: Optional[Decimal]) -> str:
    """6.50 - always two decimals"""
    return "" if value is None else str(value.quantize(_TWO_PLACES))


def hours_trim(value: Optional[Decimal]) -> str:
    """143 / 6.5 / 0 - the side box of type B prints numbers without trailing zeros"""
    return "" if value is None else format(value.normalize(), "f")


def money(value: Optional[Decimal]) -> str:
    """2,038.59"""
    return "" if value is None else "{:,.2f}".format(value)


def duration_hhmm(value: Optional[dt.timedelta]) -> str:
    """00:30 / 11:00 (a break, not a time of day, so it may pass 24 hours)"""
    if value is None:
        return ""
    minutes = int(value.total_seconds() // 60)
    return "{:02d}:{:02d}".format(minutes // 60, minutes % 60)


def day_long(day_name: str) -> str:
    """'ראשון' -> 'יום ראשון'. Type B prints 'שבת' without the prefix."""
    return day_name if day_name == "שבת" else "יום " + day_name


FILTERS = {
    "time_padded": time_padded,
    "time_short": time_short,
    "date_long": date_long,
    "date_short": date_short,
    "hours_2": hours_2,
    "hours_trim": hours_trim,
    "money": money,
    "duration_hhmm": duration_hhmm,
    "day_long": day_long,
}
