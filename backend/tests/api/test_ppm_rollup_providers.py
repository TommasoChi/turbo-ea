"""``GET /ppm/initiatives/{id}/rollup``: invoiced total and cost per Provider."""

from __future__ import annotations

import json
import uuid
from datetime import date

import pytest
from sqlalchemy import select

from app.models.card_type import CardType
from app.models.ppm_cost_line import PpmCostLine
from app.models.ppm_invoice import PpmInvoice
from app.models.stakeholder import Stakeholder
from app.services.permission_service import PermissionService
from tests.api.test_ppm import ppm_env as ppm_env
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_cost_line,
    create_role,
    create_stakeholder_role_def,
    create_user,
)

SETTINGS = "/api/v1/settings/pml/financial-fields"


def _url(card) -> str:
    return f"/api/v1/ppm/initiatives/{card.id}/rollup"


async def _line(client, headers, base, kind, body):
    response = await client.post(f"{base}/{kind}", json=body, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def _spend(client, headers, initiative, parent, child):
    """Budget on ``parent``, an 80 cost on it (30 invoiced), a 50 cost on ``child`` (20)."""
    base = f"/api/v1/ppm/initiatives/{initiative.id}"
    budget = await _line(
        client,
        headers,
        base,
        "budgets",
        {
            "fiscal_year": 2026,
            "category": "opex",
            "amount": 500,
            "field_values": {"origin": str(parent.id)},
        },
    )
    costs = []
    for actual, extra in ((80, {}), (50, {"provider_child_id": str(child.id)})):
        costs.append(
            await _line(
                client,
                headers,
                base,
                "costs",
                {
                    "budget_line_id": budget["id"],
                    "description": "Spend",
                    "category": "opex",
                    "actual": actual,
                    **extra,
                },
            )
        )
    for cost, amount, number in ((costs[0], "30", "INV-1"), (costs[1], "20", "INV-2")):
        await _line(
            client,
            headers,
            base,
            "invoices",
            {
                "cost_item_id": cost["id"],
                "invoice_date": "2026-11-23",
                "invoice_id": number,
                "amount": amount,
            },
        )


@pytest.fixture
async def tree(client, db, ppm_env):
    await create_card_type(db, key="Provider", label="Provider", has_hierarchy=True)
    parent = await create_card(db, card_type="Provider", name="Contoso Development")
    child = await create_card(
        db, card_type="Provider", name="Development Licensing", parent_id=parent.id
    )
    headers = auth_headers(ppm_env["admin"])
    configs = {
        "budget": {
            "fields": [
                {
                    "key": "origin",
                    "label": "Origin",
                    "kind": "card_reference",
                    "card_type": "Provider",
                }
            ],
            "visible_columns": ["origin"],
        },
        "cost_item": {
            "fields": [],
            "visible_columns": [],
            "provider_source": {"budget_field_key": "origin", "allow_child_selection": True},
        },
    }
    for section, body in configs.items():
        response = await client.put(f"{SETTINGS}/{section}", json=body, headers=headers)
        assert response.status_code == 200, response.text
    root = await create_card(db, card_type="Initiative", name="Root")
    kid = await create_card(db, card_type="Initiative", name="Kid", parent_id=root.id)
    await _spend(client, headers, kid, parent, child)
    return {"admin": headers, "root": root, "kid": kid, "parent": parent, "child": child}


async def _hide_type_from(db, type_key, role_key):
    card_type = (await db.execute(select(CardType).where(CardType.key == type_key))).scalar_one()
    card_type.role_permissions = {role_key: {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()


async def test_rollup_sums_the_children_invoices(client, tree):
    body = (await client.get(_url(tree["root"]), headers=tree["admin"])).json()
    assert body["total_invoiced"] == 50


async def test_rollup_breaks_cost_down_by_parent_and_effective_provider(client, tree):
    body = (await client.get(_url(tree["root"]), headers=tree["admin"])).json()
    entries = body["by_provider"]
    assert len(entries) == 2
    assert {e["parent"]["name"] for e in entries} == {"Contoso Development"}
    assert [(e["provider"]["name"], e["actual"], e["invoiced"]) for e in entries] == [
        ("Contoso Development", 80, 30),
        ("Development Licensing", 50, 20),
    ]
    assert sum(e["actual"] for e in entries) == body["total_actual"]


async def test_a_provider_the_reader_cannot_see_is_unavailable_without_a_name(client, db, tree):
    await create_role(
        db, key="reader", permissions={"ppm.view": True, "inventory.view": True, "costs.view": True}
    )
    reader = await create_user(db, email="reader@test.com", role="reader")
    await _hide_type_from(db, "Provider", "reader")

    body = (await client.get(_url(tree["root"]), headers=auth_headers(reader))).json()
    entries = body["by_provider"]
    assert entries
    assert all(e["parent"] == {"status": "UNAVAILABLE"} for e in entries)
    assert all(e["provider"] == {"status": "UNAVAILABLE"} for e in entries)
    assert "name" not in json.dumps(entries)


async def test_a_child_without_cost_access_or_hidden_is_left_out(client, db, tree):
    await create_role(db, key="reader", permissions={"ppm.view": True, "inventory.view": True})
    reader = await create_user(db, email="reader@test.com", role="reader")
    for key, permissions in (
        ("responsible", {"card.view": True, "card.view_costs": True}),
        ("observer", {"card.view": True}),
    ):
        await create_stakeholder_role_def(
            db, card_type_key="Initiative", key=key, permissions=permissions
        )
    root, kid = tree["root"], tree["kid"]
    no_cost = await create_card(db, card_type="Initiative", name="No cost", parent_id=root.id)
    hidden = await create_card(db, card_type="Initiative", name="Hidden", parent_id=root.id)
    for card in (no_cost, hidden):
        line = await create_cost_line(db, initiative_id=card.id, category="opex", actual=900)
        db.add(
            PpmInvoice(
                initiative_id=card.id,
                cost_item_id=line.id,
                invoice_date=date(2026, 11, 23),
                invoice_id=f"INV-{card.name}",
                amount=900,
            )
        )
    db.add(Stakeholder(card_id=root.id, user_id=reader.id, role="responsible"))
    db.add(Stakeholder(card_id=kid.id, user_id=reader.id, role="responsible"))
    db.add(Stakeholder(card_id=no_cost.id, user_id=reader.id, role="observer"))
    await _hide_type_from(db, "Initiative", "reader")

    body = (await client.get(_url(root), headers=auth_headers(reader))).json()
    assert body["descendant_count"] == 2
    assert body["total_actual"] == 130
    assert sum(e["actual"] for e in body["by_provider"]) == 130
    assert body["total_invoiced"] == 50
    assert sum(e["invoiced"] for e in body["by_provider"]) == 50


async def test_without_cost_access_on_the_root_both_fields_are_absent(client, db, tree):
    await create_role(db, key="reader", permissions={"ppm.view": True, "inventory.view": True})
    reader = await create_user(db, email="reader@test.com", role="reader")
    body = (await client.get(_url(tree["root"]), headers=auth_headers(reader))).json()
    assert "total_invoiced" not in body
    assert "by_provider" not in body


async def test_no_descendants_gives_zero_and_empty(client, tree):
    body = (await client.get(_url(tree["kid"]), headers=tree["admin"])).json()
    assert body["total_invoiced"] == 0
    assert body["by_provider"] == []


async def test_a_cost_line_outside_capex_and_opex_is_not_counted(client, db, tree):
    await create_cost_line(db, initiative_id=tree["kid"].id, category="other", actual=700)
    body = (await client.get(_url(tree["root"]), headers=tree["admin"])).json()
    assert sum(e["actual"] for e in body["by_provider"]) == body["total_actual"] == 130


async def test_an_invoice_on_a_cost_line_outside_capex_and_opex_is_not_counted(client, db, tree):
    other = await create_cost_line(db, initiative_id=tree["kid"].id, category="other", actual=7)
    db.add(
        PpmInvoice(
            initiative_id=tree["kid"].id,
            cost_item_id=other.id,
            invoice_date=date(2026, 11, 23),
            invoice_id="INV-X",
            amount=900,
        )
    )
    await db.flush()
    body = (await client.get(_url(tree["root"]), headers=tree["admin"])).json()
    assert body["total_invoiced"] == 50


async def test_two_hidden_providers_make_one_entry_without_id_or_name(client, db, tree):
    second = await create_card(db, card_type="Provider", name="Second Provider")
    base = f"/api/v1/ppm/initiatives/{tree['kid'].id}"
    budget = await _line(
        client,
        tree["admin"],
        base,
        "budgets",
        {
            "fiscal_year": 2026,
            "category": "opex",
            "amount": 5,
            "field_values": {"origin": str(second.id)},
        },
    )
    await _line(
        client,
        tree["admin"],
        base,
        "costs",
        {"budget_line_id": budget["id"], "description": "More", "category": "opex", "actual": 5},
    )
    await create_role(
        db, key="reader", permissions={"ppm.view": True, "inventory.view": True, "costs.view": True}
    )
    reader = await create_user(db, email="reader@test.com", role="reader")
    await _hide_type_from(db, "Provider", "reader")

    entries = (await client.get(_url(tree["root"]), headers=auth_headers(reader))).json()[
        "by_provider"
    ]
    assert entries == [
        {
            "parent": {"status": "UNAVAILABLE"},
            "provider": {"status": "UNAVAILABLE"},
            "actual": 135,
            "invoiced": 50,
        }
    ]


async def test_providers_with_equal_cost_come_back_in_a_fixed_order(client, db, tree):
    first = await create_card(db, card_type="Provider", name="Tie One")
    second = await create_card(db, card_type="Provider", name="Tie Two")
    base = f"/api/v1/ppm/initiatives/{tree['kid'].id}"
    for provider in sorted((first, second), key=lambda card: str(card.id), reverse=True):
        budget = await _line(
            client,
            tree["admin"],
            base,
            "budgets",
            {
                "fiscal_year": 2026,
                "category": "opex",
                "amount": 5,
                "field_values": {"origin": str(provider.id)},
            },
        )
        await _line(
            client,
            tree["admin"],
            base,
            "costs",
            {
                "budget_line_id": budget["id"],
                "description": "Tie",
                "category": "opex",
                "actual": 200,
            },
        )

    entries = (await client.get(_url(tree["root"]), headers=tree["admin"])).json()["by_provider"]
    assert [e["provider"]["id"] for e in entries[:2]] == sorted([str(first.id), str(second.id)])


async def _invoice(db, initiative, cost, amount, number):
    db.add(
        PpmInvoice(
            initiative_id=initiative.id,
            cost_item_id=cost.id,
            invoice_date=date(2026, 11, 23),
            invoice_id=number,
            amount=amount,
        )
    )
    await db.flush()


async def test_a_hidden_provider_and_no_provider_are_two_entries(client, db, tree):
    hidden = await create_card(db, card_type="Provider", name="Hidden Provider")
    kid = tree["kid"]
    seen = await create_cost_line(db, initiative_id=kid.id, category="opex", actual=7)
    seen.provider_child_id = hidden.id
    await create_cost_line(db, initiative_id=kid.id, category="opex", actual=11)
    await db.flush()
    await create_role(
        db, key="reader", permissions={"ppm.view": True, "inventory.view": True, "costs.view": True}
    )
    reader = await create_user(db, email="reader@test.com", role="reader")
    await _hide_type_from(db, "Provider", "reader")

    entries = (await client.get(_url(tree["root"]), headers=auth_headers(reader))).json()[
        "by_provider"
    ]
    assert [e for e in entries if e["parent"] is None] == [
        {"parent": None, "provider": None, "actual": 11, "invoiced": 0},
        {"parent": None, "provider": {"status": "UNAVAILABLE"}, "actual": 7, "invoiced": 0},
    ]


async def test_capex_and_opex_match_any_case_and_other_categories_are_left_out(client, db, tree):
    kid = tree["kid"]
    for category, actual, number in (
        ("CapEx", 3, "INV-C"),
        ("OPEX", 4, "INV-O"),
        ("other", 700, "X"),
    ):
        line = await create_cost_line(db, initiative_id=kid.id, category=category, actual=actual)
        await _invoice(db, kid, line, 5 if actual < 10 else 900, number)

    body = (await client.get(_url(tree["root"]), headers=tree["admin"])).json()
    assert body["total_invoiced"] == 60
    assert [e for e in body["by_provider"] if e["parent"] is None] == [
        {"parent": None, "provider": None, "actual": 7, "invoiced": 10}
    ]


async def test_two_child_providers_of_one_parent_are_two_entries(client, db, tree):
    other = await create_card(
        db, card_type="Provider", name="Other Child", parent_id=tree["parent"].id
    )
    base = f"/api/v1/ppm/initiatives/{tree['kid'].id}"
    budget = await _line(
        client,
        tree["admin"],
        base,
        "budgets",
        {
            "fiscal_year": 2026,
            "category": "opex",
            "amount": 5,
            "field_values": {"origin": str(tree["parent"].id)},
        },
    )
    cost = await _line(
        client,
        tree["admin"],
        base,
        "costs",
        {
            "budget_line_id": budget["id"],
            "description": "Other",
            "category": "opex",
            "actual": 40,
            "provider_child_id": str(other.id),
        },
    )
    await _line(
        client,
        tree["admin"],
        base,
        "invoices",
        {
            "cost_item_id": cost["id"],
            "invoice_date": "2026-11-23",
            "invoice_id": "INV-3",
            "amount": "9",
        },
    )

    entries = (await client.get(_url(tree["root"]), headers=tree["admin"])).json()["by_provider"]
    parent_id = str(tree["parent"].id)
    assert [
        (e["parent"]["id"], e["provider"]["id"], e["actual"], e["invoiced"]) for e in entries
    ] == [
        (parent_id, parent_id, 80, 30),
        (parent_id, str(tree["child"].id), 50, 20),
        (parent_id, str(other.id), 40, 9),
    ]


async def test_equal_cost_children_are_ordered_by_child_provider_id(client, db, tree):
    parent = tree["parent"]
    kids = [
        await create_card(db, card_type="Provider", name=f"Tie {n}", parent_id=parent.id)
        for n in (1, 2)
    ]
    ordered = sorted(kids, key=lambda card: str(card.id))
    base = f"/api/v1/ppm/initiatives/{tree['kid'].id}"
    budget = await _line(
        client,
        tree["admin"],
        base,
        "budgets",
        {
            "fiscal_year": 2026,
            "category": "opex",
            "amount": 5,
            "field_values": {"origin": str(parent.id)},
        },
    )
    for cost_id, child in zip((1, 2), reversed(ordered), strict=True):
        db.add(
            PpmCostLine(
                id=uuid.UUID(int=cost_id),
                initiative_id=tree["kid"].id,
                budget_line_id=uuid.UUID(budget["id"]),
                provider_child_id=child.id,
                description="Tie",
                category="opex",
                actual=200,
            )
        )
    await db.flush()

    entries = (await client.get(_url(tree["root"]), headers=tree["admin"])).json()["by_provider"]
    assert [e["provider"]["id"] for e in entries[:2]] == [str(card.id) for card in ordered]
