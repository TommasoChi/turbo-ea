"""A budget line or invoice answered by a write carries its stored and calculated values."""

from tests.api.test_ppm import ppm_env as ppm_env
from tests.conftest import auth_headers

SETTINGS = "/api/v1/settings/pml/financial-fields"


def _tier():
    return {
        "key": "tier",
        "label": "Tier",
        "kind": "select",
        "active": True,
        "options": [{"id": "gold", "label": "Gold", "active": True}],
    }


def _calc(key, source):
    return {
        "key": key,
        "label": key,
        "kind": "calculated",
        "active": True,
        "calculation": {"result_type": "text", "inputs": {"x": source}, "expression": "x"},
    }


async def _save(client, headers, section, *fields):
    body = {"fields": list(fields), "visible_columns": [f["key"] for f in fields]}
    response = await client.put(f"{SETTINGS}/{section}", json=body, headers=headers)
    assert response.status_code == 200, response.text


async def test_budget_line_answer_has_stored_values_and_calculations_over_the_row(client, ppm_env):
    headers = auth_headers(ppm_env["admin"])
    await _save(client, headers, "budget", _tier(), _calc("cat", "category"))
    base = f"/api/v1/ppm/initiatives/{ppm_env['initiative'].id}"
    created = await client.post(
        f"{base}/budgets",
        json={
            "fiscal_year": 2026,
            "category": "opex",
            "amount": 10,
            "field_values": {"tier": "gold"},
        },
        headers=headers,
    )
    assert created.status_code == 200, created.text
    assert created.json()["field_values"] == {"tier": "gold"}
    assert created.json()["calculated_values"] == {"cat": "opex"}
    updated = await client.patch(
        f"/api/v1/ppm/budgets/{created.json()['id']}", json={"category": "capex"}, headers=headers
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["field_values"] == {"tier": "gold"}
    assert updated.json()["calculated_values"] == {"cat": "capex"}


async def test_invoice_answer_has_stored_values_and_calculations_over_the_row(client, ppm_env):
    headers = auth_headers(ppm_env["admin"])
    await _save(client, headers, "invoice", _tier(), _calc("n", "invoice_id"))
    base = f"/api/v1/ppm/initiatives/{ppm_env['initiative'].id}"
    budget = await client.post(
        f"{base}/budgets", json={"fiscal_year": 2026, "category": "opex"}, headers=headers
    )
    cost = await client.post(
        f"{base}/costs",
        json={"budget_line_id": budget.json()["id"], "description": "C", "category": "opex"},
        headers=headers,
    )
    created = await client.post(
        f"{base}/invoices",
        json={
            "cost_item_id": cost.json()["id"],
            "invoice_date": "2026-11-10",
            "invoice_id": "INV-1",
            "amount": "3",
            "field_values": {"tier": "gold"},
        },
        headers=headers,
    )
    assert created.status_code == 200, created.text
    assert created.json()["field_values"] == {"tier": "gold"}
    assert created.json()["calculated_values"] == {"n": "INV-1"}
    updated = await client.patch(
        f"/api/v1/ppm/invoices/{created.json()['id']}",
        json={"invoice_id": "INV-2"},
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["field_values"] == {"tier": "gold"}
    assert updated.json()["calculated_values"] == {"n": "INV-2"}
