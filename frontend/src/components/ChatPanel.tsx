import { useState, type FormEvent } from "react";
import type { ChatMessage, Citation } from "../types/agentflow";
import { MarkdownContent } from "./MarkdownContent";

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
      className="flex h-full min-h-[540px] flex-col rounded-xl border border-slate-200 bg-white shadow-xs lg:h-[calc(100vh-5.75rem)] dark:border-zinc-800 dark:bg-zinc-900"
    >
      <header className="flex items-center justify-between border-b border-slate-200 px-4 py-3 dark:border-zinc-800">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-zinc-100">
            Hybrid RAG &amp; Agent Workspace
          </h2>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
            Ask a grounded question or trigger a SaaS webhook action
          </p>
        </div>
        {isStreaming && (
          <span className="inline-flex items-center gap-1.5 rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 font-mono text-[11px] font-medium text-amber-800 dark:border-amber-900 dark:bg-amber-950/60 dark:text-amber-300">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-amber-600 dark:bg-amber-400" />
            Streaming
          </span>
        )}
      </header>

      <div className="flex flex-1 flex-col gap-3 overflow-y-auto bg-slate-50/50 p-4 dark:bg-zinc-950/60">
        {messages.length === 0 ? (
          <div className="my-auto flex flex-col items-center justify-center px-4 text-center">
            <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 shadow-xs dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300">
              <svg
                aria-hidden="true"
                viewBox="0 0 20 20"
                fill="none"
                className="h-5 w-5"
              >
                <path
                  d="M4 6h12M4 10h8M4 14h10"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                />
              </svg>
            </div>
            <p className="text-sm font-semibold text-slate-800 dark:text-zinc-200">
              Start a conversation with AgentFlow
            </p>
            <p className="mt-1 max-w-md text-xs leading-relaxed text-slate-500 dark:text-zinc-400">
              Index a document in Knowledge Base, then query the pipeline to
              inspect RRF citations, LangGraph node execution, and semantic
              cache hits.
            </p>
            <div className="mt-4 grid max-w-md grid-cols-3 gap-2 text-left">
              <div className="rounded-lg border border-slate-200 bg-white px-2.5 py-2 dark:border-zinc-800 dark:bg-zinc-900">
                <div className="font-mono text-[10px] font-semibold uppercase tracking-wide text-slate-500 dark:text-zinc-400">
                  Retrieval
                </div>
                <div className="mt-0.5 text-[11px] font-medium text-slate-800 dark:text-zinc-200">
                  Dense + BM25 RRF
                </div>
              </div>
              <div className="rounded-lg border border-slate-200 bg-white px-2.5 py-2 dark:border-zinc-800 dark:bg-zinc-900">
                <div className="font-mono text-[10px] font-semibold uppercase tracking-wide text-slate-500 dark:text-zinc-400">
                  Execution
                </div>
                <div className="mt-0.5 text-[11px] font-medium text-slate-800 dark:text-zinc-200">
                  LangGraph Trace
                </div>
              </div>
              <div className="rounded-lg border border-slate-200 bg-white px-2.5 py-2 dark:border-zinc-800 dark:bg-zinc-900">
                <div className="font-mono text-[10px] font-semibold uppercase tracking-wide text-slate-500 dark:text-zinc-400">
                  Telemetry
                </div>
                <div className="mt-0.5 text-[11px] font-medium text-slate-800 dark:text-zinc-200">
                  Prometheus /metrics
                </div>
              </div>
            </div>
          </div>
        ) : (
          messages.map((message) => (
            <article
              key={message.id}
              className={`flex flex-col gap-2 rounded-xl border p-3.5 text-sm ${
                message.role === "user"
                  ? "ml-8 border-blue-200 bg-blue-50/70 text-slate-900 dark:border-blue-900/70 dark:bg-blue-950/35 dark:text-zinc-100"
                  : "mr-4 border-slate-200 bg-white text-slate-800 shadow-xs dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-200"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <span className="font-mono font-semibold uppercase tracking-wider text-slate-500 dark:text-zinc-400">
                  {message.role === "user" ? "You" : "AgentFlow"}
                </span>
                {message.role === "assistant" && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    {message.route && (
                      <span className="rounded border border-indigo-200 bg-indigo-50 px-1.5 py-0.5 font-mono text-[10px] font-medium text-indigo-700 dark:border-indigo-900 dark:bg-indigo-950/60 dark:text-indigo-300">
                        route: {message.route}
                      </span>
                    )}
                    {message.cacheHit && (
                      <span className="rounded border border-teal-200 bg-teal-50 px-1.5 py-0.5 font-mono text-[10px] font-medium text-teal-800 dark:border-teal-900 dark:bg-teal-950/60 dark:text-teal-300">
                        cache hit
                      </span>
                    )}
                    {message.tokenUsage && (
                      <span className="rounded border border-slate-200 bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-700 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
                        {message.tokenUsage.total_tokens} tok
                      </span>
                    )}
                  </div>
                )}
              </div>

              {message.error ? (
                <p className="rounded-md border border-red-200 bg-red-50 px-2.5 py-1.5 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300">
                  {message.error}
                </p>
              ) : message.role === "assistant" ? (
                message.content ? (
                  <MarkdownContent content={message.content} />
                ) : (
                  <p className="text-[13.5px] leading-relaxed text-slate-500 dark:text-zinc-400">
                    {isStreaming ? "Thinking..." : ""}
                  </p>
                )
              ) : (
                <p className="whitespace-pre-wrap text-[13.5px] leading-relaxed text-slate-800 dark:text-zinc-200">
                  {message.content}
                </p>
              )}

              {message.citations && message.citations.length > 0 && (
                <div className="mt-1 flex flex-wrap gap-1.5 border-t border-slate-200 pt-2.5 dark:border-zinc-800">
                  <span className="self-center text-[11px] font-medium text-slate-500 dark:text-zinc-400">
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
                        className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-xs transition ${
                          isSelected
                            ? "border-blue-600 bg-blue-50 text-blue-900 dark:border-blue-500 dark:bg-blue-950/60 dark:text-blue-200"
                            : "border-slate-200 bg-slate-50 text-slate-700 hover:border-slate-300 hover:bg-slate-100 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-300 dark:hover:border-zinc-600 dark:hover:bg-zinc-700"
                        }`}
                      >
                        <span className="font-mono text-[11px] font-semibold text-blue-700 dark:text-blue-400">
                          [{index + 1}]
                        </span>
                        <span className="max-w-[160px] truncate font-medium">
                          {citation.document_title}
                        </span>
                        <span className="font-mono text-[10px] text-slate-500 dark:text-zinc-400">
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
        className="flex items-center gap-2 border-t border-slate-200 bg-white p-3 dark:border-zinc-800 dark:bg-zinc-900"
      >
        <input
          type="text"
          aria-label="Query input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about indexed docs or trigger a webhook..."
          disabled={isStreaming}
          className="flex-1 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/15 focus:outline-none disabled:bg-slate-50 disabled:opacity-60 dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100 dark:placeholder:text-zinc-500 dark:disabled:bg-zinc-900"
        />
        <label className="flex items-center gap-1.5 text-xs text-slate-500 dark:text-zinc-400">
          <span className="font-mono">top_k</span>
          <select
            aria-label="Top K results"
            value={topK}
            onChange={(e) => setTopK(Number(e.target.value))}
            className="rounded-lg border border-slate-200 bg-white px-2 py-2 font-mono text-xs text-slate-800 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/15 focus:outline-none dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-200"
          >
            <option value={3}>3</option>
            <option value={5}>5</option>
            <option value={10}>10</option>
          </select>
        </label>
        <button
          type="submit"
          disabled={isStreaming || !input.trim()}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-blue-600 dark:hover:bg-blue-500"
        >
          Send
        </button>
      </form>
    </section>
  );
}
