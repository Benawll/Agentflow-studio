# ADR-001: PostgreSQL/`pgvector` + FTS vs. Dedicated Vector Database

- **Status:** Accepted
- **Date:** 2026-11-27
- **Context:** AgentFlow Studio requires hybrid retrieval combining dense semantic vector similarity and sparse lexical search (BM25/FTS) under a strict 0 EUR budget and single-command local reproducibility (`docker compose up`).

## Decision

Use **PostgreSQL 16 with `pgvector`** (`Vector(384)`) alongside PostgreSQL's native Full-Text Search (`tsvector` + `plainto_tsquery` + `ts_rank`), fused in the domain layer via **Reciprocal Rank Fusion (RRF, `k=60`)**, behind the `DocumentStorePort` interface.

## Alternatives Considered

1. **Dedicated Vector DB (Qdrant / Pinecone / Milvus)**
   - *Pros:* Purpose-built ANN indexes (HNSW/IVF), built-in payload filtering.
   - *Cons:* Adds an extra stateful service to operate, complicates transactional consistency between document metadata and chunk embeddings, and increases free-tier/local memory overhead.
2. **PostgreSQL + `pgvector` (Chosen)**
   - *Pros:* Single ACID datastore for `documents` and `document_chunks`, native `tsvector` FTS for exact keyword matching (error codes, identifiers, acronyms), zero extra infrastructure cost, and clean abstraction via `DocumentStorePort` (with `InMemoryDocumentStore` for fast unit/CI tests).
   - *Cons:* Lower raw ANN throughput at >10M vectors compared to specialized clusters, which is well beyond MVP/SME scale.

## Consequences

- **95.0% Recall@5** measured on the deterministic evaluation benchmark (`scripts/benchmark.py`) by combining dense and lexical rankings via RRF.
- Swapping to Qdrant or another vector store later only requires implementing a new `DocumentStorePort` adapter without touching `domain/` or `application/`.
