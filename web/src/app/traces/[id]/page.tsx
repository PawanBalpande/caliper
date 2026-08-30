import Link from "next/link";
import { TraceDetailView } from "@/components/trace-detail-view";

export default async function TraceDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;

  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-4 p-6">
      <Link href="/traces" className="text-muted-foreground text-xs hover:underline">
        ← traces
      </Link>
      <TraceDetailView traceId={id} />
    </main>
  );
}
