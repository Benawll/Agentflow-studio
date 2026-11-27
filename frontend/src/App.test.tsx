import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import * as client from "./api/client";
import { App } from "./App";

describe("App", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders workspace, streams a query, and opens clickable citations", async () => {
    vi.spyOn(client, "fetchHealth").mockResolvedValue({
      status: "ok",
      service: "agentflow-studio",
      version: "0.1.0",
    });
    vi.spyOn(client, "fetchMetrics").mockResolvedValue({
      requestsTotal: 3,
      cacheHits: 2,
      cacheMisses: 1,
      cacheHitRate: 0.67,
      promptTokens: 50,
      completionTokens: 25,
      ingestedDocuments: 1,
      ingestedChunks: 4,
      webhookDeliveries: 0,
      webhookErrors: 0,
      estimatedCostUsd: 0.0001,
      avgLatencyMs: 12.4,
    });

    vi.spyOn(client, "streamQuery").mockImplementation(
      async (_payload, callbacks) => {
        callbacks.onStep?.({
          node_name: "hybrid_rag",
          latency_ms: 8.5,
          detail: "Retrieved 2 chunks via RRF",
          token_usage: {
            prompt_tokens: 20,
            completion_tokens: 10,
            total_tokens: 30,
          },
        });
        callbacks.onAnswer?.({
          answer: "Hexagonal architecture isolates the domain.",
          cache_hit: true,
          citations: [
            {
              document_id: "11111111-1111-1111-1111-111111111111",
              chunk_id: "22222222-2222-2222-2222-222222222222",
              document_title: "Architecture Guide",
              excerpt: "Domain entities depend on zero frameworks.",
              score: 0.94,
            },
          ],
        });
        callbacks.onDone?.({
          run_id: "run-1",
          query_id: "query-1",
          status: "completed",
          route: "rag",
          token_usage: {
            prompt_tokens: 20,
            completion_tokens: 10,
            total_tokens: 30,
          },
        });
      }
    );

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("online")).toBeInTheDocument();
    });

    expect(
      screen.getByRole("heading", { name: /AgentFlow Studio/i })
    ).toBeInTheDocument();
    expect(screen.getByText("67%")).toBeInTheDocument();

    const input = screen.getByLabelText(/Query input/i);
    fireEvent.change(input, {
      target: { value: "Explain hexagonal architecture" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Send$/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/Hexagonal architecture isolates the domain/i)
      ).toBeInTheDocument();
    });

    expect(screen.getByText(/1\. hybrid_rag/i)).toBeInTheDocument();
    expect(screen.getByText(/^cache hit$/i)).toBeInTheDocument();

    const citationButton = screen.getByRole("button", {
      name: /Architecture Guide/i,
    });
    fireEvent.click(citationButton);

    expect(
      screen.getByLabelText(/Selected Citation Detail/i)
    ).toHaveTextContent(/Domain entities depend on zero frameworks/i);
  });
});
