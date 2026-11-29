"""FastAPI application entrypoint."""

import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from agentflow.adapters.inbound.api.dependencies import AppContainer, build_default_container
from agentflow.application.health import get_health_status
from agentflow.domain.entities import AgentRun, Query
from agentflow.domain.exceptions import InvalidDocumentError, InvalidQueryError
from agentflow.domain.value_objects import SourceType


class HealthResponse(BaseModel):
    """HTTP response schema for /health."""

    status: str
    service: str
    version: str


class IngestRequest(BaseModel):
    """JSON payload for /ingest."""

    title: str = Field(..., min_length=1, max_length=255)
    source_type: SourceType = SourceType.MARKDOWN
    content: str = Field(..., min_length=1)


class IngestResponse(BaseModel):
    """HTTP response schema for /ingest."""

    document_id: UUID
    title: str
    source_type: SourceType
    chunk_count: int


class QueryRequest(BaseModel):
    """JSON payload for /query and /query/stream."""

    text: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=50)


class CitationSchema(BaseModel):
    """Serialized source citation."""

    document_id: UUID
    chunk_id: UUID
    document_title: str
    excerpt: str
    score: float


class TokenUsageSchema(BaseModel):
    """Serialized token usage."""

    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class TraceStepSchema(BaseModel):
    """Serialized LangGraph execution step."""

    node_name: str
    latency_ms: float
    detail: str
    token_usage: TokenUsageSchema


class QueryResponse(BaseModel):
    """HTTP response schema for /query."""

    run_id: UUID
    query_id: UUID
    status: str
    route: str | None
    answer: str | None
    cache_hit: bool
    citations: list[CitationSchema]
    trace: list[TraceStepSchema]
    token_usage: TokenUsageSchema
    error_message: str | None = None


def _run_to_response(run: AgentRun) -> QueryResponse:
    return QueryResponse(
        run_id=run.id,
        query_id=run.query_id,
        status=run.status.value,
        route=run.route.value if run.route is not None else None,
        answer=run.answer,
        cache_hit=run.cache_hit,
        citations=[
            CitationSchema(
                document_id=c.document_id,
                chunk_id=c.chunk_id,
                document_title=c.document_title,
                excerpt=c.excerpt,
                score=c.score,
            )
            for c in run.citations
        ],
        trace=[
            TraceStepSchema(
                node_name=step.node_name,
                latency_ms=step.latency_ms,
                detail=step.detail,
                token_usage=TokenUsageSchema(
                    prompt_tokens=step.token_usage.prompt_tokens,
                    completion_tokens=step.token_usage.completion_tokens,
                    total_tokens=step.token_usage.total_tokens,
                ),
            )
            for step in run.trace
        ],
        token_usage=TokenUsageSchema(
            prompt_tokens=run.token_usage.prompt_tokens,
            completion_tokens=run.token_usage.completion_tokens,
            total_tokens=run.token_usage.total_tokens,
        ),
        error_message=run.error_message,
    )


def _format_sse(event: str, data: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def create_app(container: AppContainer | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    resolved_container = container or build_default_container()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if resolved_container.postgres_store is not None:
            await resolved_container.postgres_store.init_schema()
        try:
            yield
        finally:
            if resolved_container.redis_client is not None:
                await resolved_container.redis_client.aclose()
            if resolved_container.db_engine is not None:
                await resolved_container.db_engine.dispose()

    app = FastAPI(
        title="AgentFlow Studio API",
        version="0.1.0",
        description="Hybrid RAG & Agentic LLMOps platform",
        lifespan=lifespan,
    )
    app.state.container = resolved_container

    @app.get("/health", response_model=HealthResponse, tags=["system"])
    async def health_check() -> HealthResponse:
        health = get_health_status()
        return HealthResponse(
            status=health.status,
            service=health.service,
            version=health.version,
        )

    @app.get("/metrics", tags=["observability"])
    async def prometheus_metrics() -> Response:
        payload = generate_latest(resolved_container.metrics.registry)
        return Response(content=payload, media_type=CONTENT_TYPE_LATEST)

    @app.post(
        "/ingest",
        response_model=IngestResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["rag"],
    )
    async def ingest_document(request: IngestRequest) -> IngestResponse:
        try:
            document = await resolved_container.ingest_use_case.execute(
                title=request.title,
                source_type=request.source_type,
                raw_content=request.content,
            )
        except InvalidDocumentError as exc:
            resolved_container.metrics.record_ingest(
                request.source_type.value,
                chunk_count=0,
                success=False,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        resolved_container.metrics.record_ingest(
            request.source_type.value,
            chunk_count=len(document.chunks),
            success=True,
        )
        return IngestResponse(
            document_id=document.id,
            title=document.title,
            source_type=document.source_type,
            chunk_count=len(document.chunks),
        )

    @app.post(
        "/ingest/file",
        response_model=IngestResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["rag"],
    )
    async def ingest_file(
        file: Annotated[UploadFile, File(...)],
        title: Annotated[str | None, Form()] = None,
        source_type: Annotated[SourceType | None, Form()] = None,
    ) -> IngestResponse:
        filename = file.filename or "uploaded-document"
        resolved_title = title or filename
        resolved_source = source_type or (
            SourceType.PDF if filename.lower().endswith(".pdf") else SourceType.MARKDOWN
        )
        raw_bytes = await file.read()

        try:
            document = await resolved_container.ingest_use_case.execute(
                title=resolved_title,
                source_type=resolved_source,
                raw_content=raw_bytes,
            )
        except InvalidDocumentError as exc:
            resolved_container.metrics.record_ingest(
                resolved_source.value,
                chunk_count=0,
                success=False,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        resolved_container.metrics.record_ingest(
            resolved_source.value,
            chunk_count=len(document.chunks),
            success=True,
        )
        return IngestResponse(
            document_id=document.id,
            title=document.title,
            source_type=document.source_type,
            chunk_count=len(document.chunks),
        )

    @app.post("/query", response_model=QueryResponse, tags=["agent"])
    async def run_query(request: QueryRequest) -> QueryResponse:
        try:
            query = Query(text=request.text, top_k=request.top_k)
        except InvalidQueryError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc

        t0 = time.perf_counter()
        run = await resolved_container.agent_use_case.execute(query)
        duration = time.perf_counter() - t0
        resolved_container.metrics.record_agent_run("/query", run, duration)
        return _run_to_response(run)

    @app.post("/query/stream", tags=["agent"])
    async def stream_query(request: QueryRequest) -> StreamingResponse:
        try:
            query = Query(text=request.text, top_k=request.top_k)
        except InvalidQueryError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc

        async def event_stream() -> AsyncIterator[str]:
            t0 = time.perf_counter()
            try:
                run = await resolved_container.agent_use_case.execute(query)
            except Exception as exc:
                yield _format_sse(
                    "done",
                    {
                        "run_id": "",
                        "query_id": str(query.id),
                        "status": "failed",
                        "route": "rag",
                        "token_usage": {
                            "prompt_tokens": 0,
                            "completion_tokens": 0,
                            "total_tokens": 0,
                        },
                        "error_message": str(exc),
                    },
                )
                return

            duration = time.perf_counter() - t0
            resolved_container.metrics.record_agent_run("/query/stream", run, duration)

            payload = _run_to_response(run)
            for step in payload.trace:
                yield _format_sse("step", step.model_dump(mode="json"))

            yield _format_sse(
                "answer",
                {
                    "answer": payload.answer,
                    "citations": [c.model_dump(mode="json") for c in payload.citations],
                    "cache_hit": payload.cache_hit,
                },
            )
            yield _format_sse(
                "done",
                {
                    "run_id": str(payload.run_id),
                    "query_id": str(payload.query_id),
                    "status": payload.status,
                    "route": payload.route,
                    "token_usage": payload.token_usage.model_dump(mode="json"),
                    "error_message": payload.error_message,
                },
            )

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    return app


app = create_app()
