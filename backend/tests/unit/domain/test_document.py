"""Unit tests for Document and DocumentChunk domain entities."""

import pytest

from agentflow.domain.entities import Document
from agentflow.domain.exceptions import InvalidDocumentError
from agentflow.domain.value_objects import SourceType


def test_document_creation_and_sequential_chunks() -> None:
    doc = Document(
        title="Architecture Guide",
        source_type=SourceType.MARKDOWN,
        content="# Intro\nHexagonal architecture separates domain from adapters.",
    )

    chunk_0 = doc.add_chunk("Hexagonal architecture separates domain from adapters.")
    chunk_1 = doc.add_chunk("Ports define contracts owned by the domain.")

    assert len(doc.chunks) == 2
    assert chunk_0.chunk_index == 0
    assert chunk_1.chunk_index == 1
    assert chunk_0.document_id == doc.id
    assert chunk_1.document_id == doc.id


@pytest.mark.parametrize("bad_title", ["", "   "])
def test_document_rejects_empty_title(bad_title: str) -> None:
    with pytest.raises(InvalidDocumentError, match="title"):
        Document(title=bad_title, source_type=SourceType.PDF, content="Valid content")


@pytest.mark.parametrize("bad_content", ["", "   \n  "])
def test_document_rejects_empty_content(bad_content: str) -> None:
    with pytest.raises(InvalidDocumentError, match="content"):
        Document(title="Valid Title", source_type=SourceType.PDF, content=bad_content)


def test_document_rejects_empty_chunk() -> None:
    doc = Document(title="Doc", source_type=SourceType.MARKDOWN, content="Some text")
    with pytest.raises(InvalidDocumentError, match="Chunk content"):
        doc.add_chunk("   ")
