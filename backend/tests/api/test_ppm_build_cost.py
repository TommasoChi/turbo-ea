"""Integration tests for the Build cost report's Initiative scope source."""

from __future__ import annotations

import json
import uuid
from datetime import date

import pytest
from sqlalchemy import select

from app.core.permissions import VIEWER_PERMISSIONS
from app.models.app_settings import AppSettings
from app.models.card_type import CardType
from app.models.relation_type import RelationType
from app.models.stakeholder import Stakeholder
from app.services.fiscal_year import current_fiscal_year
from app.services.permission_service import PermissionService
from app.services.portal_card_filters import EMPTY_KEY
from tests.conftest import (
    auth_headers,
    create_budget_line,
    create_card,
    create_card_type,
    create_cost_line,
    create_invoice,
    create_relation,
    create_relation_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
    create_wbs,
)

URL = "/api/v1/reports/ppm/initiative-scope"
BUILD = "/api/v1/reports/ppm/build-cost"
START = 10
CUR = current_fiscal_year(START)


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", permissions={"*": True})
    await create_role(db, key="viewer", label="Viewer", permissions={**VIEWER_PERMISSIONS})
    await create_role(
        db, key="noppm", label="No PPM", permissions={**VIEWER_PERMISSIONS, "ppm.view": False}
    )
    await create_card_type(db, key="Initiative", label="Initiative")
    await create_card_type(db, key="Provider", label="Provider")
    await create_card_type(db, key="Organization", label="Organization")
    return {
        "admin": await create_user(db, email="admin@test.com", role="admin"),
        "viewer": await create_user(db, email="viewer@test.com", role="viewer"),
        "noppm": await create_user(db, email="noppm@test.com", role="noppm"),
    }


class TestInitiativeScope:
    async def test_scope_requires_ppm_view(self, client, env):
        resp = await client.get(URL, headers=auth_headers(env["noppm"]))
        assert resp.status_code == 403

    async def test_scope_lists_initiatives_without_cost_access(self, client, db, env):
        await create_card(db, card_type="Initiative", name="Alpha")
        await create_card(db, card_type="Initiative", name="Beta")
        await create_card(db, card_type="Provider", name="Vendor")
        resp = await client.get(URL, headers=auth_headers(env["viewer"]))
        assert resp.status_code == 200
        data = resp.json()
        assert [i["name"] for i in data["items"]] == ["Alpha", "Beta"]
        assert data["total"] == 2

    async def test_scope_omits_hidden_and_archived(self, client, db, env):
        viewer = env["viewer"]
        await create_stakeholder_role_def(
            db, card_type_key="Initiative", key="watcher", permissions={"card.view": True}
        )
        hidden = await create_card(db, card_type="Initiative", name="Secret")
        archived = await create_card(db, card_type="Initiative", name="Gone", status="ARCHIVED")
        child = await create_card(db, card_type="Initiative", name="Child", parent_id=hidden.id)
        for card in (child, archived):
            db.add(Stakeholder(card_id=card.id, user_id=viewer.id, role="watcher"))
        ct = (await db.execute(select(CardType).where(CardType.key == "Initiative"))).scalar_one()
        ct.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()

        resp = await client.get(URL, headers=auth_headers(viewer))
        assert resp.status_code == 200
        for card in (hidden, archived):
            assert str(card.id) not in resp.text
            assert card.name not in resp.text
        items = {i["name"]: i for i in resp.json()["items"]}
        assert set(items) == {"Child"}
        assert items["Child"]["parent_id"] is None

    async def test_scope_rejects_another_type(self, client, env):
        resp = await client.get(f"{URL}?type=Application", headers=auth_headers(env["admin"]))
        assert resp.status_code == 422

    async def test_scope_pages_and_searches(self, client, db, env):
        await create_card(db, card_type="Initiative", name="Alpha")
        await create_card(db, card_type="Initiative", name="Beta")
        headers = auth_headers(env["admin"])
        paged = (await client.get(f"{URL}?page_size=1", headers=headers)).json()
        assert len(paged["items"]) == 1
        assert paged["total"] == 2
        second = (await client.get(f"{URL}?page=2&page_size=1", headers=headers)).json()
        assert [i["name"] for i in second["items"]] == ["Beta"]
        found = (await client.get(f"{URL}?search=Alp", headers=headers)).json()
        assert [i["name"] for i in found["items"]] == ["Alpha"]

    async def test_scope_pages_by_whole_pages(self, client, db, env):
        for name in ("Alpha", "Beta", "Gamma"):
            await create_card(db, card_type="Initiative", name=name)
        headers = auth_headers(env["admin"])
        third = (await client.get(f"{URL}?page=2&page_size=2", headers=headers)).json()
        assert [i["name"] for i in third["items"]] == ["Gamma"]
        assert third["total"] == 3

    async def test_scope_orders_by_lowercase_name_then_search_rank(self, client, db, env):
        for name in ("ab", "a_", "Banana", "apple"):
            await create_card(db, card_type="Initiative", name=name)
        headers = auth_headers(env["admin"])
        listed = (await client.get(URL, headers=headers)).json()
        assert [i["name"] for i in listed["items"]] == ["a_", "ab", "apple", "Banana"]
        for name in ("Abra", "Brazil"):
            await create_card(db, card_type="Initiative", name=name)
        ranked = (await client.get(f"{URL}?search=bra", headers=headers)).json()
        assert [i["name"] for i in ranked["items"]] == ["Brazil", "Abra"]

    async def test_scope_search_ignores_descriptions_and_matches_aliases(self, client, db, env):
        await create_card(
            db, card_type="Initiative", name="Alpha", description="mentions zebra", alias="stripe"
        )
        headers = auth_headers(env["admin"])
        by_text = (await client.get(f"{URL}?search=zebra", headers=headers)).json()
        assert by_text["items"] == [] and by_text["total"] == 0
        by_alias = (await client.get(f"{URL}?search=stripe", headers=headers)).json()
        assert [i["name"] for i in by_alias["items"]] == ["Alpha"]

    async def test_scope_returns_alias_and_the_visible_parent(self, client, db, env):
        parent = await create_card(db, card_type="Initiative", name="Programme")
        child = await create_card(
            db, card_type="Initiative", name="Project", parent_id=parent.id, alias="PRJ"
        )
        items = (await client.get(URL, headers=auth_headers(env["admin"]))).json()["items"]
        by_name = {i["name"]: i for i in items}
        assert by_name["Project"]["parent_id"] == str(parent.id)
        assert by_name["Project"]["alias"] == "PRJ"
        assert by_name["Project"]["id"] == str(child.id)
        assert by_name["Programme"]["parent_id"] is None

    async def test_scope_module_read_needs_no_inventory_view(self, client, db, env):
        await create_role(db, key="ppmonly", permissions={"ppm.view": True})
        user = await create_user(db, email="ppmonly@test.com", role="ppmonly")
        await create_card(db, card_type="Initiative", name="Alpha")
        resp = await client.get(URL, headers=auth_headers(user))
        assert [i["name"] for i in resp.json()["items"]] == ["Alpha"]


def mid(year: int) -> date:
    """A date inside fiscal year ``year`` for a start month of October."""
    return date(year, 3, 15)


async def _configure(db, *, providers: bool) -> None:
    settings: dict = {"fiscalYearStart": START}
    if providers:
        settings["pml.financial_fields.cost_item"] = {
            "fields": [],
            "visible_columns": [],
            "provider_source": {"budget_field_key": "origin", "allow_child_selection": True},
        }
    await db.merge(AppSettings(id="default", general_settings=settings))
    await db.flush()


@pytest.fixture
async def bc(db, env):
    await _configure(db, providers=False)
    return env


@pytest.fixture
async def prov(db, env):
    await _configure(db, providers=True)
    ptype = (await db.execute(select(CardType).where(CardType.key == "Provider"))).scalar_one()
    ptype.has_hierarchy = True
    x = await create_card(db, card_type="Provider", name="Prov X")
    c = await create_card(db, card_type="Provider", name="Prov C", parent_id=x.id)
    y = await create_card(db, card_type="Provider", name="Prov Y")
    await create_relation_type(
        db,
        key="relProviderToInitiative",
        source_type_key="Provider",
        target_type_key="Initiative",
    )
    return {**env, "X": x, "C": c, "Y": y}


async def _link(db, provider, initiative):
    return await create_relation(
        db, type_key="relProviderToInitiative", source_id=provider.id, target_id=initiative.id
    )


async def _budget(db, initiative, provider=None, *, year=CUR, amount=100, category="capex"):
    values = {"origin": str(provider.id)} if provider is not None else {}
    return await create_budget_line(
        db,
        initiative_id=initiative.id,
        fiscal_year=year,
        amount=amount,
        category=category,
        field_values=values,
    )


async def _cost(db, initiative, budget=None, *, actual=10, when=None, child=None, **kw):
    return await create_cost_line(
        db,
        initiative_id=initiative.id,
        budget_line_id=budget.id if budget else None,
        provider_child_id=child.id if child else None,
        actual=actual,
        date=mid(CUR) if when is None else when,
        **kw,
    )


async def _get(client, user, **params):
    return await client.get(BUILD, params=params, headers=auth_headers(user))


def _grant(db, user, card, role="watcher"):
    db.add(Stakeholder(card_id=card.id, user_id=user.id, role=role))


async def _watcher_role(db, key="watcher", permissions=None):
    await create_stakeholder_role_def(
        db,
        card_type_key="Initiative",
        key=key,
        permissions=permissions or {"card.view": True, "card.view_costs": True},
    )
    PermissionService.invalidate_type_permission_cache()


def _kinds(data):
    return sorted(r["kind"] for r in data["rows"])


def _filters(**relation_filters):
    return json.dumps({"Initiative": {"relationFilters": relation_filters}})


class TestBuildCost:
    async def test_requires_ppm_view(self, client, bc):
        assert (await _get(client, bc["noppm"])).status_code == 403

    async def test_does_not_require_costs_view(self, client, db, bc):
        await _watcher_role(db)
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        beta = await create_card(db, card_type="Initiative", name="Beta")
        await _budget(db, alpha)
        await _budget(db, beta)
        _grant(db, bc["viewer"], alpha)
        await db.flush()
        resp = await _get(client, bc["viewer"])
        assert resp.status_code == 200
        data = resp.json()
        assert {r["initiative_id"] for r in data["rows"]} == {str(alpha.id)}
        assert [i["name"] for i in data["initiatives"]] == ["Alpha"]
        assert str(beta.id) not in resp.text
        assert "Beta" not in resp.text

    async def test_without_cost_access_the_payload_is_empty(self, client, db, bc):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, alpha)
        resp = await _get(client, bc["viewer"])
        assert resp.status_code == 200
        assert resp.json()["rows"] == []
        assert resp.json()["initiatives"] == []

    async def test_hidden_and_archived_initiatives_are_absent(self, client, db, bc):
        viewer = bc["viewer"]
        await _watcher_role(db)
        await _watcher_role(db, key="coster", permissions={"card.view_costs": True})
        shown = await create_card(db, card_type="Initiative", name="Shown")
        hidden = await create_card(db, card_type="Initiative", name="Secret")
        archived = await create_card(db, card_type="Initiative", name="Gone", status="ARCHIVED")
        for card, role in ((shown, "watcher"), (hidden, "coster"), (archived, "watcher")):
            await _budget(db, card)
            _grant(db, viewer, card, role)
        ct = (await db.execute(select(CardType).where(CardType.key == "Initiative"))).scalar_one()
        ct.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        resp = await _get(client, viewer)
        assert resp.status_code == 200
        assert [i["name"] for i in resp.json()["initiatives"]] == ["Shown"]
        for card in (hidden, archived):
            assert str(card.id) not in resp.text
            assert card.name not in resp.text

    async def test_rows_follow_the_fiscal_year(self, client, db, bc):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, alpha, amount=100)
        first = await _cost(db, alpha, actual=10, when=date(CUR - 1, 10, 1), category="opex")
        await _cost(db, alpha, actual=5, when=date(CUR - 1, 9, 30))
        await create_invoice(
            db,
            initiative_id=alpha.id,
            cost_item_id=first.id,
            invoice_date=date(CUR, 9, 30),
            amount=4,
        )
        data = (await _get(client, bc["admin"])).json()
        assert data["fiscal_year"] == CUR
        assert data["current_fiscal_year"] == CUR
        assert data["fiscal_year_start"] == START
        assert _kinds(data) == ["budget", "cost", "invoice"]
        by_kind = {r["kind"]: r for r in data["rows"]}
        assert by_kind["cost"]["amount"] == 10
        assert by_kind["invoice"]["amount"] == 4
        assert by_kind["invoice"]["category"] == "opex"
        assert {CUR - 1, CUR} <= set(data["years"])

    async def test_invoice_counts_in_its_own_year_whatever_its_cost_line(self, client, db, bc):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        cost = await _cost(db, alpha, when=mid(CUR - 1))
        await create_invoice(
            db, initiative_id=alpha.id, cost_item_id=cost.id, invoice_date=mid(CUR), amount=3
        )
        data = (await _get(client, bc["admin"])).json()
        assert _kinds(data) == ["invoice"]
        assert data["rows"][0]["fiscal_year"] == CUR

    async def test_invoice_of_the_year_on_an_undated_cost_line(self, client, db, bc):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        cost = await create_cost_line(db, initiative_id=alpha.id, actual=9, date=None)
        await create_invoice(
            db, initiative_id=alpha.id, cost_item_id=cost.id, invoice_date=mid(CUR), amount=3
        )
        data = (await _get(client, bc["admin"])).json()
        assert _kinds(data) == ["invoice"]
        assert data["initiatives"][0]["undated_cost"] == 9

    async def test_orphan_invoice_is_discarded(self, client, db, bc):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await _cost(db, alpha, actual=10)
        await create_invoice(
            db,
            initiative_id=alpha.id,
            cost_item_id=uuid.uuid4(),
            invoice_date=mid(CUR),
            amount=50,
        )
        data = (await _get(client, bc["admin"])).json()
        assert _kinds(data) == ["cost"]
        assert data["total"] == 1
        assert data["initiatives"][0]["lifetime_cost"] == 10

    async def test_undated_cost_is_a_total_not_a_row(self, client, db, bc):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await create_cost_line(db, initiative_id=alpha.id, actual=7, date=None)
        data = (await _get(client, bc["admin"])).json()
        assert data["rows"] == []
        item = data["initiatives"][0]
        assert item["undated_cost"] == 7
        assert item["lifetime_cost"] == 7

    async def test_years_and_forecast(self, client, db, bc):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        for year in (CUR - 7, CUR - 3, CUR, CUR + 1):
            await _budget(db, alpha, year=year)
        await _cost(db, alpha, when=mid(CUR + 1))
        data = (await _get(client, bc["admin"])).json()
        assert data["years"] == [CUR - 3, CUR, CUR + 1]
        forecast = (await _get(client, bc["admin"], fiscal_year=CUR + 1)).json()
        assert _kinds(forecast) == ["budget"]
        assert forecast["rows"][0]["fiscal_year"] == CUR + 1

    @pytest.mark.parametrize("offset", [-6, 2])
    async def test_fiscal_year_outside_the_window_is_422(self, client, bc, offset):
        resp = await _get(client, bc["admin"], fiscal_year=CUR + offset)
        assert resp.status_code == 422

    async def test_parent_counts_its_own_lines_only(self, client, db, bc):
        parent = await create_card(db, card_type="Initiative", name="Programme")
        child = await create_card(db, card_type="Initiative", name="Project", parent_id=parent.id)
        await _budget(db, child)
        data = (await _get(client, bc["admin"])).json()
        assert [i["name"] for i in data["initiatives"]] == ["Project"]
        assert {r["initiative_id"] for r in data["rows"]} == {str(child.id)}

    async def test_lifetime_map(self, client, db, bc):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        beta = await create_card(db, card_type="Initiative", name="Beta")
        for offset, (amount, actual) in zip((-2, -1, 0), ((10, 1), (20, 2), (30, 3))):
            await _budget(db, alpha, year=CUR + offset, amount=amount)
            await _cost(db, alpha, actual=actual, when=mid(CUR + offset))
        await _budget(db, beta)
        await create_wbs(db, initiative_id=alpha.id, completion=40)
        items = {i["name"]: i for i in (await _get(client, bc["admin"])).json()["initiatives"]}
        assert items["Alpha"]["lifetime_budget"] == 60
        assert items["Alpha"]["lifetime_cost"] == 6
        assert items["Alpha"]["completion"] == 40
        assert items["Beta"]["completion"] is None
        assert items["Beta"]["undated_cost"] == 0
        assert items["Alpha"]["id"] == str(alpha.id)

    async def test_initiatives_are_listed_by_name(self, client, db, bc):
        names = ["Foxtrot", "Echo", "Delta", "Charlie", "Bravo", "Alpha"]
        for name in names:
            await _budget(db, await create_card(db, card_type="Initiative", name=name))
        data = (await _get(client, bc["admin"])).json()
        assert [i["name"] for i in data["initiatives"]] == sorted(names)

    async def test_initiatives_only_on_the_first_page(self, client, db, bc):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, alpha)
        first = (await _get(client, bc["admin"])).json()
        second = (await _get(client, bc["admin"], page=2)).json()
        assert first["initiatives"] is not None
        assert second["initiatives"] is None
        assert second["rows"] == []

    async def test_field_filter_selects_initiatives(self, client, db, bc):
        ct = (await db.execute(select(CardType).where(CardType.key == "Initiative"))).scalar_one()
        ct.fields_schema = [
            {
                "section": "Info",
                "fields": [
                    {
                        "key": "phase",
                        "label": "Phase",
                        "type": "single_select",
                        "options": [{"key": "a", "label": "A"}, {"key": "b", "label": "B"}],
                    }
                ],
            }
        ]
        alpha = await create_card(
            db, card_type="Initiative", name="Alpha", attributes={"phase": "a"}
        )
        beta = await create_card(db, card_type="Initiative", name="Beta", attributes={"phase": "b"})
        await _budget(db, alpha)
        await _budget(db, beta)
        filters = json.dumps({"Initiative": {"attrFilters": {"phase": ["a"]}}})
        data = (await _get(client, bc["admin"], card_filters=filters)).json()
        assert [i["name"] for i in data["initiatives"]] == ["Alpha"]
        assert {r["initiative_id"] for r in data["rows"]} == {str(alpha.id)}

    async def test_non_facet_attribute_filter_is_ignored(self, client, db, bc):
        ct = (await db.execute(select(CardType).where(CardType.key == "Initiative"))).scalar_one()
        ct.fields_schema = [
            {"section": "Info", "fields": [{"key": "due", "label": "Due", "type": "date"}]}
        ]
        for name in ("Alpha", "Beta"):
            card = await create_card(
                db, card_type="Initiative", name=name, attributes={"due": "2030-01-01"}
            )
            await _budget(db, card)
        filters = json.dumps({"Initiative": {"attrFilters": {"due": ["2031-01-01"]}}})
        data = (await _get(client, bc["admin"], card_filters=filters)).json()
        assert len(data["initiatives"]) == 2

    async def test_malformed_card_filters_is_400(self, client, bc):
        assert (await _get(client, bc["admin"], card_filters="{nope")).status_code == 400

    async def test_unknown_relation_key_and_group_by_are_ignored(self, client, db, bc):
        for name in ("Alpha", "Beta"):
            card = await create_card(db, card_type="Initiative", name=name)
            await _budget(db, card)
        filters = _filters(relGone=[str(uuid.uuid4())])
        resp = await _get(client, bc["admin"], card_filters=filters, group_by="NoSuchType")
        assert resp.status_code == 200
        items = resp.json()["initiatives"]
        assert len(items) == 2
        assert all(i["group_id"] is None for i in items)

    async def _narrowing_world(self, db, prov):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        gamma = await create_card(db, card_type="Initiative", name="Gamma")
        delta = await create_card(db, card_type="Initiative", name="Delta")
        bx = await _budget(db, alpha, prov["X"], amount=100)
        by = await _budget(db, alpha, prov["Y"], amount=50)
        await _budget(db, gamma, prov["Y"])
        await _budget(db, delta, prov["Y"])
        c1 = await _cost(db, alpha, bx, actual=10)
        c2 = await _cost(db, alpha, bx, actual=20, child=prov["C"])
        c3 = await _cost(db, alpha, by, actual=30)
        i1 = await create_invoice(
            db, initiative_id=alpha.id, cost_item_id=c2.id, invoice_date=mid(CUR), amount=5
        )
        await create_invoice(
            db,
            initiative_id=alpha.id,
            cost_item_id=c3.id,
            invoice_date=mid(CUR),
            amount=7,
            invoice_id="INV-2",
        )
        for provider in (prov["X"], prov["Y"]):
            await _link(db, provider, alpha)
        await _link(db, prov["Y"], gamma)
        await _link(db, prov["Y"], delta)
        return {str(bx.id), str(c1.id), str(c2.id), str(i1.id)}

    @pytest.mark.parametrize(
        "key", ["Provider", "relProviderToInitiative", "relProviderToInitiative__in"]
    )
    async def test_parent_provider_narrows_the_lines(self, client, db, prov, key):
        expected = await self._narrowing_world(db, prov)
        filters = _filters(**{key: [str(prov["X"].id)]})
        data = (await _get(client, prov["admin"], card_filters=filters)).json()
        assert [i["name"] for i in data["initiatives"]] == ["Alpha"]
        assert {r["id"] for r in data["rows"]} == expected
        assert data["narrowed_by_child_provider"] is False

    async def test_empty_option_and_sub_cards_do_not_change_which_lines_count(
        self, client, db, prov
    ):
        expected = await self._narrowing_world(db, prov)
        filters = json.dumps(
            {
                "Initiative": {
                    "relationFilters": {"Provider": [EMPTY_KEY, str(prov["X"].id)]},
                    "includeDescendants": True,
                }
            }
        )
        data = (await _get(client, prov["admin"], card_filters=filters)).json()
        assert {r["id"] for r in data["rows"]} == expected
        assert [i["name"] for i in data["initiatives"]] == ["Alpha"]
        assert data["narrowed_by_child_provider"] is False

    async def test_empty_option_alone_keeps_every_line_of_the_selected_initiatives(
        self, client, db, prov
    ):
        await self._narrowing_world(db, prov)
        loner = await create_card(db, card_type="Initiative", name="Loner")
        lb = await _budget(db, loner, prov["Y"])
        lc = await _cost(db, loner, lb)
        data = (
            await _get(client, prov["admin"], card_filters=_filters(Provider=[EMPTY_KEY]))
        ).json()
        assert {r["id"] for r in data["rows"]} == {str(lb.id), str(lc.id)}
        assert data["narrowed_by_child_provider"] is False

    async def test_child_provider_keeps_only_its_cost_lines(self, client, db, prov):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        bx = await _budget(db, alpha, prov["X"])
        await _cost(db, alpha, bx, actual=10)
        c2 = await _cost(db, alpha, bx, actual=20, child=prov["C"])
        i1 = await create_invoice(
            db, initiative_id=alpha.id, cost_item_id=c2.id, invoice_date=mid(CUR), amount=5
        )
        await _link(db, prov["C"], alpha)
        filters = _filters(Provider=[str(prov["C"].id)])
        data = (await _get(client, prov["admin"], card_filters=filters)).json()
        assert {r["id"] for r in data["rows"]} == {str(c2.id), str(i1.id)}
        assert data["narrowed_by_child_provider"] is True

    async def test_provider_with_a_parent_that_holds_budget_keeps_its_budget_lines(
        self, client, db, prov
    ):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        z = await create_card(db, card_type="Provider", name="Prov Z", parent_id=prov["X"].id)
        bz = await _budget(db, alpha, z)
        await _link(db, z, alpha)
        filters = _filters(Provider=[str(z.id)])
        data = (await _get(client, prov["admin"], card_filters=filters)).json()
        assert [r["id"] for r in data["rows"]] == [str(bz.id)]
        assert data["narrowed_by_child_provider"] is False

    async def test_a_picked_card_that_is_no_provider_names_no_provider(self, client, db, prov):
        loner = await create_card(db, card_type="Initiative", name="Loner")
        budget = await _budget(db, loner, prov["Y"])
        other = await create_card(db, card_type="Organization", name="Org")
        filters = _filters(Provider=[EMPTY_KEY, str(other.id)])
        data = (await _get(client, prov["admin"], card_filters=filters)).json()
        assert [r["id"] for r in data["rows"]] == [str(budget.id)]

    async def test_a_provider_the_caller_cannot_read_narrows_nothing(self, client, db, prov):
        viewer = prov["viewer"]
        loner = await create_card(db, card_type="Initiative", name="Loner")
        budget = await _budget(db, loner, prov["Y"])
        cost = await _cost(db, loner, budget)
        await _watcher_role(db)
        _grant(db, viewer, loner)
        ptype = (await db.execute(select(CardType).where(CardType.key == "Provider"))).scalar_one()
        ptype.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        filters = _filters(Provider=[EMPTY_KEY, str(prov["X"].id)])
        data = (await _get(client, viewer, card_filters=filters)).json()
        assert {r["id"] for r in data["rows"]} == {str(budget.id), str(cost.id)}

    async def test_providers_are_read_in_module_mode_without_inventory_view(self, client, db, prov):
        await create_role(db, key="ppmonly", permissions={"ppm.view": True})
        user = await create_user(db, email="ppmonly@test.com", role="ppmonly")
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        bx = await _budget(db, alpha, prov["X"], amount=100)
        await _budget(db, alpha, prov["Y"], amount=50)
        await _link(db, prov["X"], alpha)
        await _watcher_role(db)
        _grant(db, user, alpha)
        filters = _filters(Provider=[str(prov["X"].id)])
        data = (await _get(client, user, card_filters=filters)).json()
        assert [r["id"] for r in data["rows"]] == [str(bx.id)]

    async def test_unreadable_provider_is_unspecified(self, client, db, prov):
        viewer = prov["viewer"]
        await _watcher_role(db)
        await create_stakeholder_role_def(
            db, card_type_key="Provider", key="seer", permissions={"card.view": True}
        )
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        bx = await _budget(db, alpha, prov["X"])
        await _cost(db, alpha, bx)
        await _cost(db, alpha, bx, child=prov["C"])
        _grant(db, viewer, alpha)
        db.add(Stakeholder(card_id=prov["C"].id, user_id=viewer.id, role="seer"))
        ptype = (await db.execute(select(CardType).where(CardType.key == "Provider"))).scalar_one()
        ptype.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        resp = await _get(client, viewer)
        assert resp.status_code == 200
        assert len(resp.json()["rows"]) == 3
        for row in resp.json()["rows"]:
            assert row["provider_id"] is None
            assert row["parent_provider_id"] is None
        for card in (prov["X"], prov["C"]):
            assert str(card.id) not in resp.text
            assert card.name not in resp.text

    async def test_deleted_provider_is_unspecified(self, client, db, prov):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        gone = await create_budget_line(
            db,
            initiative_id=alpha.id,
            fiscal_year=CUR,
            amount=80,
            field_values={"origin": str(uuid.uuid4())},
        )
        await _cost(db, alpha, gone, actual=12)
        data = (await _get(client, prov["admin"])).json()
        assert sorted(r["amount"] for r in data["rows"]) == [12, 80]
        for row in data["rows"]:
            assert row["provider_id"] is None
            assert row["parent_provider_id"] is None

    async def test_no_provider_source_means_unspecified(self, client, db, bc):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        px = await create_card(db, card_type="Provider", name="Prov X")
        budget = await _budget(db, alpha, px)
        await _cost(db, alpha, budget)
        data = (await _get(client, bc["admin"])).json()
        assert len(data["rows"]) == 2
        for row in data["rows"]:
            assert row["provider_id"] is None
            assert row["parent_provider_id"] is None

    async def test_provider_names_reach_the_rows(self, client, db, prov):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        bx = await _budget(db, alpha, prov["X"])
        await _cost(db, alpha, bx, child=prov["C"])
        rows = {r["kind"]: r for r in (await _get(client, prov["admin"])).json()["rows"]}
        assert rows["budget"]["provider_name"] == "Prov X"
        assert rows["cost"]["parent_provider_name"] == "Prov X"
        assert rows["cost"]["provider_id"] == str(prov["C"].id)
        assert rows["cost"]["provider_name"] == "Prov C"

    async def test_group_by_and_hidden_group_card(self, client, db, bc):
        viewer = bc["viewer"]
        await _watcher_role(db)
        await create_card_type(db, key="Capability", label="Capability")
        await create_stakeholder_role_def(
            db, card_type_key="Capability", key="seer", permissions={"card.view": True}
        )
        await create_relation_type(
            db, key="relCapToInit", source_type_key="Capability", target_type_key="Initiative"
        )
        shown = await create_card(db, card_type="Capability", name="Cap Shown")
        secret = await create_card(db, card_type="Capability", name="Cap Secret")
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        beta = await create_card(db, card_type="Initiative", name="Beta")
        for init, cap in ((alpha, shown), (beta, secret)):
            await _budget(db, init)
            await create_relation(db, type_key="relCapToInit", source_id=cap.id, target_id=init.id)
            _grant(db, viewer, init)
        db.add(Stakeholder(card_id=shown.id, user_id=viewer.id, role="seer"))
        await db.flush()
        by_admin = (await _get(client, bc["admin"], group_by="Capability")).json()
        admin_items = {i["name"]: i for i in by_admin["initiatives"]}
        assert admin_items["Alpha"]["group_id"] == str(shown.id)
        assert admin_items["Alpha"]["group_name"] == "Cap Shown"
        assert admin_items["Beta"]["group_id"] == str(secret.id)
        ct = (await db.execute(select(CardType).where(CardType.key == "Capability"))).scalar_one()
        ct.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        resp = await _get(client, viewer, group_by="Capability")
        items = {i["name"]: i for i in resp.json()["initiatives"]}
        assert items["Alpha"]["group_name"] == "Cap Shown"
        assert items["Beta"]["group_id"] is None
        assert "Cap Secret" not in resp.text

    async def test_pages_are_disjoint_and_total_is_stable(self, client, db, bc):
        for name in ("Alpha", "Beta", "Gamma"):
            card = await create_card(db, card_type="Initiative", name=name)
            budget = await _budget(db, card)
            await _cost(db, card, budget)
        full = (await _get(client, bc["admin"])).json()
        assert full["total"] == 6
        seen: list[str] = []
        for page in (1, 2, 3, 4):
            part = (await _get(client, bc["admin"], page=page, page_size=2)).json()
            assert part["total"] == 6
            seen += [r["id"] for r in part["rows"]]
        assert len(seen) == len(set(seen)) == 6
        assert set(seen) == {r["id"] for r in full["rows"]}

    async def test_page_size_over_10000_is_422(self, client, bc):
        assert (await _get(client, bc["admin"], page_size=10001)).status_code == 422


async def _relation_attributes(db, schema):
    rt = (
        await db.execute(select(RelationType).where(RelationType.key == "relProviderToInitiative"))
    ).scalar_one()
    rt.attributes_schema = schema
    await db.flush()


COST_AND_TIER = [
    {"key": "cost", "type": "cost", "label": "Cost"},
    {
        "key": "tier",
        "type": "single_select",
        "label": "Tier",
        "options": [{"key": "gold", "label": "Gold"}, {"key": "silver", "label": "Silver"}],
    },
]


def _rel_filter(composite, values):
    return json.dumps({"Initiative": {"relSubtypeFilters": {composite: values}}})


class TestRelationAttributeFilters:
    async def _world(self, db, prov):
        await _relation_attributes(db, COST_AND_TIER)
        await _watcher_role(db)
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, alpha)
        await create_relation(
            db,
            type_key="relProviderToInitiative",
            source_id=prov["X"].id,
            target_id=alpha.id,
            attributes={"cost": 4242, "tier": "gold"},
        )
        _grant(db, prov["viewer"], alpha)
        await db.flush()

    async def test_cost_attribute_filter_is_no_oracle(self, client, db, prov):
        await self._world(db, prov)
        names = []
        for value in ("4242", "4241"):
            filters = _rel_filter("relProviderToInitiative::cost", [value])
            resp = await _get(client, prov["viewer"], card_filters=filters)
            assert resp.status_code == 200
            names.append([i["name"] for i in resp.json()["initiatives"]])
        assert names == [["Alpha"], ["Alpha"]]

    async def test_facet_relation_attribute_still_filters(self, client, db, prov):
        await self._world(db, prov)
        found = {}
        for value in ("gold", "silver"):
            filters = _rel_filter("relProviderToInitiative::tier", [value])
            resp = await _get(client, prov["viewer"], card_filters=filters)
            found[value] = [i["name"] for i in resp.json()["initiatives"]]
        assert found == {"gold": ["Alpha"], "silver": []}


class TestRobustInput:
    async def test_nul_in_group_by_is_422(self, client, db, bc):
        card = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, card)
        resp = await _get(client, bc["admin"], group_by="Cap" + chr(0))
        assert resp.status_code == 422

    async def test_nul_in_a_relation_filter_key_is_ignored(self, client, db, bc):
        card = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, card)
        filters = _filters(**{"Prov\u0000ider": ["x"]})
        resp = await _get(client, bc["admin"], card_filters=filters)
        assert resp.status_code == 200
        assert len(resp.json()["initiatives"]) == 1

    async def test_page_is_bounded(self, client, bc):
        headers = auth_headers(bc["admin"])
        for url in (BUILD, URL, "/api/v1/reports/cost-scope?type=Application"):
            sep = "&" if "?" in url else "?"
            assert (await client.get(f"{url}{sep}page=1000001", headers=headers)).status_code == 422
        for url in (BUILD, URL, "/api/v1/reports/cost-scope?type=Application"):
            sep = "&" if "?" in url else "?"
            ok = await client.get(f"{url}{sep}page=1000000&page_size=10000", headers=headers)
            assert ok.status_code == 200

    async def test_served_year_is_always_offered(self, client, db, bc):
        card = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, card, year=CUR)
        data = (await _get(client, bc["admin"], fiscal_year=CUR - 3)).json()
        assert data["fiscal_year"] == CUR - 3
        assert data["rows"] == []
        assert CUR - 3 in data["years"]

    async def test_initiative_whose_lines_are_all_narrowed_away_stays_listed(
        self, client, db, prov
    ):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, alpha, prov["Y"], amount=50)
        await _link(db, prov["X"], alpha)
        filters = _filters(Provider=[str(prov["X"].id)])
        data = (await _get(client, prov["admin"], card_filters=filters)).json()
        assert data["rows"] == []
        assert [
            (i["name"], i["lifetime_budget"], i["lifetime_cost"]) for i in data["initiatives"]
        ] == [("Alpha", 0, 0)]

    async def test_negative_cost_line_passes_through(self, client, db, bc):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await _cost(db, alpha, actual=-12.5)
        data = (await _get(client, bc["admin"])).json()
        assert [r["amount"] for r in data["rows"]] == [-12.5]
        assert data["initiatives"][0]["lifetime_cost"] == -12.5


class TestRelationSchemasLoadedOnDemand:
    async def test_loader_runs_only_with_relation_filters(self, client, db, bc, monkeypatch):
        from app.api.v1 import ppm_reports

        calls = []
        real = ppm_reports.relation_attribute_schemas

        async def counting(session):
            calls.append(1)
            return await real(session)

        monkeypatch.setattr(ppm_reports, "relation_attribute_schemas", counting)
        await _get(client, bc["admin"], card_filters=_filters(Provider=[str(uuid.uuid4())]))
        assert calls == []
        await _get(
            client,
            bc["admin"],
            card_filters=_rel_filter("relProviderToInitiative::tier", ["gold"]),
        )
        assert calls == [1]


async def _pml_sections(db, **sections) -> None:
    row = await db.get(AppSettings, "default")
    settings = dict(row.general_settings)
    settings.update({f"pml.financial_fields.{name}": cfg for name, cfg in sections.items()})
    row.general_settings = settings
    await db.flush()


_TIER_FIELD = {
    "key": "tier",
    "label": "Tier",
    "kind": "select",
    "options": [{"id": "gold", "label": "Gold"}, {"id": "tin", "label": "Tin"}],
}
_PHASE_FIELD = {
    "key": "phase",
    "label": "Phase",
    "kind": "select",
    "options": [{"id": "run", "label": "Run"}],
}


async def _initiative_type(db, *, subtypes=None):
    ct = (await db.execute(select(CardType).where(CardType.key == "Initiative"))).scalar_one()
    ct.fields_schema = [
        {
            "section": "Info",
            "fields": [
                {
                    "key": "area",
                    "type": "single_select",
                    "label": "Area",
                    "options": [
                        {"key": "north", "label": "North"},
                        {"key": "south", "label": "South", "hidden": True},
                    ],
                }
            ],
        }
    ]
    ct.subtypes = subtypes or []
    await db.flush()


class TestBuildCostRadar:
    async def test_radar_catalogue_on_page_one_only(self, client, db, bc):
        await _initiative_type(db)
        await _pml_sections(db, budget={"fields": [_TIER_FIELD]})
        alpha = await create_card(db, card_type="Initiative", name="Alpha", attributes={})
        await _budget(db, alpha)
        await _budget(db, alpha)
        first = (await _get(client, bc["admin"], page_size=1)).json()
        radar = first["radar"]
        assert [f["key"] for f in radar["spoke_fields"]] == ["initiative:area"]
        assert [f["key"] for f in radar["series_fields"]] == ["category", "budget:tier"]
        assert [o["id"] for o in radar["spoke_fields"][0]["options"]] == ["north", "south"]
        assert [o["active"] for o in radar["spoke_fields"][0]["options"]] == [True, False]
        second = (await _get(client, bc["admin"], page_size=1, page=2)).json()
        assert second["radar"] is None
        assert second["initiatives"] is None
        assert all("fields" in row for row in second["rows"])

    async def test_initiative_fields_and_hidden_subtype_field_is_none(self, client, db, bc):
        await _initiative_type(
            db, subtypes=[{"key": "prog", "label": "P", "hidden_fields": ["area"]}]
        )
        plain = await create_card(
            db, card_type="Initiative", name="Plain", attributes={"area": "north"}
        )
        hidden = await create_card(
            db, card_type="Initiative", name="Hid", subtype="prog", attributes={"area": "north"}
        )
        stale = await create_card(
            db, card_type="Initiative", name="Stale", attributes={"area": "gone"}
        )
        retired = await create_card(
            db, card_type="Initiative", name="Retired", attributes={"area": "south"}
        )
        for card in (plain, hidden, stale, retired):
            await _budget(db, card)
        items = {i["name"]: i for i in (await _get(client, bc["admin"])).json()["initiatives"]}
        assert items["Retired"]["fields"] == {"initiative:area": "south"}
        assert items["Plain"]["fields"] == {"initiative:area": "north"}
        assert items["Hid"]["fields"] == {"initiative:area": None}
        assert items["Stale"]["fields"] == {"initiative:area": None}

    async def test_organization_first_by_group_map_order_counted_once(self, client, db, bc):
        for key, order in (("relOrgFirst", 1), ("relOrgSecond", 2)):
            await create_relation_type(
                db,
                key=key,
                source_type_key="Organization",
                target_type_key="Initiative",
                sort_order=order,
            )
        low = await create_card(db, card_type="Organization", name="Org Low")
        high = await create_card(db, card_type="Organization", name="Org High")
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, alpha)
        for key, org in (("relOrgSecond", high), ("relOrgFirst", low)):
            await create_relation(db, type_key=key, source_id=org.id, target_id=alpha.id)
        data = (await _get(client, bc["admin"])).json()
        assert [f["key"] for f in data["radar"]["spoke_fields"]] == ["organization"]
        assert [(i["organization_id"], i["organization_name"]) for i in data["initiatives"]] == [
            (str(low.id), "Org Low")
        ]

    async def test_hidden_organization_is_none_no_id_or_name(self, client, db, bc):
        viewer = bc["viewer"]
        await _watcher_role(db)
        await create_relation_type(
            db, key="relOrgToInit", source_type_key="Organization", target_type_key="Initiative"
        )
        secret = await create_card(db, card_type="Organization", name="Org Secret")
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, alpha)
        await create_relation(db, type_key="relOrgToInit", source_id=secret.id, target_id=alpha.id)
        _grant(db, viewer, alpha)
        ct = (await db.execute(select(CardType).where(CardType.key == "Organization"))).scalar_one()
        ct.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        resp = await _get(client, viewer)
        assert "organization" not in [f["key"] for f in resp.json()["radar"]["spoke_fields"]]
        item = resp.json()["initiatives"][0]
        assert (item["organization_id"], item["organization_name"]) == (None, None)
        assert str(secret.id) not in resp.text
        assert "Org Secret" not in resp.text

    async def test_provider_spoke_is_withheld_from_a_role_denied_the_provider_type(
        self, client, db, prov
    ):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, alpha, prov["X"])
        offered = (await _get(client, prov["admin"])).json()["radar"]["spoke_fields"]
        assert "provider" in [f["key"] for f in offered]
        ptype = (await db.execute(select(CardType).where(CardType.key == "Provider"))).scalar_one()
        ptype.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        hidden = (await _get(client, prov["viewer"])).json()["radar"]["spoke_fields"]
        assert "provider" not in [f["key"] for f in hidden]

    async def test_organization_group_map_is_built_once_when_grouping_by_organization(
        self, client, db, bc, monkeypatch
    ):
        from app.services import ppm_build_cost

        await create_relation_type(
            db, key="relOrgToInit", source_type_key="Organization", target_type_key="Initiative"
        )
        org = await create_card(db, card_type="Organization", name="Org")
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, alpha)
        await create_relation(db, type_key="relOrgToInit", source_id=org.id, target_id=alpha.id)
        calls: list[str | None] = []
        real = ppm_build_cost.build_group_map

        async def spy(db_, ids, group_by, **kw):
            calls.append(group_by)
            return await real(db_, ids, group_by, **kw)

        monkeypatch.setattr(ppm_build_cost, "build_group_map", spy)
        item = (await _get(client, bc["admin"], group_by="Organization")).json()["initiatives"][0]
        assert item["organization_name"] == "Org"
        assert calls == ["Organization"]

    async def test_row_fields_for_budget_cost_invoice(self, client, db, bc):
        await _pml_sections(
            db, budget={"fields": [_TIER_FIELD]}, cost_item={"fields": [_PHASE_FIELD]}
        )
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        budget = await create_budget_line(
            db,
            initiative_id=alpha.id,
            fiscal_year=CUR,
            amount=100,
            field_values={"tier": "gold"},
        )
        cost = await _cost(db, alpha, budget, actual=10)
        cost.field_values = {"phase": "run"}
        loose = await _cost(db, alpha, None, actual=3)
        await create_invoice(
            db, initiative_id=alpha.id, cost_item_id=cost.id, invoice_date=mid(CUR), amount=4
        )
        await db.flush()
        rows = (await _get(client, bc["admin"])).json()["rows"]
        by_id = {r["id"]: r for r in rows}
        fields = {r["kind"]: r["fields"] for r in rows if r["id"] != str(loose.id)}
        assert fields["budget"] == {"budget:tier": "gold"}
        both = {"budget:tier": "gold", "cost_item:phase": "run"}
        assert fields["cost"] == both
        assert fields["invoice"] == both
        assert by_id[str(loose.id)]["fields"] == {"budget:tier": None, "cost_item:phase": None}

    async def test_invoice_of_the_year_carries_the_values_of_a_cost_line_of_another_year(
        self, client, db, bc
    ):
        await _pml_sections(
            db, budget={"fields": [_TIER_FIELD]}, cost_item={"fields": [_PHASE_FIELD]}
        )
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        budget = await create_budget_line(
            db,
            initiative_id=alpha.id,
            fiscal_year=CUR - 1,
            amount=100,
            field_values={"tier": "gold"},
        )
        cost = await _cost(db, alpha, budget, actual=10, when=mid(CUR - 1))
        cost.field_values = {"phase": "run"}
        await create_invoice(
            db, initiative_id=alpha.id, cost_item_id=cost.id, invoice_date=mid(CUR), amount=4
        )
        await db.flush()
        rows = (await _get(client, bc["admin"])).json()["rows"]
        assert [r["kind"] for r in rows] == ["invoice"]
        assert rows[0]["fields"] == {"budget:tier": "gold", "cost_item:phase": "run"}

    async def test_viewer_without_cost_access_gets_no_radar_values(self, client, db, bc):
        await _initiative_type(db)
        await _pml_sections(db, budget={"fields": [_TIER_FIELD]})
        alpha = await create_card(
            db, card_type="Initiative", name="Alpha", attributes={"area": "north"}
        )
        await _budget(db, alpha)
        data = (await _get(client, bc["viewer"])).json()
        assert data["rows"] == []
        assert data["initiatives"] == []
        assert [f["key"] for f in data["radar"]["spoke_fields"]] == ["initiative:area"]
        assert [f["key"] for f in data["radar"]["series_fields"]] == ["category", "budget:tier"]

    async def test_role_denied_the_initiative_type_gets_no_radar_catalogue(self, client, db, bc):
        await _initiative_type(db)
        await _pml_sections(
            db,
            budget={"fields": [_TIER_FIELD]},
            cost_item={"fields": [_PHASE_FIELD]},
        )
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, alpha)
        ct = (await db.execute(select(CardType).where(CardType.key == "Initiative"))).scalar_one()
        ct.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        resp = await _get(client, bc["viewer"])
        assert resp.status_code == 200
        assert resp.json()["radar"] is None
        for label in ("Tier", "Gold", "Phase"):
            assert label not in resp.text

    async def test_values_are_computed_only_for_lines_of_the_served_year(
        self, client, db, bc, monkeypatch
    ):
        from app.services import ppm_build_cost_radar

        echo = {
            "key": "echo",
            "label": "Echo",
            "kind": "calculated",
            "calculation": {"result_type": "text", "inputs": {"x": "tier"}, "expression": "x"},
        }
        await _pml_sections(db, budget={"fields": [_TIER_FIELD, echo]})
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        shown = await _budget(db, alpha, year=CUR)
        await _budget(db, alpha, year=CUR - 1)
        seen: list[int] = []
        real = ppm_build_cost_radar.ppm_field_values.project_many

        async def spy(db_, user, config, rows, **kw):
            seen.append(len(rows))
            return await real(db_, user, config, rows, **kw)

        monkeypatch.setattr(ppm_build_cost_radar.ppm_field_values, "project_many", spy)
        data = (await _get(client, bc["admin"])).json()
        assert [r["id"] for r in data["rows"]] == [str(shown.id)]
        assert seen[0] == 1

    async def test_organization_hidden_by_a_subtype_deny_is_none_though_the_type_is_readable(
        self, client, db, bc
    ):
        viewer = bc["viewer"]
        await _watcher_role(db)
        await create_relation_type(
            db, key="relOrgToInit", source_type_key="Organization", target_type_key="Initiative"
        )
        secret = await create_card(
            db, card_type="Organization", name="Org Secret", subtype="hidden"
        )
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, alpha)
        await create_relation(db, type_key="relOrgToInit", source_id=secret.id, target_id=alpha.id)
        _grant(db, viewer, alpha)
        ct = (await db.execute(select(CardType).where(CardType.key == "Organization"))).scalar_one()
        ct.subtypes = [{"key": "hidden", "label": "Hidden"}]
        ct.role_permissions = {
            "viewer": {"inventory.view": {"value": False, "subtypes": ["hidden"]}}
        }
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        resp = await _get(client, viewer)
        assert [f["key"] for f in resp.json()["radar"]["spoke_fields"]] == ["organization"]
        item = resp.json()["initiatives"][0]
        assert (item["organization_id"], item["organization_name"]) == (None, None)
        assert str(secret.id) not in resp.text
        assert "Org Secret" not in resp.text

    async def test_provider_spoke_needs_only_module_read_of_the_provider_type(
        self, client, db, prov
    ):
        await create_role(db, key="ppmonly", permissions={"ppm.view": True})
        user = await create_user(db, email="ppmonly@test.com", role="ppmonly")
        await create_card(db, card_type="Initiative", name="Alpha")
        spokes = (await _get(client, user)).json()["radar"]["spoke_fields"]
        assert [f["key"] for f in spokes] == ["provider"]

    async def test_calculated_series_are_projected_for_the_caller_with_a_session(
        self, client, db, bc, monkeypatch
    ):
        from app.services import ppm_build_cost_radar

        def echo(key):
            return {
                "key": key,
                "label": key,
                "kind": "calculated",
                "calculation": {
                    "result_type": "text",
                    "inputs": {"x": "category"},
                    "expression": "x",
                },
            }

        await _pml_sections(db, budget={"fields": [echo("b")]}, cost_item={"fields": [echo("c")]})
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        budget = await _budget(db, alpha)
        await _cost(db, alpha, budget)
        seen: list[tuple] = []
        real = ppm_build_cost_radar.ppm_field_values.project_many

        async def spy(db_, user_, config, rows, **kw):
            seen.append((db_ is not None, getattr(user_, "id", None)))
            return await real(db_, user_, config, rows, **kw)

        monkeypatch.setattr(ppm_build_cost_radar.ppm_field_values, "project_many", spy)
        rows = (await _get(client, bc["admin"])).json()["rows"]
        assert seen == [(True, bc["admin"].id)] * 2
        assert {r["kind"]: r["fields"] for r in rows}["cost"] == {
            "budget:b": "capex",
            "cost_item:c": "capex",
        }

    async def test_initiatives_are_listed_without_fields_when_the_type_is_missing(
        self, client, db, bc
    ):
        alpha = await create_card(db, card_type="Initiative", name="Alpha")
        await _budget(db, alpha)
        ct = (await db.execute(select(CardType).where(CardType.key == "Initiative"))).scalar_one()
        await db.delete(ct)
        await db.flush()
        resp = await _get(client, bc["admin"])
        assert resp.status_code == 200
        assert [i["fields"] for i in resp.json()["initiatives"]] == [{}]
