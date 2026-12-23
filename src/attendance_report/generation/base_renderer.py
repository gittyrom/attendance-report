"""Renderer interface. Split by OUTPUT FORMAT (HTML / PDF), not by report type.

A renderer receives ONLY an AttendanceReport: it knows nothing about OCR or parsing.
"""
from abc import ABC, abstractmethod
from pathlib import Path

from ..domain.models import AttendanceReport


class BaseRenderer(ABC):
    #: file extension of the output, including the dot (the CLI uses it to name files)
    extension: str

    @abstractmethod
    def render(self, report: AttendanceReport, output_path: Path) -> None:
        """Write the report to `output_path` (a new file; the source is never touched)."""
