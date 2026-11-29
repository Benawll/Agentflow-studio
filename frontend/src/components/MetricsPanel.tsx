import type { MetricsSummary } from "../types/agentflow";

interface MetricsPanelProps {
  metrics: MetricsSummary | null;
  isLoading: boolean;
  error: string | null;
  onRefresh: () => void;
}

export function MetricsPanel({
  metrics,
  isLoading,
  error,
  onRefresh,
}: MetricsPanelProps) {
  return (
    <section
      aria-label="Live Metrics"
      className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-zinc-800 dark:bg-zinc-900"
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-zinc-100">
            LLMOps Metrics
          </h2>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
            Live Prometheus telemetry from /metrics
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={isLoading}
          className="shrink-0 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-50 hover:text-slate-900 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200 dark:hover:border-zinc-600 dark:hover:bg-zinc-700 dark:hover:text-white"
        >
          {isLoading ? "Refreshing..." : "Refresh"}
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300"
        >
          {error}
        </div>
      )}

      {metrics ? (
        <div className="grid grid-cols-2 gap-2 text-xs">
          <MetricCard
            label="Requests"
            value={String(metrics.requestsTotal)}
          />
          <MetricCard
            label="Avg Latency"
            value={`${metrics.avgLatencyMs.toFixed(1)} ms`}
          />
          <MetricCard
            label="Cache Hit Rate"
            value={`${(metrics.cacheHitRate * 100).toFixed(0)}%`}
            sub={`${metrics.cacheHits} hit / ${metrics.cacheMisses} miss`}
          />
          <MetricCard
            label="Tokens"
            value={String(metrics.promptTokens + metrics.completionTokens)}
            sub={`${metrics.promptTokens}p / ${metrics.completionTokens}c`}
          />
          <MetricCard
            label="Indexed Docs"
            value={String(metrics.ingestedDocuments)}
            sub={`${metrics.ingestedChunks} chunks`}
          />
          <MetricCard
            label="Est. Cost"
            value={`$${metrics.estimatedCostUsd.toFixed(4)}`}
            sub={`${metrics.webhookDeliveries} webhooks (${metrics.webhookErrors} err)`}
          />
        </div>
      ) : (
        <p className="text-xs text-slate-400 dark:text-zinc-500">
          Metrics unavailable. Ensure backend API is running.
        </p>
      )}
    </section>
  );
}

interface MetricCardProps {
  label: string;
  value: string;
  sub?: string;
}

function MetricCard({ label, value, sub }: MetricCardProps) {
  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 dark:border-zinc-800 dark:bg-zinc-950">
      <div className="text-[11px] font-medium text-slate-500 dark:text-zinc-400">
        {label}
      </div>
      <div className="mt-0.5 font-mono text-sm font-semibold text-slate-900 dark:text-zinc-100">
        {value}
      </div>
      {sub && (
        <div className="mt-0.5 font-mono text-[10px] text-slate-500 dark:text-zinc-500">
          {sub}
        </div>
      )}
    </div>
  );
}
