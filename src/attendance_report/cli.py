"""Command line: argument parsing, one loop over the files, one clear message per failure.

Entry points: the `attendance-report` command and `python -m attendance_report`.
The wiring of the stations is in main.py; the errors of the project are caught here, and only here.
"""
import argparse
import logging
from pathlib import Path
from typing import List, Optional

from .config.rules import DEFAULT_SEED
from .domain.exceptions import AttendanceReportError
from .main import build_renderers, build_service, process_pdf

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="attendance-report",
        description="Create a logically valid variation of a scanned attendance report.",
    )
    parser.add_argument("pdfs", nargs="+", help="input PDF files")
    parser.add_argument("-o", "--output", default="output", help="output directory (default: output)")
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help="seed of the transformation; same input + same seed = same output (default: %(default)s)",
    )
    parser.add_argument("--html", action="store_true", help="also save the HTML file next to the PDF")
    parser.add_argument("--html-only", action="store_true", help="write HTML only, no PDF (no browser needed)")
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(message)s",
    )

    service = build_service()
    renderers = build_renderers(args.html_only, args.html)
    output_dir = Path(args.output)

    failures = 0
    for name in args.pdfs:
        pdf_path = Path(name)
        try:
            for path in process_pdf(pdf_path, output_dir, args.seed, service, renderers):
                print(path)
        except AttendanceReportError as error:          # a known failure: one clear line
            failures += 1
            logger.error("Failed on %s: %s", pdf_path.name, error)
        except Exception as error:  # noqa: BLE001 - a bug must not stop the rest of the batch
            failures += 1
            logger.error("Unexpected error on %s: %s", pdf_path.name, error, exc_info=args.verbose)

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
