"""Federated provisioning and its success audit form one transaction."""

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.api.v1 import auth
from app.models.audit_log import AuditLogEntry
from app.models.sso_invitation import SsoInvitation
from app.models.user import User
from tests.api.test_auth_sso_callback import _exchange
from tests.conftest import create_role, create_user


async def sign_in(client, monkeypatch, provider, mapped=None):
    email = "atomic@example.com"
    if provider == "sso":
        cfg = (
            {"role_claim": "groups", "role_map": [{"value": "admins", "role": mapped}]}
            if mapped
            else {}
        )
        _exchange(
            monkeypatch,
            {"sub": "atomic-sub", "email": email, "groups": ["admins"]},
            provider="oidc",
            sso_cfg=cfg,
        )
        return await client.post(
            "/api/v1/auth/sso/callback",
            json={"code": "code", "redirect_uri": "http://test/auth/callback"},
        )
    monkeypatch.setattr(auth.proxy_auth_service, "is_enabled", lambda: True)
    monkeypatch.setattr(auth.proxy_auth_service, "check_shared_secret", lambda request: None)
    monkeypatch.setattr(
        auth.proxy_auth_service,
        "resolve_identity",
        lambda request: SimpleNamespace(
            email=email, subject_id="atomic-sub", display_name="Atomic", verified=True
        ),
    )

    async def resolve(db, identity):
        return mapped

    monkeypatch.setattr(auth, "_resolve_proxy_role", resolve)
    return await client.post("/api/v1/auth/proxy/session")


@pytest.mark.parametrize("provider", ["sso", "proxy"])
@pytest.mark.parametrize("mapped", [None, "admin"])
async def test_initial_role_is_audited(client, db, monkeypatch, provider, mapped):
    await create_role(db, key="viewer", permissions={})
    await create_role(db, key="admin", permissions={"*": True})
    response = await sign_in(client, monkeypatch, provider, mapped)
    assert response.status_code == 200, response.text
    row = await db.scalar(select(AuditLogEntry))
    assert row.details["context"]["created"] is True
    assert row.details["context"]["role"] == (mapped or "viewer")
    assert "changes" not in row.details


@pytest.mark.parametrize("provider", ["sso", "proxy"])
async def test_unavailable_role_preserves_invitation(client, db, monkeypatch, provider):
    invitation = SsoInvitation(email="atomic@example.com", role="retired")
    db.add(invitation)
    await db.commit()
    response = await sign_in(client, monkeypatch, provider)
    assert response.status_code == 503, response.text
    assert "set-cookie" not in response.headers
    await db.rollback()
    assert await db.scalar(select(User)) is None
    assert await db.scalar(select(SsoInvitation)) is not None
    row = await db.scalar(select(AuditLogEntry))
    assert row.outcome == "failure"
    assert row.details["reason"] == "default_role_unavailable"


@pytest.mark.parametrize("provider", ["sso", "proxy"])
@pytest.mark.parametrize("audit_fails", [False, True])
async def test_invitation_and_user_commit_with_audit(
    client, db, monkeypatch, provider, audit_fails
):
    await create_role(db, key="viewer", permissions={})
    retired = await create_role(db, key="retired", permissions={})
    retired.is_archived = True
    db.add(SsoInvitation(email="atomic@example.com", role="retired"))
    await db.commit()
    if audit_fails:

        async def fail(*args, **kwargs):
            raise RuntimeError("audit unavailable")

        monkeypatch.setattr(auth.audit_log, "record", fail)
        with pytest.raises(RuntimeError, match="audit unavailable"):
            await sign_in(client, monkeypatch, provider)
    else:
        assert (await sign_in(client, monkeypatch, provider)).status_code == 200
    await db.rollback()
    user = await db.scalar(select(User))
    invitation = await db.scalar(select(SsoInvitation))
    assert (user is None) is audit_fails
    if not audit_fails:
        assert user.role == "viewer"
        row = await db.scalar(select(AuditLogEntry))
        assert row.details["context"]["created"] is True
        assert row.details["context"]["role"] == "viewer"
        assert "changes" not in row.details
    assert (invitation is not None) is (audit_fails or provider == "proxy")


@pytest.mark.parametrize("provider", ["sso", "proxy"])
async def test_blocked_link_does_not_mutate_account(client, db, monkeypatch, provider):
    await create_role(db, key="viewer", permissions={})
    user = await create_user(db, email="atomic@example.com", role="viewer", display_name="")
    user.auth_provider = "sso"
    user.is_active = False
    db.add(SsoInvitation(email="atomic@example.com", role="viewer"))
    await db.commit()
    response = await sign_in(client, monkeypatch, provider)
    assert response.status_code == 403
    await db.rollback()
    user = await db.scalar(select(User))
    assert user.sso_subject_id is None and user.display_name == ""
    assert await db.scalar(select(SsoInvitation)) is not None


@pytest.mark.parametrize("provider", ["sso", "proxy"])
@pytest.mark.parametrize("audit_fails", [False, True])
async def test_existing_link_commits_only_with_success_audit(
    client, db, monkeypatch, provider, audit_fails
):
    await create_role(db, key="viewer", permissions={})
    user = await create_user(db, email="atomic@example.com", role="viewer")
    user.auth_provider = "sso"
    db.add(SsoInvitation(email="atomic@example.com", role="viewer"))
    await db.commit()
    if audit_fails:

        async def fail(*args, **kwargs):
            raise RuntimeError("audit unavailable")

        monkeypatch.setattr(auth.audit_log, "record", fail)
        with pytest.raises(RuntimeError, match="audit unavailable"):
            await sign_in(client, monkeypatch, provider)
    else:
        assert (await sign_in(client, monkeypatch, provider)).status_code == 200
        row = await db.scalar(select(AuditLogEntry))
        assert row.details["context"]["created"] is False
        assert "role" not in row.details["context"]
    await db.rollback()
    user = await db.scalar(select(User))
    assert user.sso_subject_id == (None if audit_fails else "atomic-sub")
    assert (await db.scalar(select(SsoInvitation)) is not None) is audit_fails


@pytest.mark.parametrize("provider", ["sso", "proxy"])
async def test_active_invitation_assigns_actual_initial_role(client, db, monkeypatch, provider):
    await create_role(db, key="viewer", permissions={})
    await create_role(db, key="admin", permissions={"*": True})
    db.add(SsoInvitation(email="atomic@example.com", role="admin"))
    await db.commit()
    assert (await sign_in(client, monkeypatch, provider)).status_code == 200
    await db.rollback()
    user = await db.scalar(select(User))
    row = await db.scalar(select(AuditLogEntry))
    expected = "admin" if provider == "sso" else "viewer"
    assert user.role == expected
    assert row.details["context"]["role"] == expected
    assert row.details["context"]["created"] is True
    assert "changes" not in row.details
    assert (await db.scalar(select(SsoInvitation)) is not None) is (provider == "proxy")


@pytest.mark.parametrize("provider", ["sso", "proxy"])
async def test_created_flag_comes_from_provisioning_branch(client, db, monkeypatch, provider):
    await create_role(db, key="viewer", permissions={})
    real = auth._provision_federated_user

    async def arriving_account(session, **kwargs):
        user = await create_user(session, email=kwargs["email"], role="viewer")
        user.auth_provider = "sso"
        user.sso_subject_id = kwargs["subject_id"]
        await session.flush()
        return await real(session, **kwargs)

    monkeypatch.setattr(auth, "_provision_federated_user", arriving_account)
    assert (await sign_in(client, monkeypatch, provider)).status_code == 200
    row = await db.scalar(select(AuditLogEntry))
    assert row.details["context"]["created"] is False
    assert "role" not in row.details["context"]


@pytest.mark.parametrize("provider", ["sso", "proxy"])
async def test_non_boolean_default_permissions_are_not_automatic(client, db, monkeypatch, provider):
    await create_role(db, key="viewer", permissions={})
    await create_role(db, key="unsafe", permissions={"admin.users": "false"}, is_default=True)
    assert (await sign_in(client, monkeypatch, provider)).status_code == 200
    user = await db.scalar(select(User))
    row = await db.scalar(select(AuditLogEntry))
    assert user.role == "viewer"
    assert row.details["context"]["role"] == "viewer"
