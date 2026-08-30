import uuid
from datetime import UTC, datetime, timedelta

from caliper.db import ensure_partitions
from caliper.repositories.spans import insert_batch
from caliper.repositories.traces import rollup_trace
from caliper.schemas.span import SpanIn


async def _seed_trace(
    db_session,
    project_id: uuid.UUID,
    *,
    name: str = "root",
    status: str = "ok",
    started_at: datetime | None = None,
) -> uuid.UUID:
    trace_id = uuid.uuid4()
    started_at = started_at or datetime.now(UTC)
    span = SpanIn(
        id=uuid.uuid4(),
        trace_id=trace_id,
        parent_span_id=None,
        kind="chain",
        name=name,
        status=status,  # type: ignore[arg-type]
        latency_ms=42,
        started_at=started_at,
    )
    await insert_batch(db_session, project_id, [span])
    await rollup_trace(db_session, project_id, trace_id)
    return trace_id


async def test_list_traces_returns_seeded_trace(
    client, db_session, project_and_key, dashboard_token
):
    project_id, _ = project_and_key
    await ensure_partitions(db_session, days_ahead=1)
    trace_id = await _seed_trace(db_session, project_id, name="my_trace")

    resp = await client.get("/v1/traces", headers={"Authorization": f"Bearer {dashboard_token}"})
    assert resp.status_code == 200
    body = resp.json()
    ids = [item["id"] for item in body["items"]]
    assert str(trace_id) in ids
    assert any(item["name"] == "my_trace" for item in body["items"])


async def test_list_traces_status_filter(client, db_session, project_and_key, dashboard_token):
    project_id, _ = project_and_key
    await ensure_partitions(db_session, days_ahead=1)
    ok_id = await _seed_trace(db_session, project_id, name="ok_one", status="ok")
    error_id = await _seed_trace(db_session, project_id, name="error_one", status="error")

    resp = await client.get(
        "/v1/traces?status=error", headers={"Authorization": f"Bearer {dashboard_token}"}
    )
    assert resp.status_code == 200
    ids = {item["id"] for item in resp.json()["items"]}
    assert str(error_id) in ids
    assert str(ok_id) not in ids


async def test_list_traces_pagination_cursor(client, db_session, project_and_key, dashboard_token):
    project_id, _ = project_and_key
    await ensure_partitions(db_session, days_ahead=1)
    now = datetime.now(UTC)
    for i in range(5):
        await _seed_trace(
            db_session, project_id, name=f"trace_{i}", started_at=now + timedelta(seconds=i)
        )

    headers = {"Authorization": f"Bearer {dashboard_token}"}
    first_page = await client.get("/v1/traces?limit=2", headers=headers)
    assert first_page.status_code == 200
    first_body = first_page.json()
    assert len(first_body["items"]) == 2
    assert first_body["next_cursor"] is not None

    second_page = await client.get(
        f"/v1/traces?limit=2&cursor={first_body['next_cursor']}", headers=headers
    )
    assert second_page.status_code == 200
    second_body = second_page.json()

    first_ids = {item["id"] for item in first_body["items"]}
    second_ids = {item["id"] for item in second_body["items"]}
    assert first_ids.isdisjoint(second_ids)


async def test_trace_detail_returns_ordered_span_tree(
    client, db_session, project_and_key, dashboard_token
):
    project_id, _ = project_and_key
    await ensure_partitions(db_session, days_ahead=1)

    trace_id = uuid.uuid4()
    root_id = uuid.uuid4()
    now = datetime.now(UTC)
    spans = [
        SpanIn(
            id=root_id,
            trace_id=trace_id,
            kind="chain",
            name="root",
            latency_ms=100,
            started_at=now,
        ),
        SpanIn(
            id=uuid.uuid4(),
            trace_id=trace_id,
            parent_span_id=root_id,
            kind="llm",
            name="child",
            latency_ms=50,
            started_at=now + timedelta(milliseconds=5),
        ),
    ]
    await insert_batch(db_session, project_id, spans)
    await rollup_trace(db_session, project_id, trace_id)

    resp = await client.get(
        f"/v1/traces/{trace_id}", headers={"Authorization": f"Bearer {dashboard_token}"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["trace"]["id"] == str(trace_id)
    assert [s["name"] for s in body["spans"]] == ["root", "child"]
    assert body["spans"][1]["parent_span_id"] == str(root_id)


async def test_trace_detail_404_for_unknown_trace(client, dashboard_token):
    resp = await client.get(
        f"/v1/traces/{uuid.uuid4()}", headers={"Authorization": f"Bearer {dashboard_token}"}
    )
    assert resp.status_code == 404


async def test_tenant_isolation_across_dashboard_endpoints(client, db_session):
    from caliper.auth import create_dashboard_token
    from caliper.models import Project

    project_a = Project(id=uuid.uuid4(), org_id=uuid.uuid4(), name="a")
    project_b = Project(id=uuid.uuid4(), org_id=uuid.uuid4(), name="b")
    db_session.add_all([project_a, project_b])
    await db_session.commit()

    await ensure_partitions(db_session, days_ahead=1)
    trace_id = await _seed_trace(db_session, project_a.id, name="belongs_to_a")

    token_b = create_dashboard_token(project_b.id)
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Project B's token can't see project A's trace in the list...
    list_resp = await client.get("/v1/traces", headers=headers_b)
    assert str(trace_id) not in [item["id"] for item in list_resp.json()["items"]]

    # ...or fetch it directly by id...
    detail_resp = await client.get(f"/v1/traces/{trace_id}", headers=headers_b)
    assert detail_resp.status_code == 404

    # ...or read project A's stats via the URL.
    stats_resp = await client.get(f"/v1/projects/{project_a.id}/stats", headers=headers_b)
    assert stats_resp.status_code == 404


async def test_dashboard_endpoints_reject_missing_or_invalid_token(client):
    for path in ["/v1/traces", f"/v1/traces/{uuid.uuid4()}", f"/v1/projects/{uuid.uuid4()}/stats"]:
        resp = await client.get(path)
        assert resp.status_code == 401, path

        resp = await client.get(path, headers={"Authorization": "Bearer not-a-real-token"})
        assert resp.status_code == 401, path


async def test_project_stats_returns_buckets_and_error_names(
    client, db_session, project_and_key, dashboard_token
):
    project_id, _ = project_and_key
    await ensure_partitions(db_session, days_ahead=1)
    await _seed_trace(db_session, project_id, name="failing_flow", status="error")
    await _seed_trace(db_session, project_id, name="ok_flow", status="ok")

    resp = await client.get(
        f"/v1/projects/{project_id}/stats",
        headers={"Authorization": f"Bearer {dashboard_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["buckets"]) >= 1
    assert body["buckets"][0]["request_count"] >= 1
    assert any(row["name"] == "failing_flow" for row in body["top_error_trace_names"])
