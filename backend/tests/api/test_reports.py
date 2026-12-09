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
