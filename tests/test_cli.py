"""The CLI wiring. The OCR step is replaced by the saved OCR text, so no Tesseract is needed."""
from pathlib import Path

import pytest

from attendance_report import cli
from attendance_report.domain.exceptions import OcrError
from attendance_report.parsing.ocr import OCRProcessor

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fake_ocr(monkeypatch):
    """extract_text(path) reads tests/fixtures/<stem>.pdf.txt instead of running Tesseract.
    A path that does not exist is still an error, as in the real OCR step."""
    def extract_text(pdf_path):
        name = Path(pdf_path).stem
        if name == "missing_file":
            raise OcrError("file not found: {}".format(pdf_path))
        return (FIXTURES / "{}.pdf.txt".format(name)).read_text(encoding="utf-8")
    monkeypatch.setattr(OCRProcessor, "extract_text", staticmethod(extract_text))


def test_html_only_writes_one_html_per_input(tmp_path, fake_ocr, capsys):
    code = cli.main(["a_r_9.pdf", "n_r_10_n.pdf", "--html-only", "-o", str(tmp_path)])
    assert code == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a_r_9_variation.html", "n_r_10_n_variation.html"]
    assert "a_r_9_variation.html" in capsys.readouterr().out


def test_same_seed_gives_identical_files(tmp_path, fake_ocr):
    for folder in ("one", "two"):
        cli.main(["n_r_5_n.pdf", "--html-only", "-o", str(tmp_path / folder), "--seed", "5"])
    first = (tmp_path / "one" / "n_r_5_n_variation.html").read_bytes()
    assert first == (tmp_path / "two" / "n_r_5_n_variation.html").read_bytes()


def test_default_run_is_deterministic_and_seed_changes_the_result(tmp_path, fake_ocr):
    cli.main(["a_r_25.pdf", "--html-only", "-o", str(tmp_path / "a")])
    cli.main(["a_r_25.pdf", "--html-only", "-o", str(tmp_path / "b")])
    cli.main(["a_r_25.pdf", "--html-only", "-o", str(tmp_path / "c"), "--seed", "1"])
    read = lambda d: (tmp_path / d / "a_r_25_variation.html").read_text(encoding="utf-8")
    assert read("a") == read("b")
    assert read("a") != read("c")


def test_a_bad_file_does_not_stop_the_batch(tmp_path, fake_ocr):
    code = cli.main(["missing_file.pdf", "a_r_25.pdf", "--html-only", "-o", str(tmp_path)])
    assert code == 1                                            # failure is reported...
    assert (tmp_path / "a_r_25_variation.html").exists()        # ...but the good file was written


def test_the_source_pdf_is_never_overwritten(tmp_path, fake_ocr):
    source = tmp_path / "a_r_25.pdf"
    source.write_bytes(b"%PDF-source")
    # the output is named <stem>_variation.<ext>, so it can never be the source itself
    cli.main([str(source), "--html-only", "-o", str(tmp_path)])
    assert source.read_bytes() == b"%PDF-source"
    assert (tmp_path / "a_r_25_variation.html").exists()


def test_a_known_error_is_one_clear_line_not_a_traceback(tmp_path, fake_ocr, caplog):
    cli.main(["missing_file.pdf", "--html-only", "-o", str(tmp_path)])
    messages = [r for r in caplog.records if r.levelname == "ERROR"]
    assert len(messages) == 1
    assert "Failed on missing_file.pdf" in messages[0].getMessage()
    assert messages[0].exc_info is None


def test_help_works(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["--help"])
    assert stop.value.code == 0
    assert "--seed" in capsys.readouterr().out


def test_default_output_is_only_a_pdf(tmp_path, fake_ocr):
    code = cli.main(["a_r_25.pdf", "-o", str(tmp_path)])
    assert code == 0
    assert [p.name for p in tmp_path.iterdir()] == ["a_r_25_variation.pdf"]
    assert (tmp_path / "a_r_25_variation.pdf").read_bytes().startswith(b"%PDF")


def test_html_flag_adds_the_html_file(tmp_path, fake_ocr):
    cli.main(["a_r_25.pdf", "--html", "-o", str(tmp_path)])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a_r_25_variation.html", "a_r_25_variation.pdf"]
