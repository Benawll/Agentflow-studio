"""Query domain entity."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from agentflow.domain.exceptions import InvalidQueryError


@dataclass(frozen=True, slots=True)
class Query:
    """Represents a user question or command submitted to the agent."""

    text: str
    id: UUID = field(default_factory=uuid4)
    top_k: int = 5
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if not self.text.strip():
            raise InvalidQueryError("Query text cannot be empty.")
        if self.top_k < 1 or self.top_k > 50:
            raise InvalidQueryError("top_k must be between 1 and 50.")
