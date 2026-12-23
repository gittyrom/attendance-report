"""AttendanceReport -> PDF.

The PDF is made FROM the HTML (one layout, two formats): HtmlRenderer builds the page and
headless Chromium prints it. Chromium lays out right-to-left Hebrew natively, and it
installs the same way on Windows, macOS, Linux and Docker.
"""
from pathlib import Path
from typing import Optional

from ..domain.exceptions import RenderError
from ..domain.models import AttendanceReport
from .base_renderer import BaseRenderer
from .html_renderer import HtmlRenderer

_INSTALL_HINT = "Install the PDF engine with:  pip install playwright  &&  playwright install chromium"


class PdfEngineError(RenderError):
    """The browser that prints the PDF is missing or failed."""


class PdfRenderer(BaseRenderer):
    extension = ".pdf"

    def __init__(self, html_renderer: Optional[HtmlRenderer] = None) -> None:
        self._html = html_renderer or HtmlRenderer()

    @staticmethod
    def _launch(playwright):
        """The Chromium that `playwright install chromium` downloads; else the installed Chrome."""
        try:
            return playwright.chromium.launch()
        except Exception:  # noqa: BLE001 - playwright raises its own Error; we only want the fallback
            return playwright.chromium.launch(channel="chrome")

    def render(self, report: AttendanceReport, output_path: Path) -> None:
        html = self._html.render_to_string(report)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            # Imported here so that the HTML-only path works without Playwright installed.
            from playwright.sync_api import Error as PlaywrightError
            from playwright.sync_api import sync_playwright
        except ImportError as error:
            raise PdfEngineError("playwright is not installed. " + _INSTALL_HINT) from error

        try:
            with sync_playwright() as playwright:
                browser = self._launch(playwright)
                try:
                    page = browser.new_page()
                    page.set_content(html)
                    page.pdf(
                        path=str(output_path),
                        format="A4",
                        print_background=True,    # keeps the grey shabbat rows
                        prefer_css_page_size=True,
                    )
                finally:
                    browser.close()
        except PlaywrightError as error:
            raise PdfEngineError("Chromium failed: {}. {}".format(error, _INSTALL_HINT)) from error
