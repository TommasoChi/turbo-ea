"""Integration tests for the /notifications endpoints.

These tests require a PostgreSQL test database and an HTTP test client.
"""

from __future__ import annotations

import uuid

import pytest

from app.core.permissions import VIEWER_PERMISSIONS
from app.models.notification import Notification
from app.services.automations.notices import Notice, compose
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_user,
)


@pytest.fixture
async def notif_env(db):
    """Prerequisite data for notification tests."""
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(
        db,
        key="viewer",
        label="Viewer",
        permissions=VIEWER_PERMISSIONS,
    )
    await create_card_type(db, key="Application", label="Application")
    admin = await create_user(db, email="admin@test.com", role="admin")
    viewer = await create_user(db, email="viewer@test.com", role="viewer")
    card = await create_card(
        db,
        card_type="Application",
        name="Notif App",
        user_id=admin.id,
    )
    return {
        "admin": admin,
        "viewer": viewer,
        "card": card,
    }


async def _insert_notification(db, *, user_id, title="Test Notification", is_read=False):
    """Insert a notification directly into the DB."""
    notif = Notification(
        user_id=user_id,
        type="card_updated",
        title=title,
        message="Something changed",
        is_read=is_read,
        data={},
    )
    db.add(notif)
    await db.flush()
    return notif


# ---------------------------------------------------------------
# GET /notifications  (list)
# ---------------------------------------------------------------


class TestListNotifications:
    async def test_list_own_notifications(self, client, db, notif_env):
        admin = notif_env["admin"]
        await _insert_notification(db, user_id=admin.id)
        await _insert_notification(db, user_id=admin.id, title="Second")

        resp = await client.get(
            "/api/v1/notifications",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 2
        assert len(data["items"]) >= 2

    async def test_filter_unread(self, client, db, notif_env):
        admin = notif_env["admin"]
        await _insert_notification(db, user_id=admin.id, is_read=False)
        await _insert_notification(
            db,
            user_id=admin.id,
            title="Read",
            is_read=True,
        )

        resp = await client.get(
            "/api/v1/notifications?is_read=false",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        for item in resp.json()["items"]:
            assert item["is_read"] is False

    async def test_other_users_notifications_not_visible(self, client, db, notif_env):
        admin = notif_env["admin"]
        viewer = notif_env["viewer"]
        await _insert_notification(db, user_id=admin.id, title="Admin only")

        resp = await client.get(
            "/api/v1/notifications",
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 200
        titles = [i["title"] for i in resp.json()["items"]]
        assert "Admin only" not in titles


# ---------------------------------------------------------------
# GET /notifications/unread-count
# ---------------------------------------------------------------


class TestUnreadCount:
    async def test_unread_count(self, client, db, notif_env):
        admin = notif_env["admin"]
        await _insert_notification(db, user_id=admin.id, is_read=False)
        await _insert_notification(db, user_id=admin.id, is_read=False)
        await _insert_notification(db, user_id=admin.id, is_read=True)

        resp = await client.get(
            "/api/v1/notifications/unread-count",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert resp.json()["count"] >= 2


# ---------------------------------------------------------------
# PATCH /notifications/{id}/read  (mark read)
# ---------------------------------------------------------------


class TestMarkRead:
    async def test_mark_as_read(self, client, db, notif_env):
        admin = notif_env["admin"]
        notif = await _insert_notification(db, user_id=admin.id, is_read=False)

        resp = await client.patch(
            f"/api/v1/notifications/{notif.id}/read",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert resp.json()["ok"] is True

    async def test_mark_nonexistent_returns_404(self, client, db, notif_env):
        admin = notif_env["admin"]
        fake_id = uuid.uuid4()
        resp = await client.patch(
            f"/api/v1/notifications/{fake_id}/read",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 404


# ---------------------------------------------------------------
# POST /notifications/mark-all-read
# ---------------------------------------------------------------


class TestMarkAllRead:
    async def test_mark_all_as_read(self, client, db, notif_env):
        admin = notif_env["admin"]
        await _insert_notification(db, user_id=admin.id, is_read=False)
        await _insert_notification(db, user_id=admin.id, is_read=False)

        resp = await client.post(
            "/api/v1/notifications/mark-all-read",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert resp.json()["marked"] >= 2


# ---------------------------------------------------------------
# GET /notifications/badge-counts
# ---------------------------------------------------------------


class TestBadgeCounts:
    async def test_open_todos_count_is_assigned_only(self, client, db, notif_env):
        """The badge counts open todos assigned to the user, not ones they
        merely created for someone else, and excludes scheduled occurrences."""
        admin = notif_env["admin"]
        viewer = notif_env["viewer"]
        card = notif_env["card"]

        from app.models.todo import Todo

        # Assigned to admin + open → counts (2 of these).
        db.add(Todo(card_id=card.id, description="A", status="open", assigned_to=admin.id))
        db.add(Todo(card_id=card.id, description="B", status="open", assigned_to=admin.id))
        # Created by admin but assigned to viewer → must NOT count.
        db.add(
            Todo(
                card_id=card.id,
                description="C",
                status="open",
                created_by=admin.id,
                assigned_to=viewer.id,
            )
        )
        # Assigned to admin but done → must NOT count.
        db.add(Todo(card_id=card.id, description="D", status="done", assigned_to=admin.id))
        # Scheduled (dormant recurring) assigned to admin → must NOT count.
        db.add(
            Todo(
                card_id=card.id,
                description="E",
                status="scheduled",
                assigned_to=admin.id,
                recurrence_unit="months",
                recurrence_interval=6,
            )
        )
        await db.flush()

        resp = await client.get(
            "/api/v1/notifications/badge-counts",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert resp.json()["open_todos"] == 2


# ---------------------------------------------------------------
# A summary names several cards (card_id is null, data.card_ids)
# ---------------------------------------------------------------


@pytest.fixture
async def summaries(db, notif_env):
    """Summaries for the viewer: one over readable cards, one naming a card of another type."""
    viewer, card = notif_env["viewer"], notif_env["card"]
    secret_type = await create_card_type(db, key="Secret", label="Secret")
    secret = await create_card(db, card_type="Secret", name="Secret card")
    for title, ids in (
        ("Readable summary", [str(card.id)]),
        ("Mixed summary", [str(card.id), str(secret.id)]),
    ):
        db.add(
            Notification(
                user_id=viewer.id,
                type="automation_notice",
                title=title,
                message="m",
                data={"card_ids": ids},
            )
        )
    await _insert_notification(db, user_id=viewer.id, title="Other kind")
    await db.flush()
    return {**notif_env, "secret_type": secret_type, "secret": secret}


async def _bell(client, user) -> tuple[set[str], int, int]:
    listed = (await client.get("/api/v1/notifications", headers=auth_headers(user))).json()
    unread = await client.get("/api/v1/notifications/unread-count", headers=auth_headers(user))
    return {i["title"] for i in listed["items"]}, listed["total"], unread.json()["count"]


class TestSummaryScope:
    async def test_a_summary_of_readable_cards_stays(self, client, db, summaries):
        titles = {"Readable summary", "Mixed summary", "Other kind"}
        assert await _bell(client, summaries["viewer"]) == (titles, 3, 3)

    async def test_losing_access_to_one_card_drops_the_summary(self, client, db, summaries):
        summaries["secret_type"].role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        titles = {"Readable summary", "Other kind"}
        assert await _bell(client, summaries["viewer"]) == (titles, 2, 2)

    async def test_a_deleted_card_drops_the_summary_for_anyone(self, client, db, summaries):
        await db.delete(summaries["secret"])
        await db.flush()
        titles = {"Readable summary", "Other kind"}
        assert await _bell(client, summaries["viewer"]) == (titles, 2, 2)

    async def test_a_malformed_card_id_drops_the_summary(self, client, db, summaries):
        db.add(
            Notification(
                user_id=summaries["viewer"].id,
                type="automation_notice",
                title="Malformed summary",
                message="m",
                data={"card_ids": [str(summaries["card"].id), "not-a-uuid"]},
            )
        )
        await db.flush()
        titles = {"Readable summary", "Mixed summary", "Other kind"}
        assert await _bell(client, summaries["viewer"]) == (titles, 3, 3)

    async def test_a_single_card_notice_stays_out_once_its_hidden_card_is_deleted(
        self, client, db, summaries
    ):
        # As stored by compose(): the FK nulls card_id on delete, data.card_ids remains.
        viewer = summaries["viewer"]
        for title, card in (("Single hidden", "secret"), ("Single readable", "card")):
            composed = compose(
                {"id": "r", "name": "R"},
                [Notice(str(viewer.id), str(summaries[card].id), card, title, "m")],
            )
            db.add(
                Notification(
                    user_id=viewer.id,
                    type="automation_notice",
                    title=composed.title,
                    message=composed.message,
                    card_id=summaries[card].id,
                    data=composed.data,
                )
            )
        summaries["secret_type"].role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        await db.delete(summaries["secret"])
        await db.flush()
        titles = {"Readable summary", "Other kind", "Single readable"}
        assert await _bell(client, viewer) == (titles, 3, 3)
