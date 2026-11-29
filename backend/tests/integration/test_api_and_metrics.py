"""Integration tests for FastAPI endpoints (/ingest, /query, /query/stream, /metrics)."""

import json

from fastapi.testclient import TestClient

from agentflow.adapters.inbound.api.dependencies import build_default_container
from agentflow.adapters.inbound.api.main import create_app
from agentflow.application.agent_workflow import RunAgentUseCase
from agentflow.domain.ports import WebhookPort


class _FailingWebhookAdapter(WebhookPort):
    async def dispatch(
        self,
        event_type: str,
        payload: dict[str, object],
        idempotency_key: str,
    ) -> bool:
        return False


def test_ingest_markdown_and_query_rag_with_cache_hit_and_metrics() -> None:
    client = TestClient(create_app())

    ingest_resp = client.post(
        "/ingest",
        json={
            "title": "Architecture Guide",
            "source_type": "markdown",
            "content": (
                "# Hexagonal Architecture\n\n"
                "AgentFlow Studio uses LangGraph, FastAPI, and Hybrid RAG with pgvector."
            ),
        },
    )
    assert ingest_resp.status_code == 201
    ingest_data = ingest_resp.json()
    assert ingest_data["title"] == "Architecture Guide"
    assert ingest_data["chunk_count"] >= 1

    first_query = client.post(
        "/query",
        json={"text": "How does AgentFlow Studio use LangGraph?", "top_k": 3},
    )
    assert first_query.status_code == 200
    first_data = first_query.json()
    assert first_data["status"] == "completed"
    assert first_data["route"] == "rag"
    assert first_data["cache_hit"] is False
    assert len(first_data["citations"]) >= 1
    assert first_data["token_usage"]["total_tokens"] > 0

    second_query = client.post(
        "/query",
        json={"text": "How does AgentFlow Studio use LangGraph?", "top_k": 3},
    )
    assert second_query.status_code == 200
    second_data = second_query.json()
    assert second_data["status"] == "completed"
    assert second_data["cache_hit"] is True
    assert second_data["token_usage"]["total_tokens"] == 0

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    body = metrics_resp.text
    assert "agentflow_request_latency_seconds_bucket" in body
    assert "agentflow_cache_hits_total 1.0" in body
    assert "agentflow_cache_misses_total 1.0" in body
    assert 'agentflow_ingest_documents_total{source_type="markdown",status="success"} 1.0' in body
    assert "agentflow_tokens_total" in body
    assert "agentflow_estimated_cost_usd_total" in body


def test_ingest_file_upload_and_invalid_document_returns_400() -> None:
    client = TestClient(create_app())

    file_resp = client.post(
        "/ingest/file",
        files={
            "file": (
                "notes.md",
                b"# Notes\n\nHybrid search combines BM25 and vector.",
                "text/markdown",
            )
        },
        data={"title": "Notes MD"},
    )
    assert file_resp.status_code == 201
    assert file_resp.json()["title"] == "Notes MD"
    assert file_resp.json()["chunk_count"] >= 1

    bad_resp = client.post(
        "/ingest",
        json={"title": "Empty", "source_type": "markdown", "content": "   "},
    )
    assert bad_resp.status_code == 400


def test_query_stream_sse_emits_step_answer_and_done_events() -> None:
    client = TestClient(create_app())
    client.post(
        "/ingest",
        json={
            "title": "SSE Doc",
            "source_type": "markdown",
            "content": "FastAPI StreamingResponse supports Server-Sent Events (SSE) for AI traces.",
        },
    )

    events: list[tuple[str, dict[str, object]]] = []
    with client.stream(
        "POST",
        "/query/stream",
        json={"text": "How does SSE work in FastAPI?", "top_k": 2},
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")

        current_event = ""
        for line in response.iter_lines():
            if line.startswith("event: "):
                current_event = line.removeprefix("event: ").strip()
            elif line.startswith("data: "):
                payload = json.loads(line.removeprefix("data: ").strip())
                events.append((current_event, payload))

    event_names = [name for name, _ in events]
    assert "step" in event_names
    assert "answer" in event_names
    assert event_names[-1] == "done"
    done_payload = events[-1][1]
    assert done_payload["status"] == "completed"
    assert done_payload["route"] == "rag"


def test_webhook_route_success_and_failure_metrics() -> None:
    client = TestClient(create_app())
    ok_resp = client.post("/query", json={"text": "Trigger alert webhook for incident"})
    assert ok_resp.status_code == 200
    assert ok_resp.json()["route"] == "webhook"
    assert ok_resp.json()["status"] == "completed"

    failing_container = build_default_container()
    failing_container.agent_use_case = RunAgentUseCase(
        embedder=failing_container.agent_use_case._embedder,
        store=failing_container.agent_use_case._store,
        llm=failing_container.agent_use_case._llm,
        cache=failing_container.agent_use_case._cache,
        webhook=_FailingWebhookAdapter(),
    )
    fail_client = TestClient(create_app(container=failing_container))
    fail_resp = fail_client.post("/query", json={"text": "Trigger alert webhook for outage"})
    assert fail_resp.status_code == 200
    assert fail_resp.json()["route"] == "webhook"
    assert fail_resp.json()["status"] == "failed"

    metrics_body = fail_client.get("/metrics").text
    assert "agentflow_webhook_errors_total 1.0" in metrics_body


def test_query_validation_error_returns_422() -> None:
    client = TestClient(create_app())
    resp = client.post("/query", json={"text": "   ", "top_k": 5})
    assert resp.status_code == 422


def test_similar_and_accented_queries_hit_semantic_cache_and_metrics() -> None:
    client = TestClient(create_app())
    ingest_resp = client.post(
        "/ingest",
        json={
            "title": "Resume Guide",
            "source_type": "markdown",
            "content": "AgentFlow Studio provides semantic caching and hybrid retrieval.",
        },
    )
    assert ingest_resp.status_code == 201

    first = client.post("/query", json={"text": "What is AgentFlow Studio?", "top_k": 3})
    assert first.status_code == 200
    assert first.json()["cache_hit"] is False

    similar = client.post("/query", json={"text": "Explain AgentFlow Studio", "top_k": 3})
    assert similar.status_code == 200
    assert similar.json()["cache_hit"] is True

    metrics_body = client.get("/metrics").text
    assert "agentflow_cache_hits_total 1.0" in metrics_body
    assert "agentflow_cache_misses_total 1.0" in metrics_body
