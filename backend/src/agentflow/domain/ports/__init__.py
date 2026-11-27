"""Hexagonal ports (abstract interfaces) owned by the domain layer."""

from typing import Any, Protocol
from uuid import UUID

from agentflow.domain.entities import Document, DocumentChunk
from agentflow.domain.value_objects import SourceType, TokenUsage


class DocumentParserPort(Protocol):
    """Port for extracting plain text from raw PDF or Markdown payloads."""

    async def extract_text(self, raw_content: bytes | str, source_type: SourceType) -> str:
        """Extract normalized text from raw document bytes or string."""
        ...


class EmbeddingPort(Protocol):
    """Port for computing dense vector embeddings."""

    async def embed_text(self, text: str) -> tuple[float, ...]:
        """Compute embedding vector for a single text."""
        ...

    async def embed_batch(self, texts: list[str]) -> list[tuple[float, ...]]:
        """Compute embedding vectors for a batch of texts."""
        ...


class LLMPort(Protocol):
    """Port for pluggable LLM generation (Gemini, Ollama, MockLLM)."""

    async def generate(self, prompt: str, system_prompt: str = "") -> tuple[str, TokenUsage]:
        """Generate a completion and return the text plus token usage."""
        ...


class DocumentStorePort(Protocol):
    """Port for persisting documents and performing hybrid retrieval."""

    async def save_document(self, document: Document) -> None:
        """Persist a document and its chunks."""
        ...

    async def hybrid_search(
        self,
        query_text: str,
        query_embedding: tuple[float, ...],
        top_k: int = 5,
    ) -> list[tuple[DocumentChunk, float]]:
        """Run hybrid vector + FTS search merged via Reciprocal Rank Fusion."""
        ...

    async def get_document(self, document_id: UUID) -> Document | None:
        """Fetch a document by its ID."""
        ...


class SemanticCachePort(Protocol):
    """Port for Redis-backed semantic caching."""

    async def get_cached_answer(
        self,
        query_embedding: tuple[float, ...],
    ) -> str | None:
        """Return cached answer if a semantically similar query exists."""
        ...

    async def store_answer(
        self,
        query_text: str,
        query_embedding: tuple[float, ...],
        answer: str,
    ) -> None:
        """Cache an answer keyed by its semantic embedding."""
        ...


class WebhookPort(Protocol):
    """Port for dispatching idempotent SaaS webhooks with retry/DLQ."""

    async def dispatch(
        self,
        event_type: str,
        payload: dict[str, Any],
        idempotency_key: str,
    ) -> bool:
        """Dispatch a webhook event and return True if delivered."""
        ...
