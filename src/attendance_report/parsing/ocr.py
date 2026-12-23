"""שלב 1: PDF סרוק -> מחרוזת טקסט גולמית.

המודול עושה OCR בלבד. ניקוי ותיקון שגיאות נמצאים ב-text_cleaning.py.

שתי אסטרטגיות, לפי מבנה העמוד:
  * עמוד עם רשת של קווים אופקיים ואנכיים (סוג A): OCR לכל תא בנפרד.
    כל שורה בפלט היא שורת טבלה, והתאים מופרדים ב-" | " מימין לשמאל.
  * עמוד בלי קווי שורות (סוג B): שני מעברי OCR על כל העמוד, עברית לטקסט
    ואנגלית לספרות, ומיזוג המילים לפי מיקומן.
"""
import re
import shutil
import statistics
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple, Union

import numpy as np
import pytesseract
from pdf2image import convert_from_path
from pytesseract import Output
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from ..config import settings
from ..domain.exceptions import OcrError

OCR_DPI = 300
DARK = 140                    # פיקסל כהה מזה נחשב "דיו" או קו
MIN_LINE_INCHES = 0.35        # אורך מינימלי של רצף כהה כדי להיחשב קו טבלה
GRID_MIN_HLINES = 25          # טבלה חודשית עם רשת: לפחות ~28 ימים + כותרות (סוג B מגיע עד 15 קווים)
EMPTY_CELL_INK = 0.008        # פחות דיו מזה: התא ריק
WORDS_HEB_THRESHOLD = 110     # סף בינארי למעבר העברי (מוחק רקע אפור של שבת)

# ---------- הגדרות OCR (הנתיבים של המחשב מגיעים מ-config/settings.py, ממשתני סביבה) ----------
OCR_LANG = "heb+eng"
OCR_CONFIG = (
    "--oem 1 "
    "--psm 6 "
    "-c preserve_interword_spaces=1 "
    "-c user_defined_dpi=300"
)

_HEBREW = re.compile(r"[א-ת]")
_NUMERIC_TOKEN = re.compile(r"^[\d:./,%]+$")
_DIGITS_ONLY = "-c tessedit_char_whitelist=0123456789:./,"


class OCRProcessor:
    """PDF סרוק -> מחרוזת טקסט גולמית (או מילים עם מיקום)."""

    @staticmethod
    def _configure_tesseract() -> None:
        """TESSERACT_CMD אם הוגדר; אחרת tesseract שב-PATH (Linux, Docker, או Windows עם PATH)."""
        configured = settings.tesseract_cmd()
        if configured:
            if not Path(configured).is_file():
                raise OcrError("TESSERACT_CMD points to a missing file: {}".format(configured))
            pytesseract.pytesseract.tesseract_cmd = configured
        elif shutil.which("tesseract") is None:
            raise OcrError(
                "Tesseract was not found on PATH. Install it (with the Hebrew pack) "
                "or set TESSERACT_CMD (see README)."
            )

    @staticmethod
    def _poppler_kwargs() -> Dict[str, str]:
        """POPPLER_PATH אם הוגדר; אחרת pdf2image מחפש ב-PATH."""
        configured = settings.poppler_path()
        return {"poppler_path": configured} if configured else {}

    @staticmethod
    def _convert_pdf(pdf_path: Union[str, Path]):
        path = Path(pdf_path)
        if not path.is_file():
            raise OcrError("file not found: {}".format(path))
        try:
            return convert_from_path(str(path), dpi=OCR_DPI, **OCRProcessor._poppler_kwargs())
        except Exception as error:  # pdf2image raises several unrelated types (Poppler missing, bad PDF)
            raise OcrError("could not read {}: {}".format(path.name, error)) from error

    @staticmethod
    def extract_text(pdf_path: Union[str, Path]) -> str:
        pages = OCRProcessor._convert_pdf(pdf_path)   # בודק גם שהקובץ קיים
        OCRProcessor._configure_tesseract()

        page_texts = []
        try:
            for page in pages:                      # every page, not only the first
                gray = _deskew(ImageOps.grayscale(page))
                hlines, vlines = _find_lines(gray)
                if len(hlines) >= GRID_MIN_HLINES:
                    page_texts.append(_grid_text(gray, hlines, vlines))
                else:
                    page_texts.append(_words_text(gray))
        except pytesseract.TesseractError as error:
            raise OcrError("Tesseract failed on {}: {}".format(Path(pdf_path).name, error)) from error
        return "\n".join(page_texts)

    @staticmethod
    def _preprocess(image: Image.Image) -> Image.Image:
        """שיפור תמונה לפני OCR של מילים עם מיקום (extract_data)."""
        image = ImageOps.grayscale(image)
        image = ImageOps.autocontrast(image, cutoff=1)
        image = image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)
        image = ImageEnhance.Contrast(image).enhance(1.5)
        return image.filter(ImageFilter.SHARPEN)

    @staticmethod
    def extract_data(pdf_path: Union[str, Path]) -> List[Dict[str, Any]]:
        """מילים שזוהו עם מיקום ורמת ביטחון. משמש את check_ocr.py ואת זיהוי העמודות בהמשך."""
        pages = OCRProcessor._convert_pdf(pdf_path)
        OCRProcessor._configure_tesseract()

        all_words: List[Dict[str, Any]] = []
        for page_number, page in enumerate(pages, start=1):
            data = pytesseract.image_to_data(
                OCRProcessor._preprocess(page),
                lang=OCR_LANG,
                config=OCR_CONFIG,
                output_type=pytesseract.Output.DICT,
            )
            for index, word in enumerate(data["text"]):
                word = word.strip()
                if not word:
                    continue
                try:
                    confidence = float(data["conf"][index])
                except (ValueError, TypeError):
                    confidence = -1
                all_words.append({
                    "page": page_number,
                    "text": word,
                    "left": data["left"][index],
                    "top": data["top"][index],
                    "width": data["width"][index],
                    "height": data["height"][index],
                    "confidence": confidence,
                    "block_num": data["block_num"][index],
                    "line_num": data["line_num"][index],
                })
        return all_words


# ---------- יישור וזיהוי קווים ----------

def _deskew(gray: Image.Image) -> Image.Image:
    """מיישר סריקה מוטה: בוחר את הזווית שבה הטקסט הכי 'מסודר' בשורות."""
    small = gray.resize((gray.width // 4, gray.height // 4))
    best_angle, best_score = 0.0, -1.0
    for angle in np.arange(-2.0, 2.0 + 1e-9, 0.1):
        rotated = small.rotate(angle, resample=Image.BILINEAR, fillcolor=255)
        score = (np.asarray(rotated) < DARK).sum(axis=1).astype(float).var()
        if score > best_score:
            best_angle, best_score = float(angle), score
    if abs(best_angle) < 0.05:
        return gray
    return gray.rotate(best_angle, resample=Image.BICUBIC, fillcolor=255)


def _longest_runs(ink: np.ndarray, axis: int) -> np.ndarray:
    """לכל שורה (axis=1) או עמודה (axis=0): אורך הרצף הכהה הארוך ביותר."""
    m = ink if axis == 1 else ink.T
    best = np.zeros(m.shape[0], dtype=int)
    current = np.zeros(m.shape[0], dtype=int)
    for i in range(m.shape[1]):
        current = np.where(m[:, i], current + 1, 0)
        best = np.maximum(best, current)
    return best


def _group(indexes: np.ndarray, gap: int = 3) -> List[int]:
    """מאחד אינדקסים סמוכים לקו אחד (ממוצע המיקומים)."""
    groups: List[List[int]] = []
    for i in indexes:
        if groups and i - groups[-1][-1] <= gap:
            groups[-1].append(int(i))
        else:
            groups.append([int(i)])
    return [int(np.mean(g)) for g in groups]


def _find_lines(gray: Image.Image) -> Tuple[List[int], List[int]]:
    ink = np.asarray(gray) < DARK
    min_len = int(OCR_DPI * MIN_LINE_INCHES)
    hlines = _group(np.where(_longest_runs(ink, 1) >= min_len)[0])
    vlines = _group(np.where(_longest_runs(ink, 0) >= min_len)[0])
    return hlines, vlines


# ---------- אסטרטגיה 1: OCR לפי תאים ----------

def _grid_text(gray: Image.Image, hlines: List[int], vlines: List[int]) -> str:
    ink = np.asarray(gray) < DARK
    bands = [(a, b) for a, b in zip(hlines, hlines[1:]) if b - a >= 25]
    columns_per_band = [_band_columns(ink, vlines, a, b) for a, b in bands]

    # עמודות הטבלה הראשית: הקווים שמופיעים ברוב השורות המלאות
    full = [i for i, cols in enumerate(columns_per_band) if len(cols) >= 5]
    main_columns: List[int] = []
    first_main = len(bands)
    if full:
        votes = Counter(x for i in full for x in columns_per_band[i])
        main_columns = sorted(x for x, c in votes.items() if c >= 0.5 * len(full))
        first_main = full[0]

    lines = []
    for i, (y0, y1) in enumerate(bands):
        columns = columns_per_band[i]
        if main_columns and i >= first_main:
            columns = _snap_columns(ink, main_columns, y0, y1)
        cells = [
            _ocr_cell(gray.crop((x0 + 8, y0 + 8, x1 - 8, y1 - 7)))
            for x0, x1 in zip(columns, columns[1:])
            if x1 - x0 >= 40
        ]
        lines.append(" | ".join(reversed(cells)))
    return "\n".join(lines)


def _band_columns(ink: np.ndarray, vlines: List[int], y0: int, y1: int) -> List[int]:
    """הקווים האנכיים שבאמת עוברים לאורך רצועת שורה (סבילות לסטייה קלה)."""
    band = ink[y0 + 4:y1 - 3]
    found: List[int] = []
    for x in vlines:
        covered = band[:, max(0, x - 8):x + 9].any(axis=1).mean()
        if covered >= 0.5 and (not found or x - found[-1] >= 30):
            found.append(x)
    return found


def _snap_columns(ink: np.ndarray, columns: List[int], y0: int, y1: int) -> List[int]:
    """מכוון כל עמודה גלובלית לקו הכהה ביותר בקרבתה, ברצועה הנוכחית."""
    band = ink[y0 + 4:y1 - 3]
    snapped = []
    for x in columns:
        lo = max(0, x - 20)
        density = band[:, lo:x + 21].mean(axis=0)
        snapped.append(lo + int(np.argmax(density)) if density.max() >= 0.5 else x)
    return snapped


def _clear_cell_edges(cell: Image.Image, edge: int = 12, frac: float = 0.5) -> Image.Image:
    """מוחק שאריות של קווי הטבלה בשולי התא בלבד (לא נוגע בספרות שבאמצע)."""
    a = np.array(cell)
    ink = a < DARK
    h, w = ink.shape
    for x in list(range(min(edge, w))) + list(range(max(0, w - edge), w)):
        if ink[:, x].mean() > frac:
            a[:, x] = 255
    for y in list(range(min(edge, h))) + list(range(max(0, h - edge), h)):
        if ink[y, :].mean() > frac:
            a[y, :] = 255
    return Image.fromarray(a)


def _ocr_cell(cell: Image.Image) -> str:
    cell = _clear_cell_edges(cell)
    background = float(np.median(np.asarray(cell)))   # לבן, או אפור בשורות שבת
    cell = cell.point(lambda p: 255 if p > background * 0.6 else 0)
    if (np.asarray(cell) == 0).mean() < EMPTY_CELL_INK:
        return ""
    w, h = cell.size
    cell = ImageOps.expand(cell.resize((w * 2, h * 2), Image.LANCZOS), border=20, fill=255)

    text = pytesseract.image_to_string(cell, lang="heb", config="--psm 7").strip()
    if len(_HEBREW.findall(text)) >= 2:
        return text                                   # תא טקסט
    text = pytesseract.image_to_string(
        cell, lang="eng", config=f"--psm 7 {_DIGITS_ONLY}"
    ).strip()
    return text if any(c.isdigit() for c in text) else ""   # תא מספרי


# ---------- אסטרטגיה 2: מיזוג מילים לפי מיקום ----------

Word = Tuple[str, int, int, int, int]   # טקסט, left, top, width, height


def _words(img: Image.Image, lang: str, threshold: int = 0) -> List[Word]:
    if threshold:
        img = img.point(lambda p: 255 if p > threshold else 0)
    data = pytesseract.image_to_data(img, lang=lang, config="--psm 6", output_type=Output.DICT)
    return [
        (t.strip(), data["left"][i], data["top"][i], data["width"][i], data["height"][i])
        for i, t in enumerate(data["text"])
        if t.strip() and float(data["conf"][i]) >= 0
    ]


def _overlap(a: Word, b: Word) -> float:
    ix = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    iy = max(0, min(a[2] + a[4], b[2] + b[4]) - max(a[2], b[2]))
    return ix * iy / max(1, min(a[3] * a[4], b[3] * b[4]))


def _words_text(gray: Image.Image) -> str:
    """עברית לטקסט, אנגלית לספרות: המודל העברי בלבד נכשל בתאריכים."""
    hebrew = [
        w for w in _words(gray, "heb", WORDS_HEB_THRESHOLD)
        if _HEBREW.search(w[0]) and not _NUMERIC_TOKEN.match(w[0])
    ]
    numbers = [w for w in _words(gray, "eng") if _NUMERIC_TOKEN.match(w[0])]
    hebrew = [h for h in hebrew if not any(_overlap(h, n) > 0.3 for n in numbers)]

    words = hebrew + numbers
    if not words:
        return ""
    row_height = statistics.median(w[4] for w in words)
    words.sort(key=lambda w: w[2] + w[4] / 2)

    rows: List[List[Word]] = []
    centers: List[float] = []
    for w in words:
        center = w[2] + w[4] / 2
        if rows and abs(center - centers[-1]) < row_height * 0.6:
            rows[-1].append(w)
            centers[-1] = (centers[-1] * (len(rows[-1]) - 1) + center) / len(rows[-1])
        else:
            rows.append([w])
            centers.append(center)

    # מימין לשמאל, כמו סדר הקריאה בדו"ח
    return "\n".join(
        " ".join(w[0] for w in sorted(row, key=lambda w: -(w[1] + w[3] / 2)))
        for row in rows
    )