"""A PML financial row write pings watchers of its Initiative, totals or not."""

from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest

from app.services import card_watch
from tests.api.test_ppm import ppm_env as ppm_env
from tests.conftest import auth_headers, create_budget_line, create_cost_line

BASE = "/api/v1/ppm"


@pytest.fixture(autouse=True)
def _clean_registry():
    card_watch._reset_for_tests()
    yield
    card_watch._reset_for_tests()


def _watch(card_id) -> asyncio.Queue:
    inbox: asyncio.Queue = asyncio.Queue()
    sid = card_watch.open_stream("u1", inbox)
    assert card_watch.set_watch(sid, "u1", [card_id]) == [card_id]
    return inbox


def _pings(inbox: asyncio.Queue) -> list[str]:
    out = []
    while not inbox.empty():
        message = inbox.get_nowait()
        assert message["event"] == "event.stream.card_changed"
        out.append(message["card_id"])
    return out


@pytest.fixture
async def rows(db, ppm_env):
    initiative = ppm_env["initiative"]
    budget = await create_budget_line(db, initiative_id=initiative.id, amount=100)
    cost = await create_cost_line(
        db, initiative_id=initiative.id, actual=10, budget_line_id=budget.id
    )
    return {"budget": budget, "cost": cost, **ppm_env}


async def _prime(client, rows) -> None:
    """Roll the totals up once, so the next budget/cost edit leaves them as they are."""
    resp = await client.patch(
        f"{BASE}/budgets/{rows['budget'].id}",
        json={"description": "first"},
        headers=auth_headers(rows["admin"]),
    )
    assert resp.status_code == 200


async def _invoice(client, rows) -> dict:
    resp = await client.post(
        f"{BASE}/initiatives/{rows['initiative'].id}/invoices",
        json={
            "cost_item_id": str(rows["cost"].id),
            "invoice_date": "2026-11-23",
            "invoice_id": "INV-1",
            "amount": 5,
        },
        headers=auth_headers(rows["admin"]),
    )
    assert resp.status_code == 200
    return resp.json()


async def test_invoice_create_pings_the_initiative(client, rows):
    inbox = _watch(rows["initiative"].id)
    await _invoice(client, rows)
    assert _pings(inbox) == [str(rows["initiative"].id)]


async def test_invoice_update_pings_the_initiative(client, rows):
    invoice = await _invoice(client, rows)
    inbox = _watch(rows["initiative"].id)
    resp = await client.patch(
        f"{BASE}/invoices/{invoice['id']}",
        json={"invoice_id": "INV-2"},
        headers=auth_headers(rows["admin"]),
    )
    assert resp.status_code == 200
    assert _pings(inbox) == [str(rows["initiative"].id)]


async def test_invoice_delete_pings_the_initiative(client, rows):
    invoice = await _invoice(client, rows)
    inbox = _watch(rows["initiative"].id)
    resp = await client.delete(
        f"{BASE}/invoices/{invoice['id']}", headers=auth_headers(rows["admin"])
    )
    assert resp.status_code == 204
    assert _pings(inbox) == [str(rows["initiative"].id)]


async def test_budget_edit_that_keeps_the_totals_pings(client, rows):
    await _prime(client, rows)
    inbox = _watch(rows["initiative"].id)
    resp = await client.patch(
        f"{BASE}/budgets/{rows['budget'].id}",
        json={"description": "renamed"},
        headers=auth_headers(rows["admin"]),
    )
    assert resp.status_code == 200
    assert _pings(inbox) == [str(rows["initiative"].id)]


async def test_cost_edit_that_keeps_the_totals_pings(client, rows):
    await _prime(client, rows)
    inbox = _watch(rows["initiative"].id)
    resp = await client.patch(
        f"{BASE}/costs/{rows['cost'].id}",
        json={"description": "renamed"},
        headers=auth_headers(rows["admin"]),
    )
    assert resp.status_code == 200
    assert _pings(inbox) == [str(rows["initiative"].id)]


async def test_a_refused_write_pings_nobody(client, rows):
    inbox = _watch(rows["initiative"].id)
    resp = await client.post(
        f"{BASE}/initiatives/{rows['initiative'].id}/invoices",
        json={
            "cost_item_id": str(uuid4()),
            "invoice_date": "2026-11-23",
            "invoice_id": "INV-X",
            "amount": 5,
        },
        headers=auth_headers(rows["admin"]),
    )
    assert resp.status_code >= 400
    assert _pings(inbox) == []
