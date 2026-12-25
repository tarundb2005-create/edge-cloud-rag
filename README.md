# Edge-to-Cloud RAG

Ask questions about a PDF and inspect which text chunks supplied the context. The current implementation runs retrieval and generation locally. Cloud routing remains a design goal.

## Request flow

```mermaid
flowchart TD
    A[PDF upload] --> B[PyPDF text extraction]
    B --> C[500-character chunks]
    C --> D[Persistent ChromaDB]
    E[Question via FastAPI] --> F[Retrieve two chunks]
    D --> F
    F --> G[Qwen3 via Ollama]
    G --> H[Answer and chunk IDs]
    F --> H
```

[FastAPI endpoints](backend/app.py) · [PDF ingestion](backend/rag/pdf_ingest.py) · [Retrieval and generation](backend/rag/rag_pipeline.py) · [Flutter client](frontend/edge_cloud_app/lib/main.dart)

## Run the API locally

Start Ollama and use a fresh Python environment. Run these commands from the repository root. The pipeline opens an existing collection at import time, so initialize it before starting Uvicorn.

```bash
cd backend
python -m pip install fastapi 'uvicorn[standard]' python-multipart chromadb pypdf ollama
ollama pull qwen3:4b
python -c "import rag.pdf_ingest"
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

## End-to-end smoke test

Use [FastAPI docs](http://127.0.0.1:8000/docs) or run the following in a second Bash terminal. Prepare a text-based demo.pdf containing the sentence “The library closes at 6 PM.” Use a fresh filename for each upload because IDs depend on the filename and chunk index.

```bash
curl -fsS http://127.0.0.1:8000/
curl -fsS -F 'file=@demo.pdf' http://127.0.0.1:8000/upload
curl -fsS http://127.0.0.1:8000/ask -H 'Content-Type: application/json' -d '{"question":"When does the library close?"}'
```

Check for a running status, a positive chunk count and an answer that says 6 PM with a matching source ID such as `demo_chunk_0`. Source IDs identify retrieved chunks. They do not establish that an answer is correct. The API also exposes a WebSocket at /ws.

## Offline regression check

Run this in a fresh Python process from the backend directory. It substitutes test doubles for PDF extraction, ChromaDB and Ollama.

```python
import sys
from unittest.mock import MagicMock
sys.modules["chromadb"] = MagicMock()
sys.modules["ollama"] = MagicMock()
from rag import rag_pipeline as r, pdf_ingest as p
r.collection.query.return_value = {"documents": [["blue", "green"]], "ids": [["a", "b"]]}
r.ollama.chat.return_value = {"message": {"content": "blue"}}
assert r.generate_answer("color?") == {"answer": "blue", "sources": ["a", "b"]}
r.collection.query.assert_called_once_with(query_texts=["color?"], n_results=2)
assert "blue\ngreen" in r.ollama.chat.call_args.kwargs["messages"][0]["content"]
p.PdfReader = MagicMock()
page = MagicMock()
page.extract_text.return_value = "a" * 501
p.PdfReader.return_value.pages = [page]
assert p.ingest_pdf("demo.pdf") == 2
assert p.collection.add.call_args.kwargs["ids"] == ["demo_chunk_1"]
```

**Observed result** · The offline assertions passed for chunk boundaries, IDs, retrieval count, prompt context and source forwarding. Real model quality, latency and end-to-end deployment remain unverified.

## Operating limits

Keep this prototype local and use trusted, non-sensitive documents. Uploads persist in backend/data, vectors persist in backend/chroma_db, and retrieved text is printed to logs. Scanned pages need OCR before ingestion. Before exposing the service, add access controls, upload validation and separate document collections for different users.
