"""Core immutable value objects for the AgentFlow domain."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from agentflow.domain.exceptions import DomainError


class SourceType(StrEnum):
    """Supported document source formats."""

    PDF = "pdf"
    MARKDOWN = "markdown"


class RunStatus(StrEnum):
    """Lifecycle states of an agent execution."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class TokenUsage:
    """Immutable token accounting for an LLM call or agent run."""

    prompt_tokens: int = 0
    completion_tokens: int = 0

    def __post_init__(self) -> None:
        if self.prompt_tokens < 0 or self.completion_tokens < 0:
            raise DomainError("Token counts cannot be negative.")

    @property
    def total_tokens(self) -> int:
        """Return total tokens consumed."""
        return self.prompt_tokens + self.completion_tokens

    def __add__(self, other: "TokenUsage") -> "TokenUsage":
        return TokenUsage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
        )


@dataclass(frozen=True, slots=True)
class Citation:
    """Mandatory source citation grounding an agent answer."""

    document_id: UUID
    chunk_id: UUID
    document_title: str
    excerpt: str
    score: float

    def __post_init__(self) -> None:
        if not self.document_title.strip():
            raise DomainError("Citation document_title cannot be empty.")
        if not self.excerpt.strip():
            raise DomainError("Citation excerpt cannot be empty.")
        if not (0.0 <= self.score <= 1.0):
            raise DomainError("Citation score must be between 0.0 and 1.0.")
