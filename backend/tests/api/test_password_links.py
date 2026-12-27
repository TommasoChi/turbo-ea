"""Token transport, expiry and redemption for local accounts."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest

from tests.conftest import create_user


@pytest.mark.parametrize("kind", ["setup", "reset"])
def test_validation_only_accepts_a_json_body(kind):
    from app.main import app

    methods = app.openapi()["paths"][f"/api/v1/auth/validate-{kind}-token"]
    assert set(methods) == {"post"}
    assert "application/json" in methods["post"]["requestBody"]["content"]
    assert not methods["post"].get("parameters")


@pytest.mark.parametrize(
    "action", ["validate-setup-token", "validate-reset-token", "set-password", "reset-password"]
)
async def test_validation_errors_dont_echo_credentials(client, action):
    resp = await client.post(f"/api/v1/auth/{action}", json={"token": ["private-value"]})
    assert resp.status_code == 422
    assert "private-value" not in resp.text


@pytest.mark.parametrize("kind", ["setup", "reset"])
async def test_old_get_is_not_served(client, kind):
    resp = await client.get(f"/api/v1/auth/validate-{kind}-token")
    assert resp.status_code == 405


def test_setup_lifetime_and_syntax():
    from app.core.password_links import generate_setup_token, setup_token_is_current

    issued = datetime(2026, 1, 1, tzinfo=UTC)
    token = generate_setup_token(now=issued)
    assert setup_token_is_current(token, now=issued)
    assert setup_token_is_current(token, now=issued + timedelta(hours=24, seconds=-1))
    assert not setup_token_is_current(token, now=issued + timedelta(hours=24))
    assert not setup_token_is_current(token, now=issued - timedelta(seconds=1))
    for malformed in (
        "",
        "legacy",
        "bad." + "a" * 64,
        "9" * 5000 + ".secret",
        token + "!",
        token.split(".")[0] + ".",
    ):
        assert not setup_token_is_current(malformed, now=issued)


async def test_setup_token_is_single_use_and_only_the_digest_is_stored(client, db):
    from app.core.password_links import generate_setup_token

    user = await create_user(db, email="link@example.test", role="member")
    user.password_hash = None
    token = generate_setup_token()
    digest = sha256(token.encode()).hexdigest()
    user.password_setup_token = digest
    await db.commit()
    validate = "/api/v1/auth/validate-setup-token"
    accept = "/api/v1/auth/set-password"
    for invalid in [digest, generate_setup_token()]:
        assert (await client.post(validate, json={"token": invalid})).status_code == 404
    checked = await client.post(validate, json={"token": token})
    assert checked.json() == {"email": user.email, "display_name": user.display_name}
    body = {"token": token, "password": "NewSecret123"}
    assert (await client.post(accept, json=body)).status_code == 200
    assert (await client.post(accept, json=body)).status_code == 404
    assert (await client.post(validate, json={"token": token})).status_code == 404
    await db.refresh(user)
    assert user.password_setup_token is None


@pytest.mark.parametrize("state", ["expired", "malformed", "legacy", "future"])
async def test_invalid_setup_link_rejected_on_validation_and_redemption(client, db, state):
    from app.core.password_links import generate_setup_token

    user = await create_user(db, email="bad@example.test", role="member")
    user.password_hash = None
    now = datetime.now(UTC)
    token = {
        "expired": generate_setup_token(now=now - timedelta(hours=25)),
        "future": generate_setup_token(now=now + timedelta(hours=1)),
        "malformed": "bad-timestamp.invalid",
        "legacy": generate_setup_token(),
    }[state]
    user.password_setup_token = token if state == "legacy" else sha256(token.encode()).hexdigest()
    await db.commit()
    for path in ["validate-setup-token", "set-password"]:
        resp = await client.post(
            f"/api/v1/auth/{path}", json={"token": token, "password": "NewSecret123"}
        )
        assert resp.status_code == 404
        assert user.email not in resp.text
        assert token not in resp.text
    await db.refresh(user)
    assert user.password_hash is None


@pytest.mark.parametrize("kind", ["setup", "reset"])
async def test_sso_account_rejects_existing_password_links(client, db, kind):
    from app.core.password_links import generate_setup_token

    user = await create_user(db, role="member")
    user.auth_provider = "sso"
    previous_hash = user.password_hash
    token = generate_setup_token() if kind == "setup" else "reset-token"
    digest = sha256(token.encode()).hexdigest()
    if kind == "setup":
        user.password_setup_token = digest
    else:
        user.password_reset_token = digest
        user.password_reset_expires_at = datetime.now(UTC) + timedelta(hours=1)
    await db.commit()

    action = "set-password" if kind == "setup" else "reset-password"
    for path in (f"validate-{kind}-token", action):
        resp = await client.post(
            f"/api/v1/auth/{path}", json={"token": token, "password": "NewSecret123"}
        )
        assert resp.status_code == 404
        assert resp.json() == {"detail": f"Invalid or expired {kind} token"}
        assert "set-cookie" not in resp.headers
    await db.refresh(user)
    assert user.password_hash == previous_hash
    assert user.last_login is None


@pytest.mark.parametrize("kind", ["setup", "reset"])
async def test_only_one_concurrent_redeemer_succeeds(test_engine, monkeypatch, kind):
    """Two independent transactions start together, without sleeps or a shared session."""
    import asyncio
    import secrets
    from unittest.mock import AsyncMock

    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import delete
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.api.v1 import auth
    from app.core.password_links import generate_setup_token
    from app.database import get_db
    from app.models.user import User

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    barrier = asyncio.Barrier(2)

    async def concurrent_db():
        async with sessions() as session:
            await session.connection()
            await asyncio.wait_for(barrier.wait(), timeout=10)
            yield session

    # Exercise the actual endpoints and commits. Leave the audit journal to its own suite.
    monkeypatch.setattr(auth.audit_log, "record", AsyncMock())
    api = FastAPI()
    api.include_router(auth.router)
    api.dependency_overrides[get_db] = concurrent_db
    async with sessions.begin() as seed:
        user = await create_user(seed, role="member")
        if kind == "setup":
            token = generate_setup_token()
            user.password_hash = None
            user.password_setup_token = sha256(token.encode()).hexdigest()
            path = "/auth/set-password"
        else:
            token = secrets.token_urlsafe(32)
            user.password_reset_token = sha256(token.encode()).hexdigest()
            user.password_reset_expires_at = datetime.now(UTC) + timedelta(hours=1)
            path = "/auth/reset-password"

    try:
        async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
            responses = await asyncio.gather(
                *(
                    client.post(path, json={"token": token, "password": f"NewPassword{i}"})
                    for i in range(2)
                )
            )
        assert sorted(response.status_code for response in responses) == [200, 404]
    finally:
        async with sessions.begin() as cleanup:
            await cleanup.execute(delete(User).where(User.id == user.id))
