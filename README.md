# Attendance Report Generator

Reads a scanned attendance report (PDF) and writes a new, logically valid **variation** of it:
entry and exit times move by a few minutes, and every total, the 100% / 125% / 150% / shabbat
split and the summary are recomputed. The output is a new PDF that looks like the
original; the source file is never touched. Same input + same seed = same output.

Two report types (the names are the same everywhere in the code):

| Type | Report | Samples | Columns |
|---|---|---|---|
| **A** | simple employee card ("כרטיס עובד") | `n_r_5_n`, `n_r_10_n` | date, weekday, entry, exit, total, notes. Summary on top: days, hours, hourly rate, total to pay |
| **B** | detailed company report ("דו"ח נוכחות") | `a_r_9`, `a_r_25` | date, weekday, workplace, entry, exit, break, total, 100%, 125%, 150%, shabbat. Totals row and a side box below |

## Install

Python 3.10+ and, on your machine:

| Needed | Why |
|---|---|
| Tesseract with the **Hebrew** language pack (`heb`) | OCR |
| Poppler | PDF -> image |

```bash
pip install -e ".[dev]"
playwright install chromium     # the browser that prints the PDF (not needed with --html-only)
```

### Where are Tesseract and Poppler? (no paths in the code)

If both are on your `PATH` (Linux, macOS with brew, Docker) there is nothing to do. Otherwise tell
the program where they are, once, with two environment variables:

```powershell
# Windows PowerShell (or put them in the run configuration of PyCharm / VS Code)
$env:TESSERACT_CMD = "<folder>\Tesseract-OCR\tesseract.exe"
$env:POPPLER_PATH  = "<folder>\poppler\Library\bin"
```

```bash
# Linux / macOS
export TESSERACT_CMD=/usr/local/bin/tesseract     # only if it is not on PATH
export POPPLER_PATH=/opt/poppler/bin              # only if it is not on PATH
```

Don't want to install anything? Use Docker, below.

## Run

From the project root, after `pip install -e .` (no `sys.path` tricks, no special working directory):

```bash
attendance-report input_pdfs/a_r_9.pdf -o output/            # a PDF only
attendance-report input_pdfs/a_r_9.pdf --html -o output/     # the PDF and also the HTML it was printed from
attendance-report input_pdfs/*.pdf --html-only -o output/    # HTML only, no PDF (no browser needed)
attendance-report input_pdfs/n_r_5_n.pdf --seed 7            # another variation
attendance-report input_pdfs/n_r_5_n.pdf -v                  # log every step
attendance-report --help
python -m attendance_report input_pdfs/a_r_9.pdf             # same thing, without the command
```

For `report.pdf` it writes `output/report_variation.pdf` (and `report_variation.html` only with `--html`),
never next to, or over, the source. `--seed` defaults to 42, so running twice gives the same files.
A bad file ends with **one clear line** (`Failed on report.pdf: ...`); the rest of the batch continues
and the exit code is 1.

### With Docker

```bash
docker build -t attendance-report .
docker run --rm -v "$(pwd)/input_pdfs:/app/input_pdfs" -v "$(pwd)/output:/app/output" \
    attendance-report /app/input_pdfs/a_r_9.pdf -o /app/output
docker run --rm --entrypoint pytest attendance-report tests/     # tests inside the container
```

The image installs `tesseract-ocr`, `tesseract-ocr-heb` and `poppler-utils`, so the OCR works inside it.

## Tests

```bash
pytest                       # about 290 tests, a few seconds
pytest --ignore=tests/test_ocr.py     # without a real Tesseract
```

`tests/test_ocr.py` runs real Tesseract and needs the Hebrew pack (skipped if it is missing); the PDF test is
skipped when Chromium is not installed. Everything else runs on the **saved OCR text** in
`tests/fixtures/`, so it needs neither. To rebuild that text: `python scripts/make_fixtures.py`.

## How the project is built

```
PDF --1 OCR--> text --2 classify--> type --3 parse--> AttendanceReport --4 transform--> AttendanceReport --5 render--> HTML / PDF
```

`main.py` is the table of contents: it builds the pieces and calls the five stations in order.

| # | Station | Takes -> returns | Code | Pattern |
|---|---|---|---|---|
| 1 | OCR + cleaning | path -> `str` | `parsing/ocr.py`, `parsing/text_cleaning.py` | the only module that imports Tesseract |
| 2 | Classify | `str` -> `ReportType` | `parsing/classifier.py` | scores several column titles, never one word; no evidence = error |
| 3 | Parse | `str` -> `AttendanceReport` | `parsing/base_parser.py`, `type_a_parser.py`, `type_b_parser.py`, `parser_factory.py` | Template Method + Factory |
| - | **Contract** | | `domain/models.py` | ONE model, frozen dataclasses, `datetime.time`, `Decimal` |
| 4 | Transform | report -> new report | `transformation/service.py`, `type_a_strategy.py`, `type_b_strategy.py`, `validation.py` | Strategy; strategies are handed to the service |
| 5 | Render | report -> file | `generation/html_renderer.py`, `pdf_renderer.py`, `templates/` | one class per output format, one template per type |

```
src/attendance_report/
  main.py            builds and connects the stations (no logic of its own)
  cli.py             argparse + one loop + one clear message per failed file
  config/            rules.py: EVERY number of the rules; settings.py: paths from the environment
  domain/            models.py, exceptions.py, report_type.py, weekdays.py (imports nothing from the project)
  parsing/           stations 1-3
  transformation/    station 4
  generation/        station 5
tests/               one file per station + architecture rules + fixtures (saved OCR text)
scripts/             make_fixtures.py, show_ocr_words.py (developer tools)
```

Rules of the layers (enforced by `tests/test_architecture.py`): `domain` imports nothing from the project;
`config` knows only `domain`; `parsing`, `transformation` and `generation` never import each other,
`main` or `cli`; only `ocr.py` imports `pytesseract`; no machine paths and no `sys.path` in the code;
after the parser nobody knows which PDF the data came from.

### What the transformation guarantees

1. Exit is after entry; both stay inside the same day.
2. Row total = (exit - entry - break) rounded to 2 decimals.
3. No new overtime: a day of at most 8 hours stays at most 8 hours.
4. Type B: each row stays in its column (shabbat stays shabbat); the columns add up to the total.
5. Summary = recomputed from the new rows. Rate, bonus and travel are copied.
6. Dates, weekday, workplace, notes and header are unchanged; Shabbat / holiday rows stay without hours.
7. Every worked row really changes (a variation is not a copy).
8. The result is checked with `transformation/validation.py` before it is returned; a source that
   already breaks the rules is rejected instead of being transformed.
9. The input report is never modified (frozen models) and the same seed gives the same output
   (one `random.Random` per row, seeded from the seed and the row's date, never `hash()`).

All numbers (shift range, step, overtime threshold, limits) live in `config/rules.py`.

### "What if...?" (what you open)

| Change | What to do |
|---|---|
| New report type C | new `type_c_parser.py` and `type_c_strategy.py` + one line each in: `ReportType`, `PARSER_REGISTRY`, `REPORT_SCHEMAS` (classifier), `RULES`, `build_service()` in `main.py`, `DEFAULT_TEMPLATES` + a template. **No existing `if`/`elif` is opened.** |
| New output format (Excel) | one new `BaseRenderer` subclass in `generation/` and one line in `build_renderers()` |
| Shift range +/-15 instead of +/-30 | one number in `config/rules.py` |
| Another OCR engine | `parsing/ocr.py` only |
| Bug in the 125% split | `transformation/type_b_strategy.py` only |
| New column in type B | an optional field in `domain/models.py`, the parser of that type, the template |

## Known limits

* If OCR loses a workplace, the row prints an empty workplace (it is flagged, never invented).
* Bonus and travel in type B are not read by the parser, so those two lines of the side box are left out.
* The employee name is printed only if OCR read it as a clean Hebrew name.
* The PDF is not byte-identical between runs (the PDF writer stamps a creation time); the HTML and all data are.
