# Structured extraction (DocumentExtractor, beta)

`DocumentExtractor` pulls typed fields out of a document (an invoice number and total, contract parties) instead of converting the whole document. It reads one page image at a time with a VLM. Install `docling-slim[extract-core,format-pdf,models-vlm-inline]` (or `docling[vlm]`).

```python
from pydantic import BaseModel
from docling.datamodel.base_models import ConversionStatus, InputFormat
from docling.document_extractor import DocumentExtractor

class Invoice(BaseModel):
    bill_no: str
    total: float

extractor = DocumentExtractor(allowed_formats=[InputFormat.PDF, InputFormat.IMAGE])
result = extractor.extract(source="invoice.pdf", template=Invoice)
if result.status in (ConversionStatus.SUCCESS, ConversionStatus.PARTIAL_SUCCESS):
    for page in result.pages:
        print(page.page_no, page.extracted_data)  # {"bill_no": "...", "total": 42.0}
```

- Pass `allowed_formats`. Only PDF and image have an extraction backend, and the default (every format) raises `RuntimeError`.
- `template` takes a Pydantic model class (typed, validated), a model instance (field values act as examples), a dict or a JSON string such as `'{"bill_no": "string", "total": "float"}'`.
- Each `ExtractedPageData` has `extracted_data`, `raw_text` and `errors`. `result.errors` holds document-level failures.
- `extract()` also takes `page_range` and `max_num_pages`; use them on long PDFs, since every page is a model call.
- `extract_all(source=[...], template=..., raises_on_error=False)` yields one result per document.
- The default model is NuExtract 2.0 2B. Granite Vision 4.1 is the alternative:

```python
from docling.backend.docling_parse_backend import ThreadedDoclingParseDocumentBackend
from docling.datamodel import vlm_model_specs
from docling.datamodel.pipeline_options import ExtractionPromptStyle, VlmExtractionPipelineOptions
from docling.document_extractor import ExtractionFormatOption
from docling.pipeline.extraction_vlm_pipeline import ExtractionVlmPipeline

opts = VlmExtractionPipelineOptions(vlm_options=vlm_model_specs.GRANITE_VISION_4_1_TRANSFORMERS, extraction_prompt_style=ExtractionPromptStyle.GRANITE_VISION)
fmt = ExtractionFormatOption(pipeline_cls=ExtractionVlmPipeline, pipeline_options=opts, backend=ThreadedDoclingParseDocumentBackend)  # ImageDocumentBackend for images
extractor = DocumentExtractor(allowed_formats=[InputFormat.PDF], extraction_format_options={InputFormat.PDF: fmt})
```
