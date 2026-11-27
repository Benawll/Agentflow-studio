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
      className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900/70 p-4"
    >
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold text-white">LLMOps Metrics</h2>
          <p className="text-xs text-slate-400">
            Live Prometheus telemetry from /metrics
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={isLoading}
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs font-medium text-slate-200 transition hover:border-emerald-500/50 hover:text-white disabled:opacity-50"
        >
          {isLoading ? "Refreshing..." : "Refresh"}
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300"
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
        <p className="text-xs italic text-slate-500">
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
    <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
      <div className="text-[11px] text-slate-400">{label}</div>
      <div className="mt-0.5 font-mono text-sm font-semibold text-white">
        {value}
      </div>
      {sub && <div className="mt-0.5 font-mono text-[10px] text-slate-500">{sub}</div>}
    </div>
  );
}
