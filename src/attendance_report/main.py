"""The table of contents of the project: the ONLY module that builds and connects the stations.

    1. OCR        pixels  -> text                     parsing/ocr.py
    2. Classify   text    -> ReportType               parsing/classifier.py
    3. Parse      text    -> AttendanceReport         parsing/base_parser.py + type parsers
    4. Transform  report  -> new AttendanceReport     transformation/
    5. Generate   report  -> file                     generation/

It does none of them itself. Run with `attendance-report` or `python -m attendance_report`.
"""
from pathlib import Path
from typing import List

from .domain.models import AttendanceReport
from .domain.report_type import ReportType
from .generation.base_renderer import BaseRenderer
from .generation.html_renderer import HtmlRenderer
from .generation.pdf_renderer import PdfRenderer
from .parsing.classifier import ReportClassifier
from .parsing.ocr import OCRProcessor
from .parsing.parser_factory import ParserFactory
from .transformation.service import TransformationService
from .transformation.type_a_strategy import TypeATransformationStrategy
from .transformation.type_b_strategy import TypeBTransformationStrategy


def build_service() -> TransformationService:
    """The strategies are created here and handed in: the service never creates them itself."""
    return TransformationService({
        ReportType.TYPE_A: TypeATransformationStrategy(),
        ReportType.TYPE_B: TypeBTransformationStrategy(),
    })


def build_renderers(html_only: bool = False, also_html: bool = False) -> List[BaseRenderer]:
    """PDF only by default. The PDF is printed from an HTML page that is built in memory,
    so saving the HTML file as well is optional (--html), or instead of the PDF (--html-only)."""
    if html_only:
        return [HtmlRenderer()]
    return [PdfRenderer(), HtmlRenderer()] if also_html else [PdfRenderer()]


def read_report(raw_text: str) -> AttendanceReport:
    """Stations 2 and 3. After this line nobody knows which PDF the data came from."""
    report_type = ReportClassifier.classify(raw_text)               # 2. which type?
    return ParserFactory.create(report_type).parse(raw_text)        # 3. text -> AttendanceReport


def process_pdf(
    pdf_path: Path, output_dir: Path, seed: int,
    service: TransformationService, renderers: List[BaseRenderer],
) -> List[Path]:
    """One PDF through all five stations. Returns the files that were written."""
    raw_text = OCRProcessor.extract_text(pdf_path)                  # 1. pixels -> text
    report = read_report(raw_text)                                  # 2-3. text -> report
    new_report = service.transform(report, seed)                    # 4. new times, same structure
    written = []
    for renderer in renderers:                                      # 5. report -> file
        target = output_dir / "{}_variation{}".format(pdf_path.stem, renderer.extension)
        renderer.render(new_report, target)                         # never the source file
        written.append(target)
    return written
