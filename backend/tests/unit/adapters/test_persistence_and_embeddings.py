"""Unit tests for outbound persistence, parser, and embedding adapters."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import httpx
import pytest

from agentflow.adapters.outbound.embeddings.local_embedding import (
    DeterministicEmbeddingAdapter,
    OllamaEmbeddingAdapter,
    SentenceTransformerEmbeddingAdapter,
)
from agentflow.adapters.outbound.parsers.document_parser import PdfAndMarkdownParser
from agentflow.adapters.outbound.persistence.models import DocumentChunkModel, DocumentModel
from agentflow.adapters.outbound.persistence.postgres_store import PostgresDocumentStore
from agentflow.domain.entities import Document
from agentflow.domain.exceptions import InvalidDocumentError
from agentflow.domain.value_objects import SourceType


@pytest.mark.asyncio
async def test_parser_rejects_empty_inputs() -> None:
    parser = PdfAndMarkdownParser()
    with pytest.raises(InvalidDocumentError):
        await parser.extract_text("   ", SourceType.MARKDOWN)
    with pytest.raises(InvalidDocumentError):
        await parser.extract_text(b"", SourceType.PDF)


@pytest.mark.asyncio
async def test_deterministic_embedding_handles_empty_text() -> None:
    embedder = DeterministicEmbeddingAdapter(dimensions=16)
    vec = await embedder.embed_text("   ")
    assert len(vec) == 16
    assert all(v == 0.0 for v in vec)


@pytest.mark.asyncio
async def test_ollama_embedding_adapter_calls_api(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/embeddings"
        return httpx.Response(200, json={"embedding": [0.1, 0.2, 0.3]})

    transport = httpx.MockTransport(handler)
    original_client = httpx.AsyncClient

    def mock_client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)

    adapter = OllamaEmbeddingAdapter(model="nomic-embed-text", base_url="http://localhost:11434")
    vectors = await adapter.embed_batch(["hello world"])
    assert vectors == [(0.1, 0.2, 0.3)]


def test_sentence_transformer_raises_when_missing() -> None:
    with pytest.raises(RuntimeError, match="sentence-transformers is not installed"):
        SentenceTransformerEmbeddingAdapter()


@pytest.mark.asyncio
async def test_postgres_store_save_get_and_hybrid_search(monkeypatch: pytest.MonkeyPatch) -> None:
    doc = Document(title="Spec", source_type=SourceType.MARKDOWN, content="Hello pgvector world")
    chunk = doc.add_chunk("Hello pgvector world", embedding=(0.5, 0.5))

    fake_conn = AsyncMock()
    fake_engine = MagicMock()

    @asynccontextmanager
    async def fake_begin() -> AsyncIterator[AsyncMock]:
        yield fake_conn

    fake_engine.begin = fake_begin

    store = PostgresDocumentStore(fake_engine)
    await store.init_schema()
    assert fake_conn.execute.await_count == 1
    assert fake_conn.run_sync.await_count == 1

    # Mock session for save_document, get_document, and hybrid_search
    doc_model = DocumentModel(
        id=doc.id,
        title=doc.title,
        source_type=doc.source_type.value,
        content=doc.content,
        created_at=doc.created_at,
        chunks=[
            DocumentChunkModel(
                id=chunk.id,
                document_id=doc.id,
                chunk_index=0,
                content=chunk.content,
                embedding=list(chunk.embedding or ()),
            )
        ],
    )

    fake_session = AsyncMock()
    fake_session.begin = MagicMock(
        return_value=AsyncMock(__aenter__=AsyncMock(), __aexit__=AsyncMock())
    )

    get_result = MagicMock()
    get_result.scalar_one_or_none.return_value = doc_model

    missing_result = MagicMock()
    missing_result.scalar_one_or_none.return_value = None

    vec_result = MagicMock()
    vec_result.all.return_value = [(doc_model.chunks[0], 0.91)]

    fts_result = MagicMock()
    fts_result.all.return_value = [(doc_model.chunks[0], 0.77)]

    fake_session.execute = AsyncMock(
        side_effect=[get_result, missing_result, vec_result, fts_result]
    )

    @asynccontextmanager
    async def fake_session_factory() -> AsyncIterator[AsyncMock]:
        yield fake_session

    store._session_factory = fake_session_factory  # type: ignore[assignment]

    await store.save_document(doc)
    assert fake_session.merge.await_count == 1

    fetched = await store.get_document(doc.id)
    assert fetched is not None
    assert fetched.id == doc.id
    assert len(fetched.chunks) == 1

    assert await store.get_document(uuid4()) is None

    results = await store.hybrid_search("pgvector", (0.5, 0.5), top_k=2)
    assert len(results) == 1
    assert results[0][0].id == chunk.id
    assert results[0][1] > 0.0
