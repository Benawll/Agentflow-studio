"""Unit tests for AgentRun aggregate root and invariants."""

from uuid import uuid4

import pytest

from agentflow.domain.entities import AgentRoute, AgentRun, TraceStep
from agentflow.domain.exceptions import (
    CitationRequiredError,
    InvalidAgentRunTransitionError,
)
from agentflow.domain.value_objects import Citation, RunStatus, TokenUsage


def test_agent_run_happy_path_rag_with_citations() -> None:
    run = AgentRun(query_id=uuid4())
    assert run.status == RunStatus.PENDING

    run.start(AgentRoute.RAG)
    assert run.status == RunStatus.RUNNING
    assert run.route == AgentRoute.RAG

    run.record_step(
        TraceStep(
            node_name="router",
            latency_ms=12.5,
            detail="Routed to hybrid_rag",
            token_usage=TokenUsage(prompt_tokens=50, completion_tokens=10),
        )
    )
    run.record_step(
        TraceStep(
            node_name="hybrid_rag",
            latency_ms=84.0,
            detail="Synthesized answer with 1 citation",
            token_usage=TokenUsage(prompt_tokens=200, completion_tokens=40),
        )
    )

    citation = Citation(
        document_id=uuid4(),
        chunk_id=uuid4(),
        document_title="Spec",
        excerpt="RRF merges dense and sparse rankings.",
        score=0.92,
    )
    run.complete(answer="RRF merges dense and sparse rankings [1].", citations=[citation])

    assert run.status == RunStatus.COMPLETED
    assert run.completed_at is not None
    assert run.token_usage.prompt_tokens == 250
    assert run.token_usage.completion_tokens == 50
    assert run.token_usage.total_tokens == 300
    assert len(run.trace) == 2
    assert len(run.citations) == 1


def test_rag_run_cannot_complete_without_citations() -> None:
    run = AgentRun(query_id=uuid4())
    run.start(AgentRoute.RAG)

    with pytest.raises(CitationRequiredError, match="citation"):
        run.complete(answer="Unsupported claim", citations=[])


def test_webhook_run_can_complete_without_citations() -> None:
    run = AgentRun(query_id=uuid4())
    run.start(AgentRoute.WEBHOOK)
    run.complete(answer="Ticket #123 created via webhook.")

    assert run.status == RunStatus.COMPLETED
    assert run.citations == []


def test_cannot_start_already_running_agent_run() -> None:
    run = AgentRun(query_id=uuid4())
    run.start(AgentRoute.RAG)

    with pytest.raises(InvalidAgentRunTransitionError):
        run.start(AgentRoute.WEBHOOK)


def test_fail_transitions_run_to_failed() -> None:
    run = AgentRun(query_id=uuid4())
    run.start(AgentRoute.WEBHOOK)
    run.fail("Redis connection timeout")

    assert run.status == RunStatus.FAILED
    assert run.error_message == "Redis connection timeout"
    assert run.completed_at is not None

    with pytest.raises(InvalidAgentRunTransitionError):
        run.fail("Double failure")
