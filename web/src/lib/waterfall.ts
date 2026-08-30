import type { SpanOut } from "@/lib/types";

export interface WaterfallNode {
  span: SpanOut;
  depth: number;
  offsetPct: number;
  widthPct: number;
}

/** Flattens the span tree into an ordered, depth-annotated list with each
 * span's horizontal position/width as a percentage of the trace's total
 * observed duration — the numbers a waterfall bar needs directly.
 *
 * A span whose parent isn't in this trace's own span list becomes a root
 * rather than being dropped, so a data gap doesn't hide it.
 */
export function buildWaterfall(spans: SpanOut[]): WaterfallNode[] {
  if (spans.length === 0) return [];

  const byId = new Map(spans.map((s) => [s.id, s]));
  const childrenByParent = new Map<string, SpanOut[]>();
  const roots: SpanOut[] = [];

  for (const span of spans) {
    const parentId = span.parent_span_id;
    if (parentId && byId.has(parentId)) {
      const siblings = childrenByParent.get(parentId) ?? [];
      siblings.push(span);
      childrenByParent.set(parentId, siblings);
    } else {
      roots.push(span);
    }
  }

  const byStartTime = (a: SpanOut, b: SpanOut) =>
    new Date(a.started_at).getTime() - new Date(b.started_at).getTime();
  roots.sort(byStartTime);
  for (const siblings of childrenByParent.values()) siblings.sort(byStartTime);

  const starts = spans.map((s) => new Date(s.started_at).getTime());
  const ends = spans.map((s) => new Date(s.started_at).getTime() + Math.max(s.latency_ms ?? 0, 0));
  const traceStart = Math.min(...starts);
  const traceDuration = Math.max(Math.max(...ends) - traceStart, 1);

  const result: WaterfallNode[] = [];

  function visit(span: SpanOut, depth: number) {
    const start = new Date(span.started_at).getTime();
    const duration = Math.max(span.latency_ms ?? 0, 0);
    result.push({
      span,
      depth,
      offsetPct: ((start - traceStart) / traceDuration) * 100,
      // Floor so a ~0ms span still renders a visible sliver.
      widthPct: Math.max((duration / traceDuration) * 100, 0.5),
    });
    for (const child of childrenByParent.get(span.id) ?? []) {
      visit(child, depth + 1);
    }
  }

  for (const root of roots) visit(root, 0);

  return result;
}
