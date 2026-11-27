"""Deterministic LLMOps evaluation & benchmark script for AgentFlow Studio.

Measures Recall@5, Citation Faithfulness, Routing Accuracy, Latency P50/P95,
and Semantic Cache Hit Rate / LLM Call Reduction using the real application
use cases and deterministic adapters (0 EUR, CI-safe).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import statistics
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

# Allow running directly without editable install if needed.
_ROOT = Path(__file__).resolve().parent.parent
_BACKEND_SRC = _ROOT / "backend" / "src"
if str(_BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(_BACKEND_SRC))

from agentflow.adapters.outbound.cache.semantic_cache import (  # noqa: E402
    InMemorySemanticCacheAdapter,
)
from agentflow.adapters.outbound.embeddings.local_embedding import (  # noqa: E402
    DeterministicEmbeddingAdapter,
)
from agentflow.adapters.outbound.llm.local_llm import MockLLMAdapter  # noqa: E402
from agentflow.adapters.outbound.parsers.document_parser import (  # noqa: E402
    PdfAndMarkdownParser,
)
from agentflow.adapters.outbound.persistence.in_memory_store import (  # noqa: E402
    InMemoryDocumentStore,
)
from agentflow.adapters.outbound.webhooks.webhook_client import (  # noqa: E402
    InMemoryWebhookAdapter,
)
from agentflow.application.agent_workflow import RunAgentUseCase  # noqa: E402
from agentflow.application.ingest import IngestDocumentUseCase  # noqa: E402
from agentflow.domain.entities import Query  # noqa: E402
from agentflow.domain.value_objects import RunStatus, SourceType  # noqa: E402


@dataclass(slots=True)
class BenchmarkReport:
    """Aggregated LLMOps evaluation metrics."""

    total_documents: int
    total_chunks: int
    total_queries: int
    rag_queries: int
    webhook_queries: int
    recall_at_5: float
    citation_faithfulness: float
    routing_accuracy: float
    cache_hit_rate: float
    llm_call_reduction_pct: float
    cold_latency_p50_ms: float
    cold_latency_p95_ms: float
    warm_latency_p50_ms: float
    warm_latency_p95_ms: float
    overall_latency_p50_ms: float
    overall_latency_p95_ms: float


def percentile(values: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile (0-100) for a non-empty list."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return ordered[low]
    weight = rank - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight


async def run_benchmark(dataset_path: Path) -> BenchmarkReport:
    """Ingest the evaluation corpus and execute all Q/A pairs."""
    raw_data: dict[str, Any] = json.loads(dataset_path.read_text(encoding="utf-8"))
    documents_spec: list[dict[str, Any]] = raw_data["documents"]
    queries_spec: list[dict[str, Any]] = raw_data["queries"]

    parser = PdfAndMarkdownParser()
    embedder = DeterministicEmbeddingAdapter(dimensions=384)
    store = InMemoryDocumentStore()
    llm = MockLLMAdapter()
    cache = InMemorySemanticCacheAdapter(similarity_threshold=0.92, max_entries=500)
    webhook = InMemoryWebhookAdapter()

    ingest_uc = IngestDocumentUseCase(parser=parser, embedder=embedder, store=store)
    agent_uc = RunAgentUseCase(
        embedder=embedder,
        store=store,
        llm=llm,
        cache=cache,
        webhook=webhook,
    )

    doc_titles_by_id: dict[str, str] = {}
    total_chunks = 0
    for doc_item in documents_spec:
        source_type = SourceType(doc_item.get("source_type", "markdown"))
        doc = await ingest_uc.execute(
            title=doc_item["title"],
            source_type=source_type,
            raw_content=doc_item["content"],
        )
        doc_titles_by_id[str(doc.id)] = doc.title
        total_chunks += len(doc.chunks)

    rag_total = 0
    rag_recall_hits = 0
    rag_faithful_hits = 0
    rag_cache_hits = 0
    webhook_total = 0
    routing_correct = 0

    cold_latencies: list[float] = []
    warm_latencies: list[float] = []
    all_latencies: list[float] = []

    for item in queries_spec:
        question: str = item["question"]
        expected_route: str = item["expected_route"]
        expected_doc_title: str | None = item.get("expected_doc_title")
        expected_keywords: list[str] = item.get("expected_keywords", [])

        # Measure Recall@5 directly via hybrid_search for RAG queries
        if expected_route == "rag":
            rag_total += 1
            q_emb = await embedder.embed_text(question)
            retrieved = await store.hybrid_search(
                query_text=question,
                query_embedding=q_emb,
                top_k=5,
            )
            matched_doc = any(
                doc_titles_by_id.get(str(chunk.document_id)) == expected_doc_title
                for chunk, _ in retrieved
            )
            matched_kw = not expected_keywords or any(
                kw.lower() in chunk.content.lower()
                for chunk, _ in retrieved
                for kw in expected_keywords
            )
            if matched_doc and matched_kw:
                rag_recall_hits += 1
        else:
            webhook_total += 1

        # Execute full LangGraph agent run
        t0 = time.perf_counter()
        run = await agent_uc.execute(Query(text=question, top_k=5))
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        all_latencies.append(elapsed_ms)

        if run.route.value == expected_route:
            routing_correct += 1

        if expected_route == "rag":
            if run.cache_hit:
                rag_cache_hits += 1
                warm_latencies.append(elapsed_ms)
            else:
                cold_latencies.append(elapsed_ms)

            valid_citations = (
                run.status == RunStatus.COMPLETED
                and len(run.citations) >= 1
                and all(str(c.document_id) in doc_titles_by_id for c in run.citations)
            )
            if valid_citations:
                rag_faithful_hits += 1

    total_queries = len(queries_spec)
    recall_at_5 = rag_recall_hits / rag_total if rag_total else 0.0
    faithfulness = rag_faithful_hits / rag_total if rag_total else 0.0
    routing_acc = routing_correct / total_queries if total_queries else 0.0
    cache_hit_rate = rag_cache_hits / rag_total if rag_total else 0.0

    return BenchmarkReport(
        total_documents=len(documents_spec),
        total_chunks=total_chunks,
        total_queries=total_queries,
        rag_queries=rag_total,
        webhook_queries=webhook_total,
        recall_at_5=round(recall_at_5, 4),
        citation_faithfulness=round(faithfulness, 4),
        routing_accuracy=round(routing_acc, 4),
        cache_hit_rate=round(cache_hit_rate, 4),
        llm_call_reduction_pct=round(cache_hit_rate * 100.0, 2),
        cold_latency_p50_ms=round(statistics.median(cold_latencies) if cold_latencies else 0.0, 3),
        cold_latency_p95_ms=round(percentile(cold_latencies, 95.0), 3),
        warm_latency_p50_ms=round(statistics.median(warm_latencies) if warm_latencies else 0.0, 3),
        warm_latency_p95_ms=round(percentile(warm_latencies, 95.0), 3),
        overall_latency_p50_ms=round(statistics.median(all_latencies) if all_latencies else 0.0, 3),
        overall_latency_p95_ms=round(percentile(all_latencies, 95.0), 3),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AgentFlow Studio LLMOps benchmark.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=_ROOT / "scripts" / "eval_dataset.json",
        help="Path to the evaluation dataset JSON file.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=_ROOT / "scripts" / "benchmark_results.json",
        help="Path to write JSON benchmark results.",
    )
    parser.add_argument(
        "--ci-smoke",
        action="store_true",
        help="Assert minimum quality thresholds and fail with non-zero exit code if unmet.",
    )
    args = parser.parse_args()

    report = asyncio.run(run_benchmark(args.dataset))
    payload = asdict(report)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    print("=== AgentFlow Studio LLMOps Benchmark ===")
    print(f"Corpus: {report.total_documents} docs / {report.total_chunks} chunks")
    print(
        f"Queries: {report.total_queries} "
        f"(RAG={report.rag_queries}, Webhook={report.webhook_queries})"
    )
    print(f"Recall@5:               {report.recall_at_5 * 100:.1f}%")
    print(f"Citation Faithfulness:  {report.citation_faithfulness * 100:.1f}%")
    print(f"Routing Accuracy:       {report.routing_accuracy * 100:.1f}%")
    print(f"Semantic Cache Hit:     {report.cache_hit_rate * 100:.1f}%")
    print(f"LLM Call Reduction:     {report.llm_call_reduction_pct:.1f}%")
    print(
        f"Cold Latency (P50/P95): {report.cold_latency_p50_ms:.2f} ms / "
        f"{report.cold_latency_p95_ms:.2f} ms"
    )
    print(
        f"Warm Latency (P50/P95): {report.warm_latency_p50_ms:.2f} ms / "
        f"{report.warm_latency_p95_ms:.2f} ms"
    )
    print(
        f"Overall (P50/P95):      {report.overall_latency_p50_ms:.2f} ms / "
        f"{report.overall_latency_p95_ms:.2f} ms"
    )
    print(f"Results written to: {args.output}")

    if args.ci_smoke:
        if report.recall_at_5 < 0.85:
            print(f"FAIL: Recall@5 {report.recall_at_5:.2f} < 0.85", file=sys.stderr)
            return 1
        if report.citation_faithfulness < 0.95:
            print(
                f"FAIL: Citation Faithfulness {report.citation_faithfulness:.2f} < 0.95",
                file=sys.stderr,
            )
            return 1
        if report.routing_accuracy < 0.95:
            print(f"FAIL: Routing Accuracy {report.routing_accuracy:.2f} < 0.95", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
