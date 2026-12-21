"""The ``created_via`` filter on ``GET /cards`` accepts the ``automation`` origin."""

from __future__ import annotations

from tests.conftest import auth_headers, create_card_type, create_role, create_user


async def test_created_via_filter_accepts_automation(client, db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_card_type(db, key="Application", label="Application")
    admin = await create_user(db, email="admin@test.com", role="admin")

    ok = await client.get("/api/v1/cards?created_via=automation", headers=auth_headers(admin))
    bad = await client.get("/api/v1/cards?created_via=bogus", headers=auth_headers(admin))

    assert ok.status_code == 200, ok.text
    assert bad.status_code == 422
