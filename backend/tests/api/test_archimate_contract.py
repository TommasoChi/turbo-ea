"""Editor/server contract.

`tests/fixtures/archimate/frontend_model.xml` is emitted by `writeExchange` on a copy of the
shared test model with a fixed linked-card UUID, pinned byte for byte by
`frontend/.../exchange/contract.test.ts`. It must pass the server's rules, be rejected until
the linked card exists and is readable, then be accepted by `POST /diagrams` and come back
from `GET` unchanged.
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest

from app.models.app_settings import AppSettings
from app.models.archimate_viewpoint import ArchimateViewpoint
from app.services.archimate.validate import validate_exchange
from tests.conftest import auth_headers, create_card, create_card_type, create_role, create_user

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "archimate" / "frontend_model.xml"
FMT = "archimate-exchange-3.1"
LINKED_CARD_ID = UUID("11111111-1111-4111-8111-111111111111")


@pytest.fixture
async def admin(db):
    db.add(AppSettings(id="default", general_settings={"archimateEnabled": True}))
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    db.add(ArchimateViewpoint(key="organization", name="Organization", layer="business"))
    await db.flush()
    return await create_user(db, email="a@t.com", role="admin")


def _xml() -> str:
    # .gitattributes pins the fixture to LF, so these are the writer's bytes on every checkout.
    return FIXTURE.read_bytes().decode("utf-8")


def test_fixture_passes_the_server_validator():
    assert validate_exchange(_xml()) == []


async def test_fixture_is_stored_and_returned_byte_for_byte(client, admin, db):
    xml = _xml()
    body = {
        "name": "From the editor",
        "kind": "archimate",
        "data": {"format": FMT, "xml": xml},
        "viewpoint_key": "organization",
    }
    missing = await client.post("/api/v1/diagrams", json=body, headers=auth_headers(admin))
    assert missing.status_code == 404

    await create_card_type(db)
    card = await create_card(db, name="CRM <core>")
    card.id = LINKED_CARD_ID
    await db.flush()
    created = await client.post(
        "/api/v1/diagrams",
        json=body,
        headers=auth_headers(admin),
    )
    assert created.status_code == 201, created.text
    assert created.json()["card_ids"] == [str(LINKED_CARD_ID)]
    got = await client.get(f"/api/v1/diagrams/{created.json()['id']}", headers=auth_headers(admin))
    assert got.status_code == 200
    assert got.json()["kind"] == "archimate"
    assert got.json()["card_ids"] == [str(LINKED_CARD_ID)]
    assert got.json()["data"] == {"format": FMT, "xml": xml}
