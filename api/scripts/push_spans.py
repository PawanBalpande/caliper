"""Phase 1 acceptance check: push N spans through the real ingest path and
verify they land in Postgres with correct parent/child links, measuring
ingest p95 along the way. This is a functional check, not the formal k6
load test (that's loadtest/, a Phase 6 deliverable) — SPEC.md §14's Phase 1
"done when" only asks for "a script."

Usage:
    uv run python scripts/push_spans.py --api-key <raw key> [--total 10000]
"""

import argparse
import asyncio
import time
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from caliper.db import async_session_maker
from caliper.models import Span

SPANS_PER_TRACE = 5
BATCH_SIZE = 500


def make_trace_spans(base_time: datetime) -> list[dict[str, object]]:
    trace_id = uuid.uuid4()
    root_id = uuid.uuid4()
    spans: list[dict[str, object]] = [
        {
            "id": str(root_id),
            "trace_id": str(trace_id),
            "parent_span_id": None,
            "kind": "chain",
            "name": "root",
            "attributes": {},
            "status": "ok",
            "latency_ms": 120,
            "started_at": base_time.isoformat(),
        }
    ]
    for i in range(SPANS_PER_TRACE - 1):
        spans.append(
            {
                "id": str(uuid.uuid4()),
                "trace_id": str(trace_id),
                "parent_span_id": str(root_id),
                "kind": "llm",
                "name": f"child-{i}",
                "attributes": {},
                "status": "ok",
                "latency_ms": 50,
                "started_at": (base_time + timedelta(milliseconds=i + 1)).isoformat(),
            }
        )
    return spans


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    idx = min(int(len(ordered) * pct), len(ordered) - 1)
    return ordered[idx]


async def push(base_url: str, api_key: str, total_spans: int) -> tuple[list[float], int]:
    num_traces = total_spans // SPANS_PER_TRACE
    now = datetime.now(UTC)
    all_spans = [span for _ in range(num_traces) for span in make_trace_spans(now)]

    latencies: list[float] = []
    accepted = 0
    async with httpx.AsyncClient(
        base_url=base_url, headers={"X-API-Key": api_key}, timeout=30
    ) as client:
        for i in range(0, len(all_spans), BATCH_SIZE):
            batch = all_spans[i : i + BATCH_SIZE]
            start = time.perf_counter()
            resp = await client.post("/v1/spans", json={"spans": batch})
            latencies.append(time.perf_counter() - start)
            resp.raise_for_status()
            accepted += resp.json()["accepted"]
    return latencies, accepted


async def wait_for_drain(expected: int, timeout_s: float = 60) -> int:
    deadline = time.monotonic() + timeout_s
    last_count = -1
    while time.monotonic() < deadline:
        async with async_session_maker() as session:
            last_count = (
                await session.execute(select(func.count()).select_from(Span))
            ).scalar_one()
        if last_count >= expected:
            return last_count
        await asyncio.sleep(1)
    return last_count


async def verify_links() -> int:
    parent = aliased(Span)
    async with async_session_maker() as session:
        orphans = (
            await session.execute(
                select(func.count())
                .select_from(Span)
                .outerjoin(parent, Span.parent_span_id == parent.id)
                .where(Span.parent_span_id.isnot(None))
                .where(parent.id.is_(None))
            )
        ).scalar_one()
    return orphans


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--api-key", required=True)
    parser.add_argument("--total", type=int, default=10_000)
    args = parser.parse_args()

    print(f"pushing {args.total} spans ({args.total // SPANS_PER_TRACE} traces)...")
    latencies, accepted = await push(args.base_url, args.api_key, args.total)
    print(f"accepted: {accepted}")
    print(f"batch request p50: {percentile(latencies, 0.50) * 1000:.1f}ms")
    print(f"batch request p95: {percentile(latencies, 0.95) * 1000:.1f}ms")

    print("waiting for span_writer to drain the stream...")
    landed = await wait_for_drain(accepted)
    print(f"landed in postgres: {landed} / {accepted}")

    orphans = await verify_links()
    print(f"orphaned child spans (parent missing): {orphans}")

    if landed < accepted or orphans > 0:
        raise SystemExit(1)
    print("OK: all spans landed with correct parent/child links")


if __name__ == "__main__":
    asyncio.run(main())
