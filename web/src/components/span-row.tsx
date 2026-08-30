"use client";

import { ChevronRight } from "lucide-react";
import { useState } from "react";
import { StatusBadge } from "@/components/status-badge";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { formatCost, formatLatency } from "@/lib/format";
import type { SpanKind } from "@/lib/types";
import type { WaterfallNode } from "@/lib/waterfall";

// Flat, muted, categorical — no gradients (SPEC.md §11). Lets you scan a
// waterfall for "which parts are LLM calls vs retrieval vs tool calls" at
// a glance.
const KIND_COLOR: Record<SpanKind, string> = {
  llm: "bg-blue-500/70",
  retriever: "bg-emerald-500/70",
  tool: "bg-amber-500/70",
  chain: "bg-zinc-400/70 dark:bg-zinc-500/70",
  embedding: "bg-purple-500/70",
};

function JsonBlock({ label, value }: { label: string; value: unknown }) {
  if (value === null || value === undefined) return null;
  return (
    <div className="flex flex-col gap-1">
      <span className="text-muted-foreground text-xs">{label}</span>
      <pre className="max-h-64 overflow-auto rounded-sm bg-muted p-2 font-mono text-xs">
        {JSON.stringify(value, null, 2)}
      </pre>
    </div>
  );
}

export function SpanRow({ node }: { node: WaterfallNode }) {
  const [open, setOpen] = useState(false);
  const { span, depth, offsetPct, widthPct } = node;

  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <CollapsibleTrigger
        render={<div />}
        nativeButton={false}
        className="flex cursor-pointer items-center gap-2 border-b py-1.5 pr-2 text-sm hover:bg-muted/50"
        style={{ paddingLeft: `${8 + depth * 16}px` }}
      >
        <ChevronRight
          className={`size-3.5 shrink-0 text-muted-foreground transition-transform ${open ? "rotate-90" : ""}`}
        />
        <span className="w-40 shrink-0 truncate font-mono text-xs">{span.name}</span>
        <span className="w-20 shrink-0 font-mono text-[10px] text-muted-foreground uppercase">
          {span.kind}
        </span>
        <div className="relative h-4 min-w-32 flex-1">
          <div
            className={`absolute h-4 rounded-sm ${KIND_COLOR[span.kind]}`}
            style={{ left: `${offsetPct}%`, width: `${widthPct}%` }}
            title={`${span.name}: ${formatLatency(span.latency_ms)}`}
          />
        </div>
        <span className="w-16 shrink-0 text-right font-mono text-xs">
          {formatLatency(span.latency_ms)}
        </span>
        <StatusBadge status={span.status} />
      </CollapsibleTrigger>
      <CollapsibleContent>
        <div
          className="flex flex-col gap-3 border-b bg-muted/30 py-3 pr-4"
          style={{ paddingLeft: `${8 + depth * 16 + 20}px` }}
        >
          <div className="flex gap-6 text-xs">
            <span>
              <span className="text-muted-foreground">cost </span>
              <span className="font-mono">{formatCost(span.cost_usd)}</span>
            </span>
            <span>
              <span className="text-muted-foreground">span id </span>
              <span className="font-mono">{span.id}</span>
            </span>
          </div>
          <JsonBlock label="input" value={span.input} />
          <JsonBlock label="output" value={span.output} />
          {Object.keys(span.attributes).length > 0 && (
            <JsonBlock label="attributes" value={span.attributes} />
          )}
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
}
