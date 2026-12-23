"""Plain string -> value helpers shared by the parsers.

No OCR, no domain models: each function takes one token and returns one typed
value, or raises ValueError. The parsers decide what to do with the error.
"""
import datetime as dt
import re
from decimal import Decimal, InvalidOperation

DATE_RE = re.compile(r"\d{1,2}/\d{1,2}/\d{2,4}")
TIME_RE = re.compile(r"\d{1,2}:\d{2}")
DECIMAL_RE = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")


def looks_like_date(token: str) -> bool:
    return DATE_RE.fullmatch(token) is not None


def looks_like_time(token: str) -> bool:
    return TIME_RE.fullmatch(token) is not None


def looks_like_decimal(token: str) -> bool:
    return DECIMAL_RE.fullmatch(token) is not None


def parse_date(token: str) -> dt.date:
    """'02/10/2022' or '1/9/22' -> date. A two-digit year means 20xx."""
    if not looks_like_date(token):
        raise ValueError("not a date: {!r}".format(token))
    day, month, year = (int(part) for part in token.split("/"))
    if year < 100:
        year += 2000
    return dt.date(year, month, day)  # ValueError for 31/02 and similar


def parse_time(token: str) -> dt.time:
    """Time of day: '8:30' or '08:30'."""
    if not looks_like_time(token):
        raise ValueError("not a time: {!r}".format(token))
    hours, minutes = (int(part) for part in token.split(":"))
    return dt.time(hours, minutes)  # ValueError for 24:00 or 12:75


def parse_duration(token: str) -> dt.timedelta:
    """Length of time: '00:30' -> 30 minutes. Unlike a time of day it may exceed 24h."""
    if not looks_like_time(token):
        raise ValueError("not a duration: {!r}".format(token))
    hours, minutes = (int(part) for part in token.split(":"))
    if minutes >= 60:
        raise ValueError("minutes out of range: {!r}".format(token))
    return dt.timedelta(hours=hours, minutes=minutes)


def parse_decimal(token: str) -> Decimal:
    """'6.50' or '2,038.59' -> Decimal. Never float: totals must add up exactly."""
    if not looks_like_decimal(token):
        raise ValueError("not a number: {!r}".format(token))
    try:
        return Decimal(token.replace(",", ""))
    except InvalidOperation:  # pragma: no cover - the regex already guards this
        raise ValueError("not a number: {!r}".format(token))
