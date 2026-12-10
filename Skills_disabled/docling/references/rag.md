# Docling for RAG

Convert, then split into chunks that keep their headings and page numbers. Three routes:

- CLI: `docling report.pdf --to chunks`; see [cli.md](cli.md).
- Python with your own pipeline options: `HybridChunker`; see [python-sdk.md](python-sdk.md).
- A framework loader, which wraps conversion and chunking (below).

## LangChain

`pip install langchain-docling`

```python
from langchain_docling import DoclingLoader
from langchain_docling.loader import ExportType

docs = DoclingLoader(file_path=["report.pdf"], export_type=ExportType.DOC_CHUNKS).load()
```

`ExportType.MARKDOWN` returns one document per file instead of chunks.

## LlamaIndex

`pip install llama-index-readers-docling llama-index-node-parser-docling`

```python
from llama_index.node_parser.docling import DoclingNodeParser
from llama_index.readers.docling import DoclingReader

nodes = DoclingNodeParser().get_nodes_from_documents(DoclingReader(export_type=DoclingReader.ExportType.JSON).load_data(file_path="report.pdf"))
```

## Haystack

`pip install docling-haystack`, then add `haystack_integrations.components.converters.docling.DoclingConverter` (with `ExportType` from the same module) to an indexing pipeline.

## Remote

`DoclingServiceClient.chunk()` and `docling convert-remote --chunks-type` chunk on a docling-serve endpoint with no local models; see [service-client.md](service-client.md).
