"""Unit tests for LLM, Redis semantic cache, and Webhook adapters."""

import json

import fakeredis.aioredis
import httpx
import pytest

from agentflow.adapters.outbound.cache import (
    InMemorySemanticCacheAdapter,
    RedisSemanticCacheAdapter,
)
from agentflow.adapters.outbound.llm import (
    GeminiLLMAdapter,
    MockLLMAdapter,
    OllamaLLMAdapter,
)
from agentflow.adapters.outbound.webhooks import (
    InMemoryWebhookAdapter,
    RedisWebhookAdapter,
)


async def test_mock_llm_generates_deterministic_output_and_usage() -> None:
    llm = MockLLMAdapter()
    answer, usage = await llm.generate(
        prompt="Context:\n[Doc] FastAPI uses async.\n\nQuestion: What does FastAPI use?",
        system_prompt="Be concise.",
    )
    assert "Based on the indexed sources:" in answer
    assert "FastAPI uses async." in answer
    assert usage.prompt_tokens > 0
    assert usage.completion_tokens > 0


async def test_ollama_llm_parses_response_and_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/generate"
        return httpx.Response(
            200,
            json={
                "response": "Hexagonal architecture isolates domain logic.",
                "prompt_eval_count": 18,
                "eval_count": 7,
            },
        )

    transport = httpx.MockTransport(handler)
    orig_client = httpx.AsyncClient

    def mock_client(*args: object, **kwargs: object) -> httpx.AsyncClient:
        kwargs["transport"] = transport
        return orig_client(**kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)
    llm = OllamaLLMAdapter(model="llama3.2:3b")
    text, usage = await llm.generate("Explain hexagonal architecture", system_prompt="Brief")
    assert text == "Hexagonal architecture isolates domain logic."
    assert usage.prompt_tokens == 18
    assert usage.completion_tokens == 7


async def test_gemini_llm_parses_response_and_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "generateContent" in request.url.path
        assert request.url.params["key"] == "test-key"
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": "pgvector stores embeddings."}]}}],
                "usageMetadata": {"promptTokenCount": 14, "candidatesTokenCount": 5},
            },
        )

    transport = httpx.MockTransport(handler)
    orig_client = httpx.AsyncClient

    def mock_client(*args: object, **kwargs: object) -> httpx.AsyncClient:
        kwargs["transport"] = transport
        return orig_client(**kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)
    llm = GeminiLLMAdapter(api_key="test-key")
    text, usage = await llm.generate("What is pgvector?", system_prompt="Cite")
    assert text == "pgvector stores embeddings."
    assert usage.prompt_tokens == 14
    assert usage.completion_tokens == 5


async def test_in_memory_semantic_cache_hit_and_miss() -> None:
    cache = InMemorySemanticCacheAdapter(similarity_threshold=0.90)
    assert await cache.get_cached_answer((1.0, 0.0, 0.0)) is None

    await cache.store_answer("What is RAG?", (1.0, 0.0, 0.0), "RAG combines retrieval and LLM.")
    assert await cache.get_cached_answer((0.99, 0.1, 0.0)) == "RAG combines retrieval and LLM."
    assert await cache.get_cached_answer((0.0, 1.0, 0.0)) is None


async def test_redis_semantic_cache_hit_and_miss() -> None:
    redis = fakeredis.aioredis.FakeRedis()
    cache = RedisSemanticCacheAdapter(redis, similarity_threshold=0.90, ttl_seconds=60)

    assert await cache.get_cached_answer((1.0, 0.0, 0.0)) is None
    await cache.store_answer("What is RRF?", (1.0, 0.0, 0.0), "RRF fuses ranked lists.")
    assert await cache.get_cached_answer((0.98, 0.1, 0.0)) == "RRF fuses ranked lists."
    assert await cache.get_cached_answer((0.0, 1.0, 0.0)) is None
    await redis.aclose()


async def test_in_memory_webhook_idempotency_and_failure() -> None:
    webhook = InMemoryWebhookAdapter()
    assert await webhook.dispatch("ticket.created", {"id": 1}, "key-1") is True
    assert await webhook.dispatch("ticket.created", {"id": 1}, "key-1") is True
    assert len(webhook.delivered) == 1

    failing = InMemoryWebhookAdapter(should_fail=True)
    assert await failing.dispatch("ticket.created", {"id": 2}, "key-2") is False
    assert len(failing.dlq) == 1


async def test_redis_webhook_retry_backoff_idempotency_and_dlq() -> None:
    redis = fakeredis.aioredis.FakeRedis()
    attempts = 0
    sleep_calls: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleep_calls.append(delay)

    def flaky_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(503, text="Service Unavailable")
        return httpx.Response(202, json={"ok": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(flaky_handler)) as client:
        webhook = RedisWebhookAdapter(
            redis_client=redis,
            target_url="https://hooks.example.test/events",
            max_retries=3,
            base_delay_s=0.25,
            http_client=client,
            sleep_fn=fake_sleep,
        )
        ok = await webhook.dispatch("alert", {"msg": "high latency"}, "idem-1")
        assert ok is True
        assert attempts == 3
        assert sleep_calls == [0.25, 0.5]

        # Duplicate idempotency key does not re-send
        ok_dup = await webhook.dispatch("alert", {"msg": "high latency"}, "idem-1")
        assert ok_dup is True
        assert attempts == 3

    def always_fail(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="Internal Server Error")

    async with httpx.AsyncClient(transport=httpx.MockTransport(always_fail)) as fail_client:
        failing_webhook = RedisWebhookAdapter(
            redis_client=redis,
            target_url="https://hooks.example.test/events",
            max_retries=2,
            base_delay_s=0.1,
            http_client=fail_client,
            sleep_fn=fake_sleep,
        )
        ok_fail = await failing_webhook.dispatch("alert", {"msg": "down"}, "idem-fail")
        assert ok_fail is False
        dlq_items = await redis.lrange(failing_webhook.dlq_key, 0, -1)
        assert len(dlq_items) == 1
        entry = json.loads(dlq_items[0])
        assert entry["idempotency_key"] == "idem-fail"
        assert "HTTP 500" in entry["error"]

    await redis.aclose()
