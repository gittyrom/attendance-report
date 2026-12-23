"""שלב ניקוי: תיקון שגיאות OCR מוכרות, לפני הסיווג והפרסור.

הקלט הוא הטקסט הגולמי של ocr.py. שתי צורות שורה אפשריות:
  * סוג A: תאים מופרדים ב-" | " (מימין לשמאל).
  * סוג B: מילים מופרדות ברווח (מימין לשמאל).

הניקוי בנוי משכבות, מהבטוחה לפחות בטוחה. כל שכבה מתקנת רק שגיאה שנצפתה בפלט אמיתי:
  1. תווים: סימני כיווניות ניקוד ותווי רעש.
  2. אסימונים: ספרות שה-OCR החליף באותיות, נקודה עשרונית שנעלמה, ספרה מיותרת.
  3. שורות שבריריות: תאריך שנשבר משוחזר לפי הרצף, ויום בשבוע מחושב מהתאריך.
  4. אינווריאנט: סה"כ = יציאה - כניסה - הפסקה מכריע בין ספרות שה-OCR מבלבל (1/4, 3/8...).
  5. תוויות: כותרות וסיכומים מתוקנים מול רשימת תוויות ידועה.

הפונקציה clean() דטרמיניסטית ואידמפוטנטית: clean(clean(x)) == clean(x).
"""
import calendar
import re
from collections import Counter
from datetime import date
from difflib import SequenceMatcher
from itertools import product
from typing import Dict, Iterator, List, Optional, Tuple

CELL_SEP = " | "

_INVISIBLE = re.compile(r"[‎‏‪-‮⁦-⁩﻿]")
_NIQQUD = re.compile(r"[֑-ׇ]")
_HEBREW = re.compile(r"[א-ת]")
_PURE_HEBREW = re.compile(r"^[א-ת'\"״׳.\- ]+$")

_TIME = re.compile(r"^\d{1,2}:\d{2}$")
_DECIMAL = re.compile(r"^\d{1,3}\.\d{2}$")
_DATE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})$")
_DATE_LIKE = re.compile(r"^[\d/]{3,}$")

# אותיות ותווים שה-OCR מחליף בספרות, רק בתוך אסימון שנראה כמספר
_NUMBER_SHAPED = re.compile(r"^[\d OolI|:.,/%\\\-]+$")
_LOOKALIKES = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "|": "1"})
_EDGE_JUNK = "/|\\-=:,;_."

# ספרות ש-OCR מבלבל זו עם זו (נצפה בפלט אמיתי: 1/4 ו-3/8)
_CONFUSABLE: Dict[str, str] = {"1": "4", "4": "1", "3": "8", "8": "3", "0": "8", "5": "6", "6": "5"}
_CONFUSABLE_REVERSE: Dict[str, List[str]] = {}
for _a, _b in _CONFUSABLE.items():
    _CONFUSABLE_REVERSE.setdefault(_a, []).append(_b)
    _CONFUSABLE_REVERSE.setdefault(_b, []).append(_a)
_CONFUSABLE_REVERSE = {k: sorted(set(v)) for k, v in _CONFUSABLE_REVERSE.items()}

# מבנה שורת נתונים בסוג A: תאריך | יום | כניסה | יציאה | סה"כ | הערות
B_COLUMNS = 6
B_ENTRY, B_EXIT, B_TOTAL = 2, 3, 4

TOTAL_TOLERANCE_HOURS = 0.006      # עיגול של שתי ספרות אחרי הנקודה
MAX_DIGIT_EDITS = 2

# python weekday(): Monday=0
_WEEKDAY_NAMES = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]

# תוויות ידועות בדו"חות (כותרות עמודות וסיכומים), לתיקון מול הפלט
KNOWN_LABELS = [
    'סה"כ ימי עבודה לחודש', 'סה"כ שעות חודשיות', "מחיר לשעה", 'סה"כ לתשלום',
    "ימים", 'סה"כ שעות', 'שעות 100%', 'שעות 125%', 'שעות 150%', 'שבת 150%',
    "בונוס", "נסיעות", "שם העובד", "כרטיס עובד לחודש",
    "תאריך", "יום בשבוע", "שעת כניסה", "שעת יציאה", "הערות",
    "כניסה", "יציאה", "הפסקה", "מקום עבודה",
]
LABEL_MATCH_RATIO = 0.75


def clean(raw_text: str) -> str:
    """טקסט OCR גולמי -> טקסט נקי. אם אין מה לתקן, השורה נשארת כמו שהיא."""
    text = _NIQQUD.sub("", _INVISIBLE.sub("", raw_text)).replace("\t", " ")
    lines = [_clean_tokens(_split_line(raw)) for raw in text.splitlines()]

    # בסוג A כל שורה אחרי כותרת הטבלה היא שורת נתונים, גם אם התאריך שלה אבד ב-OCR
    header = next((i for i, ln in enumerate(lines) if _is_header(ln)), None)
    in_body = [header is not None and i > header and ln.cells and len(ln.parts) >= 5
               for i, ln in enumerate(lines)]
    keep = [i for i, ln in enumerate(lines) if _is_meaningful(ln) or in_body[i]]
    lines = [lines[i] for i in keep]
    in_body = [in_body[i] for i in keep]

    is_row = [_is_row(ln) or in_body[i] for i, ln in enumerate(lines)]
    rows = [ln for i, ln in enumerate(lines) if is_row[i]]
    _fix_row_numbers(rows)
    _repair_dates(rows)
    _fill_weekdays(rows)
    _repair_by_totals(rows)
    for i, ln in enumerate(lines):
        if not is_row[i]:
            _fix_summary_line(ln)

    return "\n".join(_join(ln) for ln in lines)


def _is_header(line: "_Line") -> bool:
    return any(SequenceMatcher(None, p, "תאריך").ratio() >= 0.7 for p in line.parts if p)


# ---------- מבנה שורה ----------

class _Line:
    """שורה כרשימת תאים/אסימונים. cells=True אם היא הופרדה ב-' | ' (סוג A)."""

    def __init__(self, parts: List[str], cells: bool):
        self.parts = parts
        self.cells = cells


def _split_line(raw: str) -> _Line:
    if CELL_SEP.strip() in raw:
        return _Line([p.strip() for p in raw.split("|")], True)
    return _Line(raw.split(), False)


def _join(line: _Line) -> str:
    if line.cells:
        return CELL_SEP.join(line.parts).rstrip()
    return " ".join(p for p in line.parts if p)


# ---------- שכבה 2: אסימונים ----------

def _clean_token(tok: str) -> str:
    tok = tok.strip()
    if not tok:
        return ""
    if not _HEBREW.search(tok) and any(c.isdigit() for c in tok) and _NUMBER_SHAPED.match(tok):
        tok = tok.translate(_LOOKALIKES).strip(_EDGE_JUNK + " ")
        m = re.fullmatch(r"(\d{1,2}),(\d{2})", tok)         # 3,02 -> 3.02
        if m:
            tok = f"{m.group(1)}.{m.group(2)}"
        m = re.fullmatch(r"(\d{1,2}\.\d{2})0", tok)          # 0.000 -> 0.00
        if m:
            tok = m.group(1)
        return tok
    if not any(c.isalnum() for c in tok):                      # רק פיסוק
        return ""
    if len(tok) == 1 and not tok.isdigit():                    # אות בודדת = רעש
        return ""
    return tok


def _clean_tokens(line: _Line) -> _Line:
    return _Line([_clean_token(p) for p in line.parts], line.cells)


def _is_meaningful(line: _Line) -> bool:
    """שורה נשארת אם יש בה לפחות תוכן אחד שנראה אמיתי."""
    for p in line.parts:
        if _TIME.match(p) or _DECIMAL.match(p) or _DATE.match(p) or _DATE_LIKE.match(p):
            return True
        if len(_HEBREW.findall(p)) >= 2:
            return True
    return False


def _is_row(line: _Line) -> bool:
    first = next((p for p in line.parts if p), "")
    return bool(_DATE_LIKE.match(first)) and line.parts and line.parts[0] == first


def _fix_row_numbers(rows: List[_Line]) -> None:
    """בשורת נתונים: 650 -> 6.50, 1200 -> 12:00, ותא שאינו ערך חוקי מתרוקן."""
    for ln in rows:
        for i, p in enumerate(ln.parts):
            if i == 0:
                continue
            ln.parts[i] = _fix_row_token(p)
        if ln.cells:
            _normalize_b_row(ln)
        else:
            ln.parts = [p for p in ln.parts if p]


def _normalize_b_row(ln: _Line) -> None:
    """שורת B: בדיוק 6 תאים, ובכל תא רק מה שמותר בו (שעה / סה"כ / הערה)."""
    extras = ln.parts[B_COLUMNS:]
    parts = (ln.parts + [""] * B_COLUMNS)[:B_COLUMNS]
    if not parts[5]:
        parts[5] = " ".join(e for e in extras if e)
    for i in (B_ENTRY, B_EXIT):
        if parts[i] and not _TIME.match(parts[i]):
            parts[i] = ""
    if parts[B_TOTAL] and not _DECIMAL.match(parts[B_TOTAL]):
        parts[B_TOTAL] = ""
    ln.parts = parts


def _fix_row_token(tok: str) -> str:
    if not tok:
        return ""
    if re.fullmatch(r"\d{3}", tok):                              # 650 -> 6.50
        return f"{tok[0]}.{tok[1:]}"
    if re.fullmatch(r"\d{4}", tok) and int(tok[:2]) < 24 and int(tok[2:]) < 60:
        return f"{int(tok[:2])}:{tok[2:]}"                       # 1200 -> 12:00
    if _TIME.match(tok) or _DECIMAL.match(tok) or _DATE.match(tok) or _PURE_HEBREW.match(tok):
        return tok
    if _DATE_LIKE.match(tok):
        return tok
    return ""


# ---------- שכבה 3: תאריכים ויום בשבוע ----------

def _parse_date(tok: str) -> Optional[Tuple[int, int, int]]:
    m = _DATE.match(tok)
    if not m:
        return None
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    y = y + 2000 if y < 100 else y
    try:
        date(y, mo, d)
    except ValueError:
        return None
    return d, mo, y


def _repair_dates(rows: List[_Line]) -> None:
    """תאריך שבור משוחזר: בוחרים את היום הדומה ביותר לטקסט, בתוך הטווח שהרצף מאפשר."""
    parsed = [_parse_date(r.parts[0]) for r in rows]
    month_year = Counter((p[1], p[2]) for p in parsed if p)
    if not month_year:
        return
    (month, year), _ = month_year.most_common(1)[0]
    anchors = [p[0] if p and (p[1], p[2]) == (month, year) else None for p in parsed]
    anchors = _keep_increasing(anchors)

    four_digit_year = any(_DATE.match(r.parts[0]) and len(_DATE.match(r.parts[0]).group(3)) == 4 for r in rows)
    zero_pad = any(r.parts[0][:1] == "0" for r in rows)

    def render(day: int) -> str:
        if four_digit_year:
            return f"{day:02d}/{month:02d}/{year}" if zero_pad else f"{day}/{month}/{year}"
        return f"{day:02d}/{month:02d}/{year % 100:02d}" if zero_pad else f"{day}/{month}/{year % 100:02d}"

    days_in_month = calendar.monthrange(year, month)[1]
    previous = 0
    for i, row in enumerate(rows):
        if anchors[i] is not None:
            previous = anchors[i]
            continue
        upcoming = next((a for a in anchors[i + 1:] if a is not None), days_in_month + 1)
        candidates = range(previous + 1, min(upcoming, days_in_month + 1))
        best, best_ratio = None, 0.0
        for day in candidates:
            ratio = SequenceMatcher(None, row.parts[0], render(day)).ratio()
            if ratio > best_ratio:
                best, best_ratio = day, ratio
        if best is not None and best_ratio >= 0.5:
            row.parts[0] = render(best)
            anchors[i] = best
            previous = best

    _fill_missing_by_position(rows, anchors, render, days_in_month)


def _fill_missing_by_position(rows, anchors, render, days_in_month) -> None:
    """רצף שורות בלי תאריך בין שני עוגנים: אם מספרן שווה לפער, ממלאים ברצף (חודש מלא)."""
    i = 0
    while i < len(rows):
        if anchors[i] is not None:
            i += 1
            continue
        j = i
        while j < len(rows) and anchors[j] is None:
            j += 1
        before = anchors[i - 1] if i > 0 else 0
        after = anchors[j] if j < len(rows) else None
        gap_end = (after - 1) if after is not None else min(before + (j - i), days_in_month)
        if gap_end - before == j - i:
            for k, day in enumerate(range(before + 1, gap_end + 1)):
                rows[i + k].parts[0] = render(day)
                anchors[i + k] = day
        i = j


def _keep_increasing(days: List[Optional[int]]) -> List[Optional[int]]:
    """משאיר רק את התת-סדרה העולה הארוכה ביותר: תאריך שסותר את הרצף נחשב קריאה שגויה."""
    idx = [i for i, d in enumerate(days) if d is not None]
    best_len = {i: 1 for i in idx}
    prev: Dict[int, Optional[int]] = {i: None for i in idx}
    for a, i in enumerate(idx):
        for j in idx[:a]:
            if days[j] < days[i] and best_len[j] + 1 > best_len[i]:
                best_len[i], prev[i] = best_len[j] + 1, j
    if not idx:
        return days
    end = max(idx, key=lambda i: (best_len[i], -i))
    keep = set()
    while end is not None:
        keep.add(end)
        end = prev[end]
    return [d if i in keep else None for i, d in enumerate(days)]

def _fill_weekdays(rows: List[_Line]) -> None:
    """היום בשבוע נגזר מהתאריך (שורות שבת על רקע אפור מאבדות אותו ב-OCR)."""
    for row in rows:
        parsed = _parse_date(row.parts[0])
        if not parsed or len(row.parts) < 2:
            continue
        d, mo, y = parsed
        name = _WEEKDAY_NAMES[date(y, mo, d).weekday()]
        if row.cells:
            row.parts[1] = name
            continue
        second = row.parts[1]
        if second == "יום" and len(row.parts) > 2:
            del row.parts[1]
            second = row.parts[1]
        if _PURE_HEBREW.match(second) and not _looks_like_weekday(second):
            row.parts.insert(1, name)                            # שם מקום עבודה, היום חסר
        elif _looks_like_weekday(second):
            row.parts[1] = name
        elif _TIME.match(second) or _DECIMAL.match(second):
            row.parts.insert(1, name)                            # תא היום אבד לגמרי, והאסימון הבא הוא נתון אמיתי
        else:
            row.parts[1] = name                                  # זבל במקום היום


def _looks_like_weekday(tok: str) -> bool:
    letters = "".join(_HEBREW.findall(tok))
    return any(SequenceMatcher(None, letters, n).ratio() >= 0.6 for n in _WEEKDAY_NAMES)


# ---------- שכבה 4: אינווריאנט כניסה/יציאה/סה"כ ----------

def _minutes(tok: str) -> Optional[int]:
    if not _TIME.match(tok):
        return None
    h, m = tok.split(":")
    return int(h) * 60 + int(m) if int(h) < 24 and int(m) < 60 else None


def _total_matches(entry: str, exit_: str, brk: Optional[str], total: str) -> bool:
    e, x = _minutes(entry), _minutes(exit_)
    b = _minutes(brk) if brk else 0
    if e is None or x is None or b is None or x <= e:
        return False
    return abs((x - e - b) / 60 - float(total)) <= TOTAL_TOLERANCE_HOURS


def _variants(tok: str) -> Iterator[Tuple[str, int]]:
    """הטקסט המקורי, ואת כל הגרסאות שבהן ספרה אחת הוחלפה בספרה מבולבלת."""
    yield tok, 0
    for i, ch in enumerate(tok):
        for alt in _CONFUSABLE_REVERSE.get(ch, []):
            yield tok[:i] + alt + tok[i + 1:], 1


def _format_time(total_minutes: int) -> str:
    return f"{total_minutes // 60}:{total_minutes % 60:02d}"


def _complete_missing(row: _Line) -> None:
    """שורת B שבה חסר ערך אחד מתוך כניסה/יציאה/סה"כ: משלימים מהשניים האחרים."""
    if not row.cells or len(row.parts) < B_COLUMNS:
        return
    entry, exit_, total = row.parts[B_ENTRY], row.parts[B_EXIT], row.parts[B_TOTAL]
    if [bool(entry), bool(exit_), bool(total)].count(False) != 1:
        return
    e, x = _minutes(entry) if entry else None, _minutes(exit_) if exit_ else None
    if (entry and e is None) or (exit_ and x is None):
        return
    if not entry:
        value = x - round(float(total) * 60)
        if value >= 0:
            row.parts[B_ENTRY] = _format_time(value)
    elif not exit_:
        value = e + round(float(total) * 60)
        if value < 24 * 60:
            row.parts[B_EXIT] = _format_time(value)
    elif x > e:
        row.parts[B_TOTAL] = f"{(x - e) / 60:.2f}"


def _repair_by_totals(rows: List[_Line]) -> None:
    for row in rows:
        _complete_missing(row)
        times = [i for i, p in enumerate(row.parts) if _TIME.match(p)]
        decimals = [i for i, p in enumerate(row.parts) if _DECIMAL.match(p)]
        if len(times) < 2 or not decimals or decimals[0] < times[1]:
            continue
        ie, ix, it = times[0], times[1], decimals[0]
        brk = row.parts[times[2]] if len(times) >= 3 else None
        entry, exit_, total = row.parts[ie], row.parts[ix], row.parts[it]
        if _total_matches(entry, exit_, brk, total):
            continue
        solutions = []
        for (e, ec), (x, xc), (t, tc) in product(_variants(entry), _variants(exit_), _variants(total)):
            if ec + xc + tc <= MAX_DIGIT_EDITS and _DECIMAL.match(t) and _total_matches(e, x, brk, t):
                solutions.append((ec + xc + tc, e, x, t))
        if not solutions:
            continue
        fewest = min(s[0] for s in solutions)
        best = {s[1:] for s in solutions if s[0] == fewest}
        if len(best) == 1:                                        # רק אם הפתרון יחיד
            row.parts[ie], row.parts[ix], row.parts[it] = best.pop()


# ---------- שכבה 5: תוויות ----------

def _best_label(text: str) -> Optional[str]:
    best, best_ratio = None, 0.0
    for label in KNOWN_LABELS:
        ratio = SequenceMatcher(None, text, label).ratio()
        if ratio > best_ratio:
            best, best_ratio = label, ratio
    return best if best_ratio >= LABEL_MATCH_RATIO else None


def _fix_summary_line(line: _Line) -> None:
    """שורה שאינה שורת נתונים: מתקנים תוויות, ונקודה עשרונית בשורת סיכום עם מספרים."""
    if sum(1 for p in line.parts if _DECIMAL.match(p)) >= 2:
        line.parts = [f"{p[0]}.{p[1:]}" if re.fullmatch(r"\d{3}", p) else p for p in line.parts]
    if line.cells:
        for i, p in enumerate(line.parts):
            if len(_HEBREW.findall(p)) >= 2:
                label = _best_label(p)
                if label:
                    line.parts[i] = label
        return
    textual = [i for i, p in enumerate(line.parts) if _HEBREW.search(p) or "%" in p]
    if not textual:
        return
    label = _best_label(" ".join(line.parts[i] for i in textual))
    if label:
        first = textual[0]
        line.parts = [p for i, p in enumerate(line.parts) if i not in textual[1:]]
        line.parts[first] = label