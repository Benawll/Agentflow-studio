# ADR-003: Redis Semantic Cache & Webhook Idempotency / DLQ

- **Status:** Accepted
- **Date:** 2026-11-27
- **Context:** Repeated or paraphrased RAG queries waste LLM tokens and add tail latency. Additionally, outbound SaaS webhooks triggered by the `webhook_tool` node must handle transient HTTP failures safely without duplicate side effects.

## Decision

Use **Redis 7** for two complementary outbound adapters:

1. **Semantic Cache (`RedisSemanticCacheAdapter` implementing `SemanticCachePort`)**: Stores query embeddings and grounded answers with a configurable TTL (`3600s`) and cosine similarity threshold (`0.92`). Cache hits bypass `LLMPort.generate()` and record `cache_hit=true` in Prometheus metrics.
2. **Idempotent Webhook Dispatcher (`RedisWebhookAdapter` implementing `WebhookPort`)**: Enforces at-most-once delivery per `idempotency_key` (24h TTL in Redis), retries transient 5xx/network errors with exponential backoff (`base_delay_s * 2**attempt`, `max_retries=3`), and pushes exhausted events to a Redis Dead-Letter Queue (`DLQ`) list.

## Alternatives Considered

1. **Exact-string caching (e.g., `functools.lru_cache` / HTTP cache)**
   - *Cons:* Misses semantically equivalent paraphrases and is not shared across backend replicas.
2. **In-process background tasks without Redis idempotency/DLQ**
   - *Cons:* Risks duplicate ticket/CRM creation on retries and loses failed events on container restart.

## Consequences

- **20.0% Semantic Cache Hit Rate / LLM Call Reduction** on the benchmark workload (4/20 RAG queries served from cache).
- Deterministic in-memory adapters (`InMemorySemanticCacheAdapter`, `InMemoryWebhookAdapter`) implement the same ports for zero-dependency unit tests and CI.
