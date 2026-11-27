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

export function App() {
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
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3">
            <h1 className="text-lg font-bold tracking-tight text-white">
              AgentFlow Studio
            </h1>
            <span className="rounded-full border border-emerald-500/20 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-400">
              LLMOps &amp; Hybrid RAG
            </span>
          </div>
          <div className="flex items-center gap-2 text-xs">
            <span className="text-slate-400">API Status:</span>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[11px] ${
                healthStatus === "online"
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : healthStatus === "offline"
                    ? "border-rose-500/30 bg-rose-500/10 text-rose-300"
                    : "border-slate-700 bg-slate-800 text-slate-300"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  healthStatus === "online"
                    ? "bg-emerald-400"
                    : healthStatus === "offline"
                      ? "bg-rose-400"
                      : "bg-slate-400"
                }`}
              />
              {healthStatus}
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl grid-cols-1 gap-4 p-4 lg:grid-cols-12">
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
