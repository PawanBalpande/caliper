"use client";

import { Plus } from "lucide-react";
import { SpanRow } from "@/components/span-row";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { formatAbsoluteTime, formatCost, formatLatency, formatTokens } from "@/lib/format";
import { useTraceDetail } from "@/lib/queries";
import { buildWaterfall } from "@/lib/waterfall";

export function TraceDetailView({ traceId }: { traceId: string }) {
  const { data, isPending, isError } = useTraceDetail(traceId);

  if (isPending) {
    return (
      <div className="flex flex-col gap-3">
        <Skeleton className="h-6 w-64" />
        <Skeleton className="h-32 w-full" />
      </div>
    );
  }

  if (isError || !data) {
    return <p className="text-destructive text-sm">failed to load trace {traceId}</p>;
  }

  const { trace, spans } = data;
  const nodes = buildWaterfall(spans);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <div className="flex items-center gap-2">
            <h1 className="font-mono text-lg">{trace.name}</h1>
            <StatusBadge status={trace.status} />
          </div>
          <span className="font-mono text-muted-foreground text-xs">{trace.id}</span>
          <span className="text-muted-foreground text-xs">
            {formatAbsoluteTime(trace.started_at)}
          </span>
        </div>

        {/* Datasets don't exist until Phase 3 (SPEC.md §14) — the button
            is here per §11's screen spec, disabled rather than wired to
            nothing, with a tooltip explaining why. */}
        <Tooltip>
          <TooltipTrigger render={<span />}>
            <Button size="sm" disabled className="rounded-sm text-xs">
              <Plus className="size-3.5" />
              add to dataset
            </Button>
          </TooltipTrigger>
          <TooltipContent>datasets ship in Phase 3</TooltipContent>
        </Tooltip>
      </div>

      <div className="flex gap-6 rounded-sm border p-3 text-sm">
        <div className="flex flex-col gap-0.5">
          <span className="text-muted-foreground text-xs">latency</span>
          <span className="font-mono">{formatLatency(trace.latency_ms)}</span>
        </div>
        <div className="flex flex-col gap-0.5">
          <span className="text-muted-foreground text-xs">cost</span>
          <span className="font-mono">{formatCost(trace.cost_usd)}</span>
        </div>
        <div className="flex flex-col gap-0.5">
          <span className="text-muted-foreground text-xs">tokens (prompt / completion)</span>
          <span className="font-mono">
            {formatTokens(trace.prompt_tokens, trace.completion_tokens)}
          </span>
        </div>
        <div className="flex flex-col gap-0.5">
          <span className="text-muted-foreground text-xs">spans</span>
          <span className="font-mono">{spans.length}</span>
        </div>
      </div>

      <div className="rounded-sm border">
        {nodes.map((node) => (
          <SpanRow key={node.span.id} node={node} />
        ))}
        {nodes.length === 0 && (
          <p className="p-4 text-muted-foreground text-sm">no spans recorded for this trace</p>
        )}
      </div>
    </div>
  );
}
