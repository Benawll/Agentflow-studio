"""Unit tests for Reciprocal Rank Fusion (RRF) domain service."""

from uuid import uuid4

import pytest

from agentflow.domain.entities import DocumentChunk
from agentflow.domain.services.rrf import reciprocal_rank_fusion


def _make_chunk(text: str) -> DocumentChunk:
    return DocumentChunk(document_id=uuid4(), content=text, chunk_index=0)


def test_rrf_combines_and_boosts_shared_chunks() -> None:
    c1 = _make_chunk("Hybrid RAG combines pgvector and full-text search.")
    c2 = _make_chunk("LangGraph orchestrates stateful agent workflows.")
    c3 = _make_chunk("Redis semantic cache reduces LLM latency.")

    vector_results = [(c1, 0.92), (c2, 0.85)]
    fts_results = [(c3, 0.80), (c1, 0.70)]

    fused = reciprocal_rank_fusion(vector_results, fts_results, k=60, top_k=3)

    assert len(fused) == 3
    # c1 appears in both lists so it must rank first
    assert fused[0][0].id == c1.id
    expected_c1_score = (1.0 / 61) + (1.0 / 62)
    assert fused[0][1] == pytest.approx(expected_c1_score, rel=1e-6)


def test_rrf_respects_top_k_and_handles_empty_inputs() -> None:
    c1 = _make_chunk("Chunk one")
    c2 = _make_chunk("Chunk two")

    assert reciprocal_rank_fusion([], [], k=60, top_k=5) == []

    fused = reciprocal_rank_fusion([(c1, 0.9), (c2, 0.8)], [], k=60, top_k=1)
    assert len(fused) == 1
    assert fused[0][0].id == c1.id


def test_rrf_rejects_invalid_parameters() -> None:
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([], [], k=0, top_k=5)
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([], [], k=60, top_k=0)
