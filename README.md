# AgentFlow Studio

[![CI](https://img.shields.io/badge/CI-GitHub_Actions-2088FF?logo=githubactions&logoColor=white)](.github/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.x-3178C6?logo=typescript&logoColor=white)](frontend/package.json)
[![Architecture](https://img.shields.io/badge/Architecture-Hexagonal_%2B_DDD-6E56CF)](docs/adr/README.md)
[![Budget](https://img.shields.io/badge/Infra_Cost-0_EUR_Local_%2F_Free_Tier-10B981)](docker-compose.yml)

**AgentFlow Studio** is an AI-Native Full-Stack & LLMOps platform built with **Hexagonal Architecture**, **Domain-Driven Design (DDD)**, and **Test-Driven Development (TDD)**. It combines a **3-node LangGraph agent**, **Hybrid RAG** (`pgvector` cosine + PostgreSQL `tsvector` FTS fused with Reciprocal Rank Fusion), a **Redis semantic cache**, **idempotent webhooks with exponential backoff & DLQ**, and **Prometheus + Grafana** observability.

---

## Architecture

```mermaid
flowchart LR
    UI["React 19 + TypeScript UI<br/>(Upload, SSE Chat, Trace, Metrics)"] -->|/api REST & SSE| API["FastAPI Backend<br/>(Hexagonal Inbound Adapter)"]
    API --> UC["Application Use Cases<br/>(Ingest, HybridSearch, RunAgent)"]
    UC --> LG["LangGraph 3-Node Graph<br/>router -> hybrid_rag | webhook_tool"]
    LG -->|Dense + FTS + RRF k=60| PG[("PostgreSQL 16 + pgvector")]
    LG -->|Cosine >= 0.70| RD[("Redis 7<br/>Semantic Cache & Webhook DLQ")]
    LG -->|Pluggable LLMPort| LLM["Gemini Free Tier / Ollama / MockLLM"]
    API -->|/metrics| PROM["Prometheus"]
    PROM --> GRAF["Grafana Dashboard<br/>(agentflow-overview.json)"]
```

### Hexagonal & DDD Structure

- **`backend/src/agentflow/domain/`**: Pure business entities (`Document`, `DocumentChunk`, `Query`, `AgentRun`), value objects (`Citation`, `TokenUsage`, `RunStatus`), domain services (`chunking.py`, `rrf.py`), and port protocols (`DocumentStorePort`, `EmbeddingPort`, `LLMPort`, `SemanticCachePort`, `WebhookPort`).
- **`backend/src/agentflow/application/`**: Use cases (`IngestDocumentUseCase`, `HybridSearchUseCase`, `RunAgentUseCase`, `get_health_status`).
- **`backend/src/agentflow/adapters/`**: FastAPI REST/SSE endpoints, PostgreSQL/`pgvector` store (`PostgresDocumentStore`), Redis semantic cache (`RedisSemanticCacheAdapter`) & webhook dispatcher (`RedisWebhookAdapter`), PDF/Markdown parser, and pluggable LLM/Embedding adapters.
- **`frontend/src/`**: React 19 + Vite + Tailwind CSS UI with `DocumentUploadPanel`, `ChatPanel` (SSE streaming & clickable citations), `TraceInspector`, and `MetricsPanel`.
- **`docs/adr/`**: Architecture Decision Records ([ADR-001](docs/adr/001-pgvector-vs-dedicated-vectordb.md), [ADR-002](docs/adr/002-langgraph-mandatory-citations.md), [ADR-003](docs/adr/003-redis-semantic-cache-idempotency.md)).

---

## Measured LLMOps & Quality Metrics

All metrics below are measured directly on this repository against [`scripts/eval_dataset.json`](scripts/eval_dataset.json) (**12 Markdown documents / 30 chunks**, **29 queries**: 21 cold RAG + 4 cache candidates [2 exact repeats + 2 semantic paraphrases] + 4 webhooks). Live Docker benchmarks and deterministic CI smoke-tests are strictly separated.

### 1. Live Local Benchmark (Docker: PostgreSQL/`pgvector` + Redis 7 + Real LLM)

Executed end-to-end against the 6-container Docker stack (`uv run python scripts/benchmark.py --mode live --base-url http://localhost:8000`, saved in [`scripts/live_benchmark_results.json`](scripts/live_benchmark_results.json)) using **`PostgresDocumentStore`** (PostgreSQL 16 + `pgvector` + `tsvector`), **`RedisSemanticCacheAdapter`** (Redis 7, cosine threshold `0.70`), **`DeterministicEmbeddingAdapter`** (384-d), and **`GeminiLLMAdapter`** (`gemini-3.1-flash-lite` Free Tier):

| Metric | Measured Value (Live Docker) |
| :--- | :--- |
| **Corpus & Workload** | **12 docs / 30 chunks** — **29 queries** (25 RAG, 4 Webhook, 0 failed) |
| **Cold Latency (P50 / P95)** *(PostgreSQL + Gemini LLM)* | **1,601.8 ms / 9,345.7 ms** |
| **Warm Latency (P50 / P95)** *(Redis Semantic Cache Hit)* | **47.7 ms / 48.3 ms** *(~33.6× faster P50 / ~193× faster P95)* |
| **Overall Latency (P50 / P95)** | **968.9 ms / 8,403.2 ms** |
| **Semantic Cache Hit Rate** | **16.0%** (4 / 25 RAG: **2/2 exact**, **2/2 paraphrases**, 0 false positives) |
| **LLM Call Reduction** | **16.0%** (4 real Gemini calls bypassed) |
| **Tokens Consumed / Estimated Saved** | **10,084** (8,708 prompt / 1,376 completion) / **~1,921 tokens saved** |
| **Recall@5 (Hybrid RRF)** | **96.0%** (24 / 25 RAG queries) |
| **Citation Grounding Rate** *(structural guardrail)* | **100.0%** (25 / 25 RAG queries) |
| **Agent Routing Accuracy** | **100.0%** (29 / 29 queries) |

### 2. Deterministic CI Smoke-Test (`--ci-smoke`, In-Memory / `MockLLMAdapter`)

Executed on every push in GitHub Actions (`uv run python scripts/benchmark.py --ci-smoke`, saved in [`scripts/benchmark_results.json`](scripts/benchmark_results.json)) using `InMemoryDocumentStore`, `InMemorySemanticCacheAdapter`, `DeterministicEmbeddingAdapter`, and `MockLLMAdapter` at **0 EUR**. This gate verifies **functional non-regression** (retrieval, structural citation guardrail, routing, cache matching) and is intentionally **not** reported as LLM latency:

| Functional CI Gate | Measured Value | CI Threshold |
| :--- | :--- | :--- |
| **Corpus & Workload** | **12 docs / 30 chunks** — **29 queries** (25 RAG, 4 Webhook) | — |
| **Recall@5 (Hybrid RRF)** | **96.0%** | `>= 85.0%` |
| **Citation Grounding Rate** *(structural guardrail)* | **100.0%** | `>= 95.0%` |
| **Agent Routing Accuracy** | **100.0%** | `>= 95.0%` |
| **Semantic Cache Hit Rate** | **16.0%** (2/2 exact, 2/2 paraphrases) | Informational |

### 3. Test Coverage & Static Analysis

| Suite | Command | Result |
| :--- | :--- | :--- |
| **Backend Tests** | `uv run pytest --cov=agentflow` | **54 passed**, **94% coverage** |
| **Backend Lint & Types** | `uv run ruff check . && uv run ruff format --check . && uv run mypy backend/src` | **0 errors** (strict mypy) |
| **Frontend Tests** | `cd frontend && npm run test:coverage` | **12 passed** (5 files), **79.85% coverage** |
| **Frontend Build & Types** | `cd frontend && npm run lint && npm run build` | **0 errors** |

---

## Known Limitations & Production Roadmap

This project keeps its architecture intentionally lean and self-contained for local reproducibility (`0 EUR` / single `docker compose up`). Key architectural trade-offs and concrete industrialization steps:

1. **Citation guardrail is structural, not semantic NLI**: `RunAgentUseCase` and `AgentRun.complete()` enforce that every completed RAG run retrieves at least one chunk and attaches valid indexed `document_id` citations (`CitationRequiredError` otherwise), preventing zero-context hallucinations. However, `citation_grounding_rate` does not yet evaluate claim-level entailment between the generated prose and each cited excerpt.
   - *Next step*: Add an asynchronous offline/staging evaluation pipeline using **RAGAS** (faithfulness + answer relevancy) or an LLM-as-a-judge verifier against a larger domain corpus.
2. **Deterministic keyword router (`router` node)**: `classify_route()` routes queries to `webhook_tool` when any keyword in `_WEBHOOK_KEYWORDS` (`webhook`, `ticket`, `alert`, `notify`, `crm`, `trigger`, `escalate`) appears in the query. This is fast, deterministic, and costs 0 tokens, but a documentary question containing the word `"webhook"` or `"alert"` can be misrouted to the action branch.
   - *Next step*: Replace the keyword heuristic inside the `router` LangGraph node with a lightweight intent classifier (e.g. setfit/DeBERTa) or structured JSON tool-calling via `LLMPort` with a confidence threshold and RAG fallback.
3. **Sequential `O(N)` Redis semantic cache scan & hashing embeddings**: `RedisSemanticCacheAdapter` currently reads up to `max_scan=200` recent keys from a Redis list (`LRANGE` + `GET`) and computes cosine similarity in Python. Combined with `DeterministicEmbeddingAdapter` (signed unigram + character 3-gram feature hashing), this works reliably at MVP scale and catches close lexical paraphrases, but does not scale to tens of thousands of cached queries or deep conceptual paraphrases.
   - *Next step*: Migrate semantic cache lookup to **Redis Stack (`FT.SEARCH` HNSW)** or a dedicated **`pgvector` HNSW table** (`O(log N)` ANN), and enable dense neural embeddings (`OllamaEmbeddingAdapter` with `nomic-embed-text` or `SentenceTransformerEmbeddingAdapter` with `BAAI/bge-small-en-v1.5`) behind `EmbeddingPort`.

---

## Quick Start (1 Command)

```bash
cp .env.example .env
# Optional: set LLM_PROVIDER=gemini + GEMINI_API_KEY (or LLM_PROVIDER=ollama) in .env
docker compose up -d --build
```

Services started:
- **Frontend UI**: [http://localhost:5173](http://localhost:5173) (Nginx serving React build + `/api/` proxy)
- **Backend API & Swagger**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Prometheus**: [http://localhost:9090](http://localhost:9090)
- **Grafana**: [http://localhost:3000](http://localhost:3000) (`admin` / `admin`, dashboard `agentflow-llmops-overview` auto-provisioned)

Run the live benchmark against the running Docker stack:

```bash
uv run python scripts/benchmark.py --mode live --base-url http://localhost:8000 --delay-s 4.5
```

---

## Local Development

```bash
# Backend
uv sync --python 3.12
uv run ruff check .
uv run ruff format --check .
uv run mypy backend/src
uv run pytest --cov=agentflow --cov-report=term-missing
uv run python scripts/benchmark.py --ci-smoke

# Frontend
cd frontend
npm ci
npm run lint
npm run test:coverage
npm run build
```

## API Endpoints

- `GET /health` — Service health check
- `POST /ingest` — Ingest Markdown/text JSON payload
- `POST /ingest/file` — Upload `.md`, `.txt`, or `.pdf` file
- `POST /query` — Synchronous LangGraph execution (returns answer, citations, trace, token usage)
- `POST /query/stream` — Server-Sent Events (`step`, `answer`, `done`, `error`)
- `GET /metrics` — Prometheus exposition format
