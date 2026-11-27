"""Prometheus metrics instrumentation for AgentFlow Studio."""

from prometheus_client import CollectorRegistry, Counter, Histogram

from agentflow.domain.entities import AgentRoute, AgentRun
from agentflow.domain.value_objects import RunStatus

_DEFAULT_LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
_PROMPT_TOKEN_COST_USD = 0.000001
_COMPLETION_TOKEN_COST_USD = 0.000002


class AgentFlowMetrics:
    """Encapsulates Prometheus metrics for API latency, tokens, cache hits, and webhooks."""

    def __init__(self, registry: CollectorRegistry | None = None) -> None:
        self.registry = registry or CollectorRegistry(auto_describe=True)

        self.request_latency_seconds = Histogram(
            "agentflow_request_latency_seconds",
            "End-to-end request latency in seconds",
            labelnames=("endpoint", "route", "status"),
            buckets=_DEFAULT_LATENCY_BUCKETS,
            registry=self.registry,
        )
        self.requests_total = Counter(
            "agentflow_requests_total",
            "Total number of API requests",
            labelnames=("endpoint", "route", "status"),
            registry=self.registry,
        )
        self.tokens_total = Counter(
            "agentflow_tokens_total",
            "Total LLM tokens consumed",
            labelnames=("type",),
            registry=self.registry,
        )
        self.cache_hits_total = Counter(
            "agentflow_cache_hits_total",
            "Total semantic cache hits",
            registry=self.registry,
        )
        self.cache_misses_total = Counter(
            "agentflow_cache_misses_total",
            "Total semantic cache misses",
            registry=self.registry,
        )
        self.webhook_deliveries_total = Counter(
            "agentflow_webhook_deliveries_total",
            "Total webhook deliveries attempted",
            labelnames=("status",),
            registry=self.registry,
        )
        self.webhook_errors_total = Counter(
            "agentflow_webhook_errors_total",
            "Total webhook delivery failures",
            registry=self.registry,
        )
        self.ingest_documents_total = Counter(
            "agentflow_ingest_documents_total",
            "Total documents ingested",
            labelnames=("source_type", "status"),
            registry=self.registry,
        )
        self.ingest_chunks_total = Counter(
            "agentflow_ingest_chunks_total",
            "Total document chunks indexed",
            registry=self.registry,
        )
        self.estimated_cost_usd_total = Counter(
            "agentflow_estimated_cost_usd_total",
            "Simulated cumulative inference cost in USD",
            registry=self.registry,
        )

    def record_agent_run(self, endpoint: str, run: AgentRun, duration_seconds: float) -> None:
        """Record latency, request count, tokens, cache hit/miss, and webhook stats for a run."""
        route_label = run.route.value if run.route is not None else "unknown"
        status_label = run.status.value

        self.request_latency_seconds.labels(
            endpoint=endpoint,
            route=route_label,
            status=status_label,
        ).observe(max(0.0, duration_seconds))
        self.requests_total.labels(
            endpoint=endpoint,
            route=route_label,
            status=status_label,
        ).inc()

        if run.route == AgentRoute.RAG:
            if run.cache_hit:
                self.cache_hits_total.inc()
            else:
                self.cache_misses_total.inc()

        if run.route == AgentRoute.WEBHOOK:
            if run.status == RunStatus.COMPLETED:
                self.webhook_deliveries_total.labels(status="success").inc()
            else:
                self.webhook_deliveries_total.labels(status="error").inc()
                self.webhook_errors_total.inc()

        prompt_tokens = run.token_usage.prompt_tokens
        completion_tokens = run.token_usage.completion_tokens
        if prompt_tokens > 0:
            self.tokens_total.labels(type="prompt").inc(prompt_tokens)
        if completion_tokens > 0:
            self.tokens_total.labels(type="completion").inc(completion_tokens)

        estimated_cost = (
            prompt_tokens * _PROMPT_TOKEN_COST_USD + completion_tokens * _COMPLETION_TOKEN_COST_USD
        )
        if estimated_cost > 0:
            self.estimated_cost_usd_total.inc(estimated_cost)

    def record_ingest(self, source_type: str, chunk_count: int, *, success: bool) -> None:
        """Record document ingestion outcome and chunk count."""
        status_label = "success" if success else "error"
        self.ingest_documents_total.labels(source_type=source_type, status=status_label).inc()
        if success and chunk_count > 0:
            self.ingest_chunks_total.inc(chunk_count)
