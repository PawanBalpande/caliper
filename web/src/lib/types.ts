// Mirrors api/src/caliper/schemas/trace.py and schemas/span.py. Pydantic
// serializes Decimal fields (cost_usd) as JSON strings, not numbers —
// verified against the actual response, not assumed — so parse with
// Number(...) before doing arithmetic or formatting.

export type SpanKind = "llm" | "retriever" | "tool" | "chain" | "embedding";
export type TraceStatus = "ok" | "error";

export interface TraceOut {
  id: string;
  name: string;
  status: TraceStatus;
  latency_ms: number | null;
  cost_usd: string | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  metadata: Record<string, unknown>;
  started_at: string;
}

export interface TraceListResponse {
  items: TraceOut[];
  next_cursor: string | null;
}

export interface SpanOut {
  id: string;
  parent_span_id: string | null;
  kind: SpanKind;
  name: string;
  input: unknown;
  output: unknown;
  attributes: Record<string, unknown>;
  status: TraceStatus;
  latency_ms: number | null;
  cost_usd: string | null;
  started_at: string;
}

export interface TraceDetailResponse {
  trace: TraceOut;
  spans: SpanOut[];
}

export interface StatsBucket {
  bucket_start: string;
  request_count: number;
  cost_usd: string;
  p50_latency_ms: number | null;
  p95_latency_ms: number | null;
}

export interface FailureModeCount {
  name: string;
  count: number;
}

export interface StatsResponse {
  buckets: StatsBucket[];
  top_error_trace_names: FailureModeCount[];
}

export interface TraceListFilters {
  status?: TraceStatus;
  min_latency_ms?: number;
  model?: string;
  start?: string;
  end?: string;
}
