"use client";

import { useQuery } from "@tanstack/react-query";
import type {
  StatsResponse,
  TraceDetailResponse,
  TraceListFilters,
  TraceListResponse,
} from "@/lib/types";

async function fetchJson<T>(url: string): Promise<T> {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`request to ${url} failed: ${response.status}`);
  }
  return response.json() as Promise<T>;
}

function buildTraceListUrl(
  cursor: string | null,
  limit: number,
  filters: TraceListFilters,
): string {
  const params = new URLSearchParams();
  params.set("limit", String(limit));
  if (cursor) params.set("cursor", cursor);
  if (filters.status) params.set("status", filters.status);
  if (filters.min_latency_ms !== undefined) {
    params.set("min_latency_ms", String(filters.min_latency_ms));
  }
  if (filters.model) params.set("model", filters.model);
  if (filters.start) params.set("start", filters.start);
  if (filters.end) params.set("end", filters.end);
  return `/api/traces?${params.toString()}`;
}

// SPEC.md §2 rules out a real-time streaming UI ("Polling is fine"), and
// §3 locks TanStack Query specifically for "caching + polling for free."
const TRACE_LIST_POLL_MS = 15_000;
const STATS_POLL_MS = 30_000;

export function useTraceList(cursor: string | null, limit: number, filters: TraceListFilters) {
  return useQuery({
    queryKey: ["traces", cursor, limit, filters],
    queryFn: () => fetchJson<TraceListResponse>(buildTraceListUrl(cursor, limit, filters)),
    refetchInterval: TRACE_LIST_POLL_MS,
  });
}

export function useTraceDetail(traceId: string) {
  return useQuery({
    queryKey: ["trace", traceId],
    queryFn: () => fetchJson<TraceDetailResponse>(`/api/traces/${traceId}`),
  });
}

export function useProjectStats(days = 7) {
  return useQuery({
    queryKey: ["stats", days],
    queryFn: () => fetchJson<StatsResponse>(`/api/stats?days=${days}`),
    refetchInterval: STATS_POLL_MS,
  });
}
