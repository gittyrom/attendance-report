"""Debug helper: print the words Tesseract found in a PDF, grouped by table row (right to left).

    python scripts/show_ocr_words.py input_pdfs/a_r_9.pdf
"""
import argparse
from pathlib import Path

from attendance_report.parsing.ocr import OCRProcessor

ROW_TOLERANCE_PX = 40   # words whose vertical centers are this close belong to one row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pdf", type=Path)
    args = parser.parse_args()

    words = OCRProcessor.extract_data(args.pdf)
    words.sort(key=lambda w: w["top"] + w["height"] / 2)

    rows = []
    for word in words:
        center = word["top"] + word["height"] / 2
        row = next((r for r in rows if abs(r["center"] - center) <= ROW_TOLERANCE_PX), None)
        if row is None:
            rows.append({"center": center, "words": [word]})
        else:
            row["words"].append(word)

    for number, row in enumerate(rows, start=1):
        print("\nrow {} | y={:.0f}".format(number, row["center"]))
        for word in sorted(row["words"], key=lambda w: w["left"], reverse=True):
            print("  x={:<5} {:<15} confidence={}".format(word["left"], word["text"], word["confidence"]))


if __name__ == "__main__":
    main()
