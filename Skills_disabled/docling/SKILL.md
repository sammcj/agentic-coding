---
name: docling
description: Use Docling to read, convert, chunk or pull typed fields from documents you cannot read directly - PDF (including scanned), DOCX, PPTX, XLSX, HTML, images, audio and video - as Markdown or lossless JSON.
license: MIT
compatibility: Requires docling 2.156.0+ and Python 3.10+ (3.11+ for the VLM pipeline)
metadata:
  author: docling-project
  version: "2.0"
  upstream: https://github.com/docling-project/docling
allowed-tools: Bash(docling *) Bash(docling-tools *) Bash(uvx *) Bash(uv *) Bash(python3 *) Bash(python *) Bash(pip *)
---

# Docling

Docling converts documents into a `DoclingDocument` and exports it as Markdown (to read) or JSON (lossless, with page boxes and provenance).

## Convert a document

Run `docling --version` first. If docling is missing, or older than 2.156.0 (which runs the old 258M model for `--pipeline vlm`), prefix each `docling` and `python` command below with `uvx --python 3.12 --from 'docling[vlm,ocrmac,easyocr]'`. The `ocrmac` extra installs only on macOS.

1. Pick the pipeline from the input:
   - Office, HTML, Markdown, CSV, email, EPUB and other non-PDF text formats: run the step 3 command without `--pipeline vlm`. These are parsed directly, so step 2 does not apply.
   - Audio or video: follow [references/audio-video.md](references/audio-video.md) instead.
   - PDF or image: go to step 2.
2. Check whether Docling can use a GPU (Apple Silicon or NVIDIA):
   ```bash
   python -c "import torch; print(torch.cuda.is_available() or torch.backends.mps.is_available())"
   ```
   For an installed docling, use the interpreter on the `#!` line of `$(command -v docling)`. A sandboxed agent often sees no GPU even on Apple Silicon, so trust this output over the hardware name.
3. Convert:
   - `True`: `--pipeline vlm`, which runs Granite Docling V2 500M, the default vision-language model (VLM). It reads each page image in one pass.
   - `False`: the standard pipeline (no `--pipeline` flag): Heron layout model, TableFormer, OCR. It runs in seconds per page on CPU; Granite Docling V2 takes about a minute per page there.
   - Always pass `--ocr-engine ocrmac` on macOS and `--ocr-engine easyocr` elsewhere. Automatic OCR can fall back to RapidOCR, whose models download only from modelscope.cn.
   ```bash
   docling report.pdf --pipeline vlm --ocr-engine ocrmac --to md --to json --fail-on partial --output "${TMPDIR:-/tmp}"   # drop --pipeline vlm for False
   ```
4. Exit code 1 means a document or a page failed. Check the output against "Check the result" below.
5. Report the conversion status and, for PDFs, the page count:
   ```bash
   python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["pages"]))' "${TMPDIR:-/tmp}/report.json"
   ```

The output files take the input's name (`report.pdf` -> `report.md`, `report.json`).

## Install

- `docling[vlm]` adds the VLM engines: Transformers, plus mlx-vlm on Apple Silicon. Plain `docling` covers the standard pipeline only.
- Granite Docling V2 needs `mlx-vlm>=0.8.1` (Apple Silicon) or `transformers>=5.23.0`. With an older mlx-vlm, Docling falls back to Transformers.
- The first run downloads the models to the Hugging Face cache (Granite Docling V2 500M is 1.1 GB).

## Choose a stronger model

- `--vlm-model granite_docling_v2_2b` is more accurate on dense tables, newspapers and exam papers, and slower.
- `--doclang-tasks table,layout` makes Granite Docling V2 return only the listed element types; see [references/cli.md](references/cli.md).
- `docling models --vlm` lists every other VLM preset. Its backend column comes from the platform and does not check GPU access.

## Check the result

- The Markdown is not near-empty and has no runs of `�` or endlessly repeated lines.
- Expected tables and headings are present.

On a failure:

1. Scanned PDF on the standard pipeline: rerun with `--ocr-mode full_page`.
2. Still failing: rerun once on the other pipeline into a separate `--output` directory. After a `False` probe, add one `--page-range A-B` covering the bad pages (their `prov[].page_no` in the JSON, or rerun with `-v` to see which failed).
3. Both pipelines fail: report it.

## Gotchas

- If the probe printed `True` but a VLM run logs `Auto-selecting engine for system=Darwin, device=cpu` or `Selected Transformers engine` on a Mac, it will take about a minute per page. Stop it and use the standard pipeline, or rerun outside the sandbox.
- `ValueError: URL is not allowed` means the URL resolved to a private or loopback address, as happens behind a sandbox proxy. Download the file with `curl -sSL -o` and convert the local copy.
- `CAS Client Error` during a model download is Hugging Face's Xet transfer failing behind a proxy. Set `HF_HUB_DISABLE_XET=1` and rerun.
- `RuntimeError: This model requires transformers>=5.23.0` means Transformers is older than 5.23.0, usually because the environment runs Python 3.10 (Transformers 5.21+ needs 3.11). Rerun with `uvx --python 3.12`, or upgrade transformers.
- `ImportError: ocrmac is not correctly installed` (or the same for easyocr) means the engine's extra is missing. Install it, for example `uv tool install --force 'docling[vlm,ocrmac]'`, and keep `--ocr-engine` set.
- `--vlm-model` already selects the VLM pipeline. Combining it with another `--pipeline` value is an error.
- Charts and infographics convert to an image placeholder with no values. To read chart values, render the page to an image and read it with a vision-capable model. `--enrich-chart-extraction` is exact only on charts with printed data labels; on multi-series bar charts it names series `Series 1..n`, misreads values and can drop a series. `--enrich-picture-description` invents content.

## Go further

- More CLI flags (OCR engines, tables, enrichment, offline models, exit codes): [references/cli.md](references/cli.md)
- Python code (custom pipeline options, batches, exporting tables and images, chunking): [references/python-sdk.md](references/python-sdk.md)
- Audio or video transcription: [references/audio-video.md](references/audio-video.md)
- Typed fields such as an invoice number or total, rather than the whole document: [references/extraction.md](references/extraction.md)
- Chunks for a RAG index, or LangChain, LlamaIndex and Haystack loaders: [references/rag.md](references/rag.md)
- Conversion on a remote docling-serve endpoint, with no local models or GPU: [references/service-client.md](references/service-client.md)
- The smallest install for a given job (`docling-slim` extras): [references/slim-packaging.md](references/slim-packaging.md)
