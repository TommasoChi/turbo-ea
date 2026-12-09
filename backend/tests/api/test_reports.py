"""Integration tests for the /reports endpoints."""

from __future__ import annotations

import pytest

from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_user,
)


@pytest.fixture
async def reports_env(db):
    """Prerequisite data for report tests."""
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(
        db,
        key="viewer",
        label="Viewer",
        permissions={
            "reports.ea_dashboard": True,
            "inventory.view": True,
            # A SoAW event in Recent Activity is shown to SoAW readers only
            # (``test_document_event_feeds.py``).
            "soaw.view": True,
        },
    )
    await create_role(
        db,
        key="noreports",
        label="No Reports",
        permissions={"inventory.view": True},
    )
    await create_card_type(
        db,
        key="Application",
        label="Application",
        fields_schema=[
            {
                "section": "General",
                "fields": [
                    {
                        "key": "costTotalAnnual",
                        "label": "Annual Cost",
                        "type": "cost",
                        "weight": 1,
                    },
                ],
            }
        ],
    )
    admin = await create_user(db, email="admin@test.com", role="admin")
    viewer = await create_user(db, email="viewer@test.com", role="viewer")
    noreports = await create_user(db, email="noreports@test.com", role="noreports")
    return {
        "admin": admin,
        "viewer": viewer,
        "noreports": noreports,
    }


class TestDashboard:
    async def test_dashboard_empty(self, client, db, reports_env):
        """Dashboard returns valid structure with no cards."""
        admin = reports_env["admin"]
        resp = await client.get(
            "/api/v1/reports/dashboard",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_cards"] == 0
        assert data["by_type"] == {}
        assert data["avg_data_quality"] == 0
        assert "approval_statuses" in data
        assert "data_quality_distribution" in data
        assert "lifecycle_distribution" in data
        assert "recent_events" in data

    async def test_dashboard_with_cards(self, client, db, reports_env):
        """Dashboard counts cards by type correctly."""
        admin = reports_env["admin"]
        await create_card(
            db,
            card_type="Application",
            name="App A",
            user_id=admin.id,
            data_quality=80.0,
        )
        await create_card(
            db,
            card_type="Application",
            name="App B",
            user_id=admin.id,
            data_quality=40.0,
        )
        resp = await client.get(
            "/api/v1/reports/dashboard",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_cards"] == 2
        assert data["by_type"]["Application"] == 2
        assert data["avg_data_quality"] == 60.0

    async def test_dashboard_data_quality_distribution(self, client, db, reports_env):
        """Data quality distribution buckets are populated."""
        admin = reports_env["admin"]
        await create_card(
            db,
            card_type="Application",
            name="Low DQ",
            user_id=admin.id,
            data_quality=10.0,
        )
        await create_card(
            db,
            card_type="Application",
            name="High DQ",
            user_id=admin.id,
            data_quality=90.0,
        )
        resp = await client.get(
            "/api/v1/reports/dashboard",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        dist = resp.json()["data_quality_distribution"]
        assert dist["0-25"] >= 1
        assert dist["75-100"] >= 1

    async def test_dashboard_viewer_can_access(self, client, db, reports_env):
        """Users with reports.ea_dashboard permission can view."""
        viewer = reports_env["viewer"]
        resp = await client.get(
            "/api/v1/reports/dashboard",
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 200

    async def test_dashboard_forbidden_without_permission(self, client, db, reports_env):
        """Users without reports.ea_dashboard get 403."""
        noreports = reports_env["noreports"]
        resp = await client.get(
            "/api/v1/reports/dashboard",
            headers=auth_headers(noreports),
        )
        assert resp.status_code == 403

    async def test_dashboard_unauthenticated(self, client, db, reports_env):
        """No auth token returns 401."""
        resp = await client.get("/api/v1/reports/dashboard")
        assert resp.status_code == 401

    async def test_recent_activity_excludes_ops_events_only(self, client, db, reports_env):
        """Recent Activity is landscape activity, card-less or not: a SoAW
        signature with no card stays visible, while an ``ops.*`` record (an
        operator action on the instance) must not reach a dashboard reader."""
        from app.models.event import Event

        viewer = reports_env["viewer"]
        card = await create_card(db, card_type="Application", name="Visible App")
        db.add(Event(card_id=card.id, event_type="card.updated", data={"name": "Visible App"}))
        db.add(Event(card_id=None, event_type="soaw.signed", data={"name": "Target SoAW"}))
        db.add(Event(card_id=None, event_type="ops.rescue_access_granted", data={"x": 1}))
        await db.flush()

        resp = await client.get("/api/v1/reports/dashboard", headers=auth_headers(viewer))
        assert resp.status_code == 200
        events = {e["event_type"]: e for e in resp.json()["recent_events"]}
        assert set(events) == {"card.updated", "soaw.signed"}
        assert events["card.updated"]["card_id"] == str(card.id)
        assert events["soaw.signed"]["card_id"] is None

    async def test_dashboard_trends_no_snapshot(self, client, db, reports_env):
        """With no historical snapshot, trends return nulls and snapshot_available=False."""
        admin = reports_env["admin"]
        await create_card(
            db,
            card_type="Application",
            name="App",
            user_id=admin.id,
            data_quality=80.0,
        )
        resp = await client.get(
            "/api/v1/reports/dashboard",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        trends = resp.json()["trends"]
        assert trends["snapshot_available"] is False
        assert trends["snapshot_date"] is None
        for key in ("total_cards", "avg_data_quality", "approved_count", "broken_count"):
            assert trends[key]["previous"] is None
            assert trends[key]["delta_pct"] is None
            assert trends[key]["delta_abs"] is None
            assert trends[key]["current"] is not None

    async def test_dashboard_trends_with_snapshot(self, client, db, reports_env):
        """A 30-day-old snapshot drives a real delta_pct in the response."""
        from datetime import datetime, timedelta, timezone

        from app.models.kpi_snapshot import KpiSnapshot

        admin = reports_env["admin"]
        # Two ACTIVE cards now: total_cards = 2, avg_data_quality = 60.
        await create_card(
            db,
            card_type="Application",
            name="App A",
            user_id=admin.id,
            data_quality=80.0,
            approval_status="APPROVED",
        )
        await create_card(
            db,
            card_type="Application",
            name="App B",
            user_id=admin.id,
            data_quality=40.0,
        )
        baseline_date = datetime.now(timezone.utc).date() - timedelta(days=30)
        db.add(
            KpiSnapshot(
                snapshot_date=baseline_date,
                total_cards=1,
                avg_data_quality=50.0,
                approved_count=0,
                broken_count=0,
            )
        )
        await db.commit()

        resp = await client.get(
            "/api/v1/reports/dashboard",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        trends = resp.json()["trends"]
        assert trends["snapshot_available"] is True
        assert trends["snapshot_date"] == baseline_date.isoformat()
        assert trends["comparison_days"] == 30
        # 1 -> 2 cards is +100 %, +1 absolute.
        assert trends["total_cards"]["current"] == 2
        assert trends["total_cards"]["previous"] == 1
        assert trends["total_cards"]["delta_pct"] == 100.0
        assert trends["total_cards"]["delta_abs"] == 1
        # 50 -> 60 % avg dq is +20 %, +10.0 abs points.
        assert trends["avg_data_quality"]["delta_pct"] == 20.0
        assert trends["avg_data_quality"]["delta_abs"] == 10.0

    async def test_dashboard_trends_zero_previous(self, client, db, reports_env):
        """When previous == 0 and current > 0 we return delta_pct=None to avoid div-by-zero."""
        from datetime import datetime, timedelta, timezone

        from app.models.kpi_snapshot import KpiSnapshot

        admin = reports_env["admin"]
        await create_card(
            db,
            card_type="Application",
            name="App",
            user_id=admin.id,
            approval_status="APPROVED",
        )
        baseline_date = datetime.now(timezone.utc).date() - timedelta(days=30)
        db.add(
            KpiSnapshot(
                snapshot_date=baseline_date,
                total_cards=0,
                avg_data_quality=0.0,
                approved_count=0,
                broken_count=0,
            )
        )
        await db.commit()

        resp = await client.get(
            "/api/v1/reports/dashboard",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        trends = resp.json()["trends"]
        assert trends["snapshot_available"] is True
        assert trends["approved_count"]["current"] == 1
        assert trends["approved_count"]["previous"] == 0
        assert trends["approved_count"]["delta_pct"] is None
        # Absolute delta is still meaningful even when previous == 0.
        assert trends["approved_count"]["delta_abs"] == 1


async def test_dependencies_opt_in_preserves_opposite_source_records(client, db, reports_env):
    from tests.conftest import create_relation, create_relation_type

    await create_relation_type(
        db, key="ldv", source_type_key="Application", target_type_key="Application"
    )
    a = await create_card(db, name="A")
    b = await create_card(db, name="B")
    first = await create_relation(
        db,
        source_id=a.id,
        target_id=b.id,
        type_key="ldv",
        attributes={"crudRead": True, "flowDir": "forward", "caption": "Forward record"},
        lifecycle={"active": "2020-01-01"},
    )
    second = await create_relation(
        db, source_id=b.id, target_id=a.id, type_key="ldv", attributes={"crudUpdate": True}
    )
    first.description = "Forward description"
    second.description = "Reverse description"
    second.attributes = {"crudUpdate": True, "flowDir": "reverse", "caption": "Reverse record"}
    await db.flush()
    headers = auth_headers(reports_env["admin"])
    plain = (await client.get("/api/v1/reports/dependencies", headers=headers)).json()
    detailed = (
        await client.get(
            "/api/v1/reports/dependencies?include_relation_records=true", headers=headers
        )
    ).json()
    assert len(plain["edges"]) == len(detailed["edges"]) == 1
    records = detailed["edges"][0].pop("records")
    assert detailed == plain
    assert {r["id"] for r in records} == {str(first.id), str(second.id)}
    record = next(r for r in records if r["id"] == str(first.id))
    assert record == dict(
        id=str(first.id),
        source=str(a.id),
        target=str(b.id),
        type="ldv",
        description="Forward description",
        attributes=first.attributes,
        lifecycle={"active": "2020-01-01"},
        crudCreate=False,
        crudRead=True,
        crudUpdate=False,
        crudDelete=False,
    )

    reverse = next(r for r in records if r["id"] == str(second.id))
    assert reverse["description"] == "Reverse description"
    assert reverse["attributes"] == second.attributes


async def test_dependencies_records_hide_ownership_and_preserve_public_attributes(
    client, db, reports_env
):
    from app.services.bo_relationship_constants import APPLICATION_RELATION, OWNERSHIP_KEY
    from tests.conftest import create_relation, create_relation_type

    await create_card_type(db, key="DataObject")
    await create_relation_type(
        db, key=APPLICATION_RELATION, source_type_key="Application", target_type_key="DataObject"
    )
    app = await create_card(db, name="Application")
    obj = await create_card(db, card_type="DataObject", name="Business object")
    public_attributes = [
        {"crudRead": True, "flowDir": "forward", "caption": "Forward record"},
        {"crudUpdate": True, "flowDir": "reverse", "caption": "Reverse record"},
    ]
    rows = []
    for (source, target), ownership, attributes in zip(
        ((app, obj), (obj, app)), ("master", "slave"), public_attributes, strict=True
    ):
        rows.append(
            await create_relation(
                db,
                source_id=source.id,
                target_id=target.id,
                type_key=APPLICATION_RELATION,
                attributes={**attributes, OWNERSHIP_KEY: ownership},
            )
        )
    response = await client.get(
        "/api/v1/reports/dependencies?include_relation_records=true",
        headers=auth_headers(reports_env["viewer"]),
    )
    assert response.status_code == 200
    assert OWNERSHIP_KEY not in response.text
    edges = response.json()["edges"]
    assert len(edges) == 1
    assert edges[0]["attributes"] in public_attributes
    records = {record["id"]: record for record in edges[0]["records"]}
    assert set(records) == {str(row.id) for row in rows}
    for row, attributes in zip(rows, public_attributes, strict=True):
        assert records[str(row.id)]["attributes"] == attributes


@pytest.mark.parametrize("access", ["none", "source", "target", "global"])
@pytest.mark.parametrize("include_records", [False, True])
async def test_dependencies_relation_costs_follow_each_source(
    client, db, reports_env, access, include_records, monkeypatch
):
    from unittest.mock import AsyncMock

    from app.models.stakeholder import Stakeholder
    from app.services.permission_service import PermissionService
    from tests.conftest import create_relation, create_relation_type, create_stakeholder_role_def

    await create_relation_type(
        db,
        key="costed_ldv",
        source_type_key="Application",
        target_type_key="Application",
        attributes_schema=[
            {"key": "relationCost", "label": "Relation cost", "type": "cost"},
            {"key": "caption", "label": "Caption", "type": "text"},
        ],
    )
    source = await create_card(
        db, name="Source", attributes={"costTotalAnnual": 1000, "note": "Source public"}
    )
    target = await create_card(
        db, name="Target", attributes={"costTotalAnnual": 2000, "note": "Target public"}
    )
    forward = await create_relation(
        db,
        type_key="costed_ldv",
        source_id=source.id,
        target_id=target.id,
        attributes={"relationCost": 700, "caption": "Forward"},
        lifecycle={"active": "2020-01-01"},
    )
    reverse = await create_relation(
        db,
        type_key="costed_ldv",
        source_id=target.id,
        target_id=source.id,
        attributes={"relationCost": 900, "caption": "Reverse"},
    )
    reader = reports_env["admin" if access == "global" else "viewer"]
    if access in {"source", "target"}:
        await create_stakeholder_role_def(db, permissions={"card.view_costs": True})
        db.add(
            Stakeholder(
                card_id=(source if access == "source" else target).id,
                user_id=reader.id,
                role="responsible",
            )
        )
        await db.flush()
    cost_access = AsyncMock(wraps=PermissionService.card_ids_with_cost_access)
    monkeypatch.setattr(PermissionService, "card_ids_with_cost_access", cost_access)
    response = await client.get(
        "/api/v1/reports/dependencies",
        params={"include_relation_records": include_records},
        headers=auth_headers(reader),
    )
    assert response.status_code == 200
    nodes = {node["id"]: node for node in response.json()["nodes"]}
    for card, grant, amount in ((source, "source", 1000), (target, "target", 2000)):
        expected = {"note": card.attributes["note"]}
        if access in {"global", grant}:
            expected["costTotalAnnual"] = amount
        assert nodes[str(card.id)]["attributes"] == expected
    assert cost_access.await_count == 1
    assert set(cost_access.await_args.args[2]) == {source.id, target.id}
    [edge] = response.json()["edges"]
    expected_forward = {"caption": "Forward"}
    expected_reverse = {"caption": "Reverse"}
    if access in {"global", "source"}:
        expected_forward["relationCost"] = 700
    if access in {"global", "target"}:
        expected_reverse["relationCost"] = 900
    assert edge["source"] == str(target.id)
    assert edge["attributes"] == expected_reverse
    if include_records:
        records = {record["id"]: record for record in edge["records"]}
        assert records[str(forward.id)]["attributes"] == expected_forward
        assert records[str(reverse.id)]["attributes"] == expected_reverse
    else:
        assert "records" not in edge


async def test_dependencies_records_rejects_bad_flag_and_denies_reader(client, reports_env):
    url = "/api/v1/reports/dependencies"
    denied = await client.get(
        url,
        params={"include_relation_records": True},
        headers=auth_headers(reports_env["noreports"]),
    )
    assert denied.status_code == 403
    invalid = await client.get(
        url,
        params={"include_relation_records": "maybe"},
        headers=auth_headers(reports_env["admin"]),
    )
    assert invalid.status_code == 422


async def test_dependencies_omits_parent_outside_read_scope(client, db, reports_env):
    hidden_type = await create_card_type(db, key="HiddenParent")
    hidden_type.role_permissions = {"viewer": {"inventory.view": False}}
    parent = await create_card(db, card_type="HiddenParent", name="Secret parent")
    child = await create_card(db, name="Visible child", parent_id=parent.id)
    response = await client.get(
        "/api/v1/reports/dependencies", headers=auth_headers(reports_env["viewer"])
    )
    assert response.status_code == 200
    node = next(n for n in response.json()["nodes"] if n["id"] == str(child.id))
    assert node["parent_id"] is None
    assert node["path"] == []
    assert str(parent.id) not in response.text
