import { useState, type FormEvent } from "react";
import type { ChatMessage, Citation } from "../types/agentflow";

interface ChatPanelProps {
  messages: ChatMessage[];
  isStreaming: boolean;
  selectedCitation: Citation | null;
  onSendQuery: (text: string, topK: number) => Promise<void>;
  onSelectCitation: (citation: Citation) => void;
}

export function ChatPanel({
  messages,
  isStreaming,
  selectedCitation,
  onSendQuery,
  onSelectCitation,
}: ChatPanelProps) {
  const [input, setInput] = useState("");
  const [topK, setTopK] = useState(5);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isStreaming) {
      return;
    }
    setInput("");
    await onSendQuery(trimmed, topK);
  }

  return (
    <section
      aria-label="Agent Chat"
      className="flex h-full min-h-[520px] flex-col rounded-2xl border border-slate-800 bg-slate-900/70"
    >
      <header className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-white">
            Hybrid RAG &amp; Agent Workspace
          </h2>
          <p className="text-xs text-slate-400">
            Ask a grounded question or trigger a SaaS webhook action
          </p>
        </div>
        {isStreaming && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium text-amber-300">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-amber-400" />
            Streaming
          </span>
        )}
      </header>

      <div className="flex flex-1 flex-col gap-3 overflow-y-auto p-4">
        {messages.length === 0 ? (
          <div className="my-auto flex flex-col items-center justify-center text-center">
            <p className="text-sm font-medium text-slate-300">
              Start a conversation with AgentFlow
            </p>
            <p className="mt-1 max-w-md text-xs text-slate-500">
              Index a document on the left, then ask questions to inspect
              reciprocal rank fusion citations, LangGraph trace steps, and
              semantic cache hits.
            </p>
          </div>
        ) : (
          messages.map((message) => (
            <article
              key={message.id}
              className={`flex flex-col gap-2 rounded-xl border p-3.5 text-sm ${
                message.role === "user"
                  ? "ml-8 border-emerald-500/20 bg-emerald-950/30 text-slate-100"
                  : "mr-4 border-slate-800 bg-slate-950/70 text-slate-200"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <span className="font-semibold uppercase tracking-wider text-slate-400">
                  {message.role === "user" ? "You" : "AgentFlow"}
                </span>
                {message.role === "assistant" && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    {message.route && (
                      <span className="rounded bg-indigo-500/15 px-2 py-0.5 font-mono text-indigo-300">
                        route: {message.route}
                      </span>
                    )}
                    {message.cacheHit && (
                      <span className="rounded bg-emerald-500/15 px-2 py-0.5 font-mono text-emerald-300">
                        cache hit
                      </span>
                    )}
                    {message.tokenUsage && (
                      <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-slate-300">
                        {message.tokenUsage.total_tokens} tok
                      </span>
                    )}
                  </div>
                )}
              </div>

              {message.error ? (
                <p className="text-xs text-rose-300">{message.error}</p>
              ) : (
                <p className="whitespace-pre-wrap leading-relaxed">
                  {message.content || (isStreaming ? "Thinking..." : "")}
                </p>
              )}

              {message.citations && message.citations.length > 0 && (
                <div className="mt-1 flex flex-wrap gap-1.5 border-t border-slate-800/80 pt-2">
                  <span className="self-center text-[11px] font-medium text-slate-400">
                    Citations:
                  </span>
                  {message.citations.map((citation, index) => {
                    const isSelected =
                      selectedCitation?.chunk_id === citation.chunk_id;
                    return (
                      <button
                        key={citation.chunk_id}
                        type="button"
                        onClick={() => onSelectCitation(citation)}
                        className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs transition ${
                          isSelected
                            ? "border-emerald-400 bg-emerald-500/20 text-emerald-200"
                            : "border-slate-700 bg-slate-900 text-slate-300 hover:border-emerald-500/50 hover:text-white"
                        }`}
                      >
                        <span className="font-mono text-emerald-400">
                          [{index + 1}]
                        </span>
                        <span className="max-w-[160px] truncate">
                          {citation.document_title}
                        </span>
                        <span className="font-mono text-[10px] text-slate-400">
                          {citation.score.toFixed(2)}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}
            </article>
          ))
        )}
      </div>

      <form
        onSubmit={handleSubmit}
        className="flex items-center gap-2 border-t border-slate-800 p-3"
      >
        <input
          type="text"
          aria-label="Query input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about indexed docs or trigger a webhook..."
          disabled={isStreaming}
          className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none disabled:opacity-50"
        />
        <label className="flex items-center gap-1.5 text-xs text-slate-400">
          <span>top_k</span>
          <select
            aria-label="Top K results"
            value={topK}
            onChange={(e) => setTopK(Number(e.target.value))}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-2 text-xs text-slate-200 focus:border-emerald-500 focus:outline-none"
          >
            <option value={3}>3</option>
            <option value={5}>5</option>
            <option value={10}>10</option>
          </select>
        </label>
        <button
          type="submit"
          disabled={isStreaming || !input.trim()}
          className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Send
        </button>
      </form>
    </section>
  );
}
