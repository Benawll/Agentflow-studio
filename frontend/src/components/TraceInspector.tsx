import type { Citation, TraceStep } from "../types/agentflow";

interface TraceInspectorProps {
  trace: TraceStep[];
  selectedCitation: Citation | null;
  onClearCitation: () => void;
}

export function TraceInspector({
  trace,
  selectedCitation,
  onClearCitation,
}: TraceInspectorProps) {
  const totalLatencyMs = trace.reduce((sum, step) => sum + step.latency_ms, 0);

  return (
    <section
      aria-label="Trace Inspector"
      className="flex flex-col gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-zinc-800 dark:bg-zinc-900"
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-zinc-100">
            Agent Trace Inspector
          </h2>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
            LangGraph execution &amp; citation grounding
          </p>
        </div>
        {trace.length > 0 && (
          <span className="shrink-0 rounded border border-slate-200 bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-medium text-slate-700 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
            {totalLatencyMs.toFixed(1)} ms
          </span>
        )}
      </div>

      {selectedCitation && (
        <div
          aria-label="Selected Citation Detail"
          className="rounded-lg border border-blue-200 bg-blue-50/60 p-3 text-xs dark:border-blue-900 dark:bg-blue-950/35"
        >
          <div className="flex items-start justify-between gap-2">
            <div>
              <span className="font-semibold text-blue-950 dark:text-blue-200">
                {selectedCitation.document_title}
              </span>
              <div className="mt-0.5 font-mono text-[10px] text-slate-600 dark:text-zinc-400">
                score: {selectedCitation.score.toFixed(3)} · chunk:{" "}
                {selectedCitation.chunk_id.slice(0, 8)}
              </div>
            </div>
            <button
              type="button"
              onClick={onClearCitation}
              className="rounded px-1.5 py-0.5 text-[11px] font-medium text-slate-500 hover:bg-blue-100 hover:text-slate-900 dark:text-zinc-400 dark:hover:bg-blue-900/50 dark:hover:text-zinc-100"
            >
              Close
            </button>
          </div>
          <p className="mt-2 whitespace-pre-wrap rounded-md border border-blue-100 bg-white p-2.5 text-slate-800 dark:border-blue-900/60 dark:bg-zinc-950 dark:text-zinc-200">
            {selectedCitation.excerpt}
          </p>
        </div>
      )}

      {trace.length === 0 ? (
        <p className="text-xs text-slate-400 dark:text-zinc-500">
          Run a query to inspect LangGraph execution steps.
        </p>
      ) : (
        <ol className="flex flex-col gap-2">
          {trace.map((step, index) => (
            <li
              key={`${step.node_name}-${index}`}
              className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs dark:border-zinc-800 dark:bg-zinc-950"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono font-semibold text-indigo-700 dark:text-indigo-400">
                  {index + 1}. {step.node_name}
                </span>
                <span className="font-mono text-[11px] text-slate-500 dark:text-zinc-400">
                  {step.latency_ms.toFixed(2)} ms ·{" "}
                  {step.token_usage.total_tokens} tok
                </span>
              </div>
              <p className="mt-1 text-slate-700 dark:text-zinc-300">
                {step.detail}
              </p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
