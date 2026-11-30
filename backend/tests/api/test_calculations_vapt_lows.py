"""Regression tests for three Low findings from the calculations VAPT pass.

L1: the ordinary Run and Test ignored the caller's View denies.
L2: a formula result past Python's int-to-str limit gave a 500.
L3: a malformed id or an out-of-range execution_order gave a 500.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models.card_type import CardType
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_user,
)

BASE = "/api/v1/calculations"
HUGE = "10 ** 5000"
TOO_LARGE = "Result is too large to store"


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_card_type(
        db,
        key="Application",
        label="Application",
        subtypes=[{"key": "Open", "label": "Open"}, {"key": "Secret", "label": "Secret"}],
    )
    return {"admin": await create_user(db, email="admin@test.com", role="admin")}


async def _make_calc(client, headers, formula):
    body = {
        "name": "Calc",
        "target_type_key": "Application",
        "target_field_key": "out",
        "formula": formula,
    }
    created = await client.post(BASE, json=body, headers=headers)
    assert created.status_code == 201, created.text
    return created.json()["id"]


async def _active_calc(client, headers, formula):
    calc_id = await _make_calc(client, headers, formula)
    resp = await client.post(f"{BASE}/{calc_id}/activate", headers=headers)
    assert resp.status_code == 200, resp.text
    return calc_id


@pytest.fixture
async def restricted(db, env):
    """A schema admin who may not read the Secret subtype, and one card of each kind."""
    await create_role(
        db,
        key="schema_admin",
        label="Schema admin",
        permissions={"admin.metamodel": True, "inventory.view": True},
        is_system=False,
    )
    user = await create_user(db, email="schema@test.com", role="schema_admin")
    ct = (await db.execute(select(CardType).where(CardType.key == "Application"))).scalar_one()
    ct.role_permissions = {
        "schema_admin": {"inventory.view": {"value": False, "subtypes": ["Secret"]}}
    }
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    open_card = await create_card(db, name="Open App", subtype="Open")
    hidden = await create_card(db, name="Hidden Secret App", subtype="Secret")
    await db.commit()
    return {"user": user, "open": open_card, "hidden": hidden}


class TestRunAndTestHonourViewDenies:
    async def test_run_counts_and_names_only_readable_cards(self, client, env, restricted):
        admin = auth_headers(env["admin"])
        await _active_calc(client, admin, "1 / 0")

        resp = await client.post(
            f"{BASE}/recalculate/Application", headers=auth_headers(restricted["user"])
        )

        assert resp.status_code == 200, resp.text
        report = resp.json()
        assert report["cards_processed"] == 1
        assert report["calculations"][0]["failed"] == 1
        assert "Hidden Secret App" not in resp.text
        assert str(restricted["hidden"].id) not in resp.text
        assert "Open App" in resp.text

    async def test_run_by_admin_still_counts_every_card(self, client, env, restricted):
        admin = auth_headers(env["admin"])
        await _active_calc(client, admin, "1 / 0")

        resp = await client.post(f"{BASE}/recalculate/Application", headers=admin)

        assert resp.json()["cards_processed"] == 2
        assert "Hidden Secret App" in resp.text

    async def test_test_on_a_hidden_card_is_the_same_404_as_a_missing_one(
        self, client, env, restricted
    ):
        calc_id = await _make_calc(client, auth_headers(env["admin"]), "1")
        headers = auth_headers(restricted["user"])
        url = f"{BASE}/{calc_id}/test"

        hidden = await client.post(
            url, json={"card_id": str(restricted["hidden"].id)}, headers=headers
        )
        missing = await client.post(url, json={"card_id": str(uuid.uuid4())}, headers=headers)
        readable = await client.post(
            url, json={"card_id": str(restricted["open"].id)}, headers=headers
        )

        assert hidden.status_code == 404
        assert hidden.json() == missing.json() == {"detail": "Card not found"}
        assert readable.status_code == 200
        assert readable.json()["card_name"] == "Open App"

    async def test_test_by_admin_on_any_card_works(self, client, env, restricted):
        calc_id = await _make_calc(client, auth_headers(env["admin"]), "1")
        resp = await client.post(
            f"{BASE}/{calc_id}/test",
            json={"card_id": str(restricted["hidden"].id)},
            headers=auth_headers(env["admin"]),
        )
        assert resp.status_code == 200
        assert resp.json()["card_name"] == "Hidden Secret App"


class TestHugeIntegerResult:
    async def test_validate_reports_the_formula_as_invalid(self, client, env):
        resp = await client.post(
            f"{BASE}/validate",
            json={"formula": HUGE, "target_type_key": "Application"},
            headers=auth_headers(env["admin"]),
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["valid"] is False
        assert body["error"] == TOO_LARGE

    async def test_saving_a_card_under_such_a_rule_succeeds_and_records_the_error(
        self, client, env
    ):
        headers = auth_headers(env["admin"])
        calc_id = await _active_calc(client, headers, HUGE)

        created = await client.post(
            "/api/v1/cards", json={"type": "Application", "name": "A"}, headers=headers
        )
        assert created.status_code == 201, created.text
        patched = await client.patch(
            f"/api/v1/cards/{created.json()['id']}", json={"name": "B"}, headers=headers
        )
        assert patched.status_code == 200, patched.text
        calc = (await client.get(f"{BASE}/{calc_id}", headers=headers)).json()
        assert calc["last_error"] == TOO_LARGE

    async def test_run_reports_the_failure(self, client, db, env):
        headers = auth_headers(env["admin"])
        await _active_calc(client, headers, HUGE)
        await create_card(db, name="A")
        await db.commit()

        resp = await client.post(f"{BASE}/recalculate/Application", headers=headers)

        assert resp.status_code == 200, resp.text
        entry = resp.json()["calculations"][0]
        assert entry["failed"] == 1
        assert entry["failures"][0]["error"] == TOO_LARGE


class TestMalformedInput:
    @pytest.mark.parametrize(
        ("method", "suffix"),
        [
            ("get", ""),
            ("patch", ""),
            ("delete", ""),
            ("post", "/activate"),
            ("post", "/deactivate"),
            ("post", "/test"),
        ],
    )
    async def test_a_malformed_calculation_id_is_404(self, client, env, method, suffix):
        kwargs = {}
        if method == "patch":
            kwargs["json"] = {"name": "x"}
        if suffix == "/test":
            kwargs["json"] = {"card_id": str(uuid.uuid4())}
        resp = await getattr(client, method)(
            f"{BASE}/not-a-uuid{suffix}", headers=auth_headers(env["admin"]), **kwargs
        )
        assert resp.status_code == 404
        assert resp.json() == {"detail": "Calculation not found"}

    async def test_a_malformed_card_id_is_422(self, client, env):
        headers = auth_headers(env["admin"])
        calc_id = await _make_calc(client, headers, "1")
        resp = await client.post(
            f"{BASE}/{calc_id}/test", json={"card_id": "not-a-uuid"}, headers=headers
        )
        assert resp.status_code == 422

    async def test_create_bounds_execution_order_to_int32(self, client, env):
        headers = auth_headers(env["admin"])
        body = {
            "name": "C",
            "target_type_key": "Application",
            "target_field_key": "out",
            "formula": "1",
        }
        codes = {}
        for order in (2**31, -(2**31) - 1, 2**31 - 1, -(2**31)):
            resp = await client.post(BASE, json={**body, "execution_order": order}, headers=headers)
            codes[order] = resp.status_code
        assert codes == {2**31: 422, -(2**31) - 1: 422, 2**31 - 1: 201, -(2**31): 201}

    async def test_patch_bounds_execution_order_to_int32(self, client, env):
        headers = auth_headers(env["admin"])
        url = f"{BASE}/{await _make_calc(client, headers, '1')}"
        codes = {}
        for order in (2**31, -(2**31) - 1, 2**31 - 1, -(2**31)):
            resp = await client.patch(url, json={"execution_order": order}, headers=headers)
            codes[order] = resp.status_code
        assert codes == {2**31: 422, -(2**31) - 1: 422, 2**31 - 1: 200, -(2**31): 200}
