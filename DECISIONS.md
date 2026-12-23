# Decision Log

Type names are fixed once (see `domain/report_type.py`): **A = the simple employee card** (n_r_*),
**B = the detailed company report** (a_r_*).

The last column is yours: write the real question you asked the AI for each decision.

| Decision | Options | Chosen | Why | What I asked the AI |
|---|---|---|---|---|
| Names of the two report types | A = simple, B = detailed / A = detailed, B = simple | A = simple card (n_r), B = detailed report (a_r) | This is the naming agreed in class and in the review sheet. Before, the code used the opposite names, so the README, the tests and the review disagreed. One Enum with a comment is now the only place that defines it. | (write your own question) |
| How to store times | "08:00" string / datetime.time / minutes int | datetime.time | Comparable, computable, parsed once. Strings exist only in the parser (in) and the formatting filters (out). | "Pros and cons of the three ways?" |
| How to store hours | float / Decimal | Decimal | Totals must add up exactly to the cent; float gives 0.1 + 0.2 != 0.3 and a summary that "almost" matches. | (write your own question) |
| One model or one per type | two separate models / inheritance (BaseRow + TypeBRow) / one shared model with optional fields | one shared model: `AttendanceRow`, `ReportSummary`, `AttendanceReport` | Share the data, split the behaviour. With two models every station after the parser has to know which one it got (isinstance); a type C doubles it again. The type B only fields are `None` in type A; the type A parser does not fill them. The same name always means the same thing: `total_hours` is "hours worked that day" in both types, only the way it is computed differs (and that lives in the strategy). | (write your own question) |
| Frozen models, `rows` as a tuple | mutable dataclass / frozen / frozen + tuple | frozen + tuple | "The source is never changed" is guaranteed by Python instead of by discipline. `__post_init__` turns a list into a tuple, so `report.rows.append(...)` is impossible. | (write your own question) |
| Where the rules (numbers) live | inside each strategy / one `config/rules.py` | `config/rules.py` | One place, with names: shift range, step, 8-hour threshold, daily/monthly limits, tolerances, default seed. Before, the limits were in `domain/invariants.py` and the rest in `transformation/rules.py`. | (write your own question) |
| Where the validation lives | in `domain` / in `transformation/validation.py` | `transformation/validation.py` | The rules need the limits from `config`, and `domain` must import nothing from the project. One function runs on every row of every type (no `if report_type`); rules that only fit some reports look at the data ("this row has a split"). | (write your own question) |
| Errors | `ValueError` everywhere / one hierarchy | `AttendanceReportError` + `OcrError`, `UnknownReportTypeError`, `ParseError` (`RowParseError`), `TransformationError`, `RenderError` | `cli.py` catches the base class and prints one clear line per file; a test can check that the right station failed. No bare `except`. | (write your own question) |
| Paths of Tesseract and Poppler | in the code / environment variables | `TESSERACT_CMD`, `POPPLER_PATH` (`config/settings.py`), else `PATH` | A path like `C:\Users\...` breaks on every other machine. The README explains it. | (write your own question) |
| Who creates the strategies and renderers | the service creates them / `main.py` creates and passes them in | `main.py` (`build_service`, `build_renderers`) | The service only runs the loop, so a test can give it a fake strategy. A new type is one line in `build_service`. | (write your own question) |
| `ReportPipeline` class | keep (OCR + classify + parse in one call) / remove, `main.py` calls the stations | removed | The five stations should be visible in `main.py`, in order, like a table of contents. | (write your own question) |
| Shift limit (how far entry/exit may move) | 0 / 15 / 30 / 60 minutes | 30 | Big enough to change the totals visibly, small enough that the report still looks like the source (samples differ by about 10 minutes between days). | (write your own question) |
| Time step of the new times | one step for everything / per type | A: 1 min, B: 30 min | Every type B sample uses :00/:30, type A uses single minutes (8:01, 11:05). A variation with 07:47 in type B would look fake. | (write your own question) |
| What counts as overtime | copy the law / copy the samples / never create it | never create it | The samples never go above 7.67 hours, so there is no overtime example to copy. A day of at most 8 hours stays at most 8 hours; a longer source day may not grow. | (write your own question) |
| Splitting the new total into 100/125/150/shabbat (type B) | everything into 100% / keep the source columns / by weekday | keep the source columns (proportionally) | Shabbat rows and the 17/10 row (150%) must stay where they are; the calendar of holidays is not known to the program. | (write your own question) |
| How to pick the random shift | retry until valid / list all valid shifts and choose one | list all valid and choose | No loops, no "give up" case, and the result depends only on the seed. The original times are always in the list of valid options, so it is never empty; they are chosen only when nothing else is logical. | (write your own question) |
| Must a worked row differ from the source | allow unchanged rows / always change / guarantee one changed row per report | always change; the original pair stays only when it is the single logical option (e.g. shift limit 0) | The output is a variation. Before this, 1-3 rows per report came out identical to the source. Cost: no row keeps its source hours, a little less natural than a real month. | "The output is a variation: other hours, and still logical. Where is that guaranteed?" |
| Determinism: how to seed | no seed / `hash(date_string)` / one `random.seed(42)` / one `Random` per row seeded from (seed, date) | one `random.Random("<seed>:<date ordinal>")` per row | `hash()` of a string changes between Python runs (security feature). A single shared generator is deterministic but fragile: adding one row changes every shift after it. With a seed per row, a row's shift depends only on its own date. A test runs a separate Python process with different `PYTHONHASHSEED` values. | (write your own question) |
| Seed when the user gives none | random each run / fixed default | fixed (42) | The worksheet requires identical output on two runs. | (write your own question) |
| Where the shared shift code lives | copy in each strategy / function in a module / method in the base class | pure function in `time_shift.py` | Both strategies need it; it has no domain or type knowledge, so it is easy to test alone. | (write your own question) |
| What if the source report already breaks a rule | transform anyway / warn / stop | stop (`TransformationError`) | A broken source usually means an OCR/parsing mistake; the variation would copy it into a report that looks valid. | (write your own question) |
| Type A summary after the change | copy / recompute from rounded rows / recompute from exact minutes | exact minutes; days and rate copied | This is how the source computes it (`validation.check_summary`). Days are copied because no day is added or removed. | (write your own question) |
| Daily / monthly maximum in validation | 12 h and 300 h as is / change | kept (12 h, 300 h) | Wide safety limits, the samples reach 7.67 h and 143 h. | (already in the code) |
| How to create the new file | copy the source PDF as a template and fill it / build from scratch from HTML | from scratch: Jinja2 HTML, then PDF | The sources are scanned images: there is no text to replace, only pixels. Drawing a new page with a template per type is the only way to get clean text. | (write your own question) |
| HTML -> PDF engine | WeasyPrint / wkhtmltopdf / ReportLab / headless Chromium (Playwright) | Chromium via Playwright (the downloaded Chromium, else the installed Chrome) | WeasyPrint needs GTK on Windows; wkhtmltopdf is archived; ReportLab needs manual right-to-left handling and a second copy of the layout. Chromium does Hebrew RTL natively, one HTML gives both outputs. Cost: a browser download (~150 MB). | (write your own question) |
| Where the layout differs per type | `if type == ...` in the renderer / one template per type + registry | template per type + registry | A new type is a new template and one line, like parsers and strategies. | (write your own question) |
| Layout of the output | clean modern table / copy the scanned original | copy the original exactly | The output must look like the input with other numbers. Every position, column width, row height, border and grey area was measured on the 150 dpi scans (a_r_9, a_r_25, n_r_5_n, n_r_10_n) and written in `u` = one scan pixel (`--u` in `base.html.j2`). I checked it by laying the new page over the scan. The bonus and travel lines of the side box are printed as 0 (both samples have 0; the OCR text for them is unreliable). | (write your own question) |
| Which files the program writes | HTML + PDF always / PDF only, HTML on request | PDF only; `--html` adds the HTML, `--html-only` replaces the PDF | The user needs the PDF. The HTML is an in-memory step of the PDF (one layout, two formats), so saving it is a debugging convenience, not the result. | (write your own question) |
| Fonts | bundle a font file / system font stack | system stack: Arial, Liberation Sans, DejaVu Sans | All three have Hebrew. Windows has Arial, the Docker image installs Liberation. Avoids shipping a font licence. | (write your own question) |
| Split of renderers | by report type / by output format | by output format (Html, Pdf) | The type differences are handled by templates (data), the format by classes: 2 + 2 instead of 4. | (write your own question) |
| Developer scripts | in the project root with `sys.path.insert` and a personal path / in `scripts/`, with argparse | `scripts/make_fixtures.py`, `scripts/show_ocr_words.py` | A hard-coded `C:\Users\...` path and a `sys.path` hack break on any other machine. The scripts now import the installed package. | (write your own question) |

## Change log

| Date | Change | Files |
|---|---|---|
| 2026-11-12 | Output layout rebuilt from measurements of the scanned originals (A4, no margins, same columns, borders, grey cells, side box with bonus and travel). | `generation/templates/` |
| 2026-11-02 | A worked row can no longer come out with the same entry and exit as the source. | `transformation/time_shift.py`, `tests/test_transformation.py` |
| 2026-11-12 | Code review pass. Type names swapped to the agreed convention (A = simple, B = detailed). | everywhere |
| 2026-11-12 | One shared model instead of a base class + one class per type. | `domain/models.py` (replaces `domain/models/`), parsers, strategies, templates |
| 2026-11-12 | All numbers in `config/rules.py`; paths from environment variables (`config/settings.py`). | `config/`, `parsing/ocr.py` |
| 2026-11-12 | Error hierarchy; `cli.py` prints one line per failed file. | `domain/exceptions.py`, `cli.py` |
| 2026-11-12 | `main.py` wires the five stations; `ReportPipeline` removed; strategies passed into the service. | `main.py`, `transformation/service.py` |
| 2026-11-12 | One seeded `Random` per row (instead of one shared generator). | `transformation/service.py` |
| 2026-11-12 | Validation moved to `transformation/validation.py` (domain no longer needs config). | `transformation/validation.py` |
| 2026-11-12 | Developer scripts moved to `scripts/`, no personal paths, no `sys.path`. Test file `test_text_clining.py` renamed. | `scripts/`, `tests/` |
| 2026-11-12 | Parser files renamed to the names used in the review (`base_parser.py`, `parser_factory.py`). | `parsing/` |

## Where the guarantees live

| Guarantee | Where |
|---|---|
| New times are logical (same day, exit after entry, no new overtime) | `transformation/time_shift.py`, `pick_shifted_times` (candidate filter) |
| New times differ from the source | `transformation/time_shift.py`, `pick_shifted_times` (original pair dropped) |
| Totals, 100/125/150/shabbat split and summary follow the new times | `type_a_strategy.py` and `type_b_strategy.py` (`transform_row`, `rebuild_summary`) |
| Source and result are both checked against the rules | `transformation/service.py` with `transformation/validation.py` (`validate_report`) |
| Same input and same seed give the same output | `random.Random` per row in `transformation/service.py` |
| The source is not changed | frozen models, `rows` is a tuple, strategies use `dataclasses.replace` |
| Shabbat / holiday rows get no hours | first line of each strategy's `transform_row` |
