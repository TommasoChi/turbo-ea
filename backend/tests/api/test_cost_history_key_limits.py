"""Cost-history key limits apply to writes after access checks, never to legacy reads."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from app.api.v1 import cost_history
from app.services.fiscal_year import current_fiscal_year

_YEAR = current_fiscal_year(1)
_KEY = "_A0" + "k" * 61
_PATH = "/cards/{card_id}/cost-history"


@pytest.fixture
async def history(monkeypatch):
    api = FastAPI()
    api.include_router(cost_history.router)
    db = AsyncMock()
    db.execute.return_value = Mock()
    user = object()
    api.dependency_overrides[cost_history.get_db] = lambda: db
    api.dependency_overrides[cost_history.get_current_user] = lambda: user
    card = SimpleNamespace(id=uuid4(), type="Provider")
    load = AsyncMock(return_value=card)
    monkeypatch.setattr(cost_history, "_load_card_for_costs", load)
    monkeypatch.setattr(cost_history, "_publish_history_change", AsyncMock())
    monkeypatch.setattr(cost_history, "get_fiscal_year_start", AsyncMock(return_value=1))
    keys = AsyncMock(return_value=frozenset({_KEY}))
    monkeypatch.setattr(cost_history, "_cost_field_keys_for_card", keys)
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        yield SimpleNamespace(
            client=client, url=_PATH.format(card_id=card.id), db=db, card=card, load=load, keys=keys
        )


def _row(key):
    return {"field_key": key, "fiscal_year": _YEAR, "value": 10}


async def test_manual_key_at_limit(history):
    response = await history.client.put(history.url, json=_row(_KEY))
    assert response.status_code == 200
    assert response.json() == _row(_KEY)
    history.db.commit.assert_awaited_once()


@pytest.mark.parametrize("key", [_KEY + "x", "costAnnual\n", "9cost", "cost-item", ""])
async def test_invalid_manual_keys_do_not_reach_schema_lookup(history, key):
    response = await history.client.put(history.url, json=_row(key))
    assert response.status_code == 400
    assert response.json()["detail"].startswith("Invalid field_key")
    history.keys.assert_not_awaited()
    history.db.execute.assert_not_awaited()


async def test_unknown_manual_key_still_rejected(history):
    response = await history.client.put(history.url, json=_row("missing"))
    assert response.status_code == 400
    assert response.json()["detail"] == "Unknown cost field 'missing' for this card"
    history.db.execute.assert_not_awaited()


async def test_delete_accepts_generated_key_at_limit(history):
    key = "x-" + "a" * 62
    row = SimpleNamespace(field_key=key)
    history.db.execute.return_value.scalar_one_or_none.return_value = row
    response = await history.client.delete(f"{history.url}/{_YEAR}/{key}")
    assert response.status_code == 204
    history.db.delete.assert_awaited_once_with(row)
    history.db.commit.assert_awaited_once()


@pytest.mark.parametrize("method", ["put", "delete"])
@pytest.mark.parametrize("status", [403, 404, 409, 400])
async def test_key_too_long_checked_after_access_and_card_type(history, method, status):
    if status in (403, 404):
        history.load.side_effect = HTTPException(status)
    elif status == 409:
        history.card.type = "Application"
    key = _KEY + "x"
    if method == "put":
        response = await history.client.put(history.url, json=_row(key))
    else:
        response = await history.client.delete(f"{history.url}/{_YEAR}/{key}")
    assert response.status_code == status
    assert history.load.await_args.kwargs["write"] is True
    history.db.execute.assert_not_awaited()


async def test_legacy_long_key_still_readable(history):
    row = _row(_KEY + "x")
    history.db.execute.return_value.scalars.return_value.all.return_value = [SimpleNamespace(**row)]
    response = await history.client.get(history.url)
    assert response.status_code == 200
    assert response.json() == {"rows": [row]}


def test_only_write_keys_document_a_limit():
    api = FastAPI()
    api.include_router(cost_history.router)
    spec = api.openapi()
    paths = spec["paths"]
    schemas = spec["components"]["schemas"]
    body = paths[_PATH]["put"]["requestBody"]["content"]["application/json"]["schema"]
    request = schemas[body["$ref"].split("/")[-1]]
    assert request["properties"]["field_key"]["maxLength"] == 64
    assert request["properties"]["field_key"]["pattern"] == r"^[a-zA-Z_][a-zA-Z0-9_]*$"
    assert request["properties"]["fiscal_year"]["format"] == "int32"
    assert schemas["CostHistoryRow"]["properties"]["fiscal_year"]["format"] == "int32"
    params = paths[_PATH + "/{fiscal_year}/{field_key}"]["delete"]["parameters"]
    key = next(p["schema"] for p in params if p["name"] == "field_key")
    assert key["maxLength"] == 64
    assert "pattern" not in key
    assert "maxLength" not in schemas["CostHistoryRow"]["properties"]["field_key"]
