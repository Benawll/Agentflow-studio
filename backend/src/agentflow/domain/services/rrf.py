"""Reciprocal Rank Fusion (RRF) for combining vector and full-text search results."""

from uuid import UUID

from agentflow.domain.entities import DocumentChunk


def reciprocal_rank_fusion(
    vector_results: list[tuple[DocumentChunk, float]],
    fts_results: list[tuple[DocumentChunk, float]],
    k: int = 60,
    top_k: int = 5,
) -> list[tuple[DocumentChunk, float]]:
    """Fuse ranked lists using Reciprocal Rank Fusion: score = sum(1 / (k + rank))."""
    if k <= 0:
        raise ValueError("RRF smoothing constant k must be positive.")
    if top_k <= 0:
        raise ValueError("top_k must be positive.")

    scores: dict[UUID, float] = {}
    chunks_by_id: dict[UUID, DocumentChunk] = {}

    for ranked_list in (vector_results, fts_results):
        for rank, (chunk, _) in enumerate(ranked_list, start=1):
            chunks_by_id[chunk.id] = chunk
            scores[chunk.id] = scores.get(chunk.id, 0.0) + (1.0 / (k + rank))

    ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:top_k]
    return [(chunks_by_id[chunk_id], score) for chunk_id, score in ordered]
