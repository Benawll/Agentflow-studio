import { useCallback, useEffect, useState } from "react";
import { fetchHealth, fetchMetrics, streamQuery } from "./api/client";
import { ChatPanel } from "./components/ChatPanel";
import { DocumentUploadPanel } from "./components/DocumentUploadPanel";
import { MetricsPanel } from "./components/MetricsPanel";
import { TraceInspector } from "./components/TraceInspector";
import type {
  ChatMessage,
  Citation,
  IngestResponse,
  MetricsSummary,
  TraceStep,
} from "./types/agentflow";

type ThemePreference = "system" | "light" | "dark";

function getSystemPrefersDark(): boolean {
  if (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function"
  ) {
    return window.matchMedia("(prefers-color-scheme: dark)").matches;
  }
  return false;
}

export function App() {
  const [theme, setTheme] = useState<ThemePreference>(() => {
    if (
      typeof window !== "undefined" &&
      typeof window.localStorage?.getItem === "function"
    ) {
      const saved = window.localStorage.getItem("agentflow-theme");
      if (saved === "light" || saved === "dark" || saved === "system") {
        return saved;
      }
    }
    return "system";
  });
  const [healthStatus, setHealthStatus] = useState<
    "checking" | "online" | "offline"
  >("checking");
  const [ingestedDocs, setIngestedDocs] = useState<IngestResponse[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [activeTrace, setActiveTrace] = useState<TraceStep[]>([]);
  const [selectedCitation, setSelectedCitation] = useState<Citation | null>(
    null
  );
  const [isStreaming, setIsStreaming] = useState(false);
  const [metrics, setMetrics] = useState<MetricsSummary | null>(null);
  const [metricsLoading, setMetricsLoading] = useState(false);
  const [metricsError, setMetricsError] = useState<string | null>(null);

  const refreshMetrics = useCallback(async () => {
    setMetricsLoading(true);
    setMetricsError(null);
    try {
      const summary = await fetchMetrics();
      setMetrics(summary);
    } catch (err) {
      setMetricsError(
        err instanceof Error ? err.message : "Failed to load metrics"
      );
    } finally {
      setMetricsLoading(false);
    }
  }, []);

  useEffect(() => {
    const applyTheme = () => {
      const isDark =
        theme === "dark" || (theme === "system" && getSystemPrefersDark());
      document.documentElement.classList.toggle("dark", isDark);
    };

    applyTheme();

    if (typeof window.localStorage?.setItem === "function") {
      window.localStorage.setItem("agentflow-theme", theme);
    }

    if (theme !== "system" || typeof window.matchMedia !== "function") {
      return;
    }

    const mediaQuery = window.matchMedia("(prefers-color-scheme: dark)");
    mediaQuery.addEventListener("change", applyTheme);
    return () => {
      mediaQuery.removeEventListener("change", applyTheme);
    };
  }, [theme]);

  useEffect(() => {
    let cancelled = false;
    async function bootstrap() {
      try {
        const health = await fetchHealth();
        if (!cancelled) {
          setHealthStatus(health.status === "ok" ? "online" : "offline");
        }
      } catch {
        if (!cancelled) {
          setHealthStatus("offline");
        }
      }
      if (!cancelled) {
        await refreshMetrics();
      }
    }
    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, [refreshMetrics]);

  function handleIngested(doc: IngestResponse) {
    setIngestedDocs((prev) => [doc, ...prev]);
    void refreshMetrics();
  }

  async function handleSendQuery(text: string, topK: number) {
    const userMsgId = `user-${Date.now()}`;
    const assistantMsgId = `assistant-${Date.now() + 1}`;

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: text },
      { id: assistantMsgId, role: "assistant", content: "", trace: [] },
    ]);
    setActiveTrace([]);
    setSelectedCitation(null);
    setIsStreaming(true);

    try {
      await streamQuery(
        { text, top_k: topK },
        {
          onStep: (step) => {
            setActiveTrace((prev) => [...prev, step]);
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? { ...msg, trace: [...(msg.trace ?? []), step] }
                  : msg
              )
            );
          },
          onAnswer: (payload) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? {
                      ...msg,
                      content: payload.answer ?? "",
                      citations: payload.citations,
                      cacheHit: payload.cache_hit,
                    }
                  : msg
              )
            );
          },
          onDone: (payload) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? {
                      ...msg,
                      status: payload.status,
                      route: payload.route,
                      tokenUsage: payload.token_usage,
                      error: payload.error_message ?? null,
                    }
                  : msg
              )
            );
          },
        }
      );
      await refreshMetrics();
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : "Query execution failed.";
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === assistantMsgId ? { ...msg, error: errorMessage } : msg
        )
      );
    } finally {
      setIsStreaming(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-zinc-950 dark:text-zinc-100">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white dark:border-zinc-800 dark:bg-zinc-900">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-2.5 lg:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-7 w-7 items-center justify-center rounded-md border border-slate-200 bg-slate-900 text-white dark:border-zinc-700 dark:bg-zinc-800">
              <svg
                aria-hidden="true"
                viewBox="0 0 20 20"
                fill="none"
                className="h-4 w-4"
              >
                <path
                  d="M4 5.5h5v4H4v-4Zm7 5h5v4h-5v-4ZM9 7.5h2.5a1 1 0 0 1 1 1v2"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-sm font-semibold tracking-tight text-slate-900 dark:text-zinc-100">
                AgentFlow Studio
              </h1>
              <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-medium text-slate-600 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
                LLMOps · Hybrid RAG
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3 text-xs">
            <div className="flex items-center gap-2">
              <span className="text-slate-500 dark:text-zinc-400">API</span>
              <span
                className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 font-mono text-[11px] font-medium ${
                  healthStatus === "online"
                    ? "border-teal-200 bg-teal-50 text-teal-800 dark:border-teal-900 dark:bg-teal-950/60 dark:text-teal-300"
                    : healthStatus === "offline"
                      ? "border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300"
                      : "border-slate-200 bg-slate-100 text-slate-600 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-300"
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    healthStatus === "online"
                      ? "bg-teal-600 dark:bg-teal-400"
                      : healthStatus === "offline"
                        ? "bg-red-600 dark:bg-red-400"
                        : "bg-slate-400 dark:bg-zinc-400"
                  }`}
                />
                {healthStatus}
              </span>
            </div>

            <div
              role="group"
              aria-label="Theme preference"
              className="inline-flex rounded-md border border-slate-200 bg-slate-100 p-0.5 text-[11px] dark:border-zinc-700 dark:bg-zinc-800"
            >
              {(["system", "light", "dark"] as const).map((option) => {
                const isActive = theme === option;
                return (
                  <button
                    key={option}
                    type="button"
                    aria-pressed={isActive}
                    onClick={() => setTheme(option)}
                    className={`rounded px-2 py-0.5 font-medium capitalize transition ${
                      isActive
                        ? "bg-white text-slate-900 shadow-xs dark:bg-zinc-900 dark:text-zinc-100"
                        : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-200"
                    }`}
                  >
                    {option}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-[1440px] grid-cols-1 gap-4 p-4 lg:grid-cols-12 lg:p-5">
        <div className="lg:col-span-3">
          <DocumentUploadPanel
            ingestedDocs={ingestedDocs}
            onIngested={handleIngested}
          />
        </div>
        <div className="lg:col-span-6">
          <ChatPanel
            messages={messages}
            isStreaming={isStreaming}
            selectedCitation={selectedCitation}
            onSendQuery={handleSendQuery}
            onSelectCitation={setSelectedCitation}
          />
        </div>
        <div className="flex flex-col gap-4 lg:col-span-3">
          <TraceInspector
            trace={activeTrace}
            selectedCitation={selectedCitation}
            onClearCitation={() => setSelectedCitation(null)}
          />
          <MetricsPanel
            metrics={metrics}
            isLoading={metricsLoading}
            error={metricsError}
            onRefresh={() => void refreshMetrics()}
          />
        </div>
      </main>
    </div>
  );
}

export default App;
