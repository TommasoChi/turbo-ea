"""Single UUID filters keep the route's existing access and error semantics."""

from uuid import UUID

from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_diagram,
    create_relation,
    create_relation_type,
    create_risk,
    create_role,
    create_user,
)

_UNKNOWN = UUID(int=1).urn
_OVERLONG = _UNKNOWN + "-"

_FILTERS = (
    ("/todos", "assigned_to", 422, "assigned_to must be a UUID"),
    ("/adr", "card_id", 400, "Invalid card id"),
    ("/adr", "initiative_id", 400, "Invalid initiative id"),
    ("/diagrams", "card_id", 422, "card_id must be a UUID"),
    ("/diagrams", "group_id", 422, "group_id must be a UUID"),
    ("/events", "card_id", 422, "card_id must be a UUID"),
    ("/relations", "card_id", 422, "card_id must be a UUID"),
    ("/reports/licensing", "card_id", 404, "Not found"),
    ("/reports/dependencies", "center_id", 422, "center_id must be a UUID"),
    ("/soaw", "initiative_id", 400, "Invalid initiative id"),
    ("/risks", "owner_id", 400, "Invalid owner_id"),
    ("/risks/metrics", "owner_id", 400, "Invalid owner_id"),
    ("/risks/mitigation-tasks/export", "owner_id", 400, "Invalid owner_id"),
    ("/cards", "parent_id", 422, "parent_id must be a UUID"),
)


async def test_malformed_and_overlong_filters_keep_route_errors(client, admin_user):
    # UUID() would discard the extra hyphen and accept the 46th character.
    assert UUID(_OVERLONG) == UUID(_UNKNOWN)
    headers = auth_headers(admin_user)
    for route, name, status, detail in _FILTERS:
        for value in ("not-a-uuid", _OVERLONG):
            response = await client.get("/api/v1" + route, params={name: value}, headers=headers)
            assert response.status_code == status, (route, name, value, response.text)
            assert response.json()["detail"] == detail, (route, name, value)


async def test_blank_and_unknown_urn_filters_keep_their_fallbacks(client, admin_user):
    headers = auth_headers(admin_user)
    for route, name, _, _ in _FILTERS:
        for value in ("", _UNKNOWN):
            response = await client.get("/api/v1" + route, params={name: value}, headers=headers)
            if route == "/reports/licensing":
                assert response.status_code == 404
                assert response.json()["detail"] == ("Card not found" if value else "Not found")
            else:
                assert response.status_code == 200, (route, name, value, response.text)


async def test_filter_length_does_not_preempt_authentication_or_permissions(client, db):
    role = await create_role(db, key="restricted", permissions={})
    user = await create_user(db, role=role.key)
    headers = auth_headers(user)
    for route, name, _, _ in _FILTERS:
        url = "/api/v1" + route
        params = {name: _OVERLONG}
        anonymous = await client.get(url, params=params)
        assert anonymous.status_code == 401, (route, name)
        # Todos checks the assignee after parsing. Relations scopes each result.
        if route not in ("/todos", "/relations"):
            denied = await client.get(url, params=params, headers=headers)
            assert denied.status_code == 403, (route, name, denied.text)

    own = await client.get("/api/v1/todos", params={"assigned_to": user.id.urn}, headers=headers)
    assert own.status_code == 200
    other = await client.get("/api/v1/todos", params={"assigned_to": _UNKNOWN}, headers=headers)
    assert other.status_code == 403
    assert other.json()["detail"] == "Cannot view other users' todos"


async def test_urn_filters_select_the_right_cards_and_edges(client, db, admin_user, app_card_type):
    headers = auth_headers(admin_user)
    first = await create_card(db, name="First")
    second = await create_card(db, name="Second", parent_id=first.id)
    third = await create_card(db, name="Third")
    kind = await create_relation_type(db, key="app_to_app", target_type_key="Application")
    edge = await create_relation(db, type_key=kind.key, source_id=first.id, target_id=second.id)
    await create_relation(db, type_key=kind.key, source_id=second.id, target_id=third.id)
    linked = await create_diagram(db, name="Linked", card_ids=[first.id])
    await create_diagram(db, name="Other", card_ids=[third.id])

    async def get(route, **params):
        response = await client.get("/api/v1" + route, params=params, headers=headers)
        assert response.status_code == 200, response.text
        return response.json()

    scope = {str(first.id), str(second.id)}
    for center in (str(first.id), first.id.urn, first.id.hex, "", _UNKNOWN):
        report = await get("/reports/dependencies", center_id=center, depth=1)
        expected = scope if center not in ("", _UNKNOWN) else scope | {str(third.id)}
        assert {n["id"] for n in report["nodes"]} == expected
    cards = await get("/cards", parent_id=first.id.urn)
    assert cards["total"] == 1
    assert [row["id"] for row in cards["items"]] == [str(second.id)]
    relations = await get("/relations", card_id=first.id.urn)
    assert [row["id"] for row in relations] == [str(edge.id)]
    diagrams = await get("/diagrams", card_id=first.id.urn)
    assert [row["id"] for row in diagrams] == [str(linked.id)]
    await get("/reports/licensing", card_id=first.id.urn)


async def test_risk_owner_urn_filters_both_list_and_metrics(client, db, admin_user):
    mine = await create_risk(db, owner_id=admin_user.id)
    await create_risk(db, title="Unassigned")
    headers = auth_headers(admin_user)
    for route in ("/api/v1/risks", "/api/v1/risks/metrics"):
        for owner, total in ((admin_user.id.urn, 1), ("", 2), (_UNKNOWN, 0)):
            response = await client.get(route, params={"owner_id": owner}, headers=headers)
            assert response.status_code == 200, response.text
            assert response.json()["total"] == total
            if route == "/api/v1/risks" and total == 1:
                assert [risk["id"] for risk in response.json()["items"]] == [str(mine.id)]


async def test_adr_initiative_precedence_keeps_the_card_length_limit(client, db, admin_user):
    headers = auth_headers(admin_user)
    await create_card_type(db, key="Initiative", label="Initiative")
    initiative = await create_card(db, card_type="Initiative")
    route = "/api/v1/adr"
    linked = await client.post(
        route, json={"title": "Linked", "linked_card_ids": [str(initiative.id)]}, headers=headers
    )
    assert linked.status_code == 201, linked.text
    unrelated = await client.post(route, json={"title": "Other"}, headers=headers)
    assert unrelated.status_code == 201
    for params in (
        {"card_id": initiative.id.urn},
        {"initiative_id": initiative.id.urn, "card_id": _UNKNOWN},
        {"initiative_id": initiative.id.urn, "card_id": "ignored"},
    ):
        result = await client.get(route, params=params, headers=headers)
        assert result.status_code == 200
        assert [row["id"] for row in result.json()] == [linked.json()["id"]]
    for initiative_id, detail in (
        (initiative.id.urn, "Invalid card id"),
        (_OVERLONG, "Invalid initiative id"),
    ):
        params = {"initiative_id": initiative_id, "card_id": _OVERLONG}
        response = await client.get(route, params=params, headers=headers)
        assert response.status_code == 400
        assert response.json()["detail"] == detail


async def test_empty_selections_still_bound_unused_filters(client, db, admin_user, member_user):
    # An unrestricted diagram reader skips the card lookup, even for an unknown ID.
    await create_card_type(db, role_permissions={"member": {"inventory.view": False}})
    hidden = await create_card(db)
    for route, selection, name, user in (
        ("/api/v1/diagrams", {"card_id": hidden.id.urn}, "group_id", member_user),
        ("/api/v1/cards", {"ids": "broken"}, "parent_id", admin_user),
    ):
        headers = auth_headers(user)
        for value in ("ignored", _UNKNOWN):
            result = await client.get(route, params={**selection, name: value}, headers=headers)
            context = (route, name, value, result.text)
            assert result.status_code == 200, context
            assert (result.json() if name == "group_id" else result.json()["items"]) == [], context
        rejected = await client.get(route, params={**selection, name: _OVERLONG}, headers=headers)
        context = (route, name, _OVERLONG, rejected.text)
        assert rejected.status_code == 422, context
        assert rejected.json()["detail"] == f"{name} must be a UUID", context
