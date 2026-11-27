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
      className="flex flex-col gap-4 rounded-2xl border border-slate-800 bg-slate-900/70 p-4"
    >
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold text-white">
            Agent Trace Inspector
          </h2>
          <p className="text-xs text-slate-400">
            LangGraph node execution &amp; citation grounding
          </p>
        </div>
        {trace.length > 0 && (
          <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-300">
            {totalLatencyMs.toFixed(1)} ms
          </span>
        )}
      </div>

      {selectedCitation && (
        <div
          aria-label="Selected Citation Detail"
          className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 p-3 text-xs"
        >
          <div className="flex items-start justify-between gap-2">
            <div>
              <span className="font-semibold text-emerald-300">
                {selectedCitation.document_title}
              </span>
              <div className="mt-0.5 font-mono text-[10px] text-slate-400">
                score: {selectedCitation.score.toFixed(3)} · chunk:{" "}
                {selectedCitation.chunk_id.slice(0, 8)}
              </div>
            </div>
            <button
              type="button"
              onClick={onClearCitation}
              className="rounded px-1.5 py-0.5 text-[11px] text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              Close
            </button>
          </div>
          <p className="mt-2 whitespace-pre-wrap rounded-lg bg-slate-950/80 p-2.5 text-slate-200">
            {selectedCitation.excerpt}
          </p>
        </div>
      )}

      {trace.length === 0 ? (
        <p className="text-xs italic text-slate-500">
          Run a query to inspect LangGraph execution steps.
        </p>
      ) : (
        <ol className="flex flex-col gap-2">
          {trace.map((step, index) => (
            <li
              key={`${step.node_name}-${index}`}
              className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono font-semibold text-indigo-300">
                  {index + 1}. {step.node_name}
                </span>
                <span className="font-mono text-[11px] text-slate-400">
                  {step.latency_ms.toFixed(2)} ms · {step.token_usage.total_tokens}{" "}
                  tok
                </span>
              </div>
              <p className="mt-1 text-slate-300">{step.detail}</p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
