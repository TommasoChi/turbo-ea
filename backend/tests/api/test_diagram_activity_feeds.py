"""Report activity never discloses a diagram the reader cannot fully open."""

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event as sa_event
from sqlalchemy import select

from app.models.archimate_viewpoint import ArchimateViewpoint, ArchimateViewpointObject
from app.models.card_type import CardType
from app.models.diagram import Diagram
from app.models.enterprise_object import EnterpriseObject
from app.models.event import Event
from app.models.mutation_batch import MutationBatch
from app.services.permission_service import PermissionService
from tests.api.test_diagrams_archimate_kind import linked_xml
from tests.conftest import auth_headers, create_card, create_card_type, create_role, create_user

FEEDS = [
    ("/api/v1/reports/dashboard", "recent_events", 20),
    ("/api/v1/reports/admin-dashboard", "recent_activity", 50),
]


@pytest.fixture
async def env(db):
    role = await create_role(
        db,
        key="reader",
        permissions={
            "reports.ea_dashboard": True,
            "admin.users": True,
            "diagrams.view": True,
            "archimatediagrams.business.view": True,
        },
    )
    user = await create_user(db, role="reader")
    await create_card_type(db)
    private = await create_card_type(db, key="Private")
    private.role_permissions = {"reader": {"inventory.view": False}}
    visible = await create_card(db, name="Visible card")
    hidden = await create_card(db, card_type="Private", name="Secret card")
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    return role, user, visible, hidden


async def diagram_event(db, env, *, kind="drawio", card=None, viewpoint=None, data=None):
    row = Diagram(
        name="Visible diagram",
        kind=kind,
        archimate_version="3.2" if kind == "archimate" else None,
        viewpoint_key=viewpoint,
        data={"xml": linked_xml(card.id) if card else linked_xml()}
        if kind == "archimate"
        else {"xml": "<mxGraphModel/>"},
    )
    db.add(row)
    await db.flush()
    event = Event(event_type="diagram.updated", data=data or {"id": str(row.id), "name": row.name})
    db.add(event)
    await db.flush()
    return row, event


async def test_batch_history_rechecks_other_actor_access_after_parse(client, db, env, monkeypatch):
    from app.api.v1 import mutation_batches
    from app.services.archimate.reauthorization import reauthenticate_native

    role, reader, visible, _ = env
    role.permissions = {**role.permissions, "admin.events": True}
    batch = MutationBatch(tool_name="save_diagrams")
    db.add(batch)
    await db.flush()
    PermissionService._role_cache.clear()
    _, event = await diagram_event(db, env, kind="archimate", card=visible)
    event.batch_id = batch.id
    await db.flush()

    async def revoke(session, request, user):
        assert not session.in_transaction()
        current = await reauthenticate_native(session, request, user)
        role.permissions = {**role.permissions, "admin.events": False}
        await session.flush()
        return current

    monkeypatch.setattr(mutation_batches, "reauthenticate_native", revoke, raising=False)
    response = await client.get(
        f"/api/v1/mutation-batches/{batch.id}/events", headers=auth_headers(reader)
    )
    assert response.status_code == 403


async def test_batch_history_requires_current_diagram_access(client, db, env):
    role, user, visible, hidden = env
    role.permissions = {**role.permissions, "diagrams.view": False}
    batch = MutationBatch(tool_name="save_diagrams", actor_user_id=user.id)
    db.add(batch)
    await db.flush()
    PermissionService._role_cache.clear()
    _, drawing = await diagram_event(db, env)
    _, filtered = await diagram_event(db, env, kind="archimate", card=hidden)
    native, allowed = await diagram_event(db, env, kind="archimate", card=visible)
    allowed.data = {"id": str(native.id), "name": "Previous title", "card_ids": [str(hidden.id)]}
    for event in (drawing, filtered, allowed):
        event.batch_id = batch.id
    await db.flush()

    response = await client.get(
        f"/api/v1/mutation-batches/{batch.id}/events", headers=auth_headers(user)
    )
    assert response.status_code == 200, response.text
    rows = response.json()["events"]
    assert [row["id"] for row in rows] == [str(allowed.id)]
    assert rows[0]["data"] == {"id": str(native.id), "name": native.name}


@pytest.mark.parametrize(("url", "key", "limit"), FEEDS)
@pytest.mark.parametrize(
    ("kind", "allowed"),
    [("drawio", True), ("drawio", False), ("archimate", True), ("archimate", False)],
)
async def test_diagram_events_require_the_actual_kind_permission(
    client, db, env, url, key, limit, kind, allowed
):
    role, user, visible, _ = env
    if not allowed:
        role.permissions = {
            **role.permissions,
            "diagrams.view" if kind == "drawio" else "archimatediagrams.business.view": False,
        }
        await db.flush()
        PermissionService._role_cache.clear()
    row, event = await diagram_event(db, env, kind=kind, card=visible)
    response = await client.get(url, headers=auth_headers(user))
    assert response.status_code == 200, response.text
    rows = response.json()[key]
    assert [r["id"] for r in rows] == ([str(event.id)] if allowed else [])
    if allowed:
        assert rows[0]["data"] == {"id": str(row.id), "name": row.name}
    else:
        assert row.name not in json.dumps(rows)
        assert str(row.id) not in json.dumps(rows)


@pytest.mark.parametrize(("url", "key", "limit"), FEEDS)
async def test_native_filtered_projection_does_not_disclose_original_activity(
    client, db, env, url, key, limit
):
    _, user, visible, hidden = env
    row, _ = await diagram_event(db, env, kind="archimate", card=hidden)
    db.add(Event(event_type="card.updated", card_id=visible.id, data={"name": visible.name}))
    await db.flush()
    response = await client.get(url, headers=auth_headers(user))
    assert response.status_code == 200, response.text
    rows = response.json()[key]
    assert [r["event_type"] for r in rows] == ["card.updated"]
    assert str(row.id) not in json.dumps(rows)


@pytest.mark.parametrize(("url", "key", "limit"), FEEDS)
async def test_native_event_respects_viewpoint_layers(client, db, env, url, key, limit):
    _, user, visible, _ = env
    db.add(
        EnterpriseObject(
            key="ApplicationComponent", name="Application component", layer="application"
        )
    )
    db.add(ArchimateViewpoint(key="application-only", name="Application", layer="application"))
    await db.flush()
    db.add(
        ArchimateViewpointObject(
            viewpoint_key="application-only", enterprise_object_key="ApplicationComponent"
        )
    )
    await db.flush()
    row, _ = await diagram_event(
        db, env, kind="archimate", card=visible, viewpoint="application-only"
    )
    response = await client.get(url, headers=auth_headers(user))
    assert response.status_code == 200, response.text
    assert response.json()[key] == []
    assert str(row.id) not in response.text


@pytest.mark.parametrize(("url", "key", "limit"), FEEDS)
async def test_missing_and_malformed_diagrams_are_omitted(client, db, env, url, key, limit):
    _, user, _, _ = env
    for ident in [str(uuid4()), "malformed"]:
        db.add(
            Event(
                event_type="diagram.updated", data={"id": ident, "name": "Private historical title"}
            )
        )
    await db.flush()
    response = await client.get(url, headers=auth_headers(user))
    assert response.status_code == 200, response.text
    assert response.json()[key] == []


@pytest.mark.parametrize(("url", "key", "limit"), FEEDS)
async def test_visible_diagram_event_drops_historical_private_changes(
    client, db, env, url, key, limit
):
    _, user, _, hidden = env
    row, event = await diagram_event(db, env)
    event.data = {
        "id": str(row.id),
        "name": row.name,
        "removed_card_ids": [str(hidden.id)],
        "changes": {"name": {"old": hidden.name, "new": row.name}},
    }
    await db.flush()
    response = await client.get(url, headers=auth_headers(user))
    assert response.status_code == 200, response.text
    payload = response.json()[key]
    assert payload[0]["data"] == {"id": str(row.id), "name": row.name}
    assert str(hidden.id) not in json.dumps(payload)
    assert hidden.name not in json.dumps(payload)


@pytest.mark.parametrize(("url", "key", "limit"), FEEDS)
async def test_excluded_diagrams_do_not_consume_the_activity_limit(
    client, db, env, url, key, limit
):
    role, user, visible, _ = env
    role.permissions = {**role.permissions, "diagrams.view": False}
    PermissionService._role_cache.clear()
    now = datetime.now(UTC)
    row, event = await diagram_event(db, env)
    event.created_at = now
    for index in range(limit * 2 + 1):
        db.add(
            Event(
                event_type="diagram.updated",
                data={"id": str(row.id), "name": "Denied"},
                created_at=now + timedelta(seconds=index + 1),
            )
        )
    for index in range(limit):
        db.add(
            Event(
                event_type="card.updated",
                card_id=visible.id,
                data={"name": visible.name},
                created_at=now - timedelta(seconds=index + 1),
            )
        )
    await db.flush()
    response = await client.get(url, headers=auth_headers(user))
    assert response.status_code == 200, response.text
    rows = response.json()[key]
    assert len(rows) == limit
    assert {r["event_type"] for r in rows} == {"card.updated"}


@pytest.mark.parametrize(("url", "key", "limit"), FEEDS)
async def test_visible_diagram_restore_keeps_safe_version_metadata(
    client, db, env, url, key, limit
):
    _, user, _, _ = env
    row, event = await diagram_event(db, env)
    event.data = {
        "id": str(row.id),
        "name": row.name,
        "restored_from_version": 3,
        "version_no": 7,
        "xml_changed": True,
    }
    await db.flush()
    response = await client.get(url, headers=auth_headers(user))
    assert response.status_code == 200, response.text
    assert response.json()[key][0]["data"] == event.data


@pytest.mark.parametrize(("url", "key", "limit"), FEEDS)
async def test_native_parse_reauth_rechecks_all_gathered_activity_and_aggregates(
    client, db, env, monkeypatch, url, key, limit
):
    import app.api.v1.reports as reports_api
    import app.services.archimate.filtered_view as native_reads
    from app.services.archimate.reauthorization import reauthenticate_native

    _, user, visible, _ = env
    await diagram_event(db, env, kind="archimate", card=visible)
    db.add(Event(event_type="card.updated", card_id=visible.id, data={"name": visible.name}))
    await db.flush()
    calls = []
    parse = native_reads.run_in_threadpool

    async def parse_without_transaction(*args, **kwargs):
        assert not db.in_transaction()
        return await parse(*args, **kwargs)

    monkeypatch.setattr(native_reads, "run_in_threadpool", parse_without_transaction)

    async def revoke_after_parse(session, request, actor):
        calls.append(True)
        actor = await reauthenticate_native(session, request, actor)
        card_type = await session.scalar(select(CardType).where(CardType.key == "Application"))
        card_type.role_permissions = {"reader": {"inventory.view": False}}
        await session.flush()
        PermissionService.invalidate_type_permission_cache()
        return actor

    monkeypatch.setattr(reports_api, "reauthenticate_native", revoke_after_parse, raising=False)
    response = await client.get(url, headers=auth_headers(user))
    assert response.status_code == 200, response.text
    assert calls
    assert response.json()[key] == []
    if key == "recent_events":
        assert response.json()["total_cards"] == 0


@pytest.mark.parametrize(("url", "key", "limit"), FEEDS)
@pytest.mark.parametrize("kind", ["drawio", "archimate"])
async def test_diagram_event_checks_are_bulk_not_per_event(client, db, env, url, key, limit, kind):
    _, user, visible, _ = env
    await diagram_event(db, env, kind=kind, card=visible)

    async def count():
        PermissionService._role_cache.clear()
        PermissionService.invalidate_type_permission_cache()
        statements = []
        bind = db.sync_session.get_bind()

        def record(*args):
            statements.append(args[2])

        sa_event.listen(bind, "before_cursor_execute", record)
        try:
            response = await client.get(url, headers=auth_headers(user))
        finally:
            sa_event.remove(bind, "before_cursor_execute", record)
        assert response.status_code == 200, response.text
        return len(statements)

    one = await count()
    for _ in range(15):
        await diagram_event(db, env, kind=kind, card=visible)
    assert await count() == one


@pytest.mark.parametrize(("url", "key", "limit"), FEEDS)
async def test_native_parse_rechecks_report_permission_without_cached_grants(
    client, db, env, monkeypatch, url, key, limit
):
    import app.api.v1.reports as reports_api
    from app.models.role import Role
    from app.services.archimate.reauthorization import reauthenticate_native

    _, user, visible, _ = env
    await diagram_event(db, env, kind="archimate", card=visible)

    async def revoke_after_parse(session, request, actor):
        actor = await reauthenticate_native(session, request, actor)
        role = await session.scalar(select(Role).where(Role.key == "reader"))
        role.permissions = {**role.permissions, "reports.ea_dashboard": False, "admin.users": False}
        await session.flush()
        return actor

    monkeypatch.setattr(reports_api, "reauthenticate_native", revoke_after_parse)
    response = await client.get(url, headers=auth_headers(user))
    assert response.status_code == 403, response.text


@pytest.mark.parametrize(("url", "key", "limit"), FEEDS)
async def test_mixed_batch_does_not_link_drawio_deleted_during_native_parse(
    client, db, env, monkeypatch, url, key, limit
):
    import app.api.v1.reports as reports_api
    from app.services.archimate.reauthorization import reauthenticate_native

    _, user, visible, _ = env
    drawio, drawio_event = await diagram_event(db, env)
    _, native_event = await diagram_event(db, env, kind="archimate", card=visible)
    deleted_id = str(drawio.id)
    deleted_event_id = str(drawio_event.id)
    native_event_id = str(native_event.id)

    async def delete_after_parse(session, request, actor):
        actor = await reauthenticate_native(session, request, actor)
        await session.delete(drawio)
        await session.flush()
        return actor

    monkeypatch.setattr(reports_api, "reauthenticate_native", delete_after_parse)
    response = await client.get(url, headers=auth_headers(user))
    assert response.status_code == 200, response.text
    rows = response.json()[key]
    assert [row["id"] for row in rows] == [native_event_id]
    assert deleted_id not in json.dumps(rows)
    assert deleted_event_id not in json.dumps(rows)


@pytest.mark.parametrize(("url", "key", "limit"), FEEDS)
async def test_excluded_history_has_a_finite_candidate_budget(client, db, env, url, key, limit):
    role, user, visible, _ = env
    role.permissions = {**role.permissions, "diagrams.view": False}
    PermissionService._role_cache.clear()
    now = datetime.now(UTC)
    row, event = await diagram_event(db, env)
    event.created_at = now
    db.add_all(
        [
            Event(
                event_type="diagram.updated",
                data={"id": str(row.id)},
                created_at=now + timedelta(seconds=index + 1),
            )
            for index in range(limit * 8)
        ]
    )
    db.add(
        Event(event_type="card.updated", card_id=visible.id, created_at=now - timedelta(seconds=1))
    )
    await db.flush()
    candidates = []
    bind = db.sync_session.get_bind()

    def record(conn, cursor, statement, parameters, context, executemany):
        if (
            "FROM events" in statement
            and "ORDER BY events.created_at DESC, events.id DESC" in statement
        ):
            candidates.append(statement)

    sa_event.listen(bind, "before_cursor_execute", record)
    try:
        response = await client.get(url, headers=auth_headers(user))
    finally:
        sa_event.remove(bind, "before_cursor_execute", record)
    assert response.status_code == 200, response.text
    assert response.json()[key] == []
    assert len(candidates) == 3


@pytest.mark.parametrize(("url", "key", "limit"), FEEDS)
async def test_candidate_paging_keeps_tied_event_order_without_duplicates(
    client, db, env, url, key, limit
):
    role, user, visible, _ = env
    role.permissions = {**role.permissions, "diagrams.view": False}
    PermissionService._role_cache.clear()
    now = datetime.now(UTC)
    row, event = await diagram_event(db, env)
    event.created_at = now - timedelta(seconds=1)
    db.add_all(
        [
            Event(
                id=UUID(int=1000 + index),
                event_type="diagram.updated",
                data={"id": str(row.id)},
                created_at=now,
            )
            for index in range(limit * 2 + 1)
        ]
    )
    db.add_all(
        [
            Event(id=UUID(int=index), event_type="card.updated", card_id=visible.id, created_at=now)
            for index in range(1, limit + 1)
        ]
    )
    await db.flush()
    response = await client.get(url, headers=auth_headers(user))
    assert response.status_code == 200, response.text
    assert [row["id"] for row in response.json()[key]] == [
        str(UUID(int=index)) for index in range(limit, 0, -1)
    ]


@pytest.mark.parametrize("surface", ["list", "meta", "history", "preview"])
@pytest.mark.parametrize("reader", ["actor", "auditor"])
@pytest.mark.parametrize("source", ["mcp", "auto"])
async def test_batch_diagram_identifiers_are_projected_on_every_read(
    client, db, env, surface, reader, source
):
    role, user, _, _ = env
    role.permissions = {
        **role.permissions,
        "diagrams.view": False,
        "admin.events": True,
        "soaw.view": True,
        "adr.view": True,
        "costs.view": True,
    }
    PermissionService._role_cache.clear()
    diagram, event = await diagram_event(db, env)
    event.event_type = "diagram.created"
    private_type = await db.scalar(select(CardType).where(CardType.key == "Private"))
    private_type.role_permissions = {}
    PermissionService.invalidate_type_permission_cache()
    # update_diagram's MCP summary and the middleware's raw auto-batch path.
    summary = {"diagram_id": str(diagram.id), "xml_sent": True}
    batch = MutationBatch(
        actor_user_id=user.id if reader == "actor" else None,
        tool_name="update_diagram" if source == "mcp" else f"PATCH /api/v1/diagrams/{diagram.id}",
        origin="mcp" if source == "mcp" else "api",
        summary=summary,
    )
    db.add(batch)
    await db.flush()
    event.batch_id = batch.id
    await db.flush()
    url = f"/api/v1/mutation-batches/{batch.id}"
    if surface == "list":
        response = await client.get("/api/v1/mutation-batches", headers=auth_headers(user))
    elif surface == "preview":
        response = await client.post(
            url + "/rollback", json={"dry_run": True}, headers=auth_headers(user)
        )
    else:
        response = await client.get(
            url + ("/events" if surface == "history" else ""), headers=auth_headers(user)
        )
    assert response.status_code == 200, response.text
    assert str(diagram.id) not in response.text
    assert diagram.name not in response.text
    assert batch.summary == summary
    if surface == "history":
        assert response.json()["events"] == []


async def test_native_batch_history_uses_bounded_groups_without_truncating(
    client, db, env, monkeypatch
):
    from app.services import report_activity

    _, user, visible, _ = env
    batch = MutationBatch(tool_name="save_diagrams", actor_user_id=user.id)
    db.add(batch)
    await db.flush()
    expected = []
    start = datetime(2026, 1, 1, tzinfo=UTC)
    for index in range(5):
        _, event = await diagram_event(db, env, kind="archimate", card=visible)
        event.batch_id = batch.id
        event.created_at = start + timedelta(seconds=index)
        expected.append(str(event.id))
    await db.flush()
    monkeypatch.setattr(report_activity, "NATIVE_READ_GROUP_SIZE", 2, raising=False)
    classify = report_activity.classify_native_reads
    rows = report_activity._diagram_rows
    classified = []
    fetched = []

    async def record_classify(session, actor, diagrams, **kwargs):
        classified.append(len(diagrams))
        return await classify(session, actor, diagrams, **kwargs)

    async def record_rows(session, ids, *, kind=None):
        if kind == "archimate":
            fetched.append(len(ids))
        return await rows(session, ids, kind=kind)

    monkeypatch.setattr(report_activity, "classify_native_reads", record_classify)
    monkeypatch.setattr(report_activity, "_diagram_rows", record_rows)
    response = await client.get(
        f"/api/v1/mutation-batches/{batch.id}/events", headers=auth_headers(user)
    )
    assert response.status_code == 200, response.text
    assert [row["id"] for row in response.json()["events"]] == expected
    assert classified and max(classified) <= 2
    assert fetched and max(fetched) <= 2


async def test_later_native_group_invalidates_previously_classified_diagram(
    client, db, env, monkeypatch
):
    from app.services import report_activity
    from app.services.archimate import filtered_view

    _, user, visible, hidden = env
    batch = MutationBatch(tool_name="save_diagrams", actor_user_id=user.id)
    db.add(batch)
    await db.flush()
    diagrams = []
    events = []
    for index in range(3):
        diagram, event = await diagram_event(db, env, kind="archimate", card=visible)
        event.batch_id = batch.id
        event.created_at = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=index)
        diagrams.append(diagram)
        events.append(event)
    await db.flush()
    monkeypatch.setattr(report_activity, "NATIVE_READ_GROUP_SIZE", 1, raising=False)
    parse = filtered_view.run_in_threadpool
    calls = 0

    async def change_earlier_during_later_parse(function, xmls):
        nonlocal calls
        result = await parse(function, xmls)
        calls += 1
        if calls == 2:
            diagrams[0].data = {"xml": linked_xml(hidden.id)}
            await db.flush()
        return result

    monkeypatch.setattr(filtered_view, "run_in_threadpool", change_earlier_during_later_parse)
    response = await client.get(
        f"/api/v1/mutation-batches/{batch.id}/events", headers=auth_headers(user)
    )
    assert response.status_code == 200, response.text
    assert calls >= 3
    assert [row["id"] for row in response.json()["events"]] == [str(e.id) for e in events[1:]]


def test_diagram_summary_keeps_totals_and_other_operation_contracts():
    from app.services.report_activity import project_diagram_summary

    diagram_id = str(uuid4())
    other = {"op": "restore_card_fields", "detail": "Public label", "fields": {"name": "A"}}
    original = {
        "diagram_id": diagram_id,
        "rows": 2,
        "total": 2,
        "xml_sent": True,
        "operations": [
            {
                "op": "delete_diagram",
                "diagram_id": diagram_id,
                "detail": "Private historical title",
                "status": "ok",
            },
            other,
        ],
    }
    assert project_diagram_summary(original) == {
        "rows": 2,
        "total": 2,
        "xml_sent": True,
        "operations": [{"op": "delete_diagram", "status": "ok"}, other],
    }
    assert original["diagram_id"] == diagram_id


@pytest.mark.parametrize("bad_xml", [None, 42, []])
async def test_malformed_native_xml_does_not_hide_valid_batch_neighbor(client, db, env, bad_xml):
    _, user, visible, _ = env
    batch = MutationBatch(tool_name="save_diagrams", actor_user_id=user.id)
    db.add(batch)
    await db.flush()
    valid, good_event = await diagram_event(db, env, kind="archimate", card=visible)
    broken, bad_event = await diagram_event(db, env, kind="archimate", card=visible)
    broken.data = {"xml": bad_xml}
    for event in (good_event, bad_event):
        event.batch_id = batch.id
    await db.flush()
    response = await client.get(
        f"/api/v1/mutation-batches/{batch.id}/events", headers=auth_headers(user)
    )
    assert response.status_code == 200, response.text
    assert [row["id"] for row in response.json()["events"]] == [str(good_event.id)]
    assert response.json()["events"][0]["data"]["name"] == valid.name


async def test_native_title_is_bound_to_the_verified_xml_snapshot(client, db, env, monkeypatch):
    from app.services import report_activity

    _, user, visible, hidden = env
    batch = MutationBatch(tool_name="save_diagrams", actor_user_id=user.id)
    db.add(batch)
    await db.flush()
    diagrams = []
    for index in range(2):
        diagram, event = await diagram_event(db, env, kind="archimate", card=visible)
        diagrams.append(diagram)
        event.batch_id = batch.id
        event.created_at = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=index)
    await db.flush()
    monkeypatch.setattr(report_activity, "NATIVE_READ_GROUP_SIZE", 1, raising=False)
    load = report_activity.load_snapshot_references
    calls = 0

    async def change_previous_group(session, snapshots):
        nonlocal calls
        calls += 1
        if calls == 2:
            diagrams[0].name = "New private title after verification"
            diagrams[0].data = {"xml": linked_xml(hidden.id)}
            await session.flush()
        return await load(session, snapshots)

    monkeypatch.setattr(report_activity, "load_snapshot_references", change_previous_group)
    response = await client.get(
        f"/api/v1/mutation-batches/{batch.id}/events", headers=auth_headers(user)
    )
    assert response.status_code == 200, response.text
    assert calls == 2
    assert "New private title after verification" not in response.text
