import runpy
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

RAG = Path(__file__).resolve().parents[1] / 'rag'


@pytest.fixture
def store(monkeypatch):
    chroma = MagicMock()
    monkeypatch.setitem(sys.modules, 'chromadb', chroma)
    monkeypatch.setitem(sys.modules, 'ollama', MagicMock())
    return chroma.PersistentClient.return_value


@pytest.mark.parametrize('size,count', [(0, 0), (499, 1), (500, 2), (1000, 3)])
def test_page_chunks(store, monkeypatch, size, count):
    reader = MagicMock()
    page = MagicMock()
    page.extract_text.return_value = 'x' * size
    reader.PdfReader.return_value.pages = [page]
    monkeypatch.setitem(sys.modules, 'pypdf', reader)
    ingest = runpy.run_path(str(RAG / 'pdf_ingest.py'))['ingest_pdf']
    assert ingest('demo.pdf') == count
    calls = store.get_or_create_collection.return_value.add.call_args_list
    assert len(calls) == count
    chunks = [call.kwargs['documents'][0] for call in calls]
    # Ingestion appends a newline after each nonempty page.
    assert ''.join(chunks) == ('x' * size + '\n' if size else '')
    assert all(0 < len(chunk) <= 500 for chunk in chunks)
    assert [c.kwargs['ids'] for c in calls] == [[f'demo_chunk_{i}'] for i in range(count)]


def test_answer_preserves_source_ids(store):
    query = store.get_collection.return_value.query
    query.return_value = {'documents': [['blue', 'green']], 'ids': [['a', 'b']]}
    chat = sys.modules['ollama'].chat
    chat.return_value = {'message': {'content': 'blue'}}
    generate = runpy.run_path(str(RAG / 'rag_pipeline.py'))['generate_answer']
    assert generate('color?') == {'answer': 'blue', 'sources': ['a', 'b']}
    query.assert_called_once_with(query_texts=['color?'], n_results=2)
    prompt = chat.call_args.kwargs['messages'][0]['content']
    assert 'blue\ngreen' in prompt and 'color?' in prompt
