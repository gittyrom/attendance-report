FROM python:3.11-slim

# Tesseract + Hebrew pack + Poppler for the OCR step, Liberation fonts (Arial-compatible, with
# Hebrew glyphs) for the PDF output.
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-heb poppler-utils fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ src/
COPY tests/ tests/
RUN pip install --no-cache-dir -e ".[dev]" \
    && playwright install --with-deps chromium

ENTRYPOINT ["attendance-report"]
