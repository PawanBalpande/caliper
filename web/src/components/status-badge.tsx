import { Badge } from "@/components/ui/badge";
import type { TraceStatus } from "@/lib/types";

export function StatusBadge({ status }: { status: TraceStatus }) {
  if (status === "error") {
    return (
      <Badge variant="destructive" className="rounded-sm font-mono text-xs">
        error
      </Badge>
    );
  }
  return (
    <Badge variant="outline" className="rounded-sm font-mono text-xs text-muted-foreground">
      ok
    </Badge>
  );
}
