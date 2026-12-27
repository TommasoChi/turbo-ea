"""Integration tests for the control-plane ops API (/api/v1/ops)."""

from __future__ import annotations

import base64
import json
import time
import uuid
from datetime import UTC, datetime, timedelta

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import select

from app.config import settings
from app.core.ops_auth import canonical_string
from app.core.password_links import token_digest
from app.core.security import create_access_token
from app.models.notification import Notification
from app.models.user import User
from tests.conftest import create_role, create_user


async def _workspace_content(db, owner):
    from app.models.bookmark import Bookmark
    from app.models.saved_report import SavedReport

    expected = {"SavedReports": set(), "Bookmarks": set()}
    for visibility in ("private", "public", "shared"):
        report = SavedReport(
            owner_id=owner.id,
            name=f"{visibility} report",
            report_type="matrix",
            config={"private_payload": "x" * 40000} if visibility == "private" else {},
            visibility=visibility,
        )
        view = Bookmark(
            user_id=owner.id,
            name=f"{visibility} view",
            visibility=visibility,
            is_default=True,
            odata_enabled=True,
        )
        db.add_all([report, view])
        await db.flush()
        if visibility != "private":
            expected["SavedReports"].add(str(report.id))
            expected["Bookmarks"].add(str(view.id))
    return expected


def _filtered_workspace_sheets(raw, expected):
    from app.services.workspace_io import parse_bundle

    with parse_bundle(raw) as bundle:
        excluded = {"CardFavorites", "DiagramFavorites", "BookmarkShares", "SavedReportShares"}
        assert excluded.isdisjoint(bundle.sheets)
        assert excluded.isdisjoint(bundle.manifest["sections"])
        for sheet, ids in expected.items():
            rows = bundle.rows(sheet)
            assert {row["id"] for row in rows} == ids
            assert bundle.manifest["sections"][sheet] == len(ids)
            assert all(row["visibility"] == "private" for row in rows)
            assert all(row["workspace_content"] is True for row in rows)
            if sheet == "Bookmarks":
                assert all(row["is_default"] is False for row in rows)
                assert all(row["odata_enabled"] is False for row in rows)
        assert not any(key.startswith("overflow/") for key in bundle.assets.keys())
        return {
            sheet: sorted(json.dumps(row, sort_keys=True) for row in rows)
            for sheet, rows in bundle.sheets.items()
        }


def make_keypair():
    private = Ed25519PrivateKey.generate()
    public_b64 = base64.b64encode(
        private.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
    ).decode()
    return private, public_b64


def ops_headers(private: Ed25519PrivateKey, method: str, path: str, body: bytes) -> dict:
    ts = str(int(time.time()))
    nonce = str(uuid.uuid4())
    signature = base64.b64encode(
        private.sign(canonical_string(method, path, body, ts, nonce))
    ).decode()
    return {
        "X-Ops-Timestamp": ts,
        "X-Ops-Nonce": nonce,
        "X-Ops-Signature": signature,
        "Content-Type": "application/json",
    }


async def test_ops_routes_404_when_key_unset(client, monkeypatch):
    monkeypatch.setattr(settings, "OPS_PUBLIC_KEY", "")
    response = await client.get("/api/v1/ops/info")
    assert response.status_code == 404


async def test_ops_info_requires_valid_signature(client, monkeypatch):
    private, public_b64 = make_keypair()
    monkeypatch.setattr(settings, "OPS_PUBLIC_KEY", public_b64)

    # Unsigned → 401
    response = await client.get("/api/v1/ops/info")
    assert response.status_code == 401

    # Properly signed → 200 with version + counts
    headers = ops_headers(private, "GET", "/api/v1/ops/info", b"")
    response = await client.get("/api/v1/ops/info", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "version" in data and "user_count" in data

    # Replaying the exact same headers (same nonce) → 401
    response = await client.get("/api/v1/ops/info", headers=headers)
    assert response.status_code == 401


async def test_rescue_access_lifecycle(client, db, monkeypatch):
    private, public_b64 = make_keypair()
    monkeypatch.setattr(settings, "OPS_PUBLIC_KEY", public_b64)
    await create_role(db, key="admin")
    admin = await create_user(db, role="admin", email="owner@customer.example")

    request_id = uuid.uuid4().hex
    payload = {
        "request_id": request_id,
        "operator_email": "op@turboea.cloud",
        "operator_name": "Vincent",
        "reason": "Debug broken SSO configuration",
        "expires_at": (datetime.now(UTC) + timedelta(hours=4)).isoformat(),
        "break_glass": False,
    }
    body = json.dumps(payload).encode()
    headers = ops_headers(private, "POST", "/api/v1/ops/rescue-access", body)
    response = await client.post("/api/v1/ops/rescue-access", content=body, headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["setup_path"].startswith("/auth/set-password#token=")

    # A time-boxed admin account exists
    rescue = (await db.execute(select(User).where(User.email == data["admin_email"]))).scalar_one()
    assert rescue.role == "admin"
    assert rescue.access_expires_at is not None
    assert rescue.password_setup_token == token_digest(data["setup_path"].split("#token=")[1])

    # Every instance admin was notified (transparency requirement)
    notification = (
        (
            await db.execute(
                select(Notification).where(
                    Notification.user_id == admin.id,
                    Notification.type == "ops_rescue_access",
                )
            )
        )
        .scalars()
        .first()
    )
    assert notification is not None
    assert "Vincent" in notification.message

    # Revoke deactivates the account
    revoke_body = json.dumps({"request_id": request_id}).encode()
    headers = ops_headers(private, "DELETE", "/api/v1/ops/rescue-access", revoke_body)
    response = await client.request(
        "DELETE", "/api/v1/ops/rescue-access", content=revoke_body, headers=headers
    )
    assert response.status_code == 200
    assert response.json()["revoked"] is True
    await db.refresh(rescue)
    assert rescue.is_active is False


async def test_rescue_refresh_rejects_non_local_account(client, db, monkeypatch):
    from app.api.v1.ops import rescue_email_for

    private, public_b64 = make_keypair()
    monkeypatch.setattr(settings, "OPS_PUBLIC_KEY", public_b64)
    request_id = uuid.uuid4().hex
    user = await create_user(db, email=rescue_email_for(request_id), role="viewer")
    user.auth_provider = "sso"
    user.is_active = False
    await db.commit()
    body = json.dumps(
        {
            "request_id": request_id,
            "operator_email": "operator@example.com",
            "operator_name": "Operator",
            "reason": "Renew support session",
            "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        }
    ).encode()
    path = "/api/v1/ops/rescue-access"
    response = await client.post(
        path, content=body, headers=ops_headers(private, "POST", path, body)
    )
    assert response.status_code == 409
    assert "setup_path" not in response.json()
    await db.refresh(user)
    assert not user.is_active
    assert user.role == "viewer"
    assert user.password_setup_token is None
    assert user.access_expires_at is None


async def test_rescue_refresh_and_revoke_update_required_role_quality(client, db, monkeypatch):
    from app.api.v1.ops import rescue_email_for
    from app.models.stakeholder import Stakeholder
    from tests.conftest import create_card, create_card_type, create_stakeholder_role_def

    private, public_b64 = make_keypair()
    monkeypatch.setattr(settings, "OPS_PUBLIC_KEY", public_b64)
    await create_role(db, key="admin")
    request_id = uuid.uuid4().hex
    rescue = await create_user(db, email=rescue_email_for(request_id))
    rescue.access_expires_at = datetime.now(UTC) - timedelta(hours=1)
    await create_card_type(
        db,
        fields_schema=[
            {
                "section": "Details",
                "fields": [{"key": "a", "weight": 4}],
            }
        ],
        section_config={
            "__dataQuality": {
                "description": 0,
                "lifecycle": 0,
                "relations": 0,
                "tags": 0,
                "stakeholders": 1,
            }
        },
    )
    role = await create_stakeholder_role_def(db)
    role.is_required = True
    card = await create_card(db, attributes={"a": "filled"})
    card.data_quality = 80.0
    db.add(Stakeholder(card_id=card.id, user_id=rescue.id, role=role.key))
    await db.flush()

    body = json.dumps(
        {
            "request_id": request_id,
            "operator_email": "operator@example.com",
            "operator_name": "Operator",
            "reason": "Renew support session",
            "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        }
    ).encode()
    path = "/api/v1/ops/rescue-access"
    response = await client.post(
        path, content=body, headers=ops_headers(private, "POST", path, body)
    )
    assert response.status_code == 200
    await db.refresh(card)
    assert card.data_quality == 100.0

    body = json.dumps({"request_id": request_id}).encode()
    response = await client.request(
        "DELETE",
        path,
        content=body,
        headers=ops_headers(private, "DELETE", path, body),
    )
    assert response.status_code == 200
    await db.refresh(card)
    assert card.data_quality == 80.0


async def test_expired_rescue_account_is_rejected(client, db):
    await create_role(db, key="admin")
    user = await create_user(db, role="admin")
    user.access_expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db.flush()

    token = create_access_token(user.id, user.role)
    response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


async def test_unexpired_rescue_account_is_accepted(client, db):
    await create_role(db, key="admin")
    user = await create_user(db, role="admin")
    user.access_expires_at = datetime.now(UTC) + timedelta(hours=1)
    await db.flush()

    token = create_access_token(user.id, user.role)
    response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200


async def test_rescue_access_is_dual_written_to_the_audit_log(client, db, monkeypatch):
    """The ``ops.*`` events stay (docs/admin/ops-api.md promises them) and the
    Security log carries the same grant and revoke, with no actor (the caller
    is the control plane) and never the setup token."""
    from app.models.audit_log import AuditLogEntry
    from app.models.event import Event

    private, public_b64 = make_keypair()
    monkeypatch.setattr(settings, "OPS_PUBLIC_KEY", public_b64)
    await create_role(db, key="admin")
    await create_user(db, role="admin", email="owner@customer.example")
    request_id = uuid.uuid4().hex
    expires_at = (datetime.now(UTC) + timedelta(hours=4)).isoformat()
    body = json.dumps(
        {
            "request_id": request_id,
            "operator_email": "op@turboea.cloud",
            "operator_name": "Vincent",
            "reason": "Debug broken SSO configuration",
            "expires_at": expires_at,
            "break_glass": True,
        }
    ).encode()
    headers = ops_headers(private, "POST", "/api/v1/ops/rescue-access", body)
    granted_resp = await client.post("/api/v1/ops/rescue-access", content=body, headers=headers)
    assert granted_resp.status_code == 200
    data = granted_resp.json()
    token = data["setup_path"].split("token=", 1)[1]

    revoke_body = json.dumps({"request_id": request_id}).encode()
    headers = ops_headers(private, "DELETE", "/api/v1/ops/rescue-access", revoke_body)
    await client.request(
        "DELETE", "/api/v1/ops/rescue-access", content=revoke_body, headers=headers
    )

    await db.rollback()
    granted, revoked = (
        (
            await db.execute(
                select(AuditLogEntry)
                .where(AuditLogEntry.action.like("admin.ops.%"))
                .order_by(AuditLogEntry.created_at)
            )
        )
        .scalars()
        .all()
    )
    assert granted.action == "admin.ops.rescue_access.granted"
    assert granted.category == "admin" and granted.actor_user_id is None
    assert granted.subject_email == data["admin_email"]
    assert (granted.target_type, granted.target_id) == ("user", data["user_id"])
    # The free text is the operator's justification — never ``reason``, which
    # the Security log reserves for failure codes — and the request id is the
    # reference (the row's target is the rescue user).
    assert granted.details == {
        "context": {
            "operator": "Vincent <op@turboea.cloud>",
            "justification": "Debug broken SSO configuration",
            "break_glass": True,
            "expires_at": datetime.fromisoformat(expires_at).isoformat(),
            "reference": request_id,
        }
    }
    assert token not in json.dumps(granted.details)
    assert revoked.action == "admin.ops.rescue_access.revoked"
    assert revoked.subject_email == data["admin_email"]
    assert revoked.details == {"context": {"reference": request_id}}

    # The event stream the ops docs promise is still written alongside.
    events = (
        (await db.execute(select(Event.event_type).where(Event.event_type.like("ops.%"))))
        .scalars()
        .all()
    )
    assert set(events) >= {"ops.rescue_access_granted", "ops.rescue_access_revoked"}


async def test_ops_export_is_dual_written_to_the_audit_log(client, db, monkeypatch):
    """``GET /ops/export`` keeps its ``ops.workspace_exported`` event and also
    records ``access.export.workspace`` in the Security log, with no actor (the
    caller is the control plane) and ``requested_by: ops``. The response is the
    bundle itself, unchanged."""
    from app.models.audit_log import AuditLogEntry
    from app.models.event import Event

    private, public_b64 = make_keypair()
    monkeypatch.setattr(settings, "OPS_PUBLIC_KEY", public_b64)
    await create_role(db, key="admin")
    owner = await create_user(db, role="admin", email="owner@customer.example")
    expected = await _workspace_content(db, owner)

    # Unsigned → refused, nothing recorded.
    refused = await client.get("/api/v1/ops/export")
    assert refused.status_code == 401

    headers = ops_headers(private, "GET", "/api/v1/ops/export", b"")
    response = await client.get("/api/v1/ops/export", headers=headers)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.content[:2] == b"PK"
    _filtered_workspace_sheets(response.content, expected)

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
    assert row.actor_user_id is None and row.actor_email is None
    assert row.details == {"context": {"size_bytes": len(response.content), "requested_by": "ops"}}

    [event] = (
        (await db.execute(select(Event).where(Event.event_type == "ops.workspace_exported")))
        .scalars()
        .all()
    )
    assert event.data["size_bytes"] == len(response.content)


def test_operator_label_folds_the_name_and_the_email():
    from app.api.v1.ops import _operator_label

    assert _operator_label("Vincent", "op@turboea.cloud") == "Vincent <op@turboea.cloud>"
    assert _operator_label("  Ana  ", "a@x.io") == "Ana <a@x.io>"
    assert _operator_label("", "op@turboea.cloud") == "op@turboea.cloud"
    assert _operator_label("   ", "op@turboea.cloud") == "op@turboea.cloud"
    assert _operator_label(None, "op@turboea.cloud") == "op@turboea.cloud"
