"""AttendanceReport -> HTML. Must NOT import anything from parsing/.

The layout differs per report type, so each type has its own template. The renderer
picks the template from a registry: a new report type = a new template + one line here.
"""
from pathlib import Path
from typing import Mapping, Optional

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from ..domain.exceptions import RenderError
from ..domain.models import AttendanceReport
from ..domain.report_type import ReportType
from .base_renderer import BaseRenderer
from .formatting import FILTERS

TEMPLATES_DIR = Path(__file__).parent / "templates"

DEFAULT_TEMPLATES = {
    ReportType.TYPE_B: "type_b.html.j2",
    ReportType.TYPE_A: "type_a.html.j2",
}


class HtmlRenderer(BaseRenderer):
    extension = ".html"

    def __init__(self, templates: Optional[Mapping[ReportType, str]] = None) -> None:
        self._templates = dict(DEFAULT_TEMPLATES if templates is None else templates)
        self._env = Environment(
            loader=FileSystemLoader(str(TEMPLATES_DIR)),
            autoescape=True,                 # names and notes come from OCR: never trust them as HTML
            undefined=StrictUndefined,       # a typo in a template fails loudly instead of printing ''
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self._env.filters.update(FILTERS)

    def render_to_string(self, report: AttendanceReport) -> str:
        template_name = self._templates.get(report.report_type)
        if template_name is None:
            raise RenderError("no HTML template for report type {}".format(report.report_type))
        return self._env.get_template(template_name).render(report=report)

    def render(self, report: AttendanceReport, output_path: Path) -> None:
        html = self.render_to_string(report)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(html, encoding="utf-8")
