# docling-slim install extras

`docling-slim` is the same code as `docling` with no default dependencies; extras add formats, models and tools. `pip install docling` equals `docling-slim[standard]`.

## Recipes

- Granite Docling V2 locally: `docling[vlm]` (adds `models-vlm-inline`).
- Remote conversion only: `docling-client`.
- PDF without models (`--pipeline native`): `docling-slim[format-pdf,cli]`.
- PDF with the standard pipeline: `docling-slim[format-pdf,models-local,cli]`. Add an OCR engine for scans.
- Office files: `docling-slim[format-office]`. HTML and Markdown: `docling-slim[format-web]`. ODT, ODS and ODP: `docling-slim[format-opendocument]` (not in `standard` or `all`).
- Chunking: `docling-slim[feat-chunking]`. Extraction: `docling-slim[extract-core]`.
- Audio and video: see [audio-video.md](audio-video.md).

Extras combine: `pip install "docling-slim[format-pdf,models-local,feat-ocr-easyocr,cli]"`.

## OCR engines

- `feat-ocr-rapidocr-onnx` (alias `docling[rapidocr]`): RapidOCR with onnxruntime. Its models download from modelscope.cn. Plain `feat-ocr-rapidocr` needs onnxruntime or torch from elsewhere, or automatic OCR finds no engine and converts without OCR.
- `feat-ocr-easyocr`, `feat-ocr-mac` (macOS Vision), `feat-ocr-tesserocr` (needs system Tesseract).
- `feat-ocr-nemotron`: Linux x86_64, Python 3.12 and CUDA 13 only.
- Automatic OCR never picks Tesseract. Without RapidOCR, select an engine explicitly (`--ocr-engine tesseract --ocr-lang eng`) and add `opencv-python-headless`, which the table model needs and RapidOCR otherwise brings in.

## Bundles

- `standard`: `format-pdf`, `models-local`, `feat-ocr-rapidocr`, `format-office`, `format-web`, `format-latex`, `format-email`, `format-iwork`, `feat-chunking`, `extract-core`, `service-client`, `cli`.
- `all`: `standard` plus VLM, audio, HTML rendering, XML formats, remote and ONNX models, EasyOCR, Tesseract and macOS OCR. It leaves out `format-video`, `format-opendocument`, `feat-ocr-nemotron` and `feat-ocr-rapidocr-onnx`.

The `[project.optional-dependencies]` table in the docling `pyproject.toml` is the full list.
