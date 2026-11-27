"""Unit tests for semantic chunking domain service."""

import pytest

from agentflow.domain.exceptions import InvalidDocumentError
from agentflow.domain.services.chunking import ChunkingConfig, chunk_text
from agentflow.domain.value_objects import SourceType


def test_chunking_config_validation() -> None:
    with pytest.raises(InvalidDocumentError):
        ChunkingConfig(chunk_size=0)
    with pytest.raises(InvalidDocumentError):
        ChunkingConfig(chunk_size=100, chunk_overlap=100)
    with pytest.raises(InvalidDocumentError):
        ChunkingConfig(chunk_size=100, chunk_overlap=-1)


def test_chunk_markdown_preserves_heading_sections() -> None:
    md = (
        "# Introduction\n\n"
        "AgentFlow Studio is an AI-native platform.\n\n"
        "## Architecture\n\n"
        "It uses Hexagonal Architecture with strict domain boundaries.\n\n"
        "## Observability\n\n"
        "Prometheus and Grafana track latency and token usage."
    )
    config = ChunkingConfig(chunk_size=120, chunk_overlap=20, min_chunk_size=10)
    chunks = chunk_text(md, SourceType.MARKDOWN, config)

    assert len(chunks) >= 3
    assert any("# Introduction" in c for c in chunks)
    assert any("## Architecture" in c for c in chunks)
    assert any("## Observability" in c for c in chunks)
    assert all(c.strip() for c in chunks)


def test_chunk_pdf_text_splits_with_overlap() -> None:
    sentences = [
        f"Sentence number {i} discusses hybrid retrieval and vector search." for i in range(12)
    ]
    text = " ".join(sentences)
    config = ChunkingConfig(chunk_size=160, chunk_overlap=40, min_chunk_size=10)

    chunks = chunk_text(text, SourceType.PDF, config)

    assert len(chunks) > 1
    # Verify consecutive chunks share overlapping context
    assert any(word in chunks[1] for word in chunks[0].split()[-5:])


def test_chunk_empty_text_raises() -> None:
    with pytest.raises(InvalidDocumentError):
        chunk_text("   \n\t ", SourceType.MARKDOWN)
