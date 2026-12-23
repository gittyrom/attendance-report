"""The layers only know what the pipeline contract allows. Checked on the real import lines,
so a wrong import fails here and not in a code review."""
import ast
import re
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src" / "attendance_report"

# layer -> layers it must NOT import
FORBIDDEN = {
    "domain": {"config", "parsing", "transformation", "generation", "cli", "main"},
    "config": {"parsing", "transformation", "generation", "cli", "main"},
    "parsing": {"transformation", "generation", "cli", "main"},
    "transformation": {"parsing", "generation", "cli", "main"},
    "generation": {"parsing", "transformation", "cli", "main"},
}


def imported_layers(path: Path):
    """Top-level layer of every attendance_report import in a file (absolute and relative)."""
    package = path.relative_to(SRC.parent).with_suffix("").parts[:-1]   # e.g. ('attendance_report', 'generation')
    layers = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            if node.level:                                              # from ..domain import x
                base = package[: len(package) - (node.level - 1)]
                full = list(base) + (node.module.split(".") if node.module else [])
            else:
                full = (node.module or "").split(".")
            if full[0] == "attendance_report" and len(full) > 1:
                layers.add(full[1])
        elif isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if parts[0] == "attendance_report" and len(parts) > 1:
                    layers.add(parts[1])
    return layers


@pytest.mark.parametrize("layer", sorted(FORBIDDEN))
def test_layer_does_not_import_forbidden_layers(layer):
    files = sorted((SRC / layer).rglob("*.py"))
    assert files
    for path in files:
        bad = imported_layers(path) & FORBIDDEN[layer]
        assert not bad, "{} imports {}".format(path.relative_to(SRC), sorted(bad))


def test_checker_really_detects_a_bad_import(tmp_path, monkeypatch):
    """The test above must be able to fail: feed it a file with a forbidden import."""
    layer = SRC / "generation"
    bad = layer / "_probe_bad_import.py"
    bad.write_text("from ..parsing.ocr import OCRProcessor\n", encoding="utf-8")
    try:
        assert "parsing" in imported_layers(bad)
    finally:
        bad.unlink()


# ---------- more rules of the review: who may know what ----------

def all_source_files():
    return sorted(p for p in SRC.rglob("*.py") if "__pycache__" not in p.parts)


def test_only_ocr_module_imports_pytesseract():
    users = []
    for path in all_source_files():
        lines = path.read_text(encoding="utf-8").splitlines()
        if any(line.startswith(("import pytesseract", "from pytesseract")) for line in lines):
            users.append(path.name)
    assert users == ["ocr.py"]


def test_no_machine_paths_in_the_code():
    drive_path = re.compile(r"[A-Za-z]:\\{1,2}[A-Za-z]|[A-Za-z]:/Users|/home/\w+")
    for path in all_source_files():
        assert not drive_path.search(path.read_text(encoding="utf-8")), path.name


def test_no_sys_path_hacks_in_the_project():
    root = SRC.parent.parent
    for path in list(all_source_files()) + sorted((root / "tests").glob("*.py")) + sorted((root / "scripts").glob("*.py")):
        if path.name == "test_architecture.py":
            continue
        assert "sys.path" not in path.read_text(encoding="utf-8"), path.name


def test_importing_the_entry_points_runs_nothing():
    """`import main` must not start the pipeline: all work is inside functions."""
    import attendance_report.cli  # noqa: F401
    import attendance_report.main  # noqa: F401


def test_no_bare_except_anywhere():
    for path in all_source_files():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ExceptHandler):
                assert node.type is not None, "{}:{} bare except".format(path.name, node.lineno)
