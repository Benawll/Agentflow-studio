import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  fetchHealth,
  fetchMetrics,
  ingestFile,
  ingestText,
  runQuery,
  streamQuery,
} from "./client";

describe("API client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("fetches health status", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({ status: "ok", service: "agentflow", version: "0.1.0" }),
        { status: 200 }
      )
    );

    const health = await fetchHealth();
    expect(health.status).toBe("ok");
  });

  it("fetches and parses Prometheus metrics", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response("agentflow_requests_total{endpoint=\"/query\"} 2\n", {
        status: 200,
      })
    );

    const metrics = await fetchMetrics();
    expect(metrics.requestsTotal).toBe(2);
  });

  it("ingests raw text and throws ApiError on failure", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          document_id: "doc-1",
          title: "Doc",
          source_type: "markdown",
          chunk_count: 3,
        }),
        { status: 201 }
      )
    );

    const res = await ingestText({
      title: "Doc",
      source_type: "markdown",
      content: "Hello",
    });
    expect(res.chunk_count).toBe(3);

    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Empty document" }), { status: 400 })
    );

    await expect(
      ingestText({ title: "Bad", source_type: "markdown", content: " " })
    ).rejects.toThrowError(ApiError);
  });

  it("ingests a file via FormData", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          document_id: "doc-2",
          title: "guide.md",
          source_type: "markdown",
          chunk_count: 2,
        }),
        { status: 201 }
      )
    );

    const file = new File(["# Title\nBody"], "guide.md", {
      type: "text/markdown",
    });
    const res = await ingestFile(file, "Guide", "markdown");
    expect(res.title).toBe("guide.md");
  });

  it("runs synchronous query", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          run_id: "r1",
          query_id: "q1",
          status: "completed",
          route: "rag",
          answer: "42",
          cache_hit: false,
          citations: [],
          trace: [],
          token_usage: {
            prompt_tokens: 10,
            completion_tokens: 5,
            total_tokens: 15,
          },
        }),
        { status: 200 }
      )
    );

    const res = await runQuery({ text: "What is the answer?" });
    expect(res.answer).toBe("42");
  });

  it("streams SSE events from /query/stream", async () => {
    const encoder = new TextEncoder();
    const ssePayload = [
      'event: step\ndata: {"node_name":"router","latency_ms":1.2,"detail":"routed to rag","token_usage":{"prompt_tokens":2,"completion_tokens":1,"total_tokens":3}}\n\n',
      'event: answer\ndata: {"answer":"Grounded answer","citations":[],"cache_hit":true}\n\n',
      'event: done\ndata: {"run_id":"r1","query_id":"q1","status":"completed","route":"rag","token_usage":{"prompt_tokens":2,"completion_tokens":1,"total_tokens":3}}\n\n',
    ].join("");

    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(ssePayload));
        controller.close();
      },
    });

    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(stream, { status: 200 })
    );

    const steps: string[] = [];
    let answerText = "";
    let finalRoute: string | null = null;

    await streamQuery(
      { text: "hello" },
      {
        onStep: (step) => steps.push(step.node_name),
        onAnswer: (payload) => {
          answerText = payload.answer ?? "";
        },
        onDone: (payload) => {
          finalRoute = payload.route;
        },
      }
    );

    expect(steps).toEqual(["router"]);
    expect(answerText).toBe("Grounded answer");
    expect(finalRoute).toBe("rag");
  });
});
