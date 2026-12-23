"""בדיקות לשלב 1 (OCR).

שני סוגים:
  * בדיקות יחידה על תמונות סינתטיות: מהירות, בלי Tesseract, רצות תמיד.
  * בדיקת אינטגרציה עם OCR אמיתי: איטית, ודולגת אם Tesseract או קובץ ה-PDF חסרים.
    כדי להפעיל אותה, שימי את קבצי ה-PDF הסרוקים ב-tests/fixtures/pdfs/ בשמות:
    a_r_9.pdf, a_r_25.pdf, n_r_5_n.pdf, n_r_10_n.pdf
"""
import shutil
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from attendance_report.domain.exceptions import OcrError
from attendance_report.parsing import ocr
from attendance_report.parsing.ocr import OCRProcessor

PDF_DIR = Path(__file__).parent / "fixtures" / "pdfs"


def grid_page(hlines: int, vlines: int = 7, size=(1240, 1754)) -> Image.Image:
    """עמוד לבן עם רשת קווים, כמו טבלת נוכחות."""
    img = Image.new("L", size, 255)
    draw = ImageDraw.Draw(img)
    top, left, right, step = 200, 150, 1100, 40
    bottom = top + step * (hlines - 1)
    for i in range(hlines):
        draw.line([(left, top + i * step), (right, top + i * step)], fill=0, width=3)
    for j in range(vlines):
        x = left + j * (right - left) // (vlines - 1)
        draw.line([(x, top), (x, bottom)], fill=0, width=3)
    return img


# ---------- קלט לא תקין ----------

def test_missing_file_raises():
    with pytest.raises(OcrError):
        OCRProcessor.extract_text("no_such_file.pdf")


# ---------- זיהוי קווי טבלה ----------

def test_find_lines_detects_grid():
    hlines, vlines = ocr._find_lines(grid_page(hlines=30))
    assert len(hlines) == 30
    assert len(vlines) == 7


def test_find_lines_ignores_plain_text_page():
    hlines, vlines = ocr._find_lines(Image.new("L", (1240, 1754), 255))
    assert hlines == [] and vlines == []


# ---------- יישור סריקה מוטה ----------

def test_deskew_restores_lines_of_a_tilted_scan():
    tilted = grid_page(hlines=30).rotate(1.8, resample=Image.BICUBIC, fillcolor=255)
    before, _ = ocr._find_lines(tilted)
    after, _ = ocr._find_lines(ocr._deskew(tilted))
    assert len(before) < 30          # סריקה מוטה: הקווים נשברים
    assert len(after) == 30          # אחרי היישור כולם חוזרים


def test_deskew_leaves_straight_page_alone():
    page = grid_page(hlines=30)
    assert np.array_equal(np.asarray(ocr._deskew(page)), np.asarray(page))


# ---------- בחירת אסטרטגיה: רשת מול מיזוג מילים ----------

@pytest.fixture
def fake_pdf(tmp_path):
    path = tmp_path / "x.pdf"
    path.write_bytes(b"%PDF-1.4")        # נדרש רק כדי שהקובץ יתקיים
    return path


def run_with_page(monkeypatch, fake_pdf, page):
    monkeypatch.setattr(ocr, "convert_from_path", lambda *a, **k: [page.convert("RGB")])
    monkeypatch.setattr(ocr, "_grid_text", lambda *a, **k: "GRID")
    monkeypatch.setattr(ocr, "_words_text", lambda *a, **k: "WORDS")
    return OCRProcessor.extract_text(fake_pdf)


def test_full_grid_uses_cell_ocr(monkeypatch, fake_pdf):
    assert run_with_page(monkeypatch, fake_pdf, grid_page(hlines=35)) == "GRID"


def test_summary_box_only_uses_word_merge(monkeypatch, fake_pdf):
    """בסוג B יש תיבת סיכום עם קווים, אבל זו לא רשת של טבלה (באג שכבר קרה)."""
    assert run_with_page(monkeypatch, fake_pdf, grid_page(hlines=15)) == "WORDS"


def test_pages_are_joined_with_newline(monkeypatch, fake_pdf):
    page = grid_page(hlines=35).convert("RGB")
    monkeypatch.setattr(ocr, "convert_from_path", lambda *a, **k: [page, page])
    monkeypatch.setattr(ocr, "_grid_text", lambda *a, **k: "P")
    assert OCRProcessor.extract_text(fake_pdf) == "P\nP"


# ---------- אינטגרציה: OCR אמיתי על PDF סרוק ----------

def _hebrew_tesseract_available() -> bool:
    """Tesseract (from PATH or TESSERACT_CMD) with the Hebrew language pack."""
    try:
        OCRProcessor._configure_tesseract()
        return "heb" in ocr.pytesseract.get_languages()
    except Exception:  # noqa: BLE001 - any problem here simply means "do not run the real OCR"
        return False


needs_tesseract = pytest.mark.skipif(
    not _hebrew_tesseract_available(),
    reason="Tesseract with the Hebrew pack is not installed",
)

# מה שחייב להופיע בפלט הגולמי: התאריך הראשון והאחרון, וערך מהסיכום
REAL_PDFS = [
    ("a_r_9", ["02/10/2022", "31/10/2022", "143.00"]),
    ("a_r_25", ["01/02/2023", "27/02/2023", "110.50"]),
    ("n_r_5_n", ["1/9/22", "30/9/22", "2,574.60"]),
    ("n_r_10_n", ["1/1/23", "31/1/23", "2,038.59"]),
]


@needs_tesseract
@pytest.mark.parametrize("name,expected", REAL_PDFS)
def test_real_scan_contains_key_values(name, expected):
    pdf = PDF_DIR / f"{name}.pdf"
    if not pdf.exists():
        pytest.skip(f"חסר {pdf}")
    text = OCRProcessor.extract_text(pdf)
    for value in expected:
        assert value in text, f"{value} לא נמצא בפלט של {name}"


@needs_tesseract
def test_real_scan_is_deterministic():
    pdf = PDF_DIR / "n_r_10_n.pdf"
    if not pdf.exists():
        pytest.skip(f"חסר {pdf}")
    assert OCRProcessor.extract_text(pdf) == OCRProcessor.extract_text(pdf)