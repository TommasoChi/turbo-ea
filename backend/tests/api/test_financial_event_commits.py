import asyncio

import pytest
from sqlalchemy import select

from app.models.event import Event
from app.services import cost_item_types
from app.services.event_bus import event_bus
from app.services.fiscal_year import current_fiscal_year
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_license_type,
    create_role,
    create_user,
)

YEAR = current_fiscal_year(1)


@pytest.fixture
async def financial_write(request, client, db):
    domain = request.param
    await create_role(db, key="admin", permissions={"*": True})
    user = await create_user(db, role="admin")
    is_history = domain.startswith("history")
    card_type = "Provider" if is_history else "Application"
    await create_card_type(
        db,
        key=card_type,
        fields_schema=[{"section": "Cost", "fields": [{"key": "costTotalAnnual", "type": "cost"}]}],
    )
    card = await create_card(db, card_type=card_type, user_id=user.id)
    if domain == "license":
        await create_license_type(db, "standard", "Standard")
        path = f"/api/v1/cards/{card.id}/licenses/{YEAR}/items/users/standard"
        body = {"licensed": 10, "actual": 2}
        event_type = "card.licenses_updated"
    elif is_history:
        path = f"/api/v1/cards/{card.id}/cost-history"
        body = {"fiscal_year": YEAR, "field_key": "costTotalAnnual", "value": 20}
        event_type = "card.costs_updated"
    else:
        await cost_item_types.create_item(db, "standard", "Standard")
        path = f"/api/v1/cards/{card.id}/costs/{YEAR}/items/standard"
        body = {"amount": 20}
        event_type = "card.costs_updated"
    headers = auth_headers(user)
    method = "PUT"
    existing = 0
    if domain == "history-delete":
        response = await client.put(path, json=body, headers=headers)
        assert response.status_code == 200
        path += f"/{YEAR}/costTotalAnnual"
        method, body, existing = "DELETE", None, 1
    return card.id, event_type, method, path, body, headers, existing


@pytest.mark.parametrize(
    "financial_write", ["cost", "license", "history", "history-delete"], indirect=True
)
@pytest.mark.parametrize("commit_fails", [False, True])
async def test_financial_events_are_delivered_only_after_commit(
    client, db, financial_write, monkeypatch, commit_fails
):
    card_id, event_type, method, path, body, headers, existing = financial_write
    initial_events = set(await db.scalars(select(Event.id).where(Event.card_id == card_id)))
    queue = asyncio.Queue()
    subscriber = event_bus._attach(queue)
    real_commit = db.commit
    committed = False

    async def commit():
        nonlocal committed
        assert queue.empty(), "subscribers must not receive uncommitted changes"
        persisted = (await db.scalars(select(Event).where(Event.card_id == card_id))).all()
        assert len(persisted) == existing + 1
        if commit_fails:
            raise RuntimeError("commit failed")
        await real_commit()
        committed = True

    monkeypatch.setattr(db, "commit", commit)
    try:
        if commit_fails:
            with pytest.raises(RuntimeError, match="commit failed"):
                await client.request(method, path, json=body, headers=headers)
            await db.rollback()
            assert queue.empty()
            assert (
                set(await db.scalars(select(Event.id).where(Event.card_id == card_id)))
                == initial_events
            )
        else:
            response = await client.request(method, path, json=body, headers=headers)
            assert response.status_code == (204 if method == "DELETE" else 200)
            assert committed
            message = queue.get_nowait()
            assert message["event"] == event_type
            assert message["card_id"] == str(card_id)
            assert queue.empty()
    finally:
        event_bus._detach(subscriber)


@pytest.mark.parametrize("financial_write", ["cost", "license", "history"], indirect=True)
async def test_deleting_an_absent_financial_value_sends_no_event(client, db, financial_write):
    card_id, _, _, path, _, headers, _ = financial_write
    if path.endswith("cost-history"):
        path += f"/{YEAR}/costTotalAnnual"
    queue = asyncio.Queue()
    subscriber = event_bus._attach(queue)
    try:
        response = await client.delete(path, headers=headers)
        assert response.status_code == 204
        assert queue.empty()
        assert not (await db.scalars(select(Event).where(Event.card_id == card_id))).all()
    finally:
        event_bus._detach(subscriber)
