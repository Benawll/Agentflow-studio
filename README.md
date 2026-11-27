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
    LG -->|Cosine >= 0.92| RD[("Redis 7<br/>Semantic Cache & Webhook DLQ")]
    LG -->|Pluggable LLMPort| LLM["Gemini Free Tier / Ollama / MockLLM"]
    API -->|/metrics| PROM["Prometheus"]
    PROM --> GRAF["Grafana Dashboard<br/>(agentflow-overview.json)"]
```

### Hexagonal & DDD Structure

- **`backend/src/agentflow/domain/`**: Pure business entities (`Document`, `DocumentChunk`, `Query`, `AgentRun`), value objects (`Citation`, `TokenUsage`, `RunStatus`), domain services (`chunking.py`, `rrf.py`), and port protocols (`DocumentStorePort`, `EmbeddingPort`, `LLMPort`, `SemanticCachePort`, `WebhookPort`).
- **`backend/src/agentflow/application/`**: Use cases (`IngestDocumentUseCase`, `HybridSearchUseCase`, `RunAgentUseCase`, `get_health_status`).
- **`backend/src/agentflow/adapters/`**: FastAPI REST/SSE endpoints, PostgreSQL/`pgvector` store, Redis semantic cache & webhook dispatcher, PDF/Markdown parser, and pluggable LLM/Embedding adapters.
- **`frontend/src/`**: React 19 + Vite + Tailwind CSS UI with `DocumentUploadPanel`, `ChatPanel` (SSE streaming & clickable citations), `TraceInspector`, and `MetricsPanel`.
- **`docs/adr/`**: Architecture Decision Records ([ADR-001](docs/adr/001-pgvector-vs-dedicated-vectordb.md), [ADR-002](docs/adr/002-langgraph-mandatory-citations.md), [ADR-003](docs/adr/003-redis-semantic-cache-idempotency.md)).

---

## Measured LLMOps & Quality Metrics

All metrics below are measured directly on this repository (no synthetic estimates):

### LLMOps Benchmark (`uv run python scripts/benchmark.py --ci-smoke`)

Measured on [`scripts/eval_dataset.json`](scripts/eval_dataset.json) (6 Markdown documents, 12 chunks, 24 queries: 20 RAG + 4 Webhook, deterministic CI mode with `InMemoryDocumentStore` + `DeterministicEmbeddingAdapter` + `MockLLMAdapter`):

| Metric | Measured Value |
| :--- | :--- |
| **Recall@5 (Hybrid RRF)** | **95.0%** |
| **Citation Faithfulness** | **100.0%** |
| **Agent Routing Accuracy** | **100.0%** |
| **Semantic Cache Hit Rate** | **20.0%** (4 / 20 RAG queries) |
| **LLM Call Reduction** | **20.0%** |
| **Cold Latency (P50 / P95)** | **3.52 ms / 5.33 ms** |
| **Warm Latency (P50 / P95)** | **3.79 ms / 4.27 ms** |
| **Overall Latency (P50 / P95)** | **3.52 ms / 4.68 ms** |

### Test Coverage & Static Analysis

| Suite | Command | Result |
| :--- | :--- | :--- |
| **Backend Tests** | `uv run pytest --cov=agentflow` | **47 passed**, **95% coverage** |
| **Backend Lint & Types** | `uv run ruff check . && uv run mypy backend/src` | **0 errors** (strict mypy) |
| **Frontend Tests** | `cd frontend && npm run test:coverage` | **11 passed** (4 files), **81.86% coverage** |
| **Frontend Build & Types** | `cd frontend && npm run lint && npm run build` | **0 errors** |

---

## Quick Start (1 Command)

```bash
cp .env.example .env
docker compose up -d --build
```

Services started:
- **Frontend UI**: [http://localhost:5173](http://localhost:5173) (Nginx serving React build + `/api/` proxy)
- **Backend API & Swagger**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Prometheus**: [http://localhost:9090](http://localhost:9090)
- **Grafana**: [http://localhost:3000](http://localhost:3000) (`admin` / `admin`, dashboard auto-provisioned)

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
