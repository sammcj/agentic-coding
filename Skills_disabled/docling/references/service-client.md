# Docling Service Client

`docling.service_client` sends conversion to a running `docling-serve` endpoint, so the calling machine needs no torch, OCR engines or GPU. Use it for many documents or warm, shared models.

- Self-hosted: run docling-serve yourself; see <https://docling-project.github.io/docling/usage/api_server/>.
- Managed: Docling for IBM watsonx (<https://www.ibm.com/products/docling>) provides a URL and API key.

Install `docling-client` (same as `docling-slim[service-client]`); the full `docling` package includes it.

## Configure

- `docling convert-remote` reads `DOCLING_SERVICE_URL` and `DOCLING_SERVICE_API_KEY` (omit the key for an unauthenticated service). The Python client takes them as arguments.
- It reads only the environment, unless `--env-file PATH` or `--dotenv` (`.env` in the working directory) is given. Flags and real environment variables win.
- Result artifacts download only from public addresses. For storage on a private network, pass `artifact_url_allowlist=["http://minio.internal:9000"]` to the client.

## Python

```python
import os

from docling.service_client import DoclingServiceClient

with DoclingServiceClient(url=os.environ["DOCLING_SERVICE_URL"], api_key=os.environ.get("DOCLING_SERVICE_API_KEY")) as client:
    result = client.convert(source="report.pdf")  # path, URL, DocumentStream or HttpSourceRequest
    print(result.document.export_to_markdown())
```

- Per-request options: `client.convert(source=..., options=ConvertDocumentsOptions(...))` from `docling.datamodel.service.options`. Server-side models: `vlm_pipeline_preset="granite_docling_v2_500m"` (with the VLM pipeline), `layout_preset`, `table_structure_preset`, `picture_description_preset`.
- Many documents: `client.convert_all(source=[...], max_concurrency=4)`.
- Chunks: `client.chunk(source=..., chunker=ChunkerKind.HYBRID)` (or `HIERARCHICAL`) returns a response with `.chunks` (each has `.text`).
- `health()` and `version()` check the service.
- Job handles, batch sources and result targets (S3, presigned URLs): `submit`, `submit_batch`, `submit_and_retrieve_each`, `submit_and_retrieve_many`, `submit_chunk`.
- `AsyncDoclingServiceClient` has only those job methods plus `health()` and `version()`: `job = await client.submit(source=...)`, then `result = await job.result()`.
- Errors subclass `DoclingServiceClientError`: `ConversionError`, `ServiceUnavailableError`, `TaskTimeoutError`, `UsageLimitExceededError`, `ResultExpiredError`.

## CLI

```bash
docling convert-remote report.pdf --service-url https://docling.example.com --to md --output "${TMPDIR:-/tmp}"
```

It takes `--page-range`, `--fail-on`, the `--enrich-*` flags and `--chunks-type`. It exits 0 on success, 1 on a failed document or runtime error, 2 on a configuration error. Local-only flags such as `--ocr-option` are rejected.
