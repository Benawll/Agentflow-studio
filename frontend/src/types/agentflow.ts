export type SourceType = "markdown" | "pdf";

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
}

export interface IngestRequest {
  title: string;
  source_type: SourceType;
  content: string;
}

export interface IngestResponse {
  document_id: string;
  title: string;
  source_type: SourceType;
  chunk_count: number;
}

export interface QueryRequest {
  text: string;
  top_k?: number;
}

export interface Citation {
  document_id: string;
  chunk_id: string;
  document_title: string;
  excerpt: string;
  score: number;
}

export interface TokenUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
}

export interface TraceStep {
  node_name: string;
  latency_ms: number;
  detail: string;
  token_usage: TokenUsage;
}

export interface QueryResponse {
  run_id: string;
  query_id: string;
  status: string;
  route: string | null;
  answer: string | null;
  cache_hit: boolean;
  citations: Citation[];
  trace: TraceStep[];
  token_usage: TokenUsage;
  error_message?: string | null;
}

export interface SseAnswerPayload {
  answer: string | null;
  citations: Citation[];
  cache_hit: boolean;
}

export interface SseDonePayload {
  run_id: string;
  query_id: string;
  status: string;
  route: string | null;
  token_usage: TokenUsage;
  error_message?: string | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  trace?: TraceStep[];
  route?: string | null;
  cacheHit?: boolean;
  tokenUsage?: TokenUsage;
  status?: string;
  error?: string | null;
}

export interface MetricsSummary {
  requestsTotal: number;
  cacheHits: number;
  cacheMisses: number;
  cacheHitRate: number;
  promptTokens: number;
  completionTokens: number;
  ingestedDocuments: number;
  ingestedChunks: number;
  webhookDeliveries: number;
  webhookErrors: number;
  estimatedCostUsd: number;
  avgLatencyMs: number;
}
