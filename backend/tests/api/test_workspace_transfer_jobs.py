"""The workspace-transfer routes end to end, background jobs included.

``POST /admin/workspace/import`` schedules ``_preview_job`` and
``POST …/apply`` schedules ``_apply_job``; under httpx's ``ASGITransport``
a ``BackgroundTasks`` task runs before the response is returned, so the
transfer's state is final by the time the test reads it back. The jobs
open their own session, which ``patched_async_session`` points at the
test's. ``test_workspace_transfer_upload.py`` covers the upload spooling
itself; this file covers what happens after the bytes land.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import select

import app.api.v1.workspace as workspace_api
from app.core.permissions import VIEWER_PERMISSIONS
from app.models.audit_log import AuditLogEntry
from app.models.workspace_transfer import WorkspaceTransfer
from app.services.workspace_io import build_bundle
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_user,
)

IMPORT = "/api/v1/admin/workspace/import"


@pytest.fixture
async def env(db, tmp_path, monkeypatch, patched_async_session):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(db, key="viewer", label="Viewer", permissions=VIEWER_PERMISSIONS)
    admin = await create_user(db, email="admin@test.com", role="admin")
    viewer = await create_user(db, email="viewer@test.com", role="viewer")
    await create_card_type(db, key="Application", label="Application", built_in=True)
    await create_card(db, card_type="Application", name="Salesforce", user_id=admin.id)
    monkeypatch.setattr(workspace_api, "_BUNDLE_DIR", tmp_path)
    # The jobs roll the session back on failure, which would discard
    # anything still only flushed — make the fixture rows durable first.
    await db.commit()
    bundle = await build_bundle(db)
    return {"admin": admin, "viewer": viewer, "bundle": bundle, "dir": tmp_path}


async def _upload(client, user, data: bytes, name="workspace.zip"):
    return await client.post(
        IMPORT, files={"file": (name, data, "application/zip")}, headers=auth_headers(user)
    )


async def _row(db, transfer_id) -> WorkspaceTransfer:
    """Re-read the transfer, overwriting whatever the identity map holds —
    the job updated the row through the same session object."""
    return (
        await db.execute(
            select(WorkspaceTransfer)
            .where(WorkspaceTransfer.id == uuid.UUID(transfer_id))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()


@pytest.mark.parametrize(
    "change",
    [
        None,
        "changed",
        "removed",
        "newly_present",
        "missing_preview",
        "late_insert",
        "conflicting_insert",
        "configuration_race",
    ],
)
async def test_native_preview_is_private_and_apply_rechecks_destination(
    client, db, env, monkeypatch, change
):
    from app.models.diagram import Diagram
    from app.services.workspace_io.native import NATIVE_REVISIONS_KEY
    from tests.conftest import create_diagram
    from tests.services.test_workspace_io_local_state import (
        native_bundle,
        provision_native_transfer,
    )

    await provision_native_transfer(db)
    actor = env["admin"]
    existing = (
        None
        if change in {"newly_present", "late_insert", "conflicting_insert"}
        else await create_diagram(db, user_id=actor.id)
    )
    identifier = existing.id if existing else uuid.uuid4()
    source = native_bundle(identifier)
    diagram = Diagram(
        id=identifier,
        name="Incoming",
        kind="archimate",
        archimate_version="3.2",
        viewpoint_key="transfer",
        data={"xml": source.assets["native.xml"].decode()},
        created_by=actor.id,
    )
    if existing is None:
        db.add(diagram)
    else:
        existing.kind = diagram.kind
        existing.archimate_version = diagram.archimate_version
        existing.viewpoint_key = diagram.viewpoint_key
        existing.data = diagram.data
        existing.archimate_sync_enabled = True
    await db.flush()
    data = await build_bundle(db)
    if existing is None:
        await db.delete(diagram)
    await db.commit()
    upload = await _upload(client, actor, data)
    assert upload.status_code == 202
    assert NATIVE_REVISIONS_KEY not in str(upload.json())
    transfer_id = upload.json()["id"]
    polled = await client.get(f"{IMPORT}/{transfer_id}", headers=auth_headers(actor))
    assert polled.json()["status"] == "previewed", polled.json()
    assert NATIVE_REVISIONS_KEY not in str(polled.json())
    stored = await _row(db, transfer_id)
    private = stored.diff[NATIVE_REVISIONS_KEY]
    assert str(identifier) in private
    assert len(private[str(identifier)]) == (6 if existing is None else 64)
    await _change_native_destination(db, monkeypatch, change, existing, identifier, stored)
    await db.commit()
    from sqlalchemy import event

    conflict = _conflicting_native_insert(identifier)
    if change == "conflicting_insert":
        event.listen(db.bind.sync_engine, "before_cursor_execute", conflict)
    try:
        response = await client.post(f"{IMPORT}/{transfer_id}/apply", headers=auth_headers(actor))
    finally:
        if change == "conflicting_insert":
            event.remove(db.bind.sync_engine, "before_cursor_execute", conflict)
    assert response.status_code == 202
    assert NATIVE_REVISIONS_KEY not in str(response.json())
    row = await _row(db, transfer_id)
    assert row.status == ("applied" if change is None else "failed"), row.error_message
    if change is None:
        await db.refresh(existing)
        assert existing.archimate_sync_enabled is True
    else:
        assert "preview" in row.error_message.lower()
    await db.refresh(row)
    assert NATIVE_REVISIONS_KEY in row.diff or change == "missing_preview"


async def _change_native_destination(db, monkeypatch, change, existing, identifier, stored):
    from app.models.diagram import Diagram
    from app.services.workspace_io import native

    if change == "changed":
        existing.name = "Concurrent change"
    elif change == "removed":
        await db.delete(existing)
    elif change == "newly_present":
        db.add(Diagram(id=identifier, name="Concurrent insert", kind="drawio"))
    elif change == "missing_preview":
        stored.diff = {k: v for k, v in stored.diff.items() if k != native.NATIVE_REVISIONS_KEY}
    elif change in {"late_insert", "configuration_race"}:
        original = native.destination_revisions

        async def insert_after_check(*args, **kwargs):
            revisions = await original(*args, **kwargs)
            if kwargs.get("lock"):
                await _change_native_after_lock(db, identifier, change)
            return revisions

        monkeypatch.setattr(native, "destination_revisions", insert_after_check)


async def _change_native_after_lock(db, identifier, change):
    from app.models.diagram import Diagram
    from app.models.enterprise_object import EnterpriseObject

    if change == "late_insert":
        db.add(Diagram(id=identifier, name="Late insert", kind="drawio"))
    else:
        obj = await db.scalar(
            select(EnterpriseObject).where(EnterpriseObject.key == "BusinessActor")
        )
        obj.is_hidden = True
    await db.flush()


def _conflicting_native_insert(identifier):
    from sqlalchemy import insert

    from app.models.diagram import Diagram

    inserted = False

    def insert_before_flush(conn, cursor, statement, parameters, context, executemany):
        nonlocal inserted
        if not inserted and statement.startswith("INSERT INTO diagrams "):
            inserted = True
            conn.execute(insert(Diagram).values(id=identifier, name="Competing row", kind="drawio"))

    return insert_before_flush


class TestInterruptedImport:
    @pytest.mark.parametrize("status", ["parsing", "applying"])
    async def test_stale_transfer_is_failed_when_polled(self, client, db, env, monkeypatch, status):
        monkeypatch.setattr(workspace_api, "_preview_job", _noop)
        transfer_id = (await _upload(client, env["admin"], env["bundle"])).json()["id"]
        row = await _row(db, transfer_id)
        row.status = status
        row.updated_at = datetime.now(timezone.utc) - timedelta(hours=2)
        await db.commit()

        response = await client.get(f"{IMPORT}/{transfer_id}", headers=auth_headers(env["admin"]))

        assert response.status_code == 200
        assert response.json()["status"] == "failed"
        assert "interrupt" in response.json()["error_message"].lower()
        assert "_interrupted" not in (response.json()["result"] or {})
        retry = await client.post(
            f"{IMPORT}/{transfer_id}/apply", headers=auth_headers(env["admin"])
        )
        assert retry.status_code == 400

    async def test_abandoned_worker_does_not_apply_after_recovery(
        self, client, db, env, monkeypatch
    ):
        monkeypatch.setattr(workspace_api, "_preview_job", _noop)
        transfer_id = (await _upload(client, env["admin"], env["bundle"])).json()["id"]
        row = await _row(db, transfer_id)
        row.status = "applying"
        row.updated_at = datetime.now(timezone.utc) - timedelta(hours=2)
        await db.commit()
        await client.get(f"{IMPORT}/{transfer_id}", headers=auth_headers(env["admin"]))

        async def unexpected_apply(*args, **kwargs):
            raise AssertionError("an interrupted job must not apply its bundle")

        monkeypatch.setattr(workspace_api, "apply_bundle", unexpected_apply)
        await workspace_api._apply_job(transfer_id, str(env["admin"].id))
        assert (await _row(db, transfer_id)).status == "failed"

    async def test_stale_running_job_is_not_recovered_until_its_lock_is_released(
        self, test_engine, monkeypatch
    ):
        import asyncio

        from sqlalchemy import delete
        from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

        async def allow(*args, **kwargs):
            return None

        monkeypatch.setattr(workspace_api.PermissionService, "require_permission", allow)
        sessions = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
        transfer_id = uuid.uuid4()
        async with sessions() as setup:
            setup.add(
                WorkspaceTransfer(
                    id=transfer_id,
                    filename="test.zip",
                    status="applying",
                    updated_at=datetime.now(timezone.utc) - timedelta(hours=2),
                )
            )
            await setup.commit()

        try:
            async with sessions() as worker:
                await worker.execute(
                    select(WorkspaceTransfer)
                    .where(WorkspaceTransfer.id == transfer_id)
                    .with_for_update()
                )
                async with sessions() as reader:
                    response = await asyncio.wait_for(
                        workspace_api.get_workspace_transfer(transfer_id, db=reader, user=None),
                        timeout=5,
                    )
                    assert response.status == "applying"
                await worker.rollback()

            async with sessions() as reader:
                response = await workspace_api.get_workspace_transfer(
                    transfer_id, db=reader, user=None
                )
                assert response.status == "failed"
                assert "interrupt" in response.error_message.lower()
        finally:
            async with sessions() as cleanup:
                await cleanup.execute(
                    delete(WorkspaceTransfer).where(WorkspaceTransfer.id == transfer_id)
                )
                await cleanup.commit()

    async def test_recent_transfer_remains_in_progress(self, client, db, env, monkeypatch):
        monkeypatch.setattr(workspace_api, "_preview_job", _noop)
        transfer_id = (await _upload(client, env["admin"], env["bundle"])).json()["id"]

        response = await client.get(f"{IMPORT}/{transfer_id}", headers=auth_headers(env["admin"]))

        assert response.status_code == 200
        assert response.json()["status"] == "parsing"


class TestPreviewJob:
    async def test_upload_runs_the_preview_and_stores_the_diff(self, client, db, env):
        resp = await _upload(client, env["admin"], env["bundle"])
        assert resp.status_code == 202
        body = resp.json()
        assert body["status"] == "parsing"  # what the request itself returned

        shown = await client.get(f"{IMPORT}/{body['id']}", headers=auth_headers(env["admin"]))
        assert shown.status_code == 200
        out = shown.json()
        assert out["status"] == "previewed"
        assert out["format_version"] == workspace_api.FORMAT_VERSION
        assert out["source_app_version"]
        assert out["diff"]["sections"]
        assert out["previewed_at"] and out["error_message"] is None

    async def test_unsupported_format_version_fails_the_transfer(
        self, client, db, env, monkeypatch
    ):
        monkeypatch.setattr(workspace_api, "FORMAT_VERSION", "999")
        resp = await _upload(client, env["admin"], env["bundle"])
        row = await _row(db, resp.json()["id"])
        assert row.status == "failed"
        assert "Unsupported bundle format" in row.error_message
        assert "'999'" in row.error_message

    async def test_a_file_that_is_not_a_bundle_fails_with_the_format_error(self, client, db, env):
        resp = await _upload(client, env["admin"], b"definitely not a zip archive")
        row = await _row(db, resp.json()["id"])
        assert row.status == "failed"
        assert "not a valid .zip" in row.error_message

    async def test_a_crash_while_diffing_rolls_back_and_fails(self, client, db, env, monkeypatch):
        async def boom(db_, bundle, user):
            raise RuntimeError("diff exploded")

        monkeypatch.setattr(workspace_api, "diff_bundle", boom)
        resp = await _upload(client, env["admin"], env["bundle"])
        row = await _row(db, resp.json()["id"])
        assert row.status == "failed"
        assert row.error_message == "diff exploded"
        assert not row.diff

    async def test_an_unknown_transfer_is_ignored(self, env):
        await workspace_api._preview_job(str(uuid.uuid4()), str(env["admin"].id))

    async def test_a_vanished_user_fails_the_transfer(self, client, db, env, monkeypatch):
        preview_job = workspace_api._preview_job
        monkeypatch.setattr(workspace_api, "_preview_job", _noop)
        resp = await _upload(client, env["admin"], env["bundle"])
        transfer_id = resp.json()["id"]

        await preview_job(transfer_id, str(uuid.uuid4()))

        row = await _row(db, transfer_id)
        assert row.status == "failed"
        assert row.error_message == "Preview user or uploaded bundle no longer exists"


class TestApplyJob:
    async def _previewed(self, client, env) -> str:
        resp = await _upload(client, env["admin"], env["bundle"])
        return resp.json()["id"]

    async def test_apply_runs_the_import_and_records_the_result(self, client, db, env):
        transfer_id = await self._previewed(client, env)

        resp = await client.post(
            f"{IMPORT}/{transfer_id}/apply", headers=auth_headers(env["admin"])
        )
        assert resp.status_code == 202
        assert resp.json()["status"] == "applying"

        row = await _row(db, transfer_id)
        assert row.status == "applied"
        assert row.applied_at is not None and row.error_message is None
        assert row.result["sections"] and row.result["dry_run"] is False
        # Re-importing the instance's own export is a no-op: nothing failed.
        assert row.result["totals"]["failed"] == 0

    @pytest.mark.parametrize("revocation", ["inactive", "expired", "role", "grant"])
    async def test_queued_apply_requires_current_authorization(
        self, client, db, env, monkeypatch, revocation
    ):
        from app.services.permission_service import PermissionService

        importer_role = await create_role(
            db, key="importer", label="Importer", permissions={"admin.import_workspace": True}
        )
        importer = await create_user(db, email="importer@test.com", role="importer")
        importer_id = importer.id
        await db.commit()
        transfer_id = await self._previewed(client, env)
        row = await _row(db, transfer_id)
        row.status = "applying"
        await db.commit()
        # Warm the current process's role cache as a normal authorized request would.
        assert await PermissionService.has_app_permission(db, importer, "admin.import_workspace")
        if revocation == "inactive":
            importer.is_active = False
        elif revocation == "expired":
            importer.access_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        elif revocation == "role":
            importer.role = "viewer"
        else:
            importer_role.permissions = {}
        await db.commit()

        applied = False

        async def capture_apply(*args, **kwargs):
            nonlocal applied
            applied = True
            raise RuntimeError("apply should not run")

        monkeypatch.setattr(workspace_api, "apply_bundle", capture_apply)
        await workspace_api._apply_job(transfer_id, str(importer_id))

        row = await _row(db, transfer_id)
        assert not applied
        assert row.status == "failed"
        assert row.error_message
        [completed] = await _audit_rows(db, "admin.workspace.import.completed")
        assert completed.outcome == "failure"
        assert completed.actor_user_id == importer_id

    @pytest.mark.parametrize("can_impersonate", [True, False])
    async def test_queued_apply_rechecks_impersonation_authority(
        self, client, db, env, monkeypatch, can_impersonate
    ):
        from app.services.event_bus import request_impersonation

        owner_role = await create_role(
            db,
            key="import_impersonator",
            label="Import impersonator",
            permissions={"admin.impersonate": True},
        )
        await create_role(
            db,
            key="impersonated_importer",
            label="Impersonated importer",
            permissions={"admin.import_workspace": True},
        )
        owner = await create_user(db, email="import-impersonator@test.com", role=owner_role.key)
        await db.commit()
        transfer_id = await self._previewed(client, env)
        transfer = await _row(db, transfer_id)
        transfer.status = "applying"
        if not can_impersonate:
            owner_role.permissions = {}
        await db.commit()

        applied = False

        async def capture_apply(*args, **kwargs):
            nonlocal applied
            applied = True
            raise RuntimeError("apply observed")

        monkeypatch.setattr(workspace_api, "apply_bundle", capture_apply)
        token = request_impersonation.set((str(owner.id), "impersonated_importer"))
        try:
            await workspace_api._apply_job(
                transfer_id,
                str(owner.id),
                workspace_api._JobAuthorization(str(owner.id), "impersonated_importer", True),
            )
        finally:
            request_impersonation.reset(token)

        assert applied is can_impersonate

    async def test_apply_is_refused_while_the_preview_is_running(
        self, client, db, env, monkeypatch
    ):
        monkeypatch.setattr(workspace_api, "_preview_job", _noop)
        transfer_id = (await _upload(client, env["admin"], env["bundle"])).json()["id"]

        resp = await client.post(
            f"{IMPORT}/{transfer_id}/apply", headers=auth_headers(env["admin"])
        )
        assert resp.status_code == 400
        assert "'parsing'" in resp.json()["detail"]

    async def test_a_section_failure_marks_the_transfer_failed(self, client, db, env, monkeypatch):
        transfer_id = await self._previewed(client, env)

        async def boom(db_, bundle, user, **kwargs):
            raise RuntimeError("apply exploded")

        monkeypatch.setattr(workspace_api, "apply_bundle", boom)
        await client.post(f"{IMPORT}/{transfer_id}/apply", headers=auth_headers(env["admin"]))

        row = await _row(db, transfer_id)
        assert row.status == "failed" and row.error_message == "apply exploded"

    async def test_a_missing_bundle_file_fails_the_apply(self, client, db, env):
        transfer_id = await self._previewed(client, env)
        row = await _row(db, transfer_id)
        Path(row.storage_path).unlink()

        await client.post(f"{IMPORT}/{transfer_id}/apply", headers=auth_headers(env["admin"]))

        row = await _row(db, transfer_id)
        assert row.status == "failed" and row.error_message

    async def test_a_vanished_user_fails_the_apply(self, client, db, env):
        transfer_id = await self._previewed(client, env)

        # The route moves a previewed transfer to applying before queuing the job.
        row = await _row(db, transfer_id)
        row.status = "applying"
        await db.commit()
        await workspace_api._apply_job(transfer_id, str(uuid.uuid4()))

        row = await _row(db, transfer_id)
        assert row.status == "failed"
        assert row.error_message == "Apply user or uploaded bundle no longer exists"

    async def test_fail_on_an_unknown_transfer_is_a_no_op(self, env):
        await workspace_api._fail(str(uuid.uuid4()), "nothing to mark")


class TestRoutes:
    async def test_export_streams_same_filtered_content_as_ops(self, client, db, env, monkeypatch):
        from app.config import settings
        from tests.api.test_ops import (
            _filtered_workspace_sheets,
            _workspace_content,
            make_keypair,
            ops_headers,
        )

        expected = await _workspace_content(db, env["admin"])
        resp = await client.get(
            "/api/v1/admin/workspace/export?include_archived=false",
            headers=auth_headers(env["admin"]),
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "application/zip"
        assert resp.headers["content-disposition"].startswith(
            'attachment; filename="workspace_export_'
        )
        assert resp.content[:2] == b"PK"
        admin_sheets = _filtered_workspace_sheets(resp.content, expected)
        private, public_b64 = make_keypair()
        monkeypatch.setattr(settings, "OPS_PUBLIC_KEY", public_b64)
        ops_path = "/api/v1/ops/export"
        ops_response = await client.get(
            ops_path, headers=ops_headers(private, "GET", ops_path, b"")
        )
        assert ops_response.status_code == 200
        assert _filtered_workspace_sheets(ops_response.content, expected) == admin_sheets

    async def test_export_only_user_cannot_import(self, client, db, env):
        await create_role(db, key="export_only", permissions={"admin.export_workspace": True})
        exporter = await create_user(db, role="export_only")
        await db.commit()
        response = await client.get(
            "/api/v1/admin/workspace/export", headers=auth_headers(exporter)
        )
        assert response.status_code == 200
        assert (await _upload(client, exporter, env["bundle"])).status_code == 403
        transfer_id = (await _upload(client, env["admin"], env["bundle"])).json()["id"]
        headers = auth_headers(exporter)
        assert (await client.get(f"{IMPORT}/{transfer_id}", headers=headers)).status_code == 403
        assert (
            await client.post(f"{IMPORT}/{transfer_id}/apply", headers=headers)
        ).status_code == 403
        assert (await client.delete(f"{IMPORT}/{transfer_id}", headers=headers)).status_code == 403

    async def test_import_only_user_cannot_export(self, client, db, env):
        await create_role(db, key="import_only", permissions={"admin.import_workspace": True})
        importer = await create_user(db, role="import_only")
        await db.commit()
        response = await client.get(
            "/api/v1/admin/workspace/export", headers=auth_headers(importer)
        )
        assert response.status_code == 403
        response = await _upload(client, importer, env["bundle"])
        assert response.status_code == 202
        assert (await _row(db, response.json()["id"])).status == "previewed"

    async def test_export_records_an_access_row(self, client, db, env):
        admin_id = env["admin"].id
        resp = await client.get(
            "/api/v1/admin/workspace/export?include_archived=true",
            headers=auth_headers(env["admin"]),
        )
        assert resp.status_code == 200
        assert resp.content[:2] == b"PK"

        # Committed by the route: still there once the session rolls back.
        await db.rollback()
        [row] = (
            (
                await db.execute(
                    select(AuditLogEntry).where(AuditLogEntry.action == "access.export.workspace")
                )
            )
            .scalars()
            .all()
        )
        assert (row.category, row.outcome) == ("access", "success")
        assert row.actor_user_id == admin_id and row.actor_email == "admin@test.com"
        assert row.details == {
            "context": {"include_archived": True, "size_bytes": len(resp.content)}
        }

    async def test_refused_export_records_nothing(self, client, db, env):
        resp = await client.get(
            "/api/v1/admin/workspace/export", headers=auth_headers(env["viewer"])
        )
        assert resp.status_code == 403
        await db.rollback()
        rows = await db.execute(
            select(AuditLogEntry.id).where(AuditLogEntry.action == "access.export.workspace")
        )
        assert rows.all() == []

    async def test_get_unknown_transfer_is_404(self, client, db, env):
        resp = await client.get(f"{IMPORT}/{uuid.uuid4()}", headers=auth_headers(env["admin"]))
        assert resp.status_code == 404

    async def test_delete_removes_the_row_and_the_file(self, client, db, env):
        transfer_id = (await _upload(client, env["admin"], env["bundle"])).json()["id"]
        path = Path((await _row(db, transfer_id)).storage_path)
        assert path.exists()

        resp = await client.delete(f"{IMPORT}/{transfer_id}", headers=auth_headers(env["admin"]))
        assert resp.status_code == 204
        assert not path.exists()
        assert (
            await db.execute(
                select(WorkspaceTransfer.id).where(WorkspaceTransfer.id == uuid.UUID(transfer_id))
            )
        ).scalar_one_or_none() is None

    async def test_delete_tolerates_a_file_already_gone(self, client, db, env):
        transfer_id = (await _upload(client, env["admin"], env["bundle"])).json()["id"]
        Path((await _row(db, transfer_id)).storage_path).unlink()
        resp = await client.delete(f"{IMPORT}/{transfer_id}", headers=auth_headers(env["admin"]))
        assert resp.status_code == 204

    async def test_viewer_is_refused_everywhere(self, client, db, env):
        transfer_id = (await _upload(client, env["admin"], env["bundle"])).json()["id"]
        h = auth_headers(env["viewer"])
        assert (await client.get("/api/v1/admin/workspace/export", headers=h)).status_code == 403
        assert (await _upload(client, env["viewer"], env["bundle"])).status_code == 403
        assert (await client.get(f"{IMPORT}/{transfer_id}", headers=h)).status_code == 403
        assert (await client.post(f"{IMPORT}/{transfer_id}/apply", headers=h)).status_code == 403
        assert (await client.delete(f"{IMPORT}/{transfer_id}", headers=h)).status_code == 403


async def _noop(*args, **kwargs):
    return None


# ---------------------------------------------------------------------------
# Security & admin audit log
# ---------------------------------------------------------------------------


async def _audit_rows(db, prefix: str = "admin.workspace."):
    """Discard what a request flushed but never committed, then read the log."""
    from app.models.audit_log import AuditLogEntry

    await db.rollback()
    result = await db.execute(
        select(AuditLogEntry)
        .where(AuditLogEntry.action.like(f"{prefix}%"))
        .order_by(AuditLogEntry.created_at)
    )
    return list(result.scalars().all())


class TestAudit:
    async def test_upload_apply_and_completion_are_recorded(self, client, db, env):
        admin_id = env["admin"].id
        transfer_id = (await _upload(client, env["admin"], env["bundle"])).json()["id"]
        resp = await client.post(
            f"{IMPORT}/{transfer_id}/apply", headers=auth_headers(env["admin"])
        )
        assert resp.status_code == 202

        uploaded, applied, completed = await _audit_rows(db)
        assert uploaded.action == "admin.workspace.import.uploaded"
        assert uploaded.target_id == transfer_id and uploaded.target_label == "workspace.zip"
        assert uploaded.details == {
            "context": {"file_name": "workspace.zip", "file_size": len(env["bundle"])}
        }
        assert applied.action == "admin.workspace.import.applied"
        # The target is the transfer: there is nothing else to say.
        assert applied.details is None
        assert applied.actor_user_id == admin_id
        # The job has no request: the actor is the user who asked for the apply.
        assert completed.action == "admin.workspace.import.completed"
        assert completed.outcome == "success"
        assert completed.actor_user_id == admin_id
        # The run's totals, flattened — and never the transfer's own id.
        totals = (await _row(db, transfer_id)).result["totals"]
        assert set(totals) == {"created", "updated", "skipped", "conflict", "failed"}
        assert totals["failed"] == 0
        assert completed.details == {"context": totals}

    async def test_a_failed_apply_records_a_failure(self, client, db, env, monkeypatch):
        transfer_id = (await _upload(client, env["admin"], env["bundle"])).json()["id"]

        async def boom(db_, bundle, user, **kwargs):
            raise RuntimeError("apply exploded")

        monkeypatch.setattr(workspace_api, "apply_bundle", boom)
        await client.post(f"{IMPORT}/{transfer_id}/apply", headers=auth_headers(env["admin"]))

        [completed] = await _audit_rows(db, "admin.workspace.import.completed")
        assert completed.outcome == "failure"
        assert completed.details == {"context": {"error": "apply exploded"}}

    async def test_a_vanished_user_records_a_failure_with_no_actor(self, client, db, env):
        transfer_id = (await _upload(client, env["admin"], env["bundle"])).json()["id"]

        # The route moves a previewed transfer to applying before queuing the job.
        row = await _row(db, transfer_id)
        row.status = "applying"
        await db.commit()
        await workspace_api._apply_job(transfer_id, str(uuid.uuid4()))

        [completed] = await _audit_rows(db, "admin.workspace.import.completed")
        assert completed.outcome == "failure"
        assert completed.actor_user_id is None
        # Called outside any request, as the background runner does.
        assert completed.origin == "system"
        assert completed.details == {
            "context": {"error": "The bundle file or the requesting user no longer exists"}
        }

    async def test_a_transfer_without_its_bundle_records_a_failure(self, client, db, env):
        admin_id = str(env["admin"].id)
        transfer_id = (await _upload(client, env["admin"], env["bundle"])).json()["id"]
        row = await _row(db, transfer_id)
        row.storage_path = None
        row.status = "applying"
        await db.commit()

        await workspace_api._apply_job(transfer_id, admin_id)

        [completed] = await _audit_rows(db, "admin.workspace.import.completed")
        assert completed.outcome == "failure"
        assert completed.details == {
            "context": {"error": "The bundle file or the requesting user no longer exists"}
        }

    async def test_an_apply_of_a_discarded_transfer_leaves_no_row(self, client, db, env):
        """Discarded while its apply was queued: the discard is the record."""
        admin_id = str(env["admin"].id)
        transfer_id = (await _upload(client, env["admin"], env["bundle"])).json()["id"]
        resp = await client.delete(f"{IMPORT}/{transfer_id}", headers=auth_headers(env["admin"]))
        assert resp.status_code == 204

        await workspace_api._apply_job(transfer_id, admin_id)

        assert await _audit_rows(db, "admin.workspace.import.completed") == []
        [discarded] = await _audit_rows(db, "admin.workspace.import.discarded")
        assert discarded.target_id == transfer_id

    async def test_discard_is_recorded(self, client, db, env):
        transfer_id = (await _upload(client, env["admin"], env["bundle"])).json()["id"]
        resp = await client.delete(f"{IMPORT}/{transfer_id}", headers=auth_headers(env["admin"]))
        assert resp.status_code == 204

        [row] = await _audit_rows(db, "admin.workspace.import.discarded")
        assert row.target_id == transfer_id
        assert row.details == {"context": {"status": "previewed"}}


async def test_queued_apply_without_frozen_context_cannot_import_organization(
    client, db, env, monkeypatch
):
    from sqlalchemy import delete

    from app.models.card import Card

    await create_card_type(db, key="Organization", label="Organization")
    await create_card(db, card_type="Organization", name="Queued Org", user_id=env["admin"].id)
    await db.commit()
    bundle = await build_bundle(db)
    await db.execute(delete(Card).where(Card.name == "Queued Org"))
    await db.commit()
    monkeypatch.setattr(workspace_api, "_preview_job", _noop)
    transfer_id = (await _upload(client, env["admin"], bundle)).json()["id"]
    transfer = await _row(db, transfer_id)
    transfer.status = "applying"
    await db.commit()
    await workspace_api._apply_job(transfer_id, str(env["admin"].id))
    assert (await _row(db, transfer_id)).status == "failed"
    assert await db.scalar(select(Card.id).where(Card.name == "Queued Org")) is None
