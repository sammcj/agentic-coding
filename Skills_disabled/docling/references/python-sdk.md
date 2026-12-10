# Docling Python SDK reference

Contents: Convert, Granite Docling V2 (VLM pipeline), Standard PDF pipeline, Native PDF pipeline, Batches and errors, Export, Chunking, Backend limits, Offline models.

## Convert

```python
from docling.document_converter import DocumentConverter

result = DocumentConverter().convert("report.pdf")  # path, URL or DocumentStream
doc = result.document  # DoclingDocument
print(result.status, len(doc.pages))
md = doc.export_to_markdown()
data = doc.export_to_dict()  # lossless
```

- `DocumentConverter(format_options=...)` maps an `InputFormat` member to a `FormatOption`, e.g. `{InputFormat.PDF: PdfFormatOption(pipeline_options=...)}`. Passing pipeline options as the value instead of a `FormatOption` fails with `AttributeError: ... has no attribute 'backend'`.
- Format options take `backend_options=`, with classes such as `PdfBackendOptions` and `MsWordBackendOptions` from `docling.datamodel.backend_options`.
- `converter.convert_string(text, format=InputFormat.MD)` converts in-memory text.

## Granite Docling V2 (VLM pipeline)

```python
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import VlmConvertOptions, VlmPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.pipeline.vlm_pipeline import VlmPipeline

vlm_options = VlmConvertOptions.from_preset("granite_docling_v2_500m")  # or granite_docling_v2_2b
converter = DocumentConverter(format_options={
    InputFormat.PDF: PdfFormatOption(
        pipeline_cls=VlmPipeline,
        pipeline_options=VlmPipelineOptions(vlm_options=vlm_options),
    ),
})
```

- `VlmPipelineOptions()` without `vlm_options` already uses `granite_docling_v2_500m`. Use `ImageFormatOption` with the same arguments for images.
- The automatic engine picks MLX on Apple Silicon, vLLM on CUDA when `prefer_vllm=True`, and Transformers otherwise. Pin one with `VlmConvertOptions.from_preset(..., engine_options=MlxVlmEngineOptions())`; the others are `TransformersVlmEngineOptions` and `VllmVlmEngineOptions`, all in `docling.datamodel.vlm_engine_options`.
- Element types: `VlmConvertOptions.from_preset(..., doclang=DocLangOptions(tasks=[DocLangTask.TABLE, DocLangTask.LAYOUT]))`, with `DocLangOptions` from `docling.datamodel.pipeline_options` and `DocLangTask` from `docling.datamodel.vlm_prompts`. Task semantics are in [cli.md](cli.md).
- Dense pages (small print, newspapers, large tables) on the 500M model: `vlm_options.model_spec.extra_generation_config["extra_processor_kwargs"] = {"fine_route": "auto"}` lets the model choose the finer path per page (Transformers and MLX); `True` forces it. The 2B model has no fine path, so the option affects only the 500M model.

### Granite Docling V2 on a server

Serve the model with vLLM (later than 0.34.0, with `transformers>=5.23.0`), e.g. `vllm serve ibm-granite/granite-docling-v2-500m`, then:

```python
from docling.datamodel.vlm_engine_options import ApiVlmEngineOptions

vlm_options = VlmConvertOptions.from_preset(
    "granite_docling_v2_500m",
    engine_options=ApiVlmEngineOptions(url="http://localhost:8000/v1/chat/completions"),
)
pipeline_options = VlmPipelineOptions(vlm_options=vlm_options, enable_remote_services=True)
```

- `enable_remote_services=True` is required; Docling blocks outbound model calls without it.
- The preset sends the DocLang prompt and its generation settings itself. Setting `params` drops the default `"model"`, so add the served model name.
- Defaults are 4 concurrent requests and a 90 s (500M) or 180 s (2B) timeout; set `concurrency` and `timeout` to change them. Add `headers={"Authorization": "Bearer ..."}` for an authenticated endpoint.
- Fine path on a server: `params={"mm_processor_kwargs": {"fine_route": True}}`, with the server started with `--trust-request-mm-kwargs`.

## Standard PDF pipeline

```python
from docling.datamodel.pipeline_options import PdfPipelineOptions

opts = PdfPipelineOptions(do_ocr=True, do_table_structure=True)
converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
```

`PdfPipelineOptions` fields that change results:

- `do_ocr`, `ocr_options`: set `OcrMacOptions()` (macOS) or `EasyOcrOptions()`. The default `OcrAutoOptions()` can fall back to RapidOCR, whose models download only from modelscope.cn. Others: `TesseractCliOcrOptions(lang=["eng"])`, `TesseractOcrOptions`, `KserveV2OcrOptions` (needs `enable_remote_services=True`).
- `ocr_options=OcrMacOptions(replace_broken_text_layer=True)`: OCR only pages whose text copies out as garbage. `mode=OcrMode.FULL_PAGE` on the OCR options OCRs every page.
- `do_table_structure`, `table_structure_options=TableStructureOptions(mode=TableFormerMode.FAST)`: table structure (default `ACCURATE`).
- `layout_options=LayoutObjectDetectionOptions.from_preset("layout_egret_large")`: a larger layout model for complex pages. Presets: `layout_heron_default` (default), `layout_heron_101`, `layout_egret_medium`, `layout_egret_large`, `layout_egret_xlarge`.
- `heading_hierarchy_options=HeadingHierarchyOptions(enabled=True)`: heading levels from bookmarks, numbering and font style. Add non-English markers with `numbering_keywords={"chapter": ["Kapitel"]}`.
- `extract_form_fields=True`: AcroForm widgets become fields keyed by their printed labels. On 2.157.0 or later, `form_field_keying="geometric"` skips the downloaded classifier.
- `do_code_enrichment`, `do_formula_enrichment`, `do_picture_classification`, `do_picture_description`: extra models after conversion.
- `generate_page_images`, `generate_picture_images`, `images_scale`: keep rasters for export (see Export).
- `accelerator_options=AcceleratorOptions(device=AcceleratorDevice.CUDA, num_threads=8)` from `docling.datamodel.accelerator_options`.
- `document_timeout`: seconds per document; the result is `PARTIAL_SUCCESS` when it runs out.

`PdfFormatOption(backend_options=PdfBackendOptions(do_char_normalization=False))` keeps characters as the PDF encodes them (docling-parse otherwise maps dash and minus variants to `-`).

## Native PDF pipeline

No models: one text item per native text cell and one picture per embedded bitmap, with no reading order, headings or tables.

```python
from docling.datamodel.pipeline_options import NativePdfPipelineOptions
from docling.document_converter import NativePdfFormatOption

converter = DocumentConverter(format_options={
    InputFormat.PDF: NativePdfFormatOption(pipeline_options=NativePdfPipelineOptions()),
})
```

## Batches and errors

```python
from docling.datamodel.base_models import ConversionStatus

converter = DocumentConverter(allowed_formats=[InputFormat.PDF, InputFormat.DOCX])
for result in converter.convert_all(["a.pdf", "b.docx"], raises_on_error=False):
    if result.status != ConversionStatus.SUCCESS:
        print(result.input.file.name, result.status, result.errors)
```

- `raises_on_error=True` (default) raises on the first failure.
- Statuses: `SUCCESS`, `PARTIAL_SUCCESS`, `FAILURE`, `SKIPPED`.
- `DocumentConverter(show_progress=True)` prints progress bars. `progress_callback=` receives typed events from `docling.datamodel.progress`; it must be thread-safe when `settings.perf.doc_batch_concurrency > 1`.

## Export

```python
from docling_core.types.doc import ImageRefMode

doc.save_as_markdown("out.md", image_mode=ImageRefMode.REFERENCED)  # or EMBEDDED
doc.save_as_html("out.html", image_mode=ImageRefMode.EMBEDDED)
for table in doc.tables:
    table.export_to_dataframe(doc=doc).to_csv("table.csv", index=False)
for i, pic in enumerate(doc.pictures):
    if (img := pic.get_image(doc)) is not None:
        img.save(f"figure_{i}.png")
```

- Pictures need `generate_picture_images=True` on the pipeline options.
- `doc.iterate_items()` yields `(item, level)` in reading order; `item.label` gives the element type.
- Converting a saved JSON again drops images referenced by local path. Save with `ImageRefMode.EMBEDDED`, or for a trusted file pass `DoclingJSONFormatOption(backend_options=DeclarativeBackendOptions(enable_local_fetch=True))`.

## Chunking

```python
from docling.chunking import HybridChunker
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer

tokenizer = HuggingFaceTokenizer.from_pretrained(model_name="sentence-transformers/all-MiniLM-L6-v2", max_tokens=512)
chunker = HybridChunker(tokenizer=tokenizer, merge_peers=True)
for chunk in chunker.chunk(doc):
    text = chunker.contextualize(chunk)  # heading-prefixed text to embed
    print(chunk.meta.headings, chunk.meta.origin)
```

- Match the tokenizer to the embedding model. Pass a tokenizer object; a model name string is deprecated.
- OpenAI embeddings: `OpenAITokenizer(tokenizer=tiktoken.encoding_for_model("text-embedding-3-small"), max_tokens=8192)` from `docling_core.transforms.chunker.tokenizer.openai`, with `docling-core[chunking-openai]` installed.

## Backend limits

Raise these only for trusted files:

- DOCX, XLSX, PPTX and EPUB fail with `ArchiveLimitError` past their decompressed-size limits. Raise `max_file_bytes`, `max_total_bytes` or `max_member_count` on `MsWordBackendOptions`, `MsExcelBackendOptions`, `MsPowerpointBackendOptions` or `EpubBackendOptions`, passed as `backend_options=` on the format option.
- A generic ZIP expands to one document per member (use `convert_all`). Limits: `max_zip_member_size`, `max_zip_expanded_size`, `max_zip_member_count` keyword arguments on `convert` and `convert_all`.
- HTML images download only with `HTMLBackendOptions(fetch_images=True, enable_remote_fetch=True)`; `headers=` go only to the page's origin unless `headers_allowed_origins` lists others.

## Offline models

`PdfPipelineOptions(artifacts_path="/models")` and `VlmPipelineOptions(artifacts_path="/models")` load models fetched with `docling-tools models download` (see [cli.md](cli.md)) instead of the Hugging Face cache.
