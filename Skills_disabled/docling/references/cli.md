# Docling CLI reference

`docling convert --help` is the full flag list. `docling FILE` is short for `docling convert FILE`. This file covers the flags that change results.

## Inputs and outputs

- The source is a file, a directory or an http(s) URL. `--from pdf --from docx` limits which formats a directory run picks up.
- `--to` takes `md` (default), `json`, `yaml`, `html`, `html_split_page`, `text`, `doclang`, `dclx`, `vtt`, `latex` or `chunks`, and repeats.
- `--output DIR` defaults to the current directory. `--output-file PATH` names the file exactly, for one input and one format.
- `--image-export-mode placeholder|embedded|referenced` controls pictures in JSON, HTML and Markdown output.
- `--page-range 3-7` converts part of a document. Pages start at 1.

## Pipelines (PDF and images)

- `--pipeline native --from pdf`: no models. Dumps the text cells and embedded images of a born-digital PDF, with no reading order, headings or tables.

## Granite Docling V2

```bash
docling report.pdf --pipeline vlm                                   # granite_docling_v2_500m
docling report.pdf --vlm-model granite_docling_v2_2b
docling report.pdf --vlm-model granite_docling_v2_2b --doclang-tasks table,layout
```

- `--doclang-tasks` takes a comma-separated list: `ocr`, `layout`, `table`, `picture`, `detailed`, `formula`, `code`, `caption`, `section_header`, `list`, `footnote`, `page_header`, `page_footer`, `smiles`, `classification`, `description`. The model returns only those elements. Without `layout` they have no bounding boxes. `detailed` adds picture descriptions. Order has no effect.
- Reply budget: 8192 tokens (500M) and 16384 (2B). Raise it for very dense pages with `--vlm-max-new-tokens`.
- `--to doclang` writes the model's native DocLang markup; `--to dclx` writes a DocLang archive. `--keep-source` stores the input file in the archive.
- `--debug-vlm-native-output` saves each page's raw model reply to `./debug/debug_<document>/vlm_response_page_NNNNN.txt`.
- Presets from `docling models --vlm` that run model repository code need `--trust-remote-code`; review that code first.
- A VLM on your own OpenAI-compatible server needs the Python SDK; the CLI has no endpoint flag. See [python-sdk.md](python-sdk.md).

## OCR (standard pipeline)

```bash
docling scan.pdf --ocr-mode full_page              # OCR every page, replacing the PDF text
docling report.pdf --replace-broken-text-layer     # OCR only pages whose text copies out as garbage
docling report.pdf --no-ocr                        # faster on born-digital PDFs
docling scan.pdf --ocr-engine easyocr --ocr-lang iso:en,iso:de
docling scan.pdf --ocr-engine tesseract --ocr-option embed_render_dpi=false
```

- `--ocr-engine auto` (default) picks the first available of: ocrmac (macOS), nemotron-ocr (Linux with CUDA), RapidOCR (onnxruntime), EasyOCR, RapidOCR (torch). It never picks Tesseract.
- Other engines: `easyocr`, `ocrmac`, `rapidocr` (models from modelscope.cn only), `tesseract` (CLI binary), `tesserocr` (Python bindings), `nemotron-ocr`, `kserve_v2_ocr`. Each is an optional install; see [slim-packaging.md](slim-packaging.md).
- `--ocr-lang` takes the engine's own codes, or BCP-47 tags behind `iso:`.
- `--ocr-option KEY=VALUE` sets any engine field; values parse as JSON when they can. `docling options ocr <engine>` lists the keys. The same pattern works for `--layout-option` and `--table-structure-option` with `docling options layout|table-structure`.

## Tables, layout and enrichment

- `--no-tables` skips table structure. `--table-mode fast|accurate` applies only to the default TableFormer engine.
- `--table-structure-engine` and `--layout-engine` swap models. `docling options table-structure` and `docling options layout` list the engines.
- `--heading-hierarchy` infers heading levels from bookmarks, numbering and font style. Without it, PDF headings come out at one level.
- `--extract-form-fields` turns AcroForm widgets into fields keyed by their printed labels.
- `--enrich-code`, `--enrich-formula`, `--enrich-picture-classes`, `--enrich-picture-description` and `--enrich-chart-extraction` run extra models after conversion. Each adds time.

## Chunks

```bash
docling report.pdf --to chunks --chunks-type hybrid --chunks-max-tokens 512 --chunks-tokenizer sentence-transformers/all-MiniLM-L6-v2
```

This writes `report.chunks.jsonl`, one chunk per line. Match the tokenizer to the embedding model.

## Other situations

- Password-protected PDF: `--pdf-password PASSWORD`.
- Large documents: `--device cuda|mps|cpu|xpu`, `--num-threads`, `--page-batch-size`, `--document-timeout SECONDS`.
- HTML or EPUB with images: `--html-image-fetch local|remote|all`. `--html-image-headers '{"Authorization": "Bearer T"}'` goes only to the page's own origin, or to each `--html-image-headers-origin`.
- Exit codes: 1 when any document fails. `--fail-on partial` also fails partial conversions; `--fail-on never` always exits 0. `--abort-on-error` stops at the first failure.
- Whole conversion on a docling-serve endpoint: `docling convert-remote`; see [service-client.md](service-client.md).

## Offline models

```bash
docling-tools models download --output-dir /models                          # standard pipeline models, no VLM
docling-tools models download granite_docling_v2_500m --output-dir /models
docling report.pdf --pipeline vlm --artifacts-path /models
```

Without `--artifacts-path`, models load from the Hugging Face cache; `HF_HOME` moves it.
