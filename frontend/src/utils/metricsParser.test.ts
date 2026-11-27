import { describe, expect, it } from "vitest";
import { parsePrometheusMetrics } from "./metricsParser";

const SAMPLE_PROMETHEUS_TEXT = `
# HELP agentflow_requests_total Total number of API requests
# TYPE agentflow_requests_total counter
agentflow_requests_total{endpoint="/query",route="rag",status="completed"} 4
agentflow_requests_total{endpoint="/query/stream",route="webhook",status="completed"} 1
agentflow_cache_hits_total 3
agentflow_cache_misses_total 1
agentflow_tokens_total{type="prompt"} 120
agentflow_tokens_total{type="completion"} 80
agentflow_ingest_documents_total{source_type="markdown",status="success"} 2
agentflow_ingest_documents_total{source_type="markdown",status="error"} 1
agentflow_ingest_chunks_total 14
agentflow_webhook_deliveries_total{status="success"} 1
agentflow_webhook_errors_total 0
agentflow_estimated_cost_usd_total 0.00028
agentflow_request_latency_seconds_sum{endpoint="/query",route="rag",status="completed"} 0.25
agentflow_request_latency_seconds_count{endpoint="/query",route="rag",status="completed"} 5
`;

describe("parsePrometheusMetrics", () => {
  it("parses counters, labels, cache hit rate, and average latency", () => {
    const summary = parsePrometheusMetrics(SAMPLE_PROMETHEUS_TEXT);

    expect(summary.requestsTotal).toBe(5);
    expect(summary.cacheHits).toBe(3);
    expect(summary.cacheMisses).toBe(1);
    expect(summary.cacheHitRate).toBeCloseTo(0.75);
    expect(summary.promptTokens).toBe(120);
    expect(summary.completionTokens).toBe(80);
    expect(summary.ingestedDocuments).toBe(2);
    expect(summary.ingestedChunks).toBe(14);
    expect(summary.webhookDeliveries).toBe(1);
    expect(summary.webhookErrors).toBe(0);
    expect(summary.estimatedCostUsd).toBeCloseTo(0.00028);
    expect(summary.avgLatencyMs).toBeCloseTo(50);
  });

  it("handles empty input without division by zero", () => {
    const summary = parsePrometheusMetrics("");
    expect(summary.requestsTotal).toBe(0);
    expect(summary.cacheHitRate).toBe(0);
    expect(summary.avgLatencyMs).toBe(0);
  });
});
