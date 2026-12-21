"""Integration tests for the /roles endpoints.

These tests require a PostgreSQL test database and an HTTP test client.
"""

from __future__ import annotations

import pytest

from app.core.permissions import VIEWER_PERMISSIONS
from tests.conftest import auth_headers, create_role, create_user

# ---------------------------------------------------------------------------
# GET /roles
# ---------------------------------------------------------------------------


class TestListRoles:
    async def test_list_roles(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        await create_role(db, key="member", label="Member", permissions={}, is_system=False)
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.get(
            "/api/v1/roles",
            headers=auth_headers(admin),
        )
        assert response.status_code == 200
        keys = [r["key"] for r in response.json()]
        assert "admin" in keys
        assert "member" in keys

    async def test_list_excludes_archived_by_default(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        role = await create_role(db, key="old_role", label="Old", permissions={}, is_system=False)
        role.is_archived = True
        await db.flush()
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.get(
            "/api/v1/roles",
            headers=auth_headers(admin),
        )
        keys = [r["key"] for r in response.json()]
        assert "old_role" not in keys

    async def test_list_includes_archived_when_requested(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        role = await create_role(db, key="old_role", label="Old", permissions={}, is_system=False)
        role.is_archived = True
        await db.flush()
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.get(
            "/api/v1/roles?include_archived=true",
            headers=auth_headers(admin),
        )
        keys = [r["key"] for r in response.json()]
        assert "old_role" in keys

    async def test_user_count_included(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        await create_user(db, email="admin@test.com", role="admin")
        await create_user(db, email="admin2@test.com", role="admin")

        admin = await create_user(db, email="admin3@test.com", role="admin")
        response = await client.get(
            "/api/v1/roles",
            headers=auth_headers(admin),
        )
        admin_role = next(r for r in response.json() if r["key"] == "admin")
        assert admin_role["user_count"] >= 2


# ---------------------------------------------------------------------------
# GET /roles — payload shaping (RBAC matrix is admin.roles-only)
# ---------------------------------------------------------------------------


class TestRolePayloadShaping:
    async def _setup(self, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        await create_role(db, key="viewer", label="Viewer", permissions=VIEWER_PERMISSIONS)
        admin = await create_user(db, email="admin@test.com", role="admin")
        viewer = await create_user(db, email="viewer@test.com", role="viewer")
        return admin, viewer

    async def test_admin_sees_permissions_and_counts(self, client, db):
        admin, _ = await self._setup(db)
        resp = await client.get("/api/v1/roles", headers=auth_headers(admin))
        assert resp.status_code == 200
        row = next(r for r in resp.json() if r["key"] == "admin")
        assert "permissions" in row
        assert "user_count" in row

    async def test_non_admin_gets_trimmed_roles(self, client, db):
        """A viewer (no admin.roles) can resolve labels/colors but not the
        permission matrix or per-role user counts."""
        _, viewer = await self._setup(db)
        resp = await client.get("/api/v1/roles", headers=auth_headers(viewer))
        assert resp.status_code == 200
        for row in resp.json():
            assert "key" in row and "label" in row and "color" in row
            assert "permissions" not in row
            assert "user_count" not in row

    async def test_non_admin_get_single_role_trimmed(self, client, db):
        _, viewer = await self._setup(db)
        resp = await client.get("/api/v1/roles/admin", headers=auth_headers(viewer))
        assert resp.status_code == 200
        body = resp.json()
        assert body["key"] == "admin"
        assert "permissions" not in body
        assert "user_count" not in body


# ---------------------------------------------------------------------------
# GET /roles/permissions-schema
# ---------------------------------------------------------------------------


class TestPermissionsSchema:
    async def test_returns_schema(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.get(
            "/api/v1/roles/permissions-schema",
            headers=auth_headers(admin),
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
        assert len(data) > 0


# ---------------------------------------------------------------------------
# POST /roles
# ---------------------------------------------------------------------------


class TestCreateRole:
    async def test_create_role(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.post(
            "/api/v1/roles",
            json={
                "key": "custom_role",
                "label": "Custom Role",
                "permissions": {"inventory.view": True},
            },
            headers=auth_headers(admin),
        )
        assert response.status_code == 201
        data = response.json()
        assert data["key"] == "custom_role"
        assert data["is_system"] is False
        assert data["user_count"] == 0

    async def test_duplicate_key_returns_409(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.post(
            "/api/v1/roles",
            json={"key": "admin", "label": "Another Admin"},
            headers=auth_headers(admin),
        )
        assert response.status_code == 409

    async def test_invalid_key_pattern_rejected(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.post(
            "/api/v1/roles",
            json={"key": "UPPER_CASE", "label": "Bad Key"},
            headers=auth_headers(admin),
        )
        assert response.status_code == 422

    async def test_unknown_permission_key_rejected(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.post(
            "/api/v1/roles",
            json={
                "key": "bad_perms",
                "label": "Bad Perms",
                "permissions": {"fake.permission": True},
            },
            headers=auth_headers(admin),
        )
        assert response.status_code == 422

    async def test_create_as_default_clears_existing(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        old_default = await create_role(
            db, key="old_default", label="Old Default", permissions={}, is_system=False
        )
        old_default.is_default = True
        await db.flush()
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.post(
            "/api/v1/roles",
            json={
                "key": "new_default",
                "label": "New Default",
                "is_default": True,
            },
            headers=auth_headers(admin),
        )
        assert response.status_code == 201


# ---------------------------------------------------------------------------
# PATCH /roles/{key}
# ---------------------------------------------------------------------------


class TestUpdateRole:
    async def test_update_label(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        await create_role(db, key="member", label="Member", permissions={}, is_system=False)
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.patch(
            "/api/v1/roles/member",
            json={"label": "Team Member"},
            headers=auth_headers(admin),
        )
        assert response.status_code == 200
        assert response.json()["label"] == "Team Member"

    async def test_update_nonexistent_returns_404(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.patch(
            "/api/v1/roles/nonexistent",
            json={"label": "Nope"},
            headers=auth_headers(admin),
        )
        assert response.status_code == 404

    async def test_cannot_remove_admin_wildcard(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.patch(
            "/api/v1/roles/admin",
            json={"permissions": {"inventory.view": True}},
            headers=auth_headers(admin),
        )
        assert response.status_code == 400

    async def test_cannot_update_archived_role(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        role = await create_role(
            db, key="archived_role", label="Archived", permissions={}, is_system=False
        )
        role.is_archived = True
        await db.flush()
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.patch(
            "/api/v1/roles/archived_role",
            json={"label": "Updated"},
            headers=auth_headers(admin),
        )
        assert response.status_code == 400


# ---------------------------------------------------------------------------
# POST /roles/{key}/archive + /restore
# ---------------------------------------------------------------------------


class TestArchiveRestoreRole:
    async def test_archive_role(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        await create_role(db, key="custom", label="Custom", permissions={}, is_system=False)
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.post(
            "/api/v1/roles/custom/archive",
            headers=auth_headers(admin),
        )
        assert response.status_code == 200
        assert response.json()["is_archived"] is True
        assert response.json()["archived_at"] is not None

    async def test_cannot_archive_system_role(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.post(
            "/api/v1/roles/admin/archive",
            headers=auth_headers(admin),
        )
        assert response.status_code == 403

    async def test_cannot_archive_default_role(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        role = await create_role(
            db, key="default_role", label="Default", permissions={}, is_system=False
        )
        role.is_default = True
        await db.flush()
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.post(
            "/api/v1/roles/default_role/archive",
            headers=auth_headers(admin),
        )
        assert response.status_code == 409

    async def test_cannot_archive_already_archived(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        role = await create_role(
            db, key="already", label="Already", permissions={}, is_system=False
        )
        role.is_archived = True
        await db.flush()
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.post(
            "/api/v1/roles/already/archive",
            headers=auth_headers(admin),
        )
        assert response.status_code == 400

    async def test_restore_role(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        role = await create_role(
            db, key="restored", label="Restored", permissions={}, is_system=False
        )
        role.is_archived = True
        await db.flush()
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.post(
            "/api/v1/roles/restored/restore",
            headers=auth_headers(admin),
        )
        assert response.status_code == 200
        assert response.json()["is_archived"] is False

    async def test_restore_non_archived_returns_400(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        await create_role(db, key="active", label="Active", permissions={}, is_system=False)
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.post(
            "/api/v1/roles/active/restore",
            headers=auth_headers(admin),
        )
        assert response.status_code == 400


# ---------------------------------------------------------------------------
# Legacy app-level permission keys (pre-024 names)
# ---------------------------------------------------------------------------


class TestLegacyPermissionKeys:
    """A role map carrying the pre-024 permission names.

    Migration 033 renamed these in place, so an install that ran it is clean.
    They can still arrive afterwards through a workspace bundle exported from an
    instance that never did — and the roles admin renders only the keys the
    schema endpoint returns while resending the stored map verbatim, so such a
    key is invisible, un-removable, and would otherwise fail every save.
    """

    async def test_patch_with_legacy_keys_saves_and_renames_them(self, client, db):
        from sqlalchemy import select

        from app.models.role import Role

        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        await create_role(
            db,
            key="member",
            label="Member",
            is_system=False,
            permissions={"inventory.view": True, "subscriptions.view": True},
        )
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.patch(
            "/api/v1/roles/member",
            # What the admin panel sends: the stored map echoed back.
            json={
                "label": "Team Member",
                "permissions": {"inventory.view": True, "subscriptions.view": True},
            },
            headers=auth_headers(admin),
        )

        assert response.status_code == 200
        assert response.json()["label"] == "Team Member"
        stored = (
            await db.execute(select(Role.permissions).where(Role.key == "member"))
        ).scalar_one()
        # Renamed, not dropped — the role keeps the access it had.
        assert stored == {"inventory.view": True, "stakeholders.view": True}

    async def test_rename_preserves_a_false_value(self, client, db):
        """A role that did not hold the permission must not gain it."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        await create_role(db, key="member", label="Member", is_system=False, permissions={})
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.patch(
            "/api/v1/roles/member",
            json={"permissions": {"subscriptions.manage": False}},
            headers=auth_headers(admin),
        )

        assert response.status_code == 200
        assert response.json()["permissions"] == {"stakeholders.manage": False}

    async def test_create_renames_legacy_keys(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.post(
            "/api/v1/roles",
            json={
                "key": "auditor",
                "label": "Auditor",
                "permissions": {"inventory.quality_seal": True},
            },
            headers=auth_headers(admin),
        )

        assert response.status_code == 201
        assert response.json()["permissions"] == {"inventory.approval_status": True}

    async def test_unknown_key_still_rejected_alongside_a_legacy_one(self, client, db):
        """Forgiving the three known leftovers must not open the guard generally."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        await create_role(db, key="member", label="Member", is_system=False, permissions={})
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.patch(
            "/api/v1/roles/member",
            json={"permissions": {"subscriptions.view": True, "fake.permission": True}},
            headers=auth_headers(admin),
        )

        assert response.status_code == 422
        messages = " ".join(d.get("msg", "") for d in response.json()["detail"])
        assert "fake.permission" in messages
        assert "subscriptions.view" not in messages

    async def test_admin_wildcard_is_untouched(self, client, db):
        """`*` is a real app-level grant and must survive the rename pass."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        response = await client.patch(
            "/api/v1/roles/admin",
            json={"permissions": {"*": True}},
            headers=auth_headers(admin),
        )

        assert response.status_code == 200
        assert response.json()["permissions"] == {"*": True}


# ---------------------------------------------------------------------------
# Audit log: every role write records an ``admin.role.*`` row
# ---------------------------------------------------------------------------


async def _role_rows(db):
    """Read back what the route committed (the rollback drops anything merely
    flushed). Capture ids and headers before calling this: it expires ORM rows."""
    from sqlalchemy import select

    from app.models.audit_log import AuditLogEntry

    await db.rollback()
    result = await db.execute(
        select(AuditLogEntry)
        .where(AuditLogEntry.action.like("admin.role.%"))
        .order_by(AuditLogEntry.created_at)
    )
    return list(result.scalars().all())


class TestRoleAudit:
    async def _admin(self, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")
        return admin.id, auth_headers(admin)

    async def test_create_records_granted_permissions(self, client, db):
        admin_id, headers = await self._admin(db)
        resp = await client.post(
            "/api/v1/roles",
            json={
                "key": "auditor",
                "label": "Auditor",
                "permissions": {"inventory.view": True, "inventory.edit": False},
            },
            headers=headers,
        )
        assert resp.status_code == 201

        [row] = await _role_rows(db)
        assert (row.action, row.category, row.outcome) == (
            "admin.role.created",
            "admin",
            "success",
        )
        assert row.actor_user_id == admin_id
        assert (row.target_type, row.target_id, row.target_label) == ("role", "auditor", "Auditor")
        # One item per granted permission; a False cell is not a grant.
        assert row.details == {
            "context": {"color": "#757575", "is_default": False},
            "items": [{"kind": "permission.granted", "permission": "inventory.view"}],
        }

    async def test_update_records_only_the_changed_permission_keys(self, client, db):
        admin_id, headers = await self._admin(db)
        await create_role(
            db,
            key="auditor",
            label="Auditor",
            is_system=False,
            permissions={
                "inventory.view": True,
                "reports.ea_dashboard": True,
                "inventory.edit": False,
            },
        )
        resp = await client.patch(
            "/api/v1/roles/auditor",
            json={
                "label": "Auditors",
                "permissions": {
                    "inventory.view": True,  # unchanged
                    "reports.ea_dashboard": False,  # revoked
                    "inventory.edit": True,  # granted
                    "inventory.create": False,  # newly listed, still not granted
                },
            },
            headers=headers,
        )
        assert resp.status_code == 200

        [row] = await _role_rows(db)
        assert row.action == "admin.role.updated"
        assert row.actor_user_id == admin_id
        assert (row.target_id, row.target_label) == ("auditor", "Auditors")
        assert row.details == {
            "changes": {"label": {"old": "Auditor", "new": "Auditors"}},
            "items": [
                {"kind": "permission.granted", "permission": "inventory.edit"},
                {"kind": "permission.revoked", "permission": "reports.ea_dashboard"},
            ],
        }

    async def test_no_op_update_records_nothing(self, client, db):
        _, headers = await self._admin(db)
        await create_role(
            db,
            key="auditor",
            label="Auditor",
            is_system=False,
            permissions={"inventory.view": True},
        )
        resp = await client.patch(
            "/api/v1/roles/auditor",
            json={"label": "Auditor", "permissions": {"inventory.view": True}},
            headers=headers,
        )
        assert resp.status_code == 200

        assert await _role_rows(db) == []

    async def test_granting_the_wildcard_records_a_wildcard_item(self, client, db):
        _, headers = await self._admin(db)
        await create_role(
            db,
            key="auditor",
            label="Auditor",
            is_system=False,
            permissions={"inventory.view": True},
        )
        resp = await client.patch(
            "/api/v1/roles/auditor",
            json={"permissions": {"*": True, "inventory.view": True}},
            headers=headers,
        )
        assert resp.status_code == 200

        [row] = await _role_rows(db)
        assert row.details == {"items": [{"kind": "permission.wildcard", "granted": True}]}

    async def test_promoting_a_default_records_each_demoted_role(self, client, db):
        admin_id, headers = await self._admin(db)
        member = await create_role(
            db, key="member", label="Member", is_system=False, permissions={}
        )
        member.is_default = True
        await db.flush()
        await create_role(db, key="auditor", label="Auditor", is_system=False, permissions={})
        resp = await client.patch(
            "/api/v1/roles/auditor", json={"is_default": True}, headers=headers
        )
        assert resp.status_code == 200

        rows = await _role_rows(db)
        by_target = {r.target_id: r for r in rows}
        assert sorted(by_target) == ["auditor", "member"]
        assert all(r.action == "admin.role.updated" for r in rows)
        assert all(r.actor_user_id == admin_id for r in rows)
        assert by_target["member"].target_label == "Member"
        assert by_target["member"].details == {
            "changes": {"is_default": {"old": True, "new": False}}
        }
        assert by_target["auditor"].details == {
            "changes": {"is_default": {"old": False, "new": True}}
        }

    async def test_archive_and_restore_record(self, client, db):
        _, headers = await self._admin(db)
        await create_role(db, key="auditor", label="Auditor", is_system=False, permissions={})
        await create_user(db, email="a1@test.com", role="auditor")

        assert (
            await client.post("/api/v1/roles/auditor/archive", headers=headers)
        ).status_code == 200
        assert (
            await client.post("/api/v1/roles/auditor/restore", headers=headers)
        ).status_code == 200

        rows = await _role_rows(db)
        assert [r.action for r in rows] == ["admin.role.archived", "admin.role.restored"]
        assert rows[0].details == {"context": {"affected_users": 1}}
        assert rows[1].details is None
        assert all(r.target_id == "auditor" for r in rows)

    async def test_refused_write_records_nothing(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        await create_role(db, key="viewer", label="Viewer", permissions=VIEWER_PERMISSIONS)
        viewer = await create_user(db, email="viewer@test.com", role="viewer")
        resp = await client.post(
            "/api/v1/roles",
            json={"key": "sneaky", "label": "Sneaky", "permissions": {"*": True}},
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 403
        assert await _role_rows(db) == []


class TestRoleChanges:
    """``role_changes`` — the pure helper behind the role diff: ``(changes,
    items)``, the permission items built by ``audit_changes.permission_items``
    (tested in ``tests/services/test_audit_changes.py``)."""

    def test_role_changes_ignores_unchanged_fields(self):
        from app.api.v1.roles import role_changes

        before = {"label": "A", "color": "#000000", "permissions": {"x": True}}
        assert role_changes(before, dict(before)) == ({}, [])
        assert role_changes(before, {**before, "color": "#ffffff"}) == (
            {"color": {"old": "#000000", "new": "#ffffff"}},
            [],
        )

    def test_role_changes_reports_each_plain_field(self):
        from app.api.v1.roles import role_changes

        before = {"label": "A", "color": "#000000", "is_default": False, "sort_order": 1}
        after = {"label": "B", "color": "#111111", "is_default": True, "sort_order": 2}
        assert role_changes(before, after) == (
            {
                "label": {"old": "A", "new": "B"},
                "color": {"old": "#000000", "new": "#111111"},
                "is_default": {"old": False, "new": True},
                "sort_order": {"old": 1, "new": 2},
            },
            [],
        )

    def test_role_changes_turns_permissions_into_items(self):
        from app.api.v1.roles import role_changes

        before = {"label": "A", "permissions": {"*": True, "a.view": True, "b.view": False}}
        after = {"label": "A", "permissions": {"a.view": False, "b.view": True}}
        assert role_changes(before, after) == (
            {},
            [
                {"kind": "permission.wildcard", "granted": False},
                {"kind": "permission.revoked", "permission": "a.view"},
                {"kind": "permission.granted", "permission": "b.view"},
            ],
        )


async def test_new_role_gets_organization_write_denies(client, db):
    from tests.conftest import create_card_type

    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    admin = await create_user(db, email="admin@test.com", role="admin")
    organization = await create_card_type(db, key="Organization", label="Organization")
    response = await client.post(
        "/api/v1/roles",
        headers=auth_headers(admin),
        json={"key": "new_role", "label": "New role", "permissions": {"inventory.view": True}},
    )
    assert response.status_code == 201
    await db.refresh(organization)
    assert organization.role_permissions["new_role"] == {
        "inventory.create": False,
        "inventory.edit": False,
        "inventory.delete": False,
    }


async def test_default_role_creation_locks_organization_before_existing_default(test_engine):
    import asyncio
    import uuid

    from sqlalchemy import delete, func, select, update
    from sqlalchemy.exc import DBAPIError
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.api.v1.roles import RoleCreate
    from app.api.v1.roles import create_role as create_role_endpoint
    from app.models.audit_log import AuditLogEntry
    from app.models.card_type import CardType
    from app.models.role import Role
    from app.models.user import User
    from tests.conftest import create_card_type

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    suffix = uuid.uuid4().hex[:12]
    old_key, new_key = "old_default_" + suffix, "new_default_" + suffix
    async with sessions() as setup:
        prior_defaults = set(await setup.scalars(select(Role.id).where(Role.is_default)))
        created_admin_role = await setup.scalar(select(Role.id).where(Role.key == "admin")) is None
        if created_admin_role:
            await create_role(setup)
        organization = await setup.scalar(select(CardType).where(CardType.key == "Organization"))
        created_organization = organization is None
        if organization is None:
            organization = await create_card_type(setup, key="Organization")
        prior_permissions = dict(organization.role_permissions or {})
        old_default = await create_role(setup, key=old_key, is_default=True, is_system=False)
        actor = await create_user(setup, role="admin")
        await setup.commit()
        old_id, actor_id = old_default.id, actor.id

    try:
        async with sessions() as holding, sessions() as creating, sessions() as observer:
            holding_pid = await holding.scalar(select(func.pg_backend_pid()))
            creating_pid = await creating.scalar(select(func.pg_backend_pid()))
            await holding.execute(
                select(CardType).where(CardType.key == "Organization").with_for_update()
            )
            creating_actor = await creating.get(User, actor_id)
            task = asyncio.create_task(
                create_role_endpoint(
                    RoleCreate(key=new_key, label="New default", is_default=True),
                    creating,
                    creating_actor,
                )
            )
            try:

                async def wait_for_organization_lock():
                    while holding_pid not in (
                        await observer.scalar(select(func.pg_blocking_pids(creating_pid)))
                    ):
                        if task.done():
                            await task
                            raise AssertionError("Role creation did not wait for Organization")
                        await asyncio.sleep(0.01)

                await asyncio.wait_for(wait_for_organization_lock(), timeout=10)
                prior_default_locked = False
                try:
                    async with observer.begin_nested():
                        await observer.execute(
                            select(Role.id).where(Role.id == old_id).with_for_update(nowait=True)
                        )
                except DBAPIError as exc:
                    assert exc.orig.sqlstate == "55P03"
                    prior_default_locked = True
                assert not prior_default_locked, "Role row locked before Organization"
                await observer.rollback()
                await holding.commit()
                created = await asyncio.wait_for(task, timeout=10)
                assert created["key"] == new_key
                assert created["is_default"] is True
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        async with sessions() as reader:
            assert await reader.scalar(select(Role.is_default).where(Role.id == old_id)) is False
    finally:
        async with sessions() as cleanup:
            await cleanup.execute(
                delete(AuditLogEntry).where(AuditLogEntry.actor_user_id == actor_id)
            )
            await cleanup.execute(delete(User).where(User.id == actor_id))
            await cleanup.execute(delete(Role).where(Role.key.in_([old_key, new_key])))
            if prior_defaults:
                await cleanup.execute(
                    update(Role).where(Role.id.in_(prior_defaults)).values(is_default=True)
                )
            if created_organization:
                await cleanup.execute(delete(CardType).where(CardType.key == "Organization"))
            else:
                await cleanup.execute(
                    update(CardType)
                    .where(CardType.key == "Organization")
                    .values(role_permissions=prior_permissions)
                )
            if created_admin_role:
                await cleanup.execute(delete(Role).where(Role.key == "admin"))
            await cleanup.commit()


async def test_viewer_key_is_protected_even_with_stale_flags(client, db, admin_user):
    viewer = await create_role(db, key="viewer", label="Readers", permissions={}, is_system=False)
    await create_role(db, key="member", permissions={}, is_default=True)
    await create_role(db, key="local", label="Viewer", permissions={}, is_system=False)
    headers = auth_headers(admin_user)
    assert (await client.post("/api/v1/roles/viewer/archive", headers=headers)).status_code == 403
    assert (await client.delete("/api/v1/roles/viewer", headers=headers)).status_code == 405
    assert (await client.post("/api/v1/roles/local/archive", headers=headers)).status_code == 200
    viewer.is_archived = True
    viewer.is_system = True
    await db.flush()
    assert (await client.post("/api/v1/roles/viewer/restore", headers=headers)).status_code == 200
    await db.refresh(viewer)
    assert not viewer.is_archived and viewer.is_system and not viewer.is_default


async def test_explicit_recovery_creates_a_protected_viewer(client, db, admin_user):
    result = await client.post(
        "/api/v1/roles",
        json={"key": "viewer", "label": "Read only"},
        headers=auth_headers(admin_user),
    )
    assert result.status_code == 201
    assert result.json()["is_system"] and not result.json()["is_archived"]


@pytest.mark.parametrize("full", [False, True])
@pytest.mark.parametrize(
    "state, expected",
    [
        ("configured", "custom"),
        ("wildcard", "viewer"),
        ("malformed", "viewer"),
        ("non_boolean", "viewer"),
        ("archived", "viewer"),
        ("none", None),
    ],
)
async def test_automatic_role_matches_provisioning(client, db, full, state, expected):
    from app.services.permission_service import active_default_role_key

    await create_role(db, key="admin", permissions={"*": True})
    await create_role(db, key="reader", permissions={})
    viewer = await create_role(db, key="viewer", permissions={"inventory.view": True})
    custom = await create_role(db, key="custom", permissions={}, is_default=True)
    viewer.sort_order = 0
    custom.sort_order = 10
    if state == "wildcard":
        custom.permissions = {"*": True}
    elif state == "malformed":
        custom.permissions = ["inventory.view"]
    elif state == "non_boolean":
        custom.permissions = {"admin.users": "false"}
    elif state == "archived":
        custom.is_archived = True
    elif state == "none":
        custom.permissions = {"*": True}
        viewer.permissions = ["inventory.view"]
    caller = await create_user(db, email="caller@test.com", role="admin" if full else "reader")
    await db.flush()
    response = await client.get("/api/v1/roles?include_archived=true", headers=auth_headers(caller))
    assert response.status_code == 200, response.text
    rows = response.json()
    ordering = [(r["sort_order"], r["key"]) for r in rows]
    assert ordering == sorted(ordering)
    assert [r["key"] for r in rows if r["is_automatic"]] == ([expected] if expected else [])
    assert next(r for r in rows if r["key"] == "custom")["is_default"] is True
    assert all(("permissions" in r) is full and ("user_count" in r) is full for r in rows)
    assert await active_default_role_key(db) == expected


async def test_default_role_reloads_permissions_under_lock(db):
    from sqlalchemy import update

    from app.models.role import Role
    from app.services.permission_service import active_default_role_key

    await create_role(db, key="viewer", permissions={})
    configured = await create_role(db, key="custom", permissions={}, is_default=True)
    await db.execute(
        update(Role)
        .where(Role.id == configured.id)
        .values(permissions={"*": True})
        .execution_options(synchronize_session=False)
    )
    assert configured.permissions == {}
    assert await active_default_role_key(db) == "viewer"
    assert configured.permissions == {"*": True}
