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


class TestUnstorableResultApi:
    @pytest.mark.parametrize("formula", ["{1, 2}", "1e308 * 10"])
    async def test_card_save_survives_and_records_the_error(self, client, env, formula):
        headers = auth_headers(env["admin"])
        calc_id = await _active_calc(client, headers, formula)
        created = await client.post(
            "/api/v1/cards", json={"type": "Application", "name": "A"}, headers=headers
        )
        assert created.status_code == 201, created.text
        patched = await client.patch(
            f"/api/v1/cards/{created.json()['id']}", json={"name": "B"}, headers=headers
        )
        assert patched.status_code == 200, patched.text
        calc = (await client.get(f"{BASE}/{calc_id}", headers=headers)).json()
        assert calc["last_error"] == "Result cannot be stored"

    async def test_validate_reports_a_non_finite_result(self, client, env):
        resp = await client.post(
            f"{BASE}/validate",
            json={"formula": "1e308 * 10", "target_type_key": "Application"},
            headers=auth_headers(env["admin"]),
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["valid"] is False
        assert resp.json()["error"] == "Result cannot be stored"


class TestRunScopeSettlesAndModes:
    async def test_a_restricted_run_never_clears_an_error_it_could_not_see(
        self, client, db, env, restricted
    ):
        admin = auth_headers(env["admin"])
        calc_id = await _active_calc(client, admin, 'IF(data.subtype == "Secret", 1 / 0, 1)')
        await client.post(f"{BASE}/recalculate/Application", headers=admin)
        url = f"{BASE}/{calc_id}"
        assert (await client.get(url, headers=admin)).json()["last_error"] == "Division by zero"

        await client.post(
            f"{BASE}/recalculate/Application", headers=auth_headers(restricted["user"])
        )
        assert (await client.get(url, headers=admin)).json()["last_error"] == "Division by zero"

        restricted["hidden"].subtype = "Open"
        await db.commit()
        await client.post(f"{BASE}/recalculate/Application", headers=admin)
        assert (await client.get(url, headers=admin)).json()["last_error"] is None

    async def test_the_fill_pass_of_a_restricted_run_does_not_clear_it_either(
        self, client, db, env, restricted
    ):
        admin = auth_headers(env["admin"])
        calc_id = await _active_calc(client, admin, 'IF(data.subtype == "Secret", 1 / 0, 1)')
        fill = await client.post(
            BASE,
            json={
                "name": "Fill",
                "target_type_key": "Application",
                "target_field_key": "label",
                "formula": '"x"',
                "only_when_empty": True,
            },
            headers=admin,
        )
        assert (
            await client.post(f"{BASE}/{fill.json()['id']}/activate", headers=admin)
        ).status_code == 200
        await client.post(f"{BASE}/recalculate/Application", headers=admin)
        url = f"{BASE}/{calc_id}"
        assert (await client.get(url, headers=admin)).json()["last_error"] == "Division by zero"

        restricted["open"].attributes = {}
        await db.commit()
        run = await client.post(
            f"{BASE}/recalculate/Application", headers=auth_headers(restricted["user"])
        )

        assert run.json()["cards_filled"] == 1
        assert (await client.get(url, headers=admin)).json()["last_error"] == "Division by zero"

    async def test_a_restricted_run_still_sets_an_error_it_saw(self, client, env, restricted):
        admin = auth_headers(env["admin"])
        calc_id = await _active_calc(client, admin, "1 / 0")
        await client.post(
            f"{BASE}/recalculate/Application", headers=auth_headers(restricted["user"])
        )
        got = (await client.get(f"{BASE}/{calc_id}", headers=admin)).json()
        assert got["last_error"] == "Division by zero"

    async def test_module_mode_needs_no_inventory_view(self, client, db, env):
        await create_role(
            db,
            key="meta_only",
            label="Meta only",
            permissions={"admin.metamodel": True},
            is_system=False,
        )
        user = await create_user(db, email="meta@test.com", role="meta_only")
        one = await create_card(db, name="One")
        await create_card(db, name="Two")
        await db.commit()
        await _active_calc(client, auth_headers(env["admin"]), "1 / 0")
        calc_id = await _make_calc(client, auth_headers(env["admin"]), "1")
        headers = auth_headers(user)

        run = await client.post(f"{BASE}/recalculate/Application", headers=headers)
        tested = await client.post(
            f"{BASE}/{calc_id}/test", json={"card_id": str(one.id)}, headers=headers
        )

        assert run.json()["cards_processed"] == 2
        assert tested.status_code == 200
        assert tested.json()["card_name"] == "One"


class TestAllowlistAndLocks:
    @pytest.mark.parametrize("formula", ["len", r'"a\x00b"'])
    async def test_a_non_plain_result_is_recorded_as_an_error_not_a_500(self, client, env, formula):
        headers = auth_headers(env["admin"])
        calc_id = await _active_calc(client, headers, formula)
        created = await client.post(
            "/api/v1/cards", json={"type": "Application", "name": "A"}, headers=headers
        )
        assert created.status_code == 201, created.text
        patched = await client.patch(
            f"/api/v1/cards/{created.json()['id']}", json={"name": "B"}, headers=headers
        )
        assert patched.status_code == 200, patched.text
        calc = (await client.get(f"{BASE}/{calc_id}", headers=headers)).json()
        assert calc["last_error"] == "Result cannot be stored"

    async def test_a_hidden_card_of_another_type_is_the_same_404_not_a_type_mismatch(
        self, client, db, env, restricted
    ):
        await create_card_type(db, key="Secretive", label="Secretive")
        ct = (await db.execute(select(CardType).where(CardType.key == "Secretive"))).scalar_one()
        ct.role_permissions = {"schema_admin": {"inventory.view": False}}
        other = await create_card(db, card_type="Secretive", name="Other Hidden")
        await db.commit()
        PermissionService.invalidate_type_permission_cache()
        calc_id = await _make_calc(client, auth_headers(env["admin"]), "1")
        headers = auth_headers(restricted["user"])
        url = f"{BASE}/{calc_id}/test"

        hidden = await client.post(url, json={"card_id": str(other.id)}, headers=headers)
        missing = await client.post(url, json={"card_id": str(uuid.uuid4())}, headers=headers)
        visible_other = await client.post(
            url, json={"card_id": str(other.id)}, headers=auth_headers(env["admin"])
        )

        assert hidden.status_code == 404
        assert hidden.json() == missing.json() == {"detail": "Card not found"}
        assert visible_other.status_code == 400

    async def test_the_error_snapshot_locks_the_calculation_rows(self, db, env, restricted):
        from sqlalchemy import event as sa_event

        from app.services.calculation_engine import RunTally
        from app.services.card_read_scope import CardReadScope

        scope = await CardReadScope.load(db, restricted["user"])
        statements: list[str] = []
        bind = db.sync_session.get_bind()

        @sa_event.listens_for(bind, "before_cursor_execute")
        def _record(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        try:
            await RunTally().keep_errors_unless_seen(db, "Application", scope)
        finally:
            sa_event.remove(bind, "before_cursor_execute", _record)

        assert any(
            "FROM calculations" in q and q.rstrip().endswith("FOR UPDATE") for q in statements
        )


class TestMissingCalculationAndUnrestrictedRun:
    async def test_a_well_formed_unknown_calculation_id_is_404(self, client, env):
        resp = await client.get(f"{BASE}/{uuid.uuid4()}", headers=auth_headers(env["admin"]))
        assert resp.status_code == 404
        assert resp.json() == {"detail": "Calculation not found"}

    async def test_a_module_mode_run_without_denies_clears_a_stale_error(self, client, db, env):
        # A role with admin.metamodel and no inventory.view reads every card in module
        # mode, so its Run is unrestricted and may clear last_error.
        await create_role(
            db,
            key="meta_clear",
            label="Meta clear",
            permissions={"admin.metamodel": True},
            is_system=False,
        )
        user = await create_user(db, email="metaclear@test.com", role="meta_clear")
        await create_card(db, name="One")
        await db.commit()
        admin = auth_headers(env["admin"])
        calc_id = await _active_calc(client, admin, 'IF(data.name == "One", 1 / 0, 1)')
        await client.post(f"{BASE}/recalculate/Application", headers=admin)
        url = f"{BASE}/{calc_id}"
        assert (await client.get(url, headers=admin)).json()["last_error"] == "Division by zero"

        fixed = await client.patch(url, json={"formula": "1"}, headers=admin)
        assert fixed.status_code == 200, fixed.text
        await client.post(f"{BASE}/recalculate/Application", headers=auth_headers(user))

        assert (await client.get(url, headers=admin)).json()["last_error"] is None
