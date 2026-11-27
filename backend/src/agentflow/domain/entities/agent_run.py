"""AgentRun aggregate root and execution trace entities."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from agentflow.domain.exceptions import (
    CitationRequiredError,
    InvalidAgentRunTransitionError,
)
from agentflow.domain.value_objects import Citation, RunStatus, TokenUsage


class AgentRoute(StrEnum):
    """Routing decision made by the LangGraph router node."""

    RAG = "rag"
    WEBHOOK = "webhook"


@dataclass(frozen=True, slots=True)
class TraceStep:
    """Single node execution step recorded during an AgentRun."""

    node_name: str
    latency_ms: float
    detail: str = ""
    token_usage: TokenUsage = field(default_factory=TokenUsage)


@dataclass(slots=True)
class AgentRun:
    """Aggregate root tracking the full lifecycle and trace of an agent execution."""

    query_id: UUID
    id: UUID = field(default_factory=uuid4)
    status: RunStatus = RunStatus.PENDING
    route: AgentRoute | None = None
    answer: str | None = None
    citations: list[Citation] = field(default_factory=list)
    trace: list[TraceStep] = field(default_factory=list)
    token_usage: TokenUsage = field(default_factory=TokenUsage)
    cache_hit: bool = False
    error_message: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None

    def start(self, route: AgentRoute) -> None:
        """Transition run from PENDING to RUNNING with the selected route."""
        if self.status != RunStatus.PENDING:
            raise InvalidAgentRunTransitionError(
                f"Cannot start run from status {self.status.value}."
            )
        self.status = RunStatus.RUNNING
        self.route = route

    def record_step(self, step: TraceStep) -> None:
        """Append a node trace step and accumulate token usage."""
        if self.status != RunStatus.RUNNING:
            raise InvalidAgentRunTransitionError(
                f"Cannot record step when status is {self.status.value}."
            )
        self.trace.append(step)
        self.token_usage = self.token_usage + step.token_usage

    def complete(
        self,
        answer: str,
        citations: list[Citation] | None = None,
        *,
        cache_hit: bool = False,
    ) -> None:
        """Finalize a running execution, enforcing mandatory citations for RAG routes."""
        if self.status != RunStatus.RUNNING:
            raise InvalidAgentRunTransitionError(
                f"Cannot complete run from status {self.status.value}."
            )
        resolved_citations = citations or []
        if self.route == AgentRoute.RAG and not resolved_citations:
            raise CitationRequiredError("RAG agent runs must include at least one source citation.")
        self.answer = answer
        self.citations = resolved_citations
        self.cache_hit = cache_hit
        self.status = RunStatus.COMPLETED
        self.completed_at = datetime.now(UTC)

    def fail(self, error_message: str) -> None:
        """Mark a pending or running execution as failed."""
        if self.status in (RunStatus.COMPLETED, RunStatus.FAILED):
            raise InvalidAgentRunTransitionError(
                f"Cannot fail run from terminal status {self.status.value}."
            )
        self.error_message = error_message
        self.status = RunStatus.FAILED
        self.completed_at = datetime.now(UTC)
