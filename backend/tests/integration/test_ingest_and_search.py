"""Integration tests for document ingestion and hybrid RAG search."""

import pytest

from agentflow.adapters.outbound.embeddings.local_embedding import DeterministicEmbeddingAdapter
from agentflow.adapters.outbound.parsers.document_parser import PdfAndMarkdownParser
from agentflow.adapters.outbound.persistence.in_memory_store import InMemoryDocumentStore
from agentflow.application.ingest import IngestDocumentUseCase
from agentflow.application.search import HybridSearchUseCase
from agentflow.domain.entities import Query
from agentflow.domain.services.chunking import ChunkingConfig
from agentflow.domain.value_objects import SourceType


def _build_minimal_pdf(text: str) -> bytes:
    """Build a valid single-page PDF containing the given ASCII text."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        b"4 0 obj\n<< /Length "
        + str(len(stream)).encode()
        + b" >>\nstream\n"
        + stream
        + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    header = b"%PDF-1.4\n"
    offsets: list[int] = []
    body = bytearray()
    for obj in objects:
        offsets.append(len(header) + len(body))
        body.extend(obj)
    xref_pos = len(header) + len(body)
    xref = [f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()]
    for off in offsets:
        xref.append(f"{off:010d} 00000 n \n".encode())
    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
    ).encode()
    return header + bytes(body) + b"".join(xref) + trailer


@pytest.mark.asyncio
async def test_ingest_markdown_and_hybrid_search() -> None:
    parser = PdfAndMarkdownParser()
    embedder = DeterministicEmbeddingAdapter(dimensions=384)
    store = InMemoryDocumentStore()
    ingest = IngestDocumentUseCase(
        parser=parser,
        embedder=embedder,
        store=store,
        chunking_config=ChunkingConfig(chunk_size=180, chunk_overlap=30, min_chunk_size=10),
    )
    search = HybridSearchUseCase(embedder=embedder, store=store)

    md_content = (
        "# AgentFlow RAG\n\n"
        "AgentFlow uses PostgreSQL pgvector and tsvector full-text search merged with RRF.\n\n"
        "# Redis Cache\n\n"
        "Redis provides semantic caching and webhook idempotency keys."
    )
    doc = await ingest.execute(
        title="Architecture Guide",
        source_type=SourceType.MARKDOWN,
        raw_content=md_content,
    )

    assert len(doc.chunks) >= 2
    assert all(chunk.embedding is not None and len(chunk.embedding) == 384 for chunk in doc.chunks)

    stored = await store.get_document(doc.id)
    assert stored is not None
    assert stored.title == "Architecture Guide"

    results = await search.execute(Query(text="pgvector tsvector RRF", top_k=2))
    assert len(results) >= 1
    top_chunk, top_score = results[0]
    assert "pgvector" in top_chunk.content
    assert top_score > 0.0


@pytest.mark.asyncio
async def test_ingest_pdf_bytes_extracts_text_and_indexes() -> None:
    parser = PdfAndMarkdownParser()
    embedder = DeterministicEmbeddingAdapter(dimensions=384)
    store = InMemoryDocumentStore()
    ingest = IngestDocumentUseCase(parser=parser, embedder=embedder, store=store)
    search = HybridSearchUseCase(embedder=embedder, store=store)

    pdf_bytes = _build_minimal_pdf("Hexagonal architecture isolates domain logic from FastAPI.")
    doc = await ingest.execute(
        title="Hexagonal Spec",
        source_type=SourceType.PDF,
        raw_content=pdf_bytes,
    )

    assert len(doc.chunks) == 1
    assert "Hexagonal architecture" in doc.chunks[0].content

    results = await search.execute(Query(text="Hexagonal architecture FastAPI", top_k=3))
    assert len(results) == 1
    assert results[0][0].document_id == doc.id
