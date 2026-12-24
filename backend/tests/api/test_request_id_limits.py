"""UUID length boundaries for mixed batches, repeated query keys and CSV filters."""

from uuid import UUID

from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_relation,
    create_relation_type,
    create_role,
    create_stakeholder_role_def,
    create_tag,
    create_tag_group,
    create_user,
)


async def test_bulk_create_and_relations_reject_only_overlong_rows(client, db, admin_user):
    headers = auth_headers(admin_user)
    await create_card_type(db, has_hierarchy=True)
    parent = await create_card(db, name="Parent")
    rows = [
        {"row_index": 1, "type": "Application", "name": "Bad", "parent_id": parent.id.urn + "-"},
        {"row_index": 2, "type": "Application", "name": "Good", "parent_id": parent.id.urn},
    ]
    response = await client.post("/api/v1/cards/bulk-create", json={"cards": rows}, headers=headers)
    assert response.status_code == 200, response.text
    failed, created = response.json()["results"]
    assert failed["status"] == "failed"
    assert "Invalid parent_id" in failed["error"]
    assert created["status"] == "created"

    kind = await create_relation_type(db, key="app_to_app", target_type_key="Application")
    target = UUID(created["id"]).urn
    op = {"type": kind.key, "source": {"id": parent.id.urn}, "target": {"id": target}}
    operations = [
        {**op, "row_index": 1, "source": {"id": parent.id.urn + "-"}},
        {**op, "row_index": 2, "target": {"id": target + "-"}},
        {**op, "row_index": 3},
    ]
    response = await client.post(
        "/api/v1/relations/bulk", json={"operations": operations}, headers=headers
    )
    assert response.status_code == 200, response.text
    source, target_row, valid = response.json()["results"]
    assert "Invalid source UUID" in source["error"]
    assert "Invalid target UUID" in target_row["error"]
    assert valid["status"] == "upserted"


async def test_bulk_stakeholder_ids_keep_per_row_errors(client, db, admin_user, app_card_type):
    await create_stakeholder_role_def(db)
    card = await create_card(db)
    row = {"card_id": card.id.urn, "user_id": admin_user.id.urn, "role": "responsible"}
    operations = [
        {**row, "card_id": card.id.urn + "-"},
        {**row, "user_id": admin_user.id.urn + "-"},
        {"action": "remove", "stakeholder_id": UUID(int=1).urn + "-"},
        row,
    ]
    response = await client.post(
        "/api/v1/stakeholders/bulk",
        json={"operations": operations},
        headers=auth_headers(admin_user),
    )
    assert response.status_code == 200, response.text
    bad_card, bad_user, bad_assignment, valid = response.json()["results"]
    assert bad_card["error"].startswith("Invalid card_id")
    assert bad_user["error"].startswith("Invalid user_id")
    assert bad_assignment["error"] == "Invalid stakeholder_id"
    assert valid["status"] == "added"
    removal = {"action": "remove", "stakeholder_id": UUID(valid["stakeholder_id"]).urn}
    response = await client.post(
        "/api/v1/stakeholders/bulk",
        json={"operations": [removal]},
        headers=auth_headers(admin_user),
    )
    assert response.status_code == 200, response.text
    assert response.json()["results"][0]["status"] == "removed"


async def test_tags_reject_the_bad_batch_row_or_request_item(client, db, admin_user, app_card_type):
    headers = auth_headers(admin_user)
    card = await create_card(db)
    tag = await create_tag(db, group=await create_tag_group(db))
    valid = {"card_id": card.id.urn, "tag_ids": [tag.id.urn], "mode": "add"}
    operations = [
        {**valid, "card_id": card.id.urn + "-"},
        {**valid, "tag_ids": [tag.id.urn + "-"]},
        valid,
    ]
    response = await client.post(
        "/api/v1/cards/tags/bulk", json={"operations": operations}, headers=headers
    )
    assert response.status_code == 200, response.text
    rows = response.json()["results"]
    assert [row["status"] for row in rows] == ["not_found", "failed", "updated"]
    assert rows[-1]["tag_ids"] == [str(tag.id)]
    url = f"/api/v1/cards/{card.id}/tags"
    rejected = await client.post(url, json=[tag.id.urn, tag.id.urn + "-"], headers=headers)
    assert rejected.status_code == 422
    assert rejected.json()["detail"][0]["loc"] == ["body", 1]
    accepted = await client.post(url, json=[tag.id.urn], headers=headers)
    assert accepted.status_code == 201


async def test_risk_card_lists_skip_only_malformed_ids(client, db, admin_user, app_card_type):
    first = await create_card(db, name="First")
    second = await create_card(db, name="Second")
    ignored = await create_card(db, name="Ignored")
    headers = auth_headers(admin_user)
    invalid = ["malformed", ignored.id.urn + "-"]
    created = await client.post(
        "/api/v1/risks",
        headers=headers,
        json={"title": "Outage", "card_ids": [*invalid, first.id.urn]},
    )
    assert created.status_code == 200, created.text
    assert [link["card_id"] for link in created.json()["cards"]] == [str(first.id)]
    linked = await client.post(
        f"/api/v1/risks/{created.json()['id']}/cards",
        headers=headers,
        json={"card_ids": [second.id.urn, *invalid]},
    )
    assert linked.status_code == 200, linked.text
    assert {link["card_id"] for link in linked.json()["cards"]} == {str(first.id), str(second.id)}


async def test_repeated_risk_filter_checks_every_id_after_permissions(client, db, admin_user):
    role = await create_role(db, key="restricted", permissions={})
    restricted = await create_user(db, role=role.key)
    headers = auth_headers(admin_user)
    first, second = UUID(int=1).urn, UUID(int=2).urn
    for route in ("risks", "risks/metrics", "risks/mitigation-tasks/export"):
        url = "/api/v1/" + route
        valid = await client.get(url, params={"card_id": [first, second]}, headers=headers)
        assert valid.status_code == 200, (route, valid.text)
        params = {"card_id": [first, second + "-"]}
        denied = await client.get(url, params=params, headers=auth_headers(restricted))
        assert denied.status_code == 403, (route, denied.text)
        rejected = await client.get(url, params=params, headers=headers)
        assert rejected.status_code == 400, (route, rejected.text)
        assert rejected.json()["detail"] == "Invalid card_id"


async def test_csv_filters_keep_only_valid_urns(client, db, admin_user, app_card_type):
    headers = auth_headers(admin_user)
    first = await create_card(db, name="First")
    second = await create_card(db, name="Second")
    ignored = await create_card(db, name="Ignored")
    other = await create_card(db, name="Other")
    kind = await create_relation_type(db, key="app_to_app", target_type_key="Application")
    edge = await create_relation(db, type_key=kind.key, source_id=first.id, target_id=second.id)
    await create_relation(db, type_key=kind.key, source_id=ignored.id, target_id=other.id)
    value = f"{ignored.id.urn}-,broken, {first.id.urn} ,"
    cards = await client.get("/api/v1/cards", params={"ids": value}, headers=headers)
    assert [row["id"] for row in cards.json()["items"]] == [str(first.id)]
    relations = await client.get("/api/v1/relations", params={"card_ids": value}, headers=headers)
    assert [row["id"] for row in relations.json()] == [str(edge.id)]
    objectives = await client.get(
        "/api/v1/turbolens/architect/objective-dependencies",
        params={"objective_ids": value},
        headers=headers,
    )
    assert objectives.status_code == 200, objectives.text
    assert {node["id"] for node in objectives.json()["nodes"]} == {str(first.id), str(second.id)}


async def test_csv_limit_and_relation_count_precedence(client, admin_user, monkeypatch):
    # Let the in-process request reach the API even with the query key and URL prefix.
    monkeypatch.setattr("httpx._urlparse.MAX_URL_LENGTH", 200_000)
    headers = auth_headers(admin_user)
    limit = "x" * 65_535
    for route, name in (
        ("/api/v1/cards", "ids"),
        ("/api/v1/relations", "card_ids"),
        ("/api/v1/turbolens/architect/objective-dependencies", "objective_ids"),
    ):
        accepted = await client.get(route, params={name: limit}, headers=headers)
        assert accepted.status_code == 200, (route, accepted.status_code)
        rejected = await client.get(route, params={name: limit + "x"}, headers=headers)
        assert rejected.status_code == 422, (route, rejected.status_code)
        assert "65535" in rejected.json()["detail"]

    excessive = ",".join(["x" * 131] * 501)
    response = await client.get(
        "/api/v1/relations", params={"card_ids": excessive}, headers=headers
    )
    assert response.status_code == 400
    assert "at most 500" in response.json()["detail"]
