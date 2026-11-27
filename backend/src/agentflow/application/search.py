"""Hybrid RAG search use case."""

from agentflow.domain.entities import DocumentChunk, Query
from agentflow.domain.ports import DocumentStorePort, EmbeddingPort


class HybridSearchUseCase:
    """Embed a user query and run hybrid vector + full-text search."""

    def __init__(self, embedder: EmbeddingPort, store: DocumentStorePort) -> None:
        self._embedder = embedder
        self._store = store

    async def execute(self, query: Query) -> list[tuple[DocumentChunk, float]]:
        """Execute hybrid retrieval for the given Query."""
        query_embedding = await self._embedder.embed_text(query.text)
        return await self._store.hybrid_search(
            query_text=query.text,
            query_embedding=query_embedding,
            top_k=query.top_k,
        )
