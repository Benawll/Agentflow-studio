import type { MetricsSummary } from "../types/agentflow";

const METRIC_LINE_RE =
  /^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{([^}]*)\})?\s+([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)$/;

function parseLabels(rawLabels: string | undefined): Record<string, string> {
  if (!rawLabels) {
    return {};
  }
  const labels: Record<string, string> = {};
  const pairRe = /([a-zA-Z_][a-zA-Z0-9_]*)="([^"]*)"/g;
  let match: RegExpExecArray | null = pairRe.exec(rawLabels);
  while (match !== null) {
    labels[match[1]] = match[2];
    match = pairRe.exec(rawLabels);
  }
  return labels;
}

export function parsePrometheusMetrics(rawText: string): MetricsSummary {
  let requestsTotal = 0;
  let cacheHits = 0;
  let cacheMisses = 0;
  let promptTokens = 0;
  let completionTokens = 0;
  let ingestedDocuments = 0;
  let ingestedChunks = 0;
  let webhookDeliveries = 0;
  let webhookErrors = 0;
  let estimatedCostUsd = 0;
  let latencySumSeconds = 0;
  let latencyCount = 0;

  for (const rawLine of rawText.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) {
      continue;
    }
    const match = METRIC_LINE_RE.exec(line);
    if (!match) {
      continue;
    }
    const [, name, rawLabels, rawValue] = match;
    const value = Number(rawValue);
    if (!Number.isFinite(value)) {
      continue;
    }
    const labels = parseLabels(rawLabels);

    switch (name) {
      case "agentflow_requests_total":
        requestsTotal += value;
        break;
      case "agentflow_cache_hits_total":
        cacheHits += value;
        break;
      case "agentflow_cache_misses_total":
        cacheMisses += value;
        break;
      case "agentflow_tokens_total":
        if (labels.type === "prompt") {
          promptTokens += value;
        } else if (labels.type === "completion") {
          completionTokens += value;
        }
        break;
      case "agentflow_ingest_documents_total":
        if (labels.status === "success") {
          ingestedDocuments += value;
        }
        break;
      case "agentflow_ingest_chunks_total":
        ingestedChunks += value;
        break;
      case "agentflow_webhook_deliveries_total":
        webhookDeliveries += value;
        break;
      case "agentflow_webhook_errors_total":
        webhookErrors += value;
        break;
      case "agentflow_estimated_cost_usd_total":
        estimatedCostUsd += value;
        break;
      case "agentflow_request_latency_seconds_sum":
        latencySumSeconds += value;
        break;
      case "agentflow_request_latency_seconds_count":
        latencyCount += value;
        break;
      default:
        break;
    }
  }

  const totalCacheLookups = cacheHits + cacheMisses;
  const cacheHitRate = totalCacheLookups > 0 ? cacheHits / totalCacheLookups : 0;
  const avgLatencyMs =
    latencyCount > 0 ? (latencySumSeconds / latencyCount) * 1000 : 0;

  return {
    requestsTotal,
    cacheHits,
    cacheMisses,
    cacheHitRate,
    promptTokens,
    completionTokens,
    ingestedDocuments,
    ingestedChunks,
    webhookDeliveries,
    webhookErrors,
    estimatedCostUsd,
    avgLatencyMs,
  };
}
