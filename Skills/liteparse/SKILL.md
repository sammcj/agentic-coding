---
name: liteparse
description: Use liteparse for fast local extraction of text, Markdown or bounding-box JSON from PDF, Office files and images, or to render document pages as images. For accurate tables, multi-column reading order or non-Latin scripts, use docling instead.
---

# LiteParse Skill

Parse unstructured documents (PDF, DOCX, PPTX, XLSX, images, and more) locally with LiteParse: fast, lightweight, no cloud dependencies or LLM required.

## Step 0 - Use via npx, or install LiteParse

NOTE: Rather than installing `liteparse` globally, you can instead run it directly with `npx`, substituting `lit <args>` with `npx -y @llamaindex/liteparse <args>` in the commands below.

```bash
npx -y @llamaindex/liteparse
```

Otherwise if installing globally, use `pnpm install -g @llamaindex/liteparse` and then run `lit <args>`.

---

## Step 1 - Produce the CLI Command or Script

### Parse a Single File

```bash
# Basic text extraction
lit parse document.pdf

# JSON output saved to a file
lit parse document.pdf --format json -o output.json

# Specific page range
lit parse document.pdf --target-pages "1-5,10,15-20"

# Disable OCR (faster, text-only PDFs)
lit parse document.pdf --no-ocr

# Use an external HTTP OCR server for higher accuracy
lit parse document.pdf --ocr-server-url http://localhost:8828/ocr

# Higher DPI for better quality
lit parse document.pdf --dpi 300
```

### Batch Parse a Directory

```bash
lit batch-parse ./input-directory ./output-directory

# Only process PDFs, recursively
lit batch-parse ./input ./output --extension .pdf --recursive
```

### Generate Page Screenshots

Screenshots are useful for LLM agents that need to see visual layout.

```bash
# All pages
lit screenshot document.pdf -o ./screenshots

# Specific pages or a range
lit screenshot document.pdf --target-pages "1,3,5-10" -o ./screenshots

# High DPI
lit screenshot document.pdf --dpi 300 -o ./screenshots
```

### Charts, diagrams and infographics

Text and Markdown output hold no chart values, only scattered axis ticks and legend text, and OCR can misread printed labels (114 read as 14). To read a chart, screenshot its page and read the PNG with a vision-capable model, mapping each series to its legend colour.

---

## Step 2 - Key Options Reference

### OCR options

- Default: Tesseract.js, built in.
- `--ocr-language fra` sets the OCR language (ISO code).
- `--ocr-server-url <url>` uses an external HTTP OCR server (EasyOCR, PaddleOCR, custom).
- `--no-ocr` disables OCR.

### Output options

- `--format text` (default) gives plain text.
- `--format markdown` gives headings, tables and image placeholders.
- `--format json` gives text items with bounding boxes.
- `-o <file>` saves the output to a file.

### Performance and quality options

- `--dpi <n>` sets the rendering DPI (default 150; 300 for small text).
- `--max-pages <n>` limits the pages parsed.
- `--target-pages <pages>` parses only those pages, e.g. `"1-5,10"`.
- `--preserve-small-text` keeps very small text that would otherwise be dropped.

---

## Step 3 - Using a Config File

For repeated use with consistent options, generate a `liteparse.config.json`:

```json
{
  "ocrLanguage": "en",
  "ocrEnabled": true,
  "maxPages": 1000,
  "dpi": 150,
  "outputFormat": "json",
  "preciseBoundingBox": true,
  "skipDiagonalText": false,
  "preserveVerySmallText": false
}
```

For an HTTP OCR server:

```json
{
  "ocrServerUrl": "http://localhost:8828/ocr",
  "ocrLanguage": "en",
  "outputFormat": "json"
}
```

Use with:

```bash
lit parse document.pdf --config liteparse.config.json
```

---

## Step 4 - HTTP OCR Server API (Advanced)

If the user wants to plug in a custom OCR backend, the server must implement:

- **Endpoint**: `POST /ocr`
- **Accepts**: `file` (multipart) and `language` (string) parameters
- **Returns**:
```json
{
  "results": [
    { "text": "Hello", "bbox": [x1, y1, x2, y2], "confidence": 0.98 }
  ]
}
```

Ready-to-use wrappers exist for EasyOCR and PaddleOCR in the LiteParse repo.

---

## Supported Input Formats

- PDF: `.pdf`
- Word: `.doc`, `.docx`, `.docm`, `.odt`, `.rtf`
- PowerPoint: `.ppt`, `.pptx`, `.pptm`, `.odp`
- Spreadsheets: `.xls`, `.xlsx`, `.xlsm`, `.ods`, `.csv`, `.tsv`
- Images: `.jpg`, `.jpeg`, `.png`, `.gif`, `.bmp`, `.tiff`, `.webp`, `.svg`

Office documents require LibreOffice; images require ImageMagick. LiteParse auto-converts these formats to PDF before parsing.
