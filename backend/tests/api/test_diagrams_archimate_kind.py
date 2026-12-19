from __future__ import annotations

import uuid

import pytest

from app.models.app_settings import AppSettings
from app.models.archimate_viewpoint import ArchimateViewpoint
from tests.conftest import auth_headers, create_card, create_card_type, create_role, create_user

XML = '<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" identifier="m"/>'
AM = {"format": "archimate-exchange-3.1", "xml": XML}


@pytest.fixture
async def env(db):
    db.add(AppSettings(id="default", general_settings={"archimateEnabled": True}))
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    # A real, non-hidden viewpoint for the archimate-create viewpoint check
    # (Task 5) -- not the full seed.seed_metamodel(), which collides with this
    # file's own create_card_type() calls ("Application" is already seeded).
    db.add(ArchimateViewpoint(key="organization", name="Organization", layer="business"))
    await db.flush()
    return {"admin": await create_user(db, email="a@t.com", role="admin")}


async def _create(client, env, **body):
    # Every existing archimate-kind test in this file predates the viewpoint
    # requirement; default a real seeded viewpoint so they keep exercising the
    # data-shape/publish/etc. behaviour they actually test. A test for the
    # viewpoint check itself passes viewpoint_key explicitly (None or unknown)
    # to opt out of this default.
    if body.get("kind") == "archimate" and "viewpoint_key" not in body:
        body["viewpoint_key"] = "organization"
    return await client.post("/api/v1/diagrams", json=body, headers=auth_headers(env["admin"]))


async def test_default_kind_is_drawio(client, env):
    r = await _create(client, env, name="d", data={"xml": "<mxGraphModel/>"})
    assert r.status_code == 201
    got = (
        await client.get(f"/api/v1/diagrams/{r.json()['id']}", headers=auth_headers(env["admin"]))
    ).json()
    assert got["kind"] == "drawio"


async def test_archimate_diagram_roundtrips_its_data(client, env):
    r = await _create(client, env, name="a", kind="archimate", data=AM)
    assert r.status_code == 201
    got = (
        await client.get(f"/api/v1/diagrams/{r.json()['id']}", headers=auth_headers(env["admin"]))
    ).json()
    assert got["kind"] == "archimate" and got["data"] == AM
    assert got["viewpoint_key"] == "organization"


@pytest.mark.parametrize(
    "data",
    [
        None,
        {},
        {"xml": "<x/>"},
        {"format": "archimate-exchange-3.1"},
        {"format": "archimate-exchange-3.1", "xml": ""},
        {"format": "other", "xml": "<x/>"},
    ],
)
async def test_archimate_data_shape_is_enforced(client, env, data):
    r = await _create(client, env, name="a", kind="archimate", data=data)
    assert r.status_code == 422


async def test_drawio_create_refuses_archimate_data(client, env):
    assert (await _create(client, env, name="d", data=AM)).status_code == 422


async def test_archimate_diagram_without_viewpoint_is_rejected(client, env):
    r = await _create(client, env, name="a", kind="archimate", data=AM, viewpoint_key=None)
    assert r.status_code == 422


async def test_drawio_diagram_does_not_need_a_viewpoint(client, env):
    r = await _create(client, env, name="d")
    assert r.status_code == 201


@pytest.mark.parametrize("viewpoint", ["organization", "missing", ""])
async def test_drawio_rejects_viewpoint_without_catalogue_lookup(client, env, viewpoint):
    r = await _create(client, env, name="d", kind="drawio", viewpoint_key=viewpoint)
    assert r.status_code == 422


async def test_archimate_diagram_with_unknown_viewpoint_is_rejected(client, env):
    r = await _create(client, env, name="a", kind="archimate", data=AM, viewpoint_key="nope")
    assert r.status_code == 404


async def test_unknown_kind_is_rejected(client, env):
    assert (await _create(client, env, name="a", kind="visio")).status_code == 422


async def test_list_defaults_to_drawio_and_filters_by_kind(client, env):
    h = auth_headers(env["admin"])
    d = (await _create(client, env, name="draw", data={"xml": "<m/>"})).json()["id"]
    a = (await _create(client, env, name="arch", kind="archimate", data=AM)).json()["id"]
    ids = lambda rows: {x["id"] for x in rows}  # noqa: E731
    assert ids((await client.get("/api/v1/diagrams", headers=h)).json()) == {d}
    assert ids((await client.get("/api/v1/diagrams?kind=drawio", headers=h)).json()) == {d}
    assert ids((await client.get("/api/v1/diagrams?kind=archimate", headers=h)).json()) == {a}
    assert ids((await client.get("/api/v1/diagrams?kind=all", headers=h)).json()) == {d, a}
    rows = (await client.get("/api/v1/diagrams?kind=all", headers=h)).json()
    assert {x["id"]: x["kind"] for x in rows} == {d: "drawio", a: "archimate"}
    assert (await client.get("/api/v1/diagrams?kind=nope", headers=h)).status_code == 422


async def test_card_linked_listing_hides_archimate_diagrams_by_default(client, env, db):
    """`GET /diagrams?card_id=` with no `kind` lists DrawIO only (Resources tab asks `kind=all`)."""
    h = auth_headers(env["admin"])
    await create_card_type(db, key="Application", label="Application")
    card = await create_card(db, card_type="Application", name="App", user_id=env["admin"].id)
    d = (
        await _create(client, env, name="draw", data={"xml": "<m/>"}, card_ids=[str(card.id)])
    ).json()["id"]
    a = (
        await _create(
            client,
            env,
            name="arch",
            kind="archimate",
            data=AM | {"xml": linked_xml(card.id)},
            card_ids=[str(card.id)],
        )
    ).json()["id"]
    url = f"/api/v1/diagrams?card_id={card.id}"
    assert {x["id"] for x in (await client.get(url, headers=h)).json()} == {d}
    assert {x["id"] for x in (await client.get(url + "&kind=all", headers=h)).json()} == {d, a}
    # Native associations follow the model even when the explicit list is omitted.
    got = (await client.get(f"/api/v1/diagrams/{a}", headers=h)).json()
    assert got["card_ids"] == [str(card.id)]
    r = await client.patch(f"/api/v1/diagrams/{a}", json={"data": AM, "card_ids": []}, headers=h)
    assert r.status_code == 200 and r.json()["card_ids"] == []


async def test_patch_checks_the_data_shape_against_the_kind(client, env):
    h = auth_headers(env["admin"])
    a = (await _create(client, env, name="arch", kind="archimate", data=AM)).json()["id"]
    d = (await _create(client, env, name="draw", data={"xml": "<m/>"})).json()["id"]
    r = await client.patch(f"/api/v1/diagrams/{a}", json={"data": {"xml": "<m/>"}}, headers=h)
    assert r.status_code == 422
    assert (
        await client.patch(f"/api/v1/diagrams/{d}", json={"data": AM}, headers=h)
    ).status_code == 422
    new = {**AM, "xml": XML + " "}
    ok = await client.patch(f"/api/v1/diagrams/{a}", json={"data": new}, headers=h)
    assert ok.status_code == 200
    assert (await client.get(f"/api/v1/diagrams/{a}", headers=h)).json()["data"] == new


@pytest.mark.parametrize(
    ("kind", "notation"),
    [
        ("drawio", "archimate-3.2"),
        ("drawio", "archimate-4.0"),
        ("drawio", None),
        ("drawio", ["archimate"]),
        ("archimate", "standard"),
        ("archimate", "archimate"),
    ],
)
async def test_no_conversion(client, env, kind, notation):
    original = AM if kind == "archimate" else {"xml": "<mxGraphModel/>"}
    invalid = {**original, "notation": notation}
    rejected = await _create(client, env, name="Invalid", kind=kind, data=invalid)
    assert rejected.status_code == 422
    headers = auth_headers(env["admin"])
    assert (await client.get("/api/v1/diagrams?kind=all", headers=headers)).json() == []

    created = await _create(client, env, name="Original", kind=kind, data=original)
    assert created.status_code == 201
    url = f"/api/v1/diagrams/{created.json()['id']}"
    updated = await client.patch(url, json={"data": invalid}, headers=headers)
    assert updated.status_code == 422
    saved = (await client.get(url, headers=headers)).json()
    assert saved["kind"] == kind
    assert saved["data"] == original


async def test_kind_cannot_be_changed(client, env):
    h = auth_headers(env["admin"])
    d = (await _create(client, env, name="draw", data={"xml": "<m/>"})).json()["id"]
    r = await client.patch(f"/api/v1/diagrams/{d}", json={"kind": "archimate"}, headers=h)
    assert r.status_code == 422
    # Re-sending the same kind is a no-op, not an error.
    same = await client.patch(f"/api/v1/diagrams/{d}", json={"kind": "drawio"}, headers=h)
    assert same.status_code == 200


async def test_archimate_diagrams_cannot_be_published(client, env):
    h = auth_headers(env["admin"])
    a = (await _create(client, env, name="arch", kind="archimate", data=AM)).json()["id"]
    r = await client.post(f"/api/v1/diagrams/{a}/publish", json={}, headers=h)
    assert r.status_code == 400 and "cannot be published" in r.json()["detail"]
    got = (await client.get(f"/api/v1/diagrams/{a}", headers=h)).json()
    assert got["is_published"] is False and got["public_slug"] is None


async def test_drawio_diagrams_still_publish(client, env):
    h = auth_headers(env["admin"])
    d = (await _create(client, env, name="draw", data={"xml": "<m/>"})).json()["id"]
    r = await client.post(f"/api/v1/diagrams/{d}/publish", json={}, headers=h)
    assert r.status_code == 200 and r.json()["is_published"] is True


async def test_unknown_kind_on_patch_is_rejected(client, env):
    h = auth_headers(env["admin"])
    d = (await _create(client, env, name="draw", data={"xml": "<m/>"})).json()["id"]
    r = await client.patch(f"/api/v1/diagrams/{d}", json={"kind": "visio"}, headers=h)
    assert r.status_code == 422


async def test_group_diagram_count_blends_both_kinds(client, env):
    h = auth_headers(env["admin"])
    g = (await client.post("/api/v1/diagram-groups", json={"name": "G"}, headers=h)).json()["id"]
    d = (await _create(client, env, name="draw", data={"xml": "<m/>"})).json()["id"]
    a = (await _create(client, env, name="arch", kind="archimate", data=AM)).json()["id"]
    for did in (d, a):
        r = await client.put(f"/api/v1/diagrams/{did}/groups", json={"group_ids": [g]}, headers=h)
        assert r.status_code == 200
    groups = (await client.get("/api/v1/diagram-groups", headers=h)).json()
    row = next(x for x in groups if x["id"] == g)
    assert row["diagram_count"] == 2
    assert row["diagram_count_drawio"] == 1
    assert row["diagram_count_archimate"] == 1
    r = await client.patch(f"/api/v1/diagram-groups/{g}", json={"name": "G2"}, headers=h)
    assert r.json()["diagram_count"] == 2


async def test_published_archimate_row_never_serves_publicly(client, env, db):
    from app.models.diagram import Diagram

    a = (await _create(client, env, name="arch", kind="archimate", data=AM)).json()["id"]
    row = await db.get(Diagram, uuid.UUID(a))
    row.is_published, row.public_slug = True, "arch-slug"
    await db.commit()
    assert (await client.get("/api/v1/diagrams/public/arch-slug")).status_code == 404
    assert (await client.get("/api/v1/diagrams/public/arch-slug/gate")).status_code == 404


# ── card_ids sync: purged and hidden cards ───────────────────────────────────


@pytest.fixture
async def cards_env(db):
    from sqlalchemy import select

    from app.core.permissions import MEMBER_PERMISSIONS
    from app.models.card_type import CardType
    from app.services.permission_service import PermissionService

    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(db, key="member", label="Member", permissions=MEMBER_PERMISSIONS)
    await create_card_type(db, key="Application", label="Application")
    await create_card_type(db, key="Initiative", label="Initiative")
    ct = (await db.execute(select(CardType).where(CardType.key == "Initiative"))).scalar_one()
    ct.role_permissions = {"member": {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    return {
        "admin": await create_user(db, email="a@t.com", role="admin"),
        "member": await create_user(db, email="m@t.com", role="member"),
        "app": await create_card(db, card_type="Application", name="App"),
        "secret": await create_card(db, card_type="Initiative", name="Secret"),
    }


async def test_patch_drops_the_id_of_a_purged_card(client, cards_env, db):
    """A hard-purged card's id lingers in the XML: saving must not 500 on the FK."""
    h = auth_headers(cards_env["admin"])
    app = cards_env["app"]
    d = (
        await client.post(
            "/api/v1/diagrams",
            json={"name": "d", "data": {"xml": "<m/>"}, "card_ids": [str(app.id)]},
            headers=h,
        )
    ).json()["id"]
    app_id = str(app.id)
    await db.delete(app)
    await db.commit()
    r = await client.patch(f"/api/v1/diagrams/{d}", json={"card_ids": [app_id]}, headers=h)
    assert r.status_code == 200 and r.json()["card_ids"] == []
    assert (await client.get(f"/api/v1/diagrams/{d}", headers=h)).json()["card_ids"] == []


async def test_create_drops_a_non_existent_card_id(client, cards_env):
    h = auth_headers(cards_env["admin"])
    ghost = str(uuid.uuid4())
    r = await client.post(
        "/api/v1/diagrams",
        json={"name": "d", "data": {"xml": "<m/>"}, "card_ids": [ghost, str(cards_env["app"].id)]},
        headers=h,
    )
    assert r.status_code == 201 and r.json()["card_ids"] == [str(cards_env["app"].id)]


async def test_patch_keeps_an_already_linked_hidden_card(client, cards_env):
    admin_h, member_h = auth_headers(cards_env["admin"]), auth_headers(cards_env["member"])
    app, secret = str(cards_env["app"].id), str(cards_env["secret"].id)
    d = (
        await client.post(
            "/api/v1/diagrams",
            json={"name": "d", "data": {"xml": "<m/>"}, "card_ids": [app, secret]},
            headers=admin_h,
        )
    ).json()["id"]
    # The member's client only ever saw `app`, and the XML still references both.
    r = await client.patch(
        f"/api/v1/diagrams/{d}", json={"card_ids": [app, secret]}, headers=member_h
    )
    assert r.status_code == 200 and r.json()["card_ids"] == [app]
    r = await client.patch(f"/api/v1/diagrams/{d}", json={"card_ids": [app]}, headers=member_h)
    assert r.status_code == 200
    got = (await client.get(f"/api/v1/diagrams/{d}", headers=admin_h)).json()
    assert set(got["card_ids"]) == {app, secret}


async def test_patch_refuses_a_new_link_to_a_hidden_card(client, cards_env):
    admin_h, member_h = auth_headers(cards_env["admin"]), auth_headers(cards_env["member"])
    d = (
        await client.post(
            "/api/v1/diagrams", json={"name": "d", "data": {"xml": "<m/>"}}, headers=admin_h
        )
    ).json()["id"]
    r = await client.patch(
        f"/api/v1/diagrams/{d}", json={"card_ids": [str(cards_env["secret"].id)]}, headers=member_h
    )
    assert r.status_code == 404


# ── card link / unlink endpoints ─────────────────────────────────────────────

REFUSED = "An ArchiMate diagram's card links come from its model"


async def _archimate_row(db):
    from app.models.diagram import Diagram

    db.add(ArchimateViewpoint(key="organization", name="Organization", layer="business"))
    await db.flush()
    d = Diagram(
        name="a", kind="archimate", archimate_version="3.2", viewpoint_key="organization", data=AM
    )
    db.add(d)
    await db.flush()
    return d


async def _drawio(client, user):
    r = await client.post(
        "/api/v1/diagrams",
        json={"name": "d", "data": {"xml": "<m/>"}},
        headers=auth_headers(user),
    )
    return r.json()["id"]


async def test_link_an_archimate_diagram_is_refused(client, cards_env, db):
    d = await _archimate_row(db)
    h = auth_headers(cards_env["admin"])
    r = await client.post(
        f"/api/v1/diagrams/{d.id}/cards", json={"card_id": str(cards_env["app"].id)}, headers=h
    )
    assert r.status_code == 409
    assert r.json()["detail"] == REFUSED


async def test_unlink_an_archimate_diagram_is_refused(client, cards_env, db):
    d = await _archimate_row(db)
    h = auth_headers(cards_env["admin"])
    r = await client.delete(f"/api/v1/diagrams/{d.id}/cards/{cards_env['app'].id}", headers=h)
    assert r.status_code == 409
    assert r.json()["detail"] == REFUSED


async def test_link_an_archimate_diagram_needs_the_layer_key(client, cards_env, db):
    d = await _archimate_row(db)
    await create_role(db, key="dm", label="dm", permissions={"diagrams.manage": True})
    h = auth_headers(await create_user(db, email="dm@t.com", role="dm"))
    app = str(cards_env["app"].id)
    r = await client.post(f"/api/v1/diagrams/{d.id}/cards", json={"card_id": app}, headers=h)
    assert r.status_code == 403
    assert (
        await client.delete(f"/api/v1/diagrams/{d.id}/cards/{app}", headers=h)
    ).status_code == 403


async def test_link_a_hidden_card_and_a_missing_card_answer_the_same(client, cards_env):
    d = await _drawio(client, cards_env["admin"])
    h = auth_headers(cards_env["member"])
    url = f"/api/v1/diagrams/{d}/cards"
    hidden = await client.post(url, json={"card_id": str(cards_env["secret"].id)}, headers=h)
    missing = await client.post(url, json={"card_id": str(uuid.uuid4())}, headers=h)
    assert hidden.status_code == missing.status_code == 404
    assert hidden.json() == missing.json()
    hidden = await client.delete(f"{url}/{cards_env['secret'].id}", headers=h)
    missing = await client.delete(f"{url}/{uuid.uuid4()}", headers=h)
    assert hidden.status_code == missing.status_code == 404
    assert hidden.json() == missing.json()


async def test_a_caller_cannot_unlink_a_card_it_cannot_read(client, cards_env):
    d = await _drawio(client, cards_env["admin"])
    secret = str(cards_env["secret"].id)
    url = f"/api/v1/diagrams/{d}/cards"
    admin = auth_headers(cards_env["admin"])
    assert (await client.post(url, json={"card_id": secret}, headers=admin)).status_code == 201
    r = await client.delete(f"{url}/{secret}", headers=auth_headers(cards_env["member"]))
    assert r.status_code == 404 and r.json()["detail"] == "Card not found"
    r = await client.get(f"/api/v1/diagrams/{d}", headers=admin)
    assert secret in r.json()["card_ids"]


async def test_an_unrestricted_caller_gets_404_for_a_missing_card(client, cards_env):
    d = await _drawio(client, cards_env["admin"])
    h = auth_headers(cards_env["admin"])
    url = f"/api/v1/diagrams/{d}/cards"
    r = await client.post(url, json={"card_id": str(uuid.uuid4())}, headers=h)
    assert r.status_code == 404 and r.json()["detail"] == "Card not found"
    r = await client.delete(f"{url}/{uuid.uuid4()}", headers=h)
    assert r.status_code == 404 and r.json()["detail"] == "Card not found"


async def test_link_and_unlink_a_readable_card_still_work(client, cards_env):
    d = await _drawio(client, cards_env["admin"])
    h = auth_headers(cards_env["member"])
    url = f"/api/v1/diagrams/{d}/cards"
    app = str(cards_env["app"].id)
    assert (await client.post(url, json={"card_id": app}, headers=h)).status_code == 201
    assert (await client.post(url, json={"card_id": app}, headers=h)).status_code == 409
    assert (await client.delete(f"{url}/{app}", headers=h)).status_code == 204
    r = await client.delete(f"{url}/{app}", headers=h)
    assert r.status_code == 404 and r.json()["detail"] == "Link not found"


def linked_xml(*card_ids):
    elements = "".join(
        f'<element identifier="e{i}" xsi:type="ApplicationComponent"><name>Local</name>'
        '<properties><property propertyDefinitionRef="propid-turboea-cardId">'
        f"<value>{card_id}</value></property></properties></element>"
        for i, card_id in enumerate(card_ids)
    )
    return (
        '<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" identifier="m">'
        f"<elements>{elements}</elements><propertyDefinitions>"
        '<propertyDefinition identifier="propid-turboea-cardId" type="string">'
        "<name>Card</name></propertyDefinition></propertyDefinitions></model>"
    )


async def test_native_digest_is_returned_and_guards_all_protected_saves(client, env, db):
    from app.models.diagram import Diagram

    created = await _create(client, env, name="native", kind="archimate", data=AM)
    assert created.status_code == 201
    assert len(created.json()["content_digest"]) == 64
    diagram_id = created.json()["id"]
    row = await db.get(Diagram, uuid.UUID(diagram_id))
    row.archimate_sync_enabled = True
    await db.commit()
    headers = auth_headers(env["admin"])
    detail = (await client.get(f"/api/v1/diagrams/{diagram_id}", headers=headers)).json()
    token = detail["content_digest"]
    for payload in ({"name": "next"}, {"description": "next"}, {"data": AM | {"zoom": 2}}):
        response = await client.patch(
            f"/api/v1/diagrams/{diagram_id}", json=payload, headers=headers
        )
        assert response.status_code == 409
        assert response.json()["detail"] == "diagram_revision_required"
    stale = await client.patch(
        f"/api/v1/diagrams/{diagram_id}",
        headers=headers,
        json={"name": "next", "expected_digest": "stale"},
    )
    assert stale.status_code == 409 and stale.json()["detail"] == "diagram_changed"
    saved = await client.patch(
        f"/api/v1/diagrams/{diagram_id}",
        headers=headers,
        json={"name": "next", "expected_digest": token},
    )
    assert saved.status_code == 200
    assert saved.json()["content_digest"] != token


async def test_native_save_derives_associations_without_client_ids_and_rejects_extras(
    client, env, db
):
    from sqlalchemy import select

    from app.models.diagram import diagram_cards

    await create_card_type(db)
    card = await create_card(db, name="Referenced")
    extra = await create_card(db, name="Extra")
    created = await _create(client, env, name="native", kind="archimate", data=AM)
    diagram_id = created.json()["id"]
    headers = auth_headers(env["admin"])
    data = AM | {"xml": linked_xml(card.id)}
    saved = await client.patch(
        f"/api/v1/diagrams/{diagram_id}", headers=headers, json={"data": data}
    )
    assert saved.status_code == 200
    assert saved.json()["card_ids"] == [str(card.id)]
    rejected = await client.patch(
        f"/api/v1/diagrams/{diagram_id}",
        headers=headers,
        json={"data": data, "card_ids": [str(extra.id)]},
    )
    assert rejected.status_code == 422
    assert set(
        await db.scalars(
            select(diagram_cards.c.card_id).where(
                diagram_cards.c.diagram_id == uuid.UUID(diagram_id)
            )
        )
    ) == {card.id}


async def test_native_save_authorizes_stored_xml_before_removing_restricted_element(
    client, env, db
):
    from app.models.diagram import Diagram

    await create_role(
        db,
        key="restricted_writer",
        permissions={
            "archimatediagrams.business.manage": True,
        },
    )
    writer = await create_user(db, role="restricted_writer")
    await create_card_type(
        db,
        key="Private",
        role_permissions={
            "restricted_writer": {"inventory.view": False},
        },
    )
    hidden = await create_card(db, card_type="Private", name="Secret")
    row = Diagram(
        name="Native",
        kind="archimate",
        archimate_version="3.2",
        data=AM | {"xml": linked_xml(hidden.id)},
    )
    db.add(row)
    await db.flush()
    response = await client.patch(
        f"/api/v1/diagrams/{row.id}", headers=auth_headers(writer), json={"data": AM}
    )
    assert response.status_code == 404
    await db.refresh(row)
    assert str(hidden.id) in row.data["xml"]


async def test_native_save_preserves_hidden_database_only_association(client, env, db):
    from sqlalchemy import insert, select

    from app.models.diagram import Diagram, diagram_cards

    await create_role(
        db,
        key="restricted_writer",
        permissions={
            "archimatediagrams.business.manage": True,
        },
    )
    writer = await create_user(db, role="restricted_writer")
    await create_card_type(
        db,
        key="Private",
        role_permissions={
            "restricted_writer": {"inventory.view": False, "inventory.edit": False},
        },
    )
    hidden = await create_card(db, card_type="Private", name="Secret")
    row = Diagram(name="Native", kind="archimate", archimate_version="3.2", data=AM)
    db.add(row)
    await db.flush()
    await db.execute(insert(diagram_cards).values(diagram_id=row.id, card_id=hidden.id))
    response = await client.patch(
        f"/api/v1/diagrams/{row.id}",
        headers=auth_headers(writer),
        json={"data": AM, "card_ids": []},
    )
    assert response.status_code == 200
    assert response.json()["card_ids"] == []
    assert (
        await db.scalar(select(diagram_cards.c.card_id).where(diagram_cards.c.diagram_id == row.id))
        == hidden.id
    )


async def test_scope_revocation_during_parse_precedes_stale_save_conflict(
    client, env, db, monkeypatch
):
    from app.api.v1 import diagrams as controller
    from app.models.diagram import Diagram

    await create_role(
        db,
        key="restricted_writer",
        permissions={
            "archimatediagrams.business.manage": True,
        },
    )
    writer = await create_user(db, role="restricted_writer")
    await create_card_type(
        db,
        key="Private",
        role_permissions={
            "restricted_writer": {"inventory.view": False, "inventory.edit": False},
        },
    )
    hidden = await create_card(db, card_type="Private", name="Secret")
    row = Diagram(name="Native", kind="archimate", archimate_version="3.2", data=AM)
    db.add(row)
    await db.flush()
    original = controller.run_in_threadpool
    changed = False

    async def concurrent_parse(function, *args, **kwargs):
        nonlocal changed
        result = await original(function, *args, **kwargs)
        if function.__name__ == "parse_save_snapshots" and not changed:
            changed = True
            row.data = AM | {"xml": linked_xml(hidden.id)}
            await db.commit()
        return result

    monkeypatch.setattr(controller, "run_in_threadpool", concurrent_parse)
    response = await client.patch(
        f"/api/v1/diagrams/{row.id}",
        headers=auth_headers(writer),
        json={"name": "attempt", "expected_digest": "stale"},
    )
    assert response.status_code == 404
    await db.refresh(row)
    assert row.name == "Native"
    assert str(hidden.id) in row.data["xml"]


@pytest.mark.parametrize("action", ["delete", "propose_hidden"])
async def test_native_mutations_refuse_restricted_complete_model(client, env, db, action):
    from app.models.diagram import Diagram

    await create_role(
        db,
        key="restricted_writer",
        permissions={
            "archimatediagrams.business.manage": True,
        },
    )
    writer = await create_user(db, role="restricted_writer")
    await create_card_type(
        db,
        key="Private",
        role_permissions={
            "restricted_writer": {"inventory.view": False, "inventory.edit": False},
        },
    )
    hidden = await create_card(db, card_type="Private", name="Secret")
    data = AM | {"xml": linked_xml(hidden.id)}
    row = Diagram(
        name="Native",
        kind="archimate",
        archimate_version="3.2",
        data=data if action == "delete" else AM,
    )
    db.add(row)
    await db.flush()
    if action == "delete":
        response = await client.delete(f"/api/v1/diagrams/{row.id}", headers=auth_headers(writer))
    else:
        response = await client.patch(
            f"/api/v1/diagrams/{row.id}", headers=auth_headers(writer), json={"data": data}
        )
    assert response.status_code == 404
    assert await db.get(Diagram, row.id) is not None


@pytest.mark.parametrize("operation", ["create", "update"])
async def test_native_write_response_keeps_its_own_committed_revision(
    client, env, db, monkeypatch, operation
):
    from sqlalchemy import select

    from app.models.diagram import Diagram
    from app.services.archimate.sync_revision import content_digest

    diagram_id = None
    if operation == "update":
        created = await _create(client, env, name="before", kind="archimate", data=AM)
        diagram_id = created.json()["id"]
    original_commit = db.commit
    own_digest = None
    competing_data = AM | {"xml": XML + " "}

    async def competing_commit():
        nonlocal own_digest
        await original_commit()
        row = await db.scalar(select(Diagram).where(Diagram.name == "writer A"))
        if row is not None and own_digest is None:
            own_digest = content_digest(row, [])
            row.name = "writer B"
            row.data = competing_data
            await original_commit()

    monkeypatch.setattr(db, "commit", competing_commit)
    if operation == "create":
        response = await _create(client, env, name="writer A", kind="archimate", data=AM)
    else:
        response = await client.patch(
            f"/api/v1/diagrams/{diagram_id}",
            headers=auth_headers(env["admin"]),
            json={"name": "writer A", "data": AM},
        )
    assert response.status_code in {200, 201}
    assert response.json()["name"] == "writer A"
    assert response.json()["content_digest"] == own_digest
    stale = await client.patch(
        f"/api/v1/diagrams/{response.json()['id']}",
        headers=auth_headers(env["admin"]),
        json={"data": AM, "expected_digest": own_digest},
    )
    assert stale.status_code == 409
    row = await db.get(Diagram, uuid.UUID(response.json()["id"]))
    assert row.name == "writer B" and row.data == competing_data


@pytest.mark.parametrize("revocation", ["manage", "viewpoint"])
async def test_native_create_rechecks_access_after_xml_preparation(
    client, env, db, monkeypatch, revocation
):
    from sqlalchemy import select

    from app.api.v1 import diagrams as controller
    from app.models.diagram import Diagram

    role = await create_role(
        db, key="native_creator", permissions={"archimatediagrams.business.manage": True}
    )
    actor = await create_user(db, role="native_creator")
    original = controller.run_in_threadpool

    async def revoke_during_parse(function, *args, **kwargs):
        result = await original(function, *args, **kwargs)
        if hasattr(result, "card_ids"):
            if revocation == "manage":
                role.permissions = {}
            else:
                viewpoint = await db.scalar(
                    select(ArchimateViewpoint).where(ArchimateViewpoint.key == "organization")
                )
                viewpoint.is_hidden = True
            await db.commit()
        return result

    monkeypatch.setattr(controller, "run_in_threadpool", revoke_during_parse)
    response = await client.post(
        "/api/v1/diagrams",
        headers=auth_headers(actor),
        json={
            "name": "denied",
            "kind": "archimate",
            "viewpoint_key": "organization",
            "data": AM,
        },
    )
    assert response.status_code == (403 if revocation == "manage" else 404)
    assert await db.scalar(select(Diagram.id).where(Diagram.name == "denied")) is None


@pytest.mark.parametrize("operation", ["rename", "delete"])
async def test_malformed_stored_native_model_is_unavailable_for_mutation(
    client, env, db, operation
):
    from app.models.diagram import Diagram

    malformed = linked_xml(uuid.uuid4()).replace(
        "</value></property>",
        '</value></property><property propertyDefinitionRef="propid-turboea-cardId">'
        "<value>duplicate</value></property>",
    )
    row = Diagram(
        name="legacy", kind="archimate", archimate_version="3.2", data=AM | {"xml": malformed}
    )
    db.add(row)
    await db.flush()
    if operation == "delete":
        response = await client.delete(
            f"/api/v1/diagrams/{row.id}", headers=auth_headers(env["admin"])
        )
    else:
        response = await client.patch(
            f"/api/v1/diagrams/{row.id}",
            headers=auth_headers(env["admin"]),
            json={"name": "changed"},
        )
    assert response.status_code == 404
    await db.refresh(row)
    assert row.name == "legacy" and row.data["xml"] == malformed


async def test_native_read_and_patch_sort_uuid_links(client, env, db):
    await create_card_type(db)
    cards = [await create_card(db, name=str(index)) for index in range(8)]
    data = AM | {"xml": linked_xml(*(card.id for card in reversed(cards)))}
    created = await _create(client, env, name="ordered", kind="archimate", data=data)
    expected = sorted(str(card.id) for card in cards)
    read = await client.get(
        f"/api/v1/diagrams/{created.json()['id']}", headers=auth_headers(env["admin"])
    )
    assert read.json()["card_ids"] == expected
    saved = await client.patch(
        f"/api/v1/diagrams/{created.json()['id']}",
        headers=auth_headers(env["admin"]),
        json={"name": "ordered again"},
    )
    assert saved.json()["card_ids"] == expected


async def test_drawio_detail_keeps_existing_link_order(client, env, db, monkeypatch):
    from app.api.v1 import diagrams as controller

    await create_card_type(db)
    cards = [await create_card(db, name=str(index)) for index in range(8)]
    created = await _create(
        client,
        env,
        name="draw order",
        data={"xml": "<mxGraphModel/>"},
        card_ids=[str(card.id) for card in cards],
    )
    original_order = [str(card.id) for card in reversed(cards)]
    original = controller._get_card_ids

    async def supplied_order(session, diagram_id):
        if str(diagram_id) == created.json()["id"]:
            return list(original_order)
        return await original(session, diagram_id)

    monkeypatch.setattr(controller, "_get_card_ids", supplied_order)
    response = await client.get(
        f"/api/v1/diagrams/{created.json()['id']}", headers=auth_headers(env["admin"])
    )
    assert response.json()["card_ids"] == original_order


@pytest.mark.parametrize("operation", ["create", "update"])
async def test_malformed_proposed_native_model_is_still_validation_error(
    client, env, db, operation
):
    from app.models.diagram import Diagram

    data = AM | {"xml": "<broken>"}
    if operation == "create":
        response = await _create(client, env, name="invalid", kind="archimate", data=data)
    else:
        created = await _create(client, env, name="before invalid", kind="archimate", data=AM)
        response = await client.patch(
            f"/api/v1/diagrams/{created.json()['id']}",
            headers=auth_headers(env["admin"]),
            json={"data": data},
        )
        row = await db.get(Diagram, uuid.UUID(created.json()["id"]))
        assert row.data == AM
    assert response.status_code == 422
