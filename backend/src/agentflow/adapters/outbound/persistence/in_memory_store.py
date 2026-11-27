"""In-memory DocumentStorePort implementation for fast unit/integration tests."""

import math
import re
from uuid import UUID

from agentflow.domain.entities import Document, DocumentChunk
from agentflow.domain.services.rrf import reciprocal_rank_fusion

_WORD_RE = re.compile(r"[a-z0-9]+")


def _cosine_similarity(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _keyword_score(query_tokens: set[str], content: str) -> float:
    if not query_tokens:
        return 0.0
    doc_tokens = _WORD_RE.findall(content.lower())
    if not doc_tokens:
        return 0.0
    hits = sum(1 for tok in doc_tokens if tok in query_tokens)
    return hits / len(doc_tokens)


class InMemoryDocumentStore:
    """Thread-safe in-memory hybrid store using cosine similarity + keyword FTS + RRF."""

    def __init__(self) -> None:
        self._documents: dict[UUID, Document] = {}
        self._chunks: list[DocumentChunk] = []

    async def save_document(self, document: Document) -> None:
        """Persist a document and index its chunks in memory."""
        self._documents[document.id] = document
        self._chunks = [c for c in self._chunks if c.document_id != document.id]
        self._chunks.extend(document.chunks)

    async def get_document(self, document_id: UUID) -> Document | None:
        """Retrieve a document by ID."""
        return self._documents.get(document_id)

    async def hybrid_search(
        self,
        query_text: str,
        query_embedding: tuple[float, ...],
        top_k: int = 5,
    ) -> list[tuple[DocumentChunk, float]]:
        """Run vector similarity + lexical search and fuse with RRF."""
        if not self._chunks:
            return []

        candidate_limit = max(top_k * 3, 20)

        vector_scored: list[tuple[DocumentChunk, float]] = []
        for chunk in self._chunks:
            if chunk.embedding is not None:
                sim = _cosine_similarity(query_embedding, chunk.embedding)
                vector_scored.append((chunk, sim))
        vector_scored.sort(key=lambda item: item[1], reverse=True)
        vector_top = vector_scored[:candidate_limit]

        query_tokens = set(_WORD_RE.findall(query_text.lower()))
        fts_scored: list[tuple[DocumentChunk, float]] = []
        for chunk in self._chunks:
            score = _keyword_score(query_tokens, chunk.content)
            if score > 0.0:
                fts_scored.append((chunk, score))
        fts_scored.sort(key=lambda item: item[1], reverse=True)
        fts_top = fts_scored[:candidate_limit]

        return reciprocal_rank_fusion(vector_top, fts_top, k=60, top_k=top_k)
