"""Rebuild the saved OCR text of the sample PDFs (tests/fixtures/<name>.pdf.txt and .clean.txt).

Run once after a change in the OCR step. It is slow (Tesseract on every page) and needs the
Hebrew language pack. The tests then run on the saved text and never need Tesseract.

    python scripts/make_fixtures.py                       # the 4 samples in tests/fixtures/pdfs
    python scripts/make_fixtures.py path/to/report.pdf    # any other PDF

Requires `pip install -e .` (the installed package is imported directly).
"""
import argparse
from pathlib import Path

from attendance_report.parsing.ocr import OCRProcessor
from attendance_report.parsing.text_cleaning import clean

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pdfs", nargs="*", type=Path, help="PDF files (default: tests/fixtures/pdfs/*.pdf)")
    args = parser.parse_args()

    pdfs = args.pdfs or sorted((FIXTURES / "pdfs").glob("*.pdf"))
    for pdf in pdfs:
        print("OCR: {} ...".format(pdf.name))
        raw = OCRProcessor.extract_text(pdf)
        (FIXTURES / "{}.pdf.txt".format(pdf.stem)).write_text(raw, encoding="utf-8", newline="\n")
        (FIXTURES / "{}.clean.txt".format(pdf.stem)).write_text(clean(raw), encoding="utf-8", newline="\n")
        print("saved: {} ({} lines)".format(pdf.stem, len(raw.splitlines())))


if __name__ == "__main__":
    main()
