"""Integration tests for the 3-node LangGraph agentic workflow."""

import fakeredis.aioredis

from agentflow.adapters.outbound.cache import RedisSemanticCacheAdapter
from agentflow.adapters.outbound.embeddings.local_embedding import DeterministicEmbeddingAdapter
from agentflow.adapters.outbound.llm import MockLLMAdapter
from agentflow.adapters.outbound.parsers.document_parser import PdfAndMarkdownParser
from agentflow.adapters.outbound.persistence.in_memory_store import InMemoryDocumentStore
from agentflow.adapters.outbound.webhooks import InMemoryWebhookAdapter
from agentflow.application.agent_workflow import RunAgentUseCase
from agentflow.application.ingest import IngestDocumentUseCase
from agentflow.domain.entities import AgentRoute, Query
from agentflow.domain.value_objects import RunStatus, SourceType


async def _build_use_case(
    *,
    webhook_fail: bool = False,
    seed_docs: bool = True,
) -> tuple[RunAgentUseCase, InMemoryWebhookAdapter, fakeredis.aioredis.FakeRedis]:
    embedder = DeterministicEmbeddingAdapter(dimensions=128)
    store = InMemoryDocumentStore()
    if seed_docs:
        ingest = IngestDocumentUseCase(
            parser=PdfAndMarkdownParser(),
            embedder=embedder,
            store=store,
        )
        await ingest.execute(
            title="Architecture Guide",
            source_type=SourceType.MARKDOWN,
            raw_content=(
                "# AgentFlow Architecture\n\n"
                "AgentFlow Studio uses Hexagonal Architecture with PostgreSQL pgvector "
                "and Reciprocal Rank Fusion for hybrid retrieval."
            ),
        )
    redis = fakeredis.aioredis.FakeRedis()
    cache = RedisSemanticCacheAdapter(redis, similarity_threshold=0.92)
    webhook = InMemoryWebhookAdapter(should_fail=webhook_fail)
    use_case = RunAgentUseCase(
        embedder=embedder,
        store=store,
        llm=MockLLMAdapter(),
        cache=cache,
        webhook=webhook,
    )
    return use_case, webhook, redis


async def test_rag_workflow_returns_grounded_citations_and_caches() -> None:
    use_case, _, redis = await _build_use_case()
    try:
        run1 = await use_case.execute(Query(text="How does AgentFlow perform hybrid retrieval?"))
        assert run1.status == RunStatus.COMPLETED
        assert run1.route == AgentRoute.RAG
        assert run1.cache_hit is False
        assert run1.answer is not None
        assert len(run1.citations) >= 1
        assert run1.citations[0].document_title == "Architecture Guide"
        assert run1.token_usage.total_tokens > 0
        assert [step.node_name for step in run1.trace] == ["router", "hybrid_rag"]

        # Second identical/equivalent query hits semantic cache and skips LLM tokens
        run2 = await use_case.execute(Query(text="How does AgentFlow perform hybrid retrieval?"))
        assert run2.status == RunStatus.COMPLETED
        assert run2.route == AgentRoute.RAG
        assert run2.cache_hit is True
        assert run2.answer == run1.answer
        assert len(run2.citations) >= 1
        assert run2.token_usage.total_tokens == 0
    finally:
        await redis.aclose()


async def test_rag_workflow_fails_when_no_citations_available() -> None:
    use_case, _, redis = await _build_use_case(seed_docs=False)
    try:
        run = await use_case.execute(Query(text="What is the SLA policy?"))
        assert run.status == RunStatus.FAILED
        assert run.route == AgentRoute.RAG
        assert run.error_message is not None
        assert "citation required" in run.error_message.lower()
    finally:
        await redis.aclose()


async def test_webhook_workflow_dispatches_idempotently_and_handles_failure() -> None:
    use_case, webhook, redis = await _build_use_case()
    try:
        run = await use_case.execute(Query(text="Créer un ticket CRM pour latence élevée"))
        assert run.status == RunStatus.COMPLETED
        assert run.route == AgentRoute.WEBHOOK
        assert run.answer is not None
        assert len(webhook.delivered) == 1
        assert [step.node_name for step in run.trace] == ["router", "webhook_tool"]
    finally:
        await redis.aclose()

    failing_uc, failing_wh, redis2 = await _build_use_case(webhook_fail=True)
    try:
        failed_run = await failing_uc.execute(Query(text="Trigger alert webhook for incident"))
        assert failed_run.status == RunStatus.FAILED
        assert failed_run.route == AgentRoute.WEBHOOK
        assert len(failing_wh.dlq) == 1
    finally:
        await redis2.aclose()
