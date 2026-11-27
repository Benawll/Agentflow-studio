import type {
  HealthResponse,
  IngestRequest,
  IngestResponse,
  MetricsSummary,
  QueryRequest,
  QueryResponse,
  SourceType,
  SseAnswerPayload,
  SseDonePayload,
  TraceStep,
} from "../types/agentflow";
import { parsePrometheusMetrics } from "../utils/metricsParser";

const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ??
  "/api";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as { detail?: string };
    if (typeof data.detail === "string" && data.detail.trim()) {
      return data.detail;
    }
  } catch {
    // Ignore non-JSON error bodies
  }
  return `Request failed with status ${response.status}`;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await fetch(`${API_BASE}/health`);
  if (!response.ok) {
    throw new ApiError(response.status, await parseErrorMessage(response));
  }
  return (await response.json()) as HealthResponse;
}

export async function fetchMetrics(): Promise<MetricsSummary> {
  const response = await fetch(`${API_BASE}/metrics`);
  if (!response.ok) {
    throw new ApiError(response.status, await parseErrorMessage(response));
  }
  const raw = await response.text();
  return parsePrometheusMetrics(raw);
}

export async function ingestText(payload: IngestRequest): Promise<IngestResponse> {
  const response = await fetch(`${API_BASE}/ingest`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    throw new ApiError(response.status, await parseErrorMessage(response));
  }
  return (await response.json()) as IngestResponse;
}

export async function ingestFile(
  file: File,
  title?: string,
  sourceType?: SourceType
): Promise<IngestResponse> {
  const formData = new FormData();
  formData.append("file", file);
  if (title && title.trim()) {
    formData.append("title", title.trim());
  }
  if (sourceType) {
    formData.append("source_type", sourceType);
  }

  const response = await fetch(`${API_BASE}/ingest/file`, {
    method: "POST",
    body: formData,
  });
  if (!response.ok) {
    throw new ApiError(response.status, await parseErrorMessage(response));
  }
  return (await response.json()) as IngestResponse;
}

export async function runQuery(payload: QueryRequest): Promise<QueryResponse> {
  const response = await fetch(`${API_BASE}/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    throw new ApiError(response.status, await parseErrorMessage(response));
  }
  return (await response.json()) as QueryResponse;
}

export interface StreamQueryCallbacks {
  onStep?: (step: TraceStep) => void;
  onAnswer?: (payload: SseAnswerPayload) => void;
  onDone?: (payload: SseDonePayload) => void;
}

function processSseBlock(block: string, callbacks: StreamQueryCallbacks): void {
  const lines = block.split(/\r?\n/);
  let eventName = "message";
  const dataLines: string[] = [];

  for (const line of lines) {
    if (line.startsWith("event:")) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trim());
    }
  }

  if (dataLines.length === 0) {
    return;
  }

  const parsed = JSON.parse(dataLines.join("\n")) as unknown;
  if (eventName === "step") {
    callbacks.onStep?.(parsed as TraceStep);
  } else if (eventName === "answer") {
    callbacks.onAnswer?.(parsed as SseAnswerPayload);
  } else if (eventName === "done") {
    callbacks.onDone?.(parsed as SseDonePayload);
  }
}

export async function streamQuery(
  payload: QueryRequest,
  callbacks: StreamQueryCallbacks
): Promise<void> {
  const response = await fetch(`${API_BASE}/query/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new ApiError(response.status, await parseErrorMessage(response));
  }

  if (!response.body) {
    const rawText = await response.text();
    for (const block of rawText.split(/\r?\n\r?\n/)) {
      if (block.trim()) {
        processSseBlock(block, callbacks);
      }
    }
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() ?? "";
    for (const block of parts) {
      if (block.trim()) {
        processSseBlock(block, callbacks);
      }
    }
  }

  if (buffer.trim()) {
    processSseBlock(buffer, callbacks);
  }
}
