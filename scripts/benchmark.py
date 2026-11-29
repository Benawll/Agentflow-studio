"""LLMOps evaluation & benchmark script for AgentFlow Studio.

Supports two distinct execution modes:
- ``--mode ci-smoke`` (default): Deterministic, 0 EUR, in-memory functional regression
  gate (InMemoryDocumentStore + DeterministicEmbeddingAdapter + MockLLMAdapter).
- ``--mode live --base-url http://localhost:8000``: Real end-to-end benchmark against
  the running Docker stack (PostgreSQL/pgvector + Redis + real LLM provider).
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

import httpx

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

_DEFAULT_CACHE_THRESHOLD = 0.70


@dataclass(slots=True)
class BenchmarkReport:
    """Aggregated LLMOps evaluation metrics."""

    mode: str
    base_url: str | None
    total_documents: int
    total_chunks: int
    total_queries: int
    rag_queries: int
    webhook_queries: int
    failed_queries: int
    recall_at_5: float
    citation_grounding_rate: float
    routing_accuracy: float
    cache_hit_rate: float
    cache_hits_total: int
    cache_hits_exact: int
    cache_candidates_exact: int
    cache_hits_paraphrase: int
    cache_candidates_paraphrase: int
    llm_call_reduction_pct: float
    prompt_tokens_total: int
    completion_tokens_total: int
    total_tokens: int
    estimated_tokens_saved: int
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


def _build_report(
    *,
    mode: str,
    base_url: str | None,
    total_documents: int,
    total_chunks: int,
    total_queries: int,
    rag_total: int,
    webhook_total: int,
    failed_queries: int,
    rag_recall_hits: int,
    rag_grounded_hits: int,
    routing_correct: int,
    rag_cache_hits: int,
    cache_hits_exact: int,
    cache_candidates_exact: int,
    cache_hits_paraphrase: int,
    cache_candidates_paraphrase: int,
    prompt_tokens_total: int,
    completion_tokens_total: int,
    cold_latencies: list[float],
    warm_latencies: list[float],
    all_latencies: list[float],
) -> BenchmarkReport:
    recall_at_5 = rag_recall_hits / rag_total if rag_total else 0.0
    grounding_rate = rag_grounded_hits / rag_total if rag_total else 0.0
    routing_acc = routing_correct / total_queries if total_queries else 0.0
    cache_hit_rate = rag_cache_hits / rag_total if rag_total else 0.0
    total_tokens = prompt_tokens_total + completion_tokens_total
    cold_rag_count = len(cold_latencies)
    avg_cold_tokens = total_tokens / cold_rag_count if cold_rag_count else 0.0
    estimated_tokens_saved = round(avg_cold_tokens * rag_cache_hits)

    return BenchmarkReport(
        mode=mode,
        base_url=base_url,
        total_documents=total_documents,
        total_chunks=total_chunks,
        total_queries=total_queries,
        rag_queries=rag_total,
        webhook_queries=webhook_total,
        failed_queries=failed_queries,
        recall_at_5=round(recall_at_5, 4),
        citation_grounding_rate=round(grounding_rate, 4),
        routing_accuracy=round(routing_acc, 4),
        cache_hit_rate=round(cache_hit_rate, 4),
        cache_hits_total=rag_cache_hits,
        cache_hits_exact=cache_hits_exact,
        cache_candidates_exact=cache_candidates_exact,
        cache_hits_paraphrase=cache_hits_paraphrase,
        cache_candidates_paraphrase=cache_candidates_paraphrase,
        llm_call_reduction_pct=round(cache_hit_rate * 100.0, 2),
        prompt_tokens_total=prompt_tokens_total,
        completion_tokens_total=completion_tokens_total,
        total_tokens=total_tokens,
        estimated_tokens_saved=estimated_tokens_saved,
        cold_latency_p50_ms=round(statistics.median(cold_latencies) if cold_latencies else 0.0, 3),
        cold_latency_p95_ms=round(percentile(cold_latencies, 95.0), 3),
        warm_latency_p50_ms=round(statistics.median(warm_latencies) if warm_latencies else 0.0, 3),
        warm_latency_p95_ms=round(percentile(warm_latencies, 95.0), 3),
        overall_latency_p50_ms=round(statistics.median(all_latencies) if all_latencies else 0.0, 3),
        overall_latency_p95_ms=round(percentile(all_latencies, 95.0), 3),
    )


async def run_ci_smoke_benchmark(
    dataset_path: Path,
    similarity_threshold: float = _DEFAULT_CACHE_THRESHOLD,
) -> BenchmarkReport:
    """Run deterministic in-memory CI smoke evaluation (0 EUR, no external services)."""
    raw_data: dict[str, Any] = json.loads(dataset_path.read_text(encoding="utf-8"))
    documents_spec: list[dict[str, Any]] = raw_data["documents"]
    queries_spec: list[dict[str, Any]] = raw_data["queries"]

    parser = PdfAndMarkdownParser()
    embedder = DeterministicEmbeddingAdapter(dimensions=384)
    store = InMemoryDocumentStore()
    llm = MockLLMAdapter()
    cache = InMemorySemanticCacheAdapter(
        similarity_threshold=similarity_threshold,
        max_entries=500,
    )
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
    rag_grounded_hits = 0
    rag_cache_hits = 0
    cache_hits_exact = 0
    cache_candidates_exact = 0
    cache_hits_paraphrase = 0
    cache_candidates_paraphrase = 0
    webhook_total = 0
    routing_correct = 0
    failed_queries = 0
    prompt_tokens_total = 0
    completion_tokens_total = 0

    cold_latencies: list[float] = []
    warm_latencies: list[float] = []
    all_latencies: list[float] = []

    for item in queries_spec:
        question: str = item["question"]
        expected_route: str = item["expected_route"]
        expected_doc_title: str | None = item.get("expected_doc_title")
        expected_keywords: list[str] = item.get("expected_keywords", [])
        cache_type: str | None = item.get("cache_type")

        if cache_type == "exact":
            cache_candidates_exact += 1
        elif cache_type == "paraphrase":
            cache_candidates_paraphrase += 1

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

        t0 = time.perf_counter()
        run = await agent_uc.execute(Query(text=question, top_k=5))
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        all_latencies.append(elapsed_ms)

        if run.status != RunStatus.COMPLETED:
            failed_queries += 1

        if run.route is not None and run.route.value == expected_route:
            routing_correct += 1

        prompt_tokens_total += run.token_usage.prompt_tokens
        completion_tokens_total += run.token_usage.completion_tokens

        if expected_route == "rag":
            if run.cache_hit:
                rag_cache_hits += 1
                warm_latencies.append(elapsed_ms)
                if cache_type == "exact":
                    cache_hits_exact += 1
                elif cache_type == "paraphrase":
                    cache_hits_paraphrase += 1
            else:
                cold_latencies.append(elapsed_ms)

            valid_citations = (
                run.status == RunStatus.COMPLETED
                and len(run.citations) >= 1
                and all(str(c.document_id) in doc_titles_by_id for c in run.citations)
            )
            if valid_citations:
                rag_grounded_hits += 1

    return _build_report(
        mode="ci-smoke",
        base_url=None,
        total_documents=len(documents_spec),
        total_chunks=total_chunks,
        total_queries=len(queries_spec),
        rag_total=rag_total,
        webhook_total=webhook_total,
        failed_queries=failed_queries,
        rag_recall_hits=rag_recall_hits,
        rag_grounded_hits=rag_grounded_hits,
        routing_correct=routing_correct,
        rag_cache_hits=rag_cache_hits,
        cache_hits_exact=cache_hits_exact,
        cache_candidates_exact=cache_candidates_exact,
        cache_hits_paraphrase=cache_hits_paraphrase,
        cache_candidates_paraphrase=cache_candidates_paraphrase,
        prompt_tokens_total=prompt_tokens_total,
        completion_tokens_total=completion_tokens_total,
        cold_latencies=cold_latencies,
        warm_latencies=warm_latencies,
        all_latencies=all_latencies,
    )


async def _post_query_with_retry(
    client: httpx.AsyncClient,
    question: str,
    *,
    max_attempts: int = 5,
) -> tuple[dict[str, Any], float]:
    """Execute POST /query with polite retry on transient HTTP 429/5xx rate limits."""
    retry_delays = (12.0, 20.0, 30.0, 45.0)
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        t0 = time.perf_counter()
        try:
            resp = await client.post("/query", json={"text": question, "top_k": 5})
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if resp.status_code in {429, 500, 502, 503, 504} and attempt < max_attempts - 1:
                wait_s = retry_delays[min(attempt, len(retry_delays) - 1)]
                print(
                    f"  [retry {attempt + 1}/{max_attempts - 1}] HTTP {resp.status_code}, "
                    f"sleeping {wait_s:.0f}s...",
                    flush=True,
                )
                await asyncio.sleep(wait_s)
                continue
            resp.raise_for_status()
            return dict(resp.json()), elapsed_ms
        except httpx.HTTPError as exc:
            last_exc = exc
            if attempt < max_attempts - 1:
                wait_s = retry_delays[min(attempt, len(retry_delays) - 1)]
                print(
                    f"  [retry {attempt + 1}/{max_attempts - 1}] {exc}, sleeping {wait_s:.0f}s...",
                    flush=True,
                )
                await asyncio.sleep(wait_s)
                continue
            raise
    raise RuntimeError(f"Query failed after {max_attempts} attempts: {last_exc}")


async def run_live_benchmark(
    dataset_path: Path,
    base_url: str,
    *,
    timeout_s: float = 60.0,
    delay_s: float = 0.0,
) -> BenchmarkReport:
    """Run live end-to-end benchmark against the Docker stack (/ingest + /query)."""
    raw_data: dict[str, Any] = json.loads(dataset_path.read_text(encoding="utf-8"))
    documents_spec: list[dict[str, Any]] = raw_data["documents"]
    queries_spec: list[dict[str, Any]] = raw_data["queries"]
    normalized_url = base_url.rstrip("/")

    async with httpx.AsyncClient(base_url=normalized_url, timeout=timeout_s) as client:
        health_resp = await client.get("/health")
        health_resp.raise_for_status()

        doc_titles_by_id: dict[str, str] = {}
        corpus_titles: set[str] = set()
        total_chunks = 0
        for doc_item in documents_spec:
            ingest_resp = await client.post(
                "/ingest",
                json={
                    "title": doc_item["title"],
                    "source_type": doc_item.get("source_type", "markdown"),
                    "content": doc_item["content"],
                },
            )
            ingest_resp.raise_for_status()
            ingest_data = ingest_resp.json()
            doc_titles_by_id[str(ingest_data["document_id"])] = str(ingest_data["title"])
            corpus_titles.add(str(ingest_data["title"]))
            total_chunks += int(ingest_data["chunk_count"])

        rag_total = 0
        rag_recall_hits = 0
        rag_grounded_hits = 0
        rag_cache_hits = 0
        cache_hits_exact = 0
        cache_candidates_exact = 0
        cache_hits_paraphrase = 0
        cache_candidates_paraphrase = 0
        webhook_total = 0
        routing_correct = 0
        failed_queries = 0
        prompt_tokens_total = 0
        completion_tokens_total = 0

        cold_latencies: list[float] = []
        warm_latencies: list[float] = []
        all_latencies: list[float] = []

        for idx, item in enumerate(queries_spec, start=1):
            question: str = item["question"]
            expected_route: str = item["expected_route"]
            expected_doc_title: str | None = item.get("expected_doc_title")
            expected_keywords: list[str] = item.get("expected_keywords", [])
            cache_type: str | None = item.get("cache_type")

            if cache_type == "exact":
                cache_candidates_exact += 1
            elif cache_type == "paraphrase":
                cache_candidates_paraphrase += 1

            data, elapsed_ms = await _post_query_with_retry(client, question)
            all_latencies.append(elapsed_ms)

            status_val = str(data.get("status", ""))
            route_val = data.get("route")
            cache_hit = bool(data.get("cache_hit", False))
            citations: list[dict[str, Any]] = list(data.get("citations", []))
            token_usage: dict[str, Any] = dict(data.get("token_usage", {}))
            print(
                f"  [{idx}/{len(queries_spec)}] {item['id']} route={route_val} "
                f"cache_hit={cache_hit} {elapsed_ms:.1f}ms "
                f"tok={token_usage.get('total_tokens', 0)}",
                flush=True,
            )

            if status_val != "completed":
                failed_queries += 1

            if route_val == expected_route:
                routing_correct += 1

            prompt_tokens_total += int(token_usage.get("prompt_tokens", 0))
            completion_tokens_total += int(token_usage.get("completion_tokens", 0))

            if expected_route == "rag":
                rag_total += 1
                if cache_hit:
                    rag_cache_hits += 1
                    warm_latencies.append(elapsed_ms)
                    if cache_type == "exact":
                        cache_hits_exact += 1
                    elif cache_type == "paraphrase":
                        cache_hits_paraphrase += 1
                else:
                    cold_latencies.append(elapsed_ms)

                matched_doc = any(c.get("document_title") == expected_doc_title for c in citations)
                combined_text = " ".join(
                    [str(c.get("excerpt", "")) for c in citations] + [str(data.get("answer") or "")]
                ).lower()
                matched_kw = not expected_keywords or any(
                    kw.lower() in combined_text for kw in expected_keywords
                )
                if matched_doc and matched_kw:
                    rag_recall_hits += 1

                valid_citations = (
                    status_val == "completed"
                    and len(citations) >= 1
                    and all(
                        str(c.get("document_id")) in doc_titles_by_id
                        or str(c.get("document_title")) in corpus_titles
                        for c in citations
                    )
                )
                if valid_citations:
                    rag_grounded_hits += 1

                if not cache_hit and delay_s > 0:
                    await asyncio.sleep(delay_s)
            else:
                webhook_total += 1

    return _build_report(
        mode="live",
        base_url=normalized_url,
        total_documents=len(documents_spec),
        total_chunks=total_chunks,
        total_queries=len(queries_spec),
        rag_total=rag_total,
        webhook_total=webhook_total,
        failed_queries=failed_queries,
        rag_recall_hits=rag_recall_hits,
        rag_grounded_hits=rag_grounded_hits,
        routing_correct=routing_correct,
        rag_cache_hits=rag_cache_hits,
        cache_hits_exact=cache_hits_exact,
        cache_candidates_exact=cache_candidates_exact,
        cache_hits_paraphrase=cache_hits_paraphrase,
        cache_candidates_paraphrase=cache_candidates_paraphrase,
        prompt_tokens_total=prompt_tokens_total,
        completion_tokens_total=completion_tokens_total,
        cold_latencies=cold_latencies,
        warm_latencies=warm_latencies,
        all_latencies=all_latencies,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AgentFlow Studio LLMOps benchmark.")
    parser.add_argument(
        "--mode",
        choices=["ci-smoke", "live"],
        default="ci-smoke",
        help="Execution mode: deterministic in-memory ci-smoke (default) or live Docker API.",
    )
    parser.add_argument(
        "--base-url",
        type=str,
        default="http://localhost:8000",
        help="Base URL of the running AgentFlow API (used with --mode live).",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=_ROOT / "scripts" / "eval_dataset.json",
        help="Path to the evaluation dataset JSON file.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Path to write JSON benchmark results (defaults per mode).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=60.0,
        help="HTTP request timeout in seconds for --mode live.",
    )
    parser.add_argument(
        "--delay-s",
        type=float,
        default=0.0,
        help="Optional pause in seconds between cold LLM queries in --mode live.",
    )
    parser.add_argument(
        "--ci-smoke",
        action="store_true",
        help="Assert minimum quality thresholds and fail with non-zero exit code if unmet.",
    )
    args = parser.parse_args()

    mode: str = args.mode
    output_path: Path = args.output or (
        _ROOT / "scripts" / "live_benchmark_results.json"
        if mode == "live"
        else _ROOT / "scripts" / "benchmark_results.json"
    )

    if mode == "live":
        report = asyncio.run(
            run_live_benchmark(
                args.dataset,
                base_url=args.base_url,
                timeout_s=args.timeout,
                delay_s=args.delay_s,
            )
        )
    else:
        report = asyncio.run(run_ci_smoke_benchmark(args.dataset))

    payload = asdict(report)
    output_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    header = (
        f"=== AgentFlow Studio LLMOps Benchmark ({report.mode}"
        + (f" @ {report.base_url}" if report.base_url else "")
        + ") ==="
    )
    print(header)
    print(
        f"Corpus:                    {report.total_documents} docs / {report.total_chunks} chunks"
    )
    print(
        f"Queries:                   {report.total_queries} "
        f"(RAG={report.rag_queries}, Webhook={report.webhook_queries}, "
        f"Failed={report.failed_queries})"
    )
    print(f"Recall@5:                  {report.recall_at_5 * 100:.1f}%")
    print(f"Citation Grounding Rate:   {report.citation_grounding_rate * 100:.1f}%")
    print(f"Routing Accuracy:          {report.routing_accuracy * 100:.1f}%")
    print(
        f"Semantic Cache Hit Rate:   {report.cache_hit_rate * 100:.1f}% "
        f"({report.cache_hits_total}/{report.rag_queries} RAG; "
        f"exact={report.cache_hits_exact}/{report.cache_candidates_exact}, "
        f"paraphrase={report.cache_hits_paraphrase}/{report.cache_candidates_paraphrase})"
    )
    print(f"LLM Call Reduction:        {report.llm_call_reduction_pct:.1f}%")
    print(
        f"Tokens Consumed / Saved:   {report.total_tokens} "
        f"(prompt={report.prompt_tokens_total}, completion={report.completion_tokens_total}) / "
        f"~{report.estimated_tokens_saved} saved"
    )
    print(
        f"Cold Latency (P50/P95):    {report.cold_latency_p50_ms:.2f} ms / "
        f"{report.cold_latency_p95_ms:.2f} ms"
    )
    print(
        f"Warm Latency (P50/P95):    {report.warm_latency_p50_ms:.2f} ms / "
        f"{report.warm_latency_p95_ms:.2f} ms"
    )
    print(
        f"Overall (P50/P95):         {report.overall_latency_p50_ms:.2f} ms / "
        f"{report.overall_latency_p95_ms:.2f} ms"
    )
    print(f"Results written to:        {output_path}")

    if args.ci_smoke:
        if report.recall_at_5 < 0.85:
            print(f"FAIL: Recall@5 {report.recall_at_5:.2f} < 0.85", file=sys.stderr)
            return 1
        if report.citation_grounding_rate < 0.95:
            print(
                f"FAIL: Citation Grounding Rate {report.citation_grounding_rate:.2f} < 0.95",
                file=sys.stderr,
            )
            return 1
        if report.routing_accuracy < 0.95:
            print(f"FAIL: Routing Accuracy {report.routing_accuracy:.2f} < 0.95", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
