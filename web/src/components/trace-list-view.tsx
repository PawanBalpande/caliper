"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { VolumeSparkline } from "@/components/volume-sparkline";
import { formatCost, formatLatency, formatRelativeTime, formatTokens } from "@/lib/format";
import { useProjectStats, useTraceList } from "@/lib/queries";
import type { TraceListFilters, TraceStatus } from "@/lib/types";

const PAGE_SIZE = 50;

export function TraceListView() {
  const router = useRouter();
  const [filters, setFilters] = useState<TraceListFilters>({});
  const [modelInput, setModelInput] = useState("");
  const [minLatencyInput, setMinLatencyInput] = useState("");
  const [cursorStack, setCursorStack] = useState<(string | null)[]>([null]);
  const [pageIndex, setPageIndex] = useState(0);

  const cursor = cursorStack[pageIndex];
  const { data, isPending, isError, isFetching } = useTraceList(cursor, PAGE_SIZE, filters);
  const { data: stats } = useProjectStats(1);

  function applyFilters() {
    setFilters({
      status: filters.status,
      model: modelInput || undefined,
      min_latency_ms: minLatencyInput ? Number(minLatencyInput) : undefined,
    });
    setCursorStack([null]);
    setPageIndex(0);
  }

  function goNext() {
    if (!data?.next_cursor) return;
    const nextStack = cursorStack.slice(0, pageIndex + 1);
    nextStack.push(data.next_cursor);
    setCursorStack(nextStack);
    setPageIndex(pageIndex + 1);
  }

  function goPrevious() {
    if (pageIndex === 0) return;
    setPageIndex(pageIndex - 1);
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-end justify-between gap-6">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <span className="text-muted-foreground text-xs">status</span>
            <Select
              value={filters.status ?? "all"}
              onValueChange={(value) => {
                setFilters((f) => ({
                  ...f,
                  status: value === "all" ? undefined : (value as TraceStatus),
                }));
                setCursorStack([null]);
                setPageIndex(0);
              }}
            >
              <SelectTrigger className="h-8 w-28 rounded-sm text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">all</SelectItem>
                <SelectItem value="ok">ok</SelectItem>
                <SelectItem value="error">error</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-muted-foreground text-xs">model</span>
            <Input
              value={modelInput}
              onChange={(e) => setModelInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && applyFilters()}
              placeholder="gpt-4o-mini"
              className="h-8 w-40 rounded-sm font-mono text-xs"
            />
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-muted-foreground text-xs">min latency (ms)</span>
            <Input
              value={minLatencyInput}
              onChange={(e) => setMinLatencyInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && applyFilters()}
              placeholder="0"
              type="number"
              className="h-8 w-28 rounded-sm font-mono text-xs"
            />
          </div>
          <Button
            size="sm"
            variant="outline"
            className="h-8 rounded-sm text-xs"
            onClick={applyFilters}
          >
            apply
          </Button>
        </div>
        {stats && stats.buckets.length > 0 && (
          <div className="flex items-center gap-2">
            <span className="text-muted-foreground text-xs">volume (24h)</span>
            <VolumeSparkline buckets={stats.buckets} />
          </div>
        )}
      </div>

      <div className="overflow-x-auto rounded-sm border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-32">started</TableHead>
              <TableHead>name</TableHead>
              <TableHead className="w-20">status</TableHead>
              <TableHead className="w-24 text-right">latency</TableHead>
              <TableHead className="w-24 text-right">cost</TableHead>
              <TableHead className="w-28 text-right">tokens (p/c)</TableHead>
              <TableHead className="w-44 font-mono">trace id</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isPending &&
              Array.from({ length: 8 }).map((_, i) => (
                // biome-ignore lint/suspicious/noArrayIndexKey: static skeleton rows
                <TableRow key={i}>
                  <TableCell colSpan={7}>
                    <Skeleton className="h-4 w-full" />
                  </TableCell>
                </TableRow>
              ))}
            {isError && (
              <TableRow>
                <TableCell colSpan={7} className="text-destructive text-sm">
                  failed to load traces
                </TableCell>
              </TableRow>
            )}
            {data?.items.length === 0 && (
              <TableRow>
                <TableCell colSpan={7} className="text-muted-foreground text-sm">
                  no traces match these filters
                </TableCell>
              </TableRow>
            )}
            {data?.items.map((trace) => (
              <TableRow
                key={trace.id}
                className="cursor-pointer"
                onClick={() => router.push(`/traces/${trace.id}`)}
              >
                <TableCell className="text-muted-foreground text-xs">
                  {formatRelativeTime(trace.started_at)}
                </TableCell>
                <TableCell className="max-w-64 truncate text-sm">{trace.name}</TableCell>
                <TableCell>
                  <StatusBadge status={trace.status} />
                </TableCell>
                <TableCell className="text-right font-mono text-xs">
                  {formatLatency(trace.latency_ms)}
                </TableCell>
                <TableCell className="text-right font-mono text-xs">
                  {formatCost(trace.cost_usd)}
                </TableCell>
                <TableCell className="text-right font-mono text-xs">
                  {formatTokens(trace.prompt_tokens, trace.completion_tokens)}
                </TableCell>
                <TableCell className="truncate font-mono text-muted-foreground text-xs">
                  {trace.id}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      <div className="flex items-center justify-between">
        <span className="text-muted-foreground text-xs">
          {isFetching ? "refreshing…" : `page ${pageIndex + 1}`}
        </span>
        <div className="flex gap-2">
          <Button
            size="sm"
            variant="outline"
            className="h-7 rounded-sm text-xs"
            disabled={pageIndex === 0}
            onClick={goPrevious}
          >
            previous
          </Button>
          <Button
            size="sm"
            variant="outline"
            className="h-7 rounded-sm text-xs"
            disabled={!data?.next_cursor}
            onClick={goNext}
          >
            next
          </Button>
        </div>
      </div>
    </div>
  );
}
