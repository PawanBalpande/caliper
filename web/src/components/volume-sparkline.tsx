"use client";

import { Area, AreaChart, ResponsiveContainer, Tooltip } from "recharts";
import type { StatsBucket } from "@/lib/types";

export function VolumeSparkline({ buckets }: { buckets: StatsBucket[] }) {
  const data = buckets.map((b) => ({
    time: new Date(b.bucket_start).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
    }),
    count: b.request_count,
  }));

  // A line/area chart can't draw anything meaningful from a single point —
  // real traffic spread across multiple hourly buckets renders fine, but a
  // freshly-seeded project's first hour would otherwise show a blank box
  // with no indication why.
  if (data.length < 2) {
    return (
      <div className="flex h-16 w-48 items-center justify-center text-muted-foreground text-xs">
        not enough data yet
      </div>
    );
  }

  return (
    <div className="h-16 w-48">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 4, right: 4, bottom: 0, left: 4 }}>
          <defs>
            <linearGradient id="volumeFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--foreground)" stopOpacity={0.35} />
              <stop offset="100%" stopColor="var(--foreground)" stopOpacity={0} />
            </linearGradient>
          </defs>
          <Tooltip
            cursor={false}
            contentStyle={{
              fontSize: 11,
              fontFamily: "var(--font-geist-mono)",
              borderRadius: "var(--radius-sm)",
              padding: "4px 8px",
            }}
            formatter={(value) => [`${value} traces`, ""]}
            labelFormatter={(label) => label}
          />
          <Area
            type="monotone"
            dataKey="count"
            stroke="var(--foreground)"
            strokeWidth={1.5}
            fill="url(#volumeFill)"
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
