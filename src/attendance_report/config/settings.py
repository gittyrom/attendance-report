"""Machine-specific settings. They come from the environment, never from the code.

    TESSERACT_CMD   full path of the tesseract executable (only if it is not on PATH)
    POPPLER_PATH    folder of the Poppler binaries (only if they are not on PATH)

Set them in your shell or in the run configuration of your IDE. Examples are in the README.
"""
import os
from typing import Optional


def tesseract_cmd() -> Optional[str]:
    return os.environ.get("TESSERACT_CMD") or None


def poppler_path() -> Optional[str]:
    return os.environ.get("POPPLER_PATH") or None
