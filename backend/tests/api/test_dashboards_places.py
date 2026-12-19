"""Integration tests for ``GET /dashboards/places`` — the map chart's cards
placed by a text field: one row per place, the head count summed over the
cards with nothing placed beneath them, ``beneath`` by name or path through
the reader's scope (a hidden parent answers as a missing one), the gate
(``reports.ea_dashboard``, ``costs.view`` for a cost size), the read scope
and the 400 codes."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import MEMBER_PERMISSIONS, VIEWER_PERMISSIONS
from app.models.app_settings import AppSettings
from app.models.card_type import CardType
from app.models.dashboard import Dashboard
from app.models.stakeholder import Stakeholder
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_relation,
    create_relation_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)

URL = "/api/v1/dashboards/places"
SCHEMA = [
    {
        "section": "Organization Information",
        "fields": [
            {"key": "headCount", "type": "number"},
            {"key": "location", "type": "text"},
            {"key": "budget", "type": "cost"},
            {"key": "notes", "type": "multiline_text"},
        ],
    }
]
MAP = {"card_type": "Organization", "group_by": "card", "location": "location"}
SIZED = {**MAP, "size": "headCount"}


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(
        db, key="member", label="Member", permissions={**MEMBER_PERMISSIONS, "costs.view": True}
    )
    await create_role(db, key="viewer", label="Viewer", permissions=VIEWER_PERMISSIONS)
    await create_role(db, key="nobody", label="Nobody", permissions={"inventory.view": True})
    await create_card_type(
        db, key="Organization", label="Organization", fields_schema=SCHEMA, has_hierarchy=True
    )
    cards: dict = {}

    async def org(name, location, head, parent=None, **attrs):
        attributes = {"headCount": head, **attrs}
        if location is not None:
            attributes["location"] = location
        cards[name] = await create_card(
            db,
            card_type="Organization",
            name=name,
            attributes=attributes,
            parent_id=cards[parent].id if parent else None,
        )

    await org("Group", "Munich, Germany", 1000, budget=50)
    await org("Eng", "Munich, Germany", 300, "Group")
    await org("Eng Berlin", "Berlin, Germany", 100, "Eng")
    await org("Eng Munich", "München", 200, "Eng")
    await org("Sales", "Chicago, USA", 150, "Group")
    await org("Sales US", "Chicago, USA", 100, "Sales")
    await org("Sales CN", "Shanghai, China", 50, "Sales")
    await org("Lab", "Zzyzx Qwerty", 10, "Group")
    await org("Blank", None, 5, "Group")
    users = {
        role: await create_user(db, email=f"{role}@places.test", role=role)
        for role in ("admin", "member", "viewer", "nobody")
    }
    return {"cards": cards, **users}


def _id(env, name: str) -> str:
    return str(env["cards"][name].id)


def _summary(body) -> list[tuple[str, float, int]]:
    return [(p["name"], p["value"], p["count"]) for p in body["places"]]


class TestPlaces:
    async def test_one_dot_per_place_sized_by_the_leaves(self, client, env):
        r = await client.get(URL, params=SIZED, headers=auth_headers(env["viewer"]))
        assert r.status_code == 200, r.text
        body = r.json()
        # Munich holds Group, Eng and Eng Munich: only Eng Munich has nothing
        # placed beneath it, so the dot is 200, not 1 500.
        assert _summary(body) == [
            ("Munich", 200, 3),
            ("Chicago", 100, 2),
            ("Berlin", 100, 1),
            ("Shanghai", 50, 1),
        ]
        munich = body["places"][0]
        assert munich["precision"] == "city"
        assert munich["country"] == "DE"
        assert munich["key"].startswith("city:")
        assert round(munich["lat"]) == 48 and round(munich["lng"]) == 12
        assert munich["cards"] == [
            {"id": _id(env, "Eng"), "name": "Eng"},
            {"id": _id(env, "Eng Munich"), "name": "Eng Munich"},
            {"id": _id(env, "Group"), "name": "Group"},
        ]
        assert body["unplaced"] == {"count": 1, "samples": ["Zzyzx Qwerty"]}
        assert body["no_location"] == 1
        assert body["total"] == 9
        assert "fiscal_year" not in body

    async def test_without_a_size_a_dot_counts_its_cards(self, client, env):
        r = await client.get(URL, params=MAP, headers=auth_headers(env["viewer"]))
        assert r.status_code == 200, r.text
        assert _summary(r.json()) == [
            ("Munich", 3, 3),
            ("Chicago", 2, 2),
            ("Berlin", 1, 1),
            ("Shanghai", 1, 1),
        ]

    async def test_beneath_keeps_one_parent_and_its_descendants(self, client, env):
        headers = auth_headers(env["viewer"])
        r = await client.get(URL, params={**SIZED, "beneath": "Eng"}, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert _summary(body) == [("Munich", 200, 2), ("Berlin", 100, 1)]
        assert body["total"] == 3
        assert body["unplaced"] == {"count": 0, "samples": []}
        assert body["no_location"] == 0

        r = await client.get(URL, params={**SIZED, "beneath": "Group / Sales"}, headers=headers)
        assert r.status_code == 200, r.text
        assert _summary(r.json()) == [("Chicago", 100, 2), ("Shanghai", 50, 1)]

    async def test_a_parent_alone_on_the_map_counts_its_own_size(self, client, env):
        """Beneath Sales US, the card is a leaf of itself."""
        r = await client.get(
            URL, params={**SIZED, "beneath": "Sales US"}, headers=auth_headers(env["viewer"])
        )
        assert r.status_code == 200, r.text
        assert _summary(r.json()) == [("Chicago", 100, 1)]

    async def test_an_ambiguous_parent_asks_for_the_path(self, client, db, env):
        await create_card(
            db,
            card_type="Organization",
            name="Eng",
            attributes={"location": "Paris, France"},
            parent_id=env["cards"]["Sales"].id,
        )
        headers = auth_headers(env["viewer"])
        r = await client.get(URL, params={**MAP, "beneath": "Eng"}, headers=headers)
        assert r.status_code == 400
        assert r.json()["detail"] == "places_parent_ambiguous"
        r = await client.get(URL, params={**MAP, "beneath": "Group / Sales / Eng"}, headers=headers)
        assert r.status_code == 200, r.text
        assert _summary(r.json()) == [("Paris", 1, 1)]

    async def test_a_missing_parent_is_400(self, client, env):
        r = await client.get(
            URL, params={**MAP, "beneath": "Nope"}, headers=auth_headers(env["viewer"])
        )
        assert r.status_code == 400
        assert r.json()["detail"] == "places_parent_not_found"

    async def test_a_hidden_parent_answers_as_a_missing_one(self, client, db, env):
        """Organization is denied to the viewer, who keeps Eng Berlin alone
        through a stakeholder role: Eng is hidden, so naming it answers
        exactly as a name that matches nothing, and the hidden cards are
        neither a dot, a name nor an id."""
        await create_stakeholder_role_def(
            db, card_type_key="Organization", key="responsible", permissions={"card.view": True}
        )
        db.add(
            Stakeholder(
                card_id=env["cards"]["Eng Berlin"].id, user_id=env["viewer"].id, role="responsible"
            )
        )
        ct = (await db.execute(select(CardType).where(CardType.key == "Organization"))).scalar_one()
        ct.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        headers = auth_headers(env["viewer"])

        hidden = await client.get(URL, params={**MAP, "beneath": "Eng"}, headers=headers)
        missing = await client.get(URL, params={**MAP, "beneath": "Nope"}, headers=headers)
        assert (hidden.status_code, hidden.json()) == (missing.status_code, missing.json())

        r = await client.get(URL, params=SIZED, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert _summary(body) == [("Berlin", 100, 1)]
        assert body["total"] == 1
        for name in ("Group", "Eng Munich", "Sales", "Lab", "Blank"):
            assert _id(env, name) not in r.text
            assert f'"{name}"' not in r.text
        # The control: an unrestricted reader resolves the parent and gets them.
        r = await client.get(
            URL, params={**MAP, "beneath": "Eng"}, headers=auth_headers(env["admin"])
        )
        assert r.status_code == 200
        assert r.json()["total"] == 3

    async def test_a_cost_size_needs_costs_view(self, client, env):
        params = {**MAP, "size": "budget"}
        r = await client.get(URL, params=params, headers=auth_headers(env["viewer"]))
        assert r.status_code == 403
        r = await client.get(URL, params=params, headers=auth_headers(env["member"]))
        assert r.status_code == 200, r.text
        body = r.json()
        assert "fiscal_year" in body
        assert body["places"][0]["name"] == "Munich"

    async def test_a_cost_size_sums_only_what_is_live_this_fiscal_year(self, client, db, env):
        """Group's budget is the one cost at Munich (its children carry none,
        so they do not cancel it), and a Berlin unit retired in 2000 counts
        nothing: the retired card is absent."""
        await create_card(
            db,
            card_type="Organization",
            name="Retired",
            attributes={"location": "Berlin, Germany", "budget": 999},
            lifecycle={"endOfLife": "2000-01-01"},
            parent_id=env["cards"]["Eng"].id,
        )
        r = await client.get(
            URL, params={**MAP, "size": "budget"}, headers=auth_headers(env["member"])
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert ("Munich", 50, 3) in _summary(body)
        assert ("Berlin", 0, 1) in _summary(body)
        assert "Retired" not in r.text and body["total"] == 9

    async def test_a_child_without_a_size_does_not_cancel_its_parent(self, client, db, env):
        await create_card(
            db,
            card_type="Organization",
            name="Sales CN Ops",
            attributes={"location": "Shanghai, China"},
            parent_id=env["cards"]["Sales CN"].id,
        )
        r = await client.get(URL, params=SIZED, headers=auth_headers(env["viewer"]))
        assert r.status_code == 200, r.text
        assert ("Shanghai", 50, 2) in _summary(r.json())

    async def test_a_root_is_its_bare_name_beside_a_nested_namesake(self, client, db, env):
        await create_card(
            db,
            card_type="Organization",
            name="Group",
            attributes={"location": "Paris, France"},
            parent_id=env["cards"]["Sales"].id,
        )
        headers = auth_headers(env["viewer"])
        r = await client.get(URL, params={**MAP, "beneath": "Group"}, headers=headers)
        assert r.status_code == 200, r.text
        assert r.json()["total"] == 10
        r = await client.get(
            URL, params={**MAP, "beneath": "Group / Sales / Group"}, headers=headers
        )
        assert r.status_code == 200, r.text
        assert _summary(r.json()) == [("Paris", 1, 1)]

    async def test_a_path_skips_an_ancestor_the_reader_cannot_see(self, client, db, env):
        """The viewer reads Group and Eng Berlin through stakeholder roles,
        not Eng between them: Eng Berlin's path is "Group / Eng Berlin", as
        its Hierarchy section shows it, and a path through the hidden Eng
        matches nothing — so its name cannot be probed for."""
        await create_stakeholder_role_def(
            db, card_type_key="Organization", key="responsible", permissions={"card.view": True}
        )
        for name in ("Group", "Eng Berlin"):
            db.add(
                Stakeholder(
                    card_id=env["cards"][name].id, user_id=env["viewer"].id, role="responsible"
                )
            )
        ct = (await db.execute(select(CardType).where(CardType.key == "Organization"))).scalar_one()
        ct.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        headers = auth_headers(env["viewer"])

        r = await client.get(URL, params={**MAP, "beneath": "Group / Eng Berlin"}, headers=headers)
        assert r.status_code == 200, r.text
        assert _summary(r.json()) == [("Berlin", 1, 1)]
        r = await client.get(
            URL, params={**MAP, "beneath": "Group / Eng / Eng Berlin"}, headers=headers
        )
        assert (r.status_code, r.json()["detail"]) == (400, "places_parent_not_found")
        r = await client.get(URL, params={**MAP, "beneath": "Group"}, headers=headers)
        assert r.status_code == 200, r.text
        assert _summary(r.json()) == [("Berlin", 1, 1), ("Munich", 1, 1)]
        assert _id(env, "Eng") not in r.text

    async def test_a_reader_without_the_inventory_resolves_the_parent(self, client, db, env):
        """The map is a report: a role holding the dashboard but not the
        inventory still reads the cards, and names a parent, in module mode."""
        await create_role(
            db, key="reporter", label="Reporter", permissions={"reports.ea_dashboard": True}
        )
        reporter = await create_user(db, email="reporter@places.test", role="reporter")
        r = await client.get(
            URL, params={**SIZED, "beneath": "Group / Sales"}, headers=auth_headers(reporter)
        )
        assert r.status_code == 200, r.text
        assert _summary(r.json()) == [("Chicago", 100, 2), ("Shanghai", 50, 1)]

    async def test_an_archived_parent_is_not_found(self, client, db, env):
        await create_card(
            db,
            card_type="Organization",
            name="Old Division",
            attributes={"location": "Berlin, Germany"},
            status="ARCHIVED",
        )
        r = await client.get(
            URL, params={**MAP, "beneath": "Old Division"}, headers=auth_headers(env["viewer"])
        )
        assert (r.status_code, r.json()["detail"]) == (400, "places_parent_not_found")

    async def test_an_ancestor_of_another_type_is_part_of_the_path(self, client, db, env):
        """A card's path reads past its own type, as its Hierarchy section
        does; the other type's card is in the path but is no parent to pick."""
        await create_card_type(db, key="Region", label="Region", has_hierarchy=True)
        region = await create_card(db, card_type="Region", name="EMEA")
        await create_card(
            db,
            card_type="Organization",
            name="Field Office",
            attributes={"location": "Paris, France", "headCount": 7},
            parent_id=region.id,
        )
        headers = auth_headers(env["viewer"])
        r = await client.get(
            URL, params={**SIZED, "beneath": "EMEA / Field Office"}, headers=headers
        )
        assert r.status_code == 200, r.text
        assert _summary(r.json()) == [("Paris", 7, 1)]
        r = await client.get(URL, params={**SIZED, "beneath": "EMEA"}, headers=headers)
        assert (r.status_code, r.json()["detail"]) == (400, "places_parent_not_found")

    async def test_needs_the_dashboard_permission(self, client, env):
        r = await client.get(URL, params=MAP, headers=auth_headers(env["nobody"]))
        assert r.status_code == 403

    async def test_requires_authentication(self, client, env):
        r = await client.get(URL, params=MAP)
        assert r.status_code == 401

    @pytest.mark.parametrize(
        "params",
        [
            {k: v for k, v in MAP.items() if k != "location"},
            {**MAP, "location": ""},
            {**MAP, "location": "l" * 101},
            {**MAP, "size": "s" * 101},
            {**MAP, "beneath": "b" * 301},
        ],
    )
    async def test_parameters_are_bounded(self, client, env, params):
        r = await client.get(URL, params=params, headers=auth_headers(env["viewer"]))
        assert r.status_code == 422

    @pytest.mark.parametrize(
        ("params", "detail"),
        [
            ({**MAP, "location": "nope"}, "unknown_location_field"),
            ({**MAP, "location": "headCount"}, "unknown_location_field"),
            ({**MAP, "location": "notes"}, "unknown_location_field"),
            ({**MAP, "size": "location"}, "unknown_field"),
            ({**MAP, "size": "nope"}, "unknown_field"),
            ({**MAP, "size": ""}, "invalid_size_field"),
            ({**MAP, "beneath": "   "}, "places_invalid_beneath"),
            ({**MAP, "card_type": None}, "places_need_card_type"),
            ({**MAP, "card_type": "Nope"}, "unknown_card_type"),
            ({**MAP, "group_by": "type"}, "places_need_card_dimension"),
            ({**MAP, "group_by_2": "subtype"}, "places_second_dimension"),
            ({**MAP, "metric": "sum", "metric_field": "headCount"}, "places_need_count"),
            ({**MAP, "relation_type": "r"}, "places_relation_type"),
        ],
    )
    async def test_rejected_queries_are_400(self, client, env, params, detail):
        params = {k: v for k, v in params.items() if v is not None}
        r = await client.get(URL, params=params, headers=auth_headers(env["viewer"]))
        assert r.status_code == 400, r.text
        assert r.json()["detail"] == detail


BASE = "/api/v1/dashboards"
PRIVATE = "Group / Eng"
CONFIG = {
    "chart": "map",
    "query": {"card_type": "Organization", "group_by": "card"},
    "location_field": "location",
    "beneath": PRIVATE,
}


async def test_incomplete_tree(client, db, env):
    parent = await create_card(
        db,
        card_type="Organization",
        name="Office",
        attributes={"location": "Rome", "headCount": 100},
    )
    first = await create_card(
        db,
        card_type="Organization",
        name="First",
        parent_id=parent.id,
        attributes={"location": "London", "headCount": 60},
    )
    second = await create_card(
        db,
        card_type="Organization",
        name="Second",
        parent_id=parent.id,
        attributes={"location": "Paris", "headCount": 40},
    )
    totals = []
    for location, size in (("Paris", 60), (None, 60), (None, None), (None, 0)):
        second.attributes = {"location": location, "headCount": 40}
        first.attributes = {"location": "London", "headCount": size}
        await db.flush()
        r = await client.get(
            URL, params={**SIZED, "beneath": "Office"}, headers=auth_headers(env["viewer"])
        )
        assert r.status_code == 200, r.text
        totals.append(sum(place["value"] for place in r.json()["places"]))
    assert totals == [100, 60, 100, 0]


async def _restrict(db, env, role):
    ct = await db.scalar(select(CardType).where(CardType.key == "Organization"))
    ct.role_permissions = {role: {"inventory.view": {"value": False, "subtypes": ["private"]}}}
    env["cards"]["Group"].subtype = "private"
    await db.flush()
    PermissionService.invalidate_type_permission_cache()


async def _create_map(client, env, config=CONFIG):
    widgets = [
        {
            "id": "map1",
            "type": "chart",
            "title": f"Saved {PRIVATE}",
            "config": config,
            "layout": {"x": 0, "y": 0, "w": 6, "h": 4},
        },
        {
            "id": "other",
            "type": "chart",
            "config": {"chart": "bar", "query": {"group_by": "type"}},
            "layout": {"x": 6, "y": 0, "w": 6, "h": 4},
        },
    ]
    created = await client.post(
        BASE, json={"name": "Test", "widgets": widgets}, headers=auth_headers(env["admin"])
    )
    assert created.status_code == 201, created.text
    return created.json()


async def _row(client, headers, identifier):
    rows = await client.get(BASE, headers=headers)
    return next(row for row in rows.json() if row["id"] == identifier)


@pytest.mark.parametrize("stale", [False, True])
async def test_preserve_private_branch_on_full_patch(client, db, env, stale):
    await create_role(
        db,
        key="manager",
        label="Manager",
        permissions={**VIEWER_PERMISSIONS, "admin.dashboards": True},
    )
    manager = await create_user(db, email="manager@places.test", role="manager")
    headers = auth_headers(manager)
    original = await _create_map(client, env)
    identifier = original["id"]
    url = f"{BASE}/{identifier}"
    if not stale:
        await _restrict(db, env, "manager")
    widgets = (await _row(client, headers, identifier))["widgets"]
    if stale:
        assert widgets[0]["config"]["beneath"] == PRIVATE
        await _restrict(db, env, "manager")
    else:
        assert widgets[0]["map_unavailable"] is True and "beneath" not in widgets[0]["config"]
        assert PRIVATE not in str(widgets)
    widgets[0]["map_unavailable"] = False
    widgets[1]["layout"]["y"] = 6
    saved = await client.patch(url, json={"widgets": widgets[::-1]}, headers=headers)
    assert saved.status_code == 200 and PRIVATE not in saved.text, saved.text
    assert saved.json()["widgets"][1]["map_unavailable"] is True
    assert saved.json()["widgets"][0]["layout"]["y"] == 6
    copied = await client.post(url + "/duplicate", headers=headers)
    assert copied.status_code == 201 and PRIVATE not in copied.text
    assert copied.json()["widgets"][1]["map_unavailable"] is True
    widgets[0]["config"]["beneath"] = "Sales"
    widgets[0]["config"]["size_field"] = "headCount"
    denied = await client.patch(url, json={"widgets": widgets}, headers=headers)
    assert denied.status_code == 403 and PRIVATE not in denied.text
    widgets[0]["config"].pop("size_field")
    widgets[0]["config"]["beneath"] = PRIVATE
    duplicate = await client.patch(url, json={"widgets": [widgets[0], widgets[0]]}, headers=headers)
    assert duplicate.status_code == 422 and PRIVATE not in duplicate.text
    for dashboard_id in (identifier, copied.json()["id"]):
        reopened = await _row(client, auth_headers(env["admin"]), dashboard_id)
        assert reopened["widgets"][1]["config"] == original["widgets"][0]["config"]
        assert "map_unavailable" not in reopened["widgets"][1]
        assert reopened["widgets"][1]["title"] == f"Saved {PRIVATE}"


async def test_missing_permission_ambiguous_path_and_identity(client, db, env):
    original = await _create_map(client, env)
    identifier = original["id"]
    widget = (await _row(client, auth_headers(env["nobody"]), identifier))["widgets"][0]
    assert widget["map_unavailable"] and "beneath" not in widget["config"]
    await create_card(db, card_type="Organization", name="Eng", parent_id=env["cards"]["Group"].id)
    headers = auth_headers(env["admin"])
    widget = (await _row(client, headers, identifier))["widgets"][0]
    assert widget["map_unavailable"] and "beneath" not in widget["config"]
    dashboard = await db.get(Dashboard, identifier)
    dashboard.widgets = [dashboard.widgets[0]] * 2
    await db.flush()
    rejected = await client.patch(
        f"{BASE}/{identifier}", headers=headers, json={"widgets": [widget]}
    )
    assert rejected.status_code == 409 and PRIVATE not in rejected.text


async def test_inherited_branch_and_hierarchy_respect_private_subtype(client, db, env):
    await _restrict(db, env, "viewer")
    headers = auth_headers(env["viewer"])
    cards = env["cards"]
    hidden = await client.get(URL, params={**MAP, "beneath": PRIVATE}, headers=headers)
    assert hidden.status_code == 400 and "Group" not in hidden.text
    path = await client.get(f"/api/v1/cards/{cards['Eng'].id}/hierarchy", headers=headers)
    assert path.json()["ancestors"] == []
    position = await create_stakeholder_role_def(
        db, card_type_key="Organization", key="position", permissions={}
    )
    position.is_position_role = True
    await create_stakeholder_role_def(
        db, card_type_key="Organization", key="reader", permissions={"card.view": True}
    )
    cards["Sales"].organization_cone_state = cards["Sales US"].organization_cone_state = cards[
        "Group"
    ].organization_cone_state = "connected"
    db.add_all(
        [
            AppSettings(id="default", organization_visibility_cones=True),
            Stakeholder(card_id=cards["Sales"].id, user_id=env["viewer"].id, role="position"),
            Stakeholder(card_id=cards["Sales US"].id, user_id=env["member"].id, role="position"),
            Stakeholder(card_id=cards["Group"].id, user_id=env["member"].id, role="reader"),
        ]
    )
    await db.flush()
    allowed = await client.get(URL, params={**MAP, "beneath": PRIVATE}, headers=headers)
    assert allowed.status_code == 200 and allowed.json()["total"] == 3, allowed.text


async def test_cost_access_before_branches_samples_and_totals(client, db, env, monkeypatch):
    await _restrict(db, env, "member")
    headers = auth_headers(env["member"])
    await create_stakeholder_role_def(
        db, card_type_key="Organization", key="reader", permissions={"card.view": True}
    )
    cards = env["cards"]
    for name in ("Group", "Lab", "Blank"):
        cards[name].subtype = "private"
        db.add(Stakeholder(card_id=cards[name].id, user_id=env["member"].id, role="reader"))
    await db.flush()
    control = await client.get(URL, params={**MAP, "beneath": PRIVATE}, headers=headers)
    assert control.status_code == 200
    bulk = PermissionService.card_ids_with_cost_access
    calls = []

    async def record(db, user, ids):
        calls.append(True)
        return await bulk(db, user, ids)

    monkeypatch.setattr(PermissionService, "card_ids_with_cost_access", record)
    cost = {**MAP, "size": "budget"}
    r = await client.get(URL, params=cost, headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(calls) == 1 and body["total"] == 6
    assert body["unplaced"] == {"count": 0, "samples": []} and body["no_location"] == 0
    assert "Group" not in r.text and sum(p["value"] for p in body["places"]) == 0
    denied = await client.get(URL, params={**cost, "beneath": PRIVATE}, headers=headers)
    assert denied.status_code == 400 and "Group" not in denied.text
    saved = await _create_map(client, env, {**CONFIG, "size_field": "budget"})
    for reader in (env["member"], env["viewer"]):
        widget = (await _row(client, auth_headers(reader), saved["id"]))["widgets"][0]
        assert widget["map_unavailable"] and "beneath" not in widget["config"]


async def test_imported_branch_survives_redacted_save_and_preserves_titles(client, db, env):
    # A transferred layout may omit the query's implicit count and carry a custom title.
    created = await _create_map(client, env)
    dashboard = await db.get(Dashboard, created["id"])
    dashboard.widgets = [
        {
            **dashboard.widgets[0],
            "title": title,
            "id": key,
            "config": {**CONFIG, "custom_label": PRIVATE},
        }
        for title, key in (("Sync map", "safe"), (f"Units of {PRIVATE}", "hidden"))
    ]
    await db.flush()
    await create_role(db, key="curator", label="Curator", permissions={"admin.dashboards": True})
    manager = await create_user(db, email="curator@places.test", role="curator")
    headers = auth_headers(manager)
    widgets = (await _row(client, headers, created["id"]))["widgets"]
    assert widgets[0]["title"] is None
    assert not widgets[1]["title"] and "Group" not in str(widgets)
    saved = await client.patch(f"{BASE}/{dashboard.id}", json={"widgets": widgets}, headers=headers)
    assert saved.status_code == 200 and "Group" not in saved.text, saved.text
    reopened = (await _row(client, auth_headers(env["admin"]), created["id"]))["widgets"]
    assert reopened[0]["title"] == "Sync map"
    assert reopened[1]["title"] == f"Units of {PRIVATE}"
    assert reopened[0]["config"] == {**CONFIG, "custom_label": PRIVATE}


async def test_relation_size_counts_only_current_visible_links(client, db, env):
    deny = {"viewer": {"inventory.view": {"value": False, "subtypes": ["private"]}}}
    await create_card_type(db, key="ITComponent", label="Component", role_permissions=deny)
    await create_relation_type(db, key="org_to_itc", source_type_key="Organization")
    for subtype, lifecycle in (
        ("public", {}),
        ("private", {}),
        ("public", {"endOfLife": "2001-01-01"}),
    ):
        target = await create_card(db, card_type="ITComponent", subtype=subtype)
        await create_relation(
            db,
            type_key="org_to_itc",
            source_id=env["cards"]["Eng Berlin"].id,
            target_id=target.id,
            lifecycle=lifecycle,
        )
    PermissionService.invalidate_type_permission_cache()
    params = {**MAP, "size": "@relations:org_to_itc", "beneath": "Eng Berlin"}
    for role, count in (("viewer", 1), ("admin", 2)):
        r = await client.get(URL, params=params, headers=auth_headers(env[role]))
        assert r.status_code == 200 and _summary(r.json()) == [("Berlin", count, 1)], r.text


async def test_cost_branch_omitted_when_fiscal_eligibility_changes(client, db, env):
    original = await _create_map(client, env, {**CONFIG, "size_field": "budget"})
    env["cards"]["Group"].lifecycle = {"endOfLife": "2001-01-01"}
    await db.flush()
    headers = auth_headers(env["admin"])
    widget = (await _row(client, headers, original["id"]))["widgets"][0]
    assert widget["map_unavailable"] is True and "Group" not in str(widget)
    r = await client.get(URL, params={**MAP, "size": "budget", "beneath": PRIVATE}, headers=headers)
    assert r.status_code == 400 and "Group" not in r.text
    invalid = await client.get(URL, params={**MAP, "beneath": PRIVATE * 40}, headers=headers)
    assert invalid.status_code == 422 and "Group" not in invalid.text


async def test_restored_manager_access_requires_explicit_branch_clear(client, db, env):
    await create_role(
        db,
        key="editor",
        label="Editor",
        permissions={**VIEWER_PERMISSIONS, "admin.dashboards": True},
    )
    manager = await create_user(db, email="editor@places.test", role="editor")
    headers = auth_headers(manager)
    created = await _create_map(client, env)
    await _restrict(db, env, "editor")
    url = f"{BASE}/{created['id']}"
    widgets = (await _row(client, headers, created["id"]))["widgets"]
    assert widgets[0]["map_unavailable"] and "beneath" not in widgets[0]["config"]
    widgets[0]["config"]["beneath"] = None
    denied = await client.patch(url, json={"widgets": widgets}, headers=headers)
    assert denied.status_code == 403 and "Group" not in denied.text
    del widgets[0]["config"]["beneath"]
    del widgets[0]["map_unavailable"]
    env["cards"]["Group"].subtype = "public"
    await db.flush()
    widgets[1]["layout"]["y"] = 6
    saved = await client.patch(url, json={"widgets": widgets}, headers=headers)
    assert saved.status_code == 200, saved.text
    assert saved.json()["widgets"][0] == created["widgets"][0]
    widgets = saved.json()["widgets"]
    widgets[0]["config"]["beneath"] = None
    cleared = await client.patch(url, json={"widgets": widgets}, headers=headers)
    assert cleared.status_code == 200, cleared.text
    assert "beneath" not in cleared.json()["widgets"][0]["config"]


BRANCHES = URL + "/branches"


async def _editor(db, **permissions):
    await create_role(
        db,
        key="branch_editor",
        label="Editor",
        permissions={"admin.dashboards": True, "reports.ea_dashboard": True, **permissions},
    )
    return await create_user(db, email="editor@branches.test", role="branch_editor")


async def test_branch_picker_needs_editor_and_report_permissions(client, db, env):
    for reader in (env["viewer"], await _editor(db, **{"reports.ea_dashboard": False})):
        response = await client.get(BRANCHES, params=MAP, headers=auth_headers(reader))
        assert response.status_code == 403


async def test_branch_picker_without_inventory_and_escaped_path(client, db, env):
    editor = await _editor(db)
    headers = auth_headers(editor)
    await _restrict(db, env, editor.role)
    cards = env["cards"]
    cards["Eng"].name = "A/B"
    cards["Eng Berlin"].name = r"C\D"
    await db.flush()
    r = await client.get(BRANCHES, params={**MAP, "search": "c\\d"}, headers=headers)
    assert r.status_code == 200, r.text
    path = r"A\/B / C\\D"
    assert r.json() == [
        {"id": _id(env, "Eng Berlin"), "name": r"C\D", "type": "Organization", "path": path}
    ]
    hidden = await client.get(BRANCHES, params={**MAP, "search": "Group"}, headers=headers)
    assert hidden.json() == []
    missing = await client.get(URL, params={**MAP, "exact_path": True}, headers=headers)
    assert missing.status_code == 400 and missing.json()["detail"] == "places_invalid_beneath"
    result = await client.get(
        URL, params={**SIZED, "beneath": path, "exact_path": True}, headers=headers
    )
    assert _summary(result.json()) == [("Berlin", 100, 1)]
    saved = await _create_map(client, {"admin": editor}, {**CONFIG, "beneath": path})
    assert saved["widgets"][0]["config"]["beneath"] == path
    restricted = await client.get(BRANCHES, params={**MAP, "size": "budget"}, headers=headers)
    assert restricted.status_code == 403


async def test_branch_picker_removes_ambiguous_and_inactive_before_limit(client, db, env):
    headers = auth_headers(env["admin"])
    for name in ("Unit", "unit", "   ", "12345678-2222-1234-4321-123456789012"):
        await create_card(db, card_type="Organization", name=name)
    await create_card(db, card_type="Organization", name="Archive", status="ARCHIVED")
    for index in range(52):
        await create_card(db, card_type="Organization", name=f"Z{index:02d}")
    response = await client.get(BRANCHES, params=MAP, headers=headers)
    assert response.status_code == 200, response.text
    rows = response.json()
    assert len(rows) == 50
    assert {row["name"] for row in rows} == {*env["cards"], *(f"Z{i:02d}" for i in range(41))}
    response = await client.get(BRANCHES, params={**MAP, "search": "z51"}, headers=headers)
    assert [row["path"] for row in response.json()] == ["Z51"]


async def test_branch_picker_excludes_cost_denials_and_retired_ancestors(client, db, env):
    editor = await _editor(db, **{"costs.view": True})
    await _restrict(db, env, editor.role)
    await create_stakeholder_role_def(
        db, card_type_key="Organization", key="reader", permissions={"card.view": True}
    )
    cards = env["cards"]
    db.add(Stakeholder(card_id=cards["Group"].id, user_id=editor.id, role="reader"))
    cards["Eng"].lifecycle = {"endOfLife": "2001-01-01"}
    await db.flush()
    headers = auth_headers(editor)
    r = await client.get(BRANCHES, params=MAP, headers=headers)
    assert r.status_code == 200, r.text
    assert PRIVATE in [row["path"] for row in r.json()]
    r = await client.get(BRANCHES, params={**MAP, "size": "budget"}, headers=headers)
    assert "Group" not in r.text and "Eng /" not in r.text
    paths = {row["path"] for row in r.json()}
    assert len(paths) == 7 and "Eng Berlin" in paths and "Eng" not in paths


async def test_hidden_saved_root_does_not_fall_back_to_a_nested_namesake(client, db, env):
    saved = await _create_map(client, env, {**CONFIG, "beneath": "Group"})
    await _restrict(db, env, "viewer")
    region = await create_card(db, card_type="Organization", name="EMEA")
    await create_card(
        db,
        card_type="Organization",
        name="Group",
        parent_id=region.id,
        attributes={"location": "Rome"},
    )
    headers = auth_headers(env["viewer"])
    row = await _row(client, headers, saved["id"])
    assert "Group" not in str(row) and row["widgets"][0]["map_unavailable"]
    manual = await client.get(URL, params={**MAP, "beneath": "Group"}, headers=headers)
    assert _summary(manual.json()) == [("Rome", 1, 1)]
    stale = await client.get(
        URL, params={**MAP, "beneath": "Group", "exact_path": True}, headers=headers
    )
    assert stale.status_code == 400 and stale.json()["detail"] == "places_parent_not_found"


@pytest.fixture
async def committed_map(test_engine):
    # The independent writer needs one committed row. The client's db fixture
    # rolls back before this fixture removes that row.
    async with AsyncSession(test_engine, expire_on_commit=False) as owner:
        dashboard = Dashboard(
            key="race",
            name="Race",
            widgets=[
                {
                    "id": "map1",
                    "type": "chart",
                    "config": CONFIG,
                    "layout": {"x": 0, "y": 0, "w": 6, "h": 4},
                }
            ],
        )
        owner.add(dashboard)
        await owner.commit()
        key = dashboard.id
        try:
            yield owner, dashboard
        finally:
            await owner.rollback()
            await owner.execute(delete(Dashboard).where(Dashboard.id == key))
            await owner.commit()


async def test_waiting_layout_patch_retains_newly_committed_private_branch(
    committed_map, client, db, env
):
    owner, dashboard = committed_map
    editor = await _editor(db)
    await _restrict(db, env, editor.role)
    headers = auth_headers(editor)
    key = str(dashboard.id)
    previous = await db.get(Dashboard, dashboard.id)
    assert previous.widgets[0]["config"]["beneath"] == PRIVATE
    draft = (await _row(client, headers, key))["widgets"]
    assert draft[0]["map_unavailable"]
    draft[0]["layout"]["y"] = 6
    dashboard.widgets = [{**dashboard.widgets[0], "config": {**CONFIG, "beneath": "Group / Sales"}}]
    await owner.flush()
    pid = await db.scalar(select(func.pg_backend_pid()))
    task = asyncio.create_task(
        client.patch(f"{BASE}/{key}", json={"widgets": draft}, headers=headers)
    )
    try:
        async with asyncio.timeout(10):
            while not await owner.scalar(select(func.pg_blocking_pids(pid))):
                assert not task.done()
                await asyncio.sleep(0.01)
    finally:
        await owner.commit()
        result = await asyncio.wait_for(task, 10)
    assert result.status_code == 200 and "Group" not in result.text
    await db.refresh(previous)
    assert previous.widgets[0]["layout"]["y"] == 6
    assert previous.widgets[0]["config"]["beneath"] == "Group / Sales"


async def test_map_tree_reads_topology_without_names_or_location(db, env, monkeypatch):
    from app.services import dashboard_places

    statements = []
    execute = db.execute

    async def record(statement, *args, **kwargs):
        statements.append(statement)
        return await execute(statement, *args, **kwargs)

    monkeypatch.setattr(db, "execute", record)
    tree = await dashboard_places._load_tree(db, "Organization", "location")
    assert tree.parent_of[_id(env, "Eng Berlin")] == _id(env, "Eng")
    assert statements
    for statement in statements:
        columns = list(statement.selected_columns)
        assert {column.key for column in columns} == {"id", "parent_id", "type", "status"}
    assert tree.names == {}
    assert tree.texts == {}


async def test_map_reads_location_only_for_final_selected_cards(client, db, env, monkeypatch):
    statements = []
    execute = db.execute

    async def record(statement, *args, **kwargs):
        if hasattr(statement, "selected_columns"):
            columns = list(statement.selected_columns)
            if any(
                "attributes[" in str(column) or "attributes ->" in str(column) for column in columns
            ):
                statements.append(statement)
        return await execute(statement, *args, **kwargs)

    monkeypatch.setattr(db, "execute", record)
    response = await client.get(
        URL, params={**MAP, "beneath": "Eng Berlin"}, headers=auth_headers(env["viewer"])
    )
    assert response.status_code == 200, response.text
    assert _summary(response.json()) == [("Berlin", 1, 1)]
    assert len(statements) == 1
    statement = statements[0]
    assert len(list(statement.selected_columns)) == 2
    parameters = statement.compile().params
    id_arrays = [value for value in parameters.values() if isinstance(value, list)]
    assert id_arrays == [[env["cards"]["Eng Berlin"].id]]


@pytest.mark.parametrize("removed", ["Eng Berlin", "Eng"])
async def test_map_path_survives_card_disappearing_before_name_projection(
    client, db, env, monkeypatch, removed
):
    from sqlalchemy import update

    from app.models.card import Card

    execute = db.execute
    removed_once = False

    async def remove_before_names(statement, *args, **kwargs):
        nonlocal removed_once
        columns = list(statement.selected_columns) if hasattr(statement, "selected_columns") else []
        if [column.key for column in columns] == ["id", "name"] and not removed_once:
            removed_once = True
            removed_id = env["cards"][removed].id
            await execute(update(Card).where(Card.parent_id == removed_id).values(parent_id=None))
            await execute(delete(Card).where(Card.id == removed_id))
        return await execute(statement, *args, **kwargs)

    monkeypatch.setattr(db, "execute", remove_before_names)
    response = await client.get(
        URL, params={**MAP, "beneath": "Eng Berlin"}, headers=auth_headers(env["viewer"])
    )
    assert removed_once
    assert response.status_code == (400 if removed == "Eng Berlin" else 200), response.text
    if removed == "Eng Berlin":
        assert response.json()["detail"] == "places_parent_not_found"
    else:
        assert _summary(response.json()) == [("Berlin", 1, 1)]


async def test_hidden_branch_layout_save_does_not_compare_private_path(client, db, env):
    editor = await _editor(db)
    created = await _create_map(client, env)
    original = created["widgets"][0]
    await _restrict(db, env, editor.role)
    outcomes = []
    for incoming in (PRIVATE, "Different / Unreadable branch"):
        widget = {
            **original,
            "config": {**original["config"], "beneath": incoming},
            "title": "Ignored incoming private title",
            "layout": {**original["layout"], "y": 8},
        }
        response = await client.patch(
            f"{BASE}/{created['id']}", json={"widgets": [widget]}, headers=auth_headers(editor)
        )
        outcomes.append(response.status_code)
        assert PRIVATE not in response.text
        stored = await db.get(Dashboard, created["id"], populate_existing=True)
        assert stored.widgets[0]["config"] == original["config"]
        assert stored.widgets[0]["title"] == original["title"]
        assert stored.widgets[0]["layout"]["y"] == 8
    assert outcomes == [200, 200]


@pytest.mark.parametrize("change", ["clear", "type", "public_setting"])
async def test_hidden_map_rejects_clear_type_and_public_setting_changes(client, db, env, change):
    editor = await _editor(db)
    created = await _create_map(client, env)
    original = created["widgets"][0]
    await _restrict(db, env, editor.role)
    widget = {**original, "config": {**original["config"]}}
    if change == "clear":
        widget["config"]["beneath"] = None
    elif change == "type":
        widget["type"] = "kpi"
        widget["config"] = {"query": {"card_type": "Organization"}}
    else:
        widget["config"]["size_field"] = "headCount"
    response = await client.patch(
        f"{BASE}/{created['id']}", json={"widgets": [widget]}, headers=auth_headers(editor)
    )
    assert response.status_code == 403, response.text
    stored = await db.get(Dashboard, created["id"], populate_existing=True)
    assert stored.widgets == created["widgets"]
