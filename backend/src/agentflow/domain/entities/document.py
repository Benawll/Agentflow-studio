"""Document and DocumentChunk domain entities."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from agentflow.domain.exceptions import InvalidDocumentError
from agentflow.domain.value_objects import SourceType


@dataclass(frozen=True, slots=True)
class DocumentChunk:
    """A single indexed text chunk belonging to a Document."""

    document_id: UUID
    content: str
    chunk_index: int
    id: UUID = field(default_factory=uuid4)
    embedding: tuple[float, ...] | None = None

    def __post_init__(self) -> None:
        if not self.content.strip():
            raise InvalidDocumentError("Chunk content cannot be empty.")
        if self.chunk_index < 0:
            raise InvalidDocumentError("Chunk index cannot be negative.")


@dataclass(slots=True)
class Document:
    """Aggregate root representing an ingested knowledge document."""

    title: str
    source_type: SourceType
    content: str
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    chunks: list[DocumentChunk] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.title.strip():
            raise InvalidDocumentError("Document title cannot be empty.")
        if not self.content.strip():
            raise InvalidDocumentError("Document content cannot be empty.")

    def add_chunk(self, content: str, embedding: tuple[float, ...] | None = None) -> DocumentChunk:
        """Create and attach the next sequential chunk to this document."""
        chunk = DocumentChunk(
            document_id=self.id,
            content=content,
            chunk_index=len(self.chunks),
            embedding=embedding,
        )
        self.chunks.append(chunk)
        return chunk
