import { TraceListView } from "@/components/trace-list-view";

export default function TracesPage() {
  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-4 p-6">
      <h1 className="font-mono text-lg">traces</h1>
      <TraceListView />
    </main>
  );
}
