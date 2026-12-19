"""Native reads revoke the complete artifact before returning a safe projection."""

import json

import pytest
from sqlalchemy import insert, select

from app.models.card_type import CardType
from app.models.diagram import Diagram, diagram_cards
from app.services.permission_service import PermissionService
from tests.api.test_diagrams_archimate_kind import linked_xml
from tests.conftest import auth_headers, create_card, create_card_type, create_role, create_user


@pytest.fixture
async def native_env(db):
    await create_role(
        db,
        key="reader",
        permissions={
            "archimatediagrams.business.view": True,
            "archimatediagrams.business.manage": True,
        },
    )
    user = await create_user(db, role="reader")
    await create_card_type(db)
    await create_card_type(db, key="Private")
    visible = await create_card(db, name="Current visible name")
    hidden = await create_card(db, card_type="Private", name="Protected inventory label")
    xml = linked_xml(visible.id, hidden.id).replace(
        "</model>",
        """<views><diagrams>
      <view identifier="view-original" xsi:type="Diagram"><name>Protected view title</name>
        <node identifier="node-visible" xsi:type="Element" elementRef="e0"
          x="10" y="20" w="120" h="60"/>
        <node identifier="node-hidden" xsi:type="Element" elementRef="e1"
          x="999" y="999" w="120" h="60">
          <node identifier="child-visible" xsi:type="Element" elementRef="e0"
            x="12345" y="67890" w="100" h="50"/>
        </node>
      </view><view identifier="inactive-view" xsi:type="Diagram">
        <node identifier="inactive-hidden" xsi:type="Element" elementRef="e1"
          x="77777" y="77777" w="100" h="50"/>
      </view></diagrams></views></model>""",
    )
    row = Diagram(
        name="Protected stored title",
        description="Protected description",
        kind="archimate",
        archimate_version="3.2",
        archimate_sync_enabled=True,
        data={
            "format": "archimate-exchange-3.1",
            "xml": xml,
            "thumbnail": "Protected old thumbnail",
        },
    )
    db.add(row)
    await db.flush()
    return user, visible, hidden, row


async def deny_private(db):
    ct = await db.scalar(select(CardType).where(CardType.key == "Private"))
    ct.role_permissions = {"reader": {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()


async def test_scope_loss_native_detail(client, db, native_env):
    user, visible, hidden, row = native_env
    headers = auth_headers(user)
    full = await client.get(f"/api/v1/diagrams/{row.id}", headers=headers)
    assert full.status_code == 200
    assert full.json()["native_access"] == "full"
    digest = full.json()["content_digest"]
    await deny_private(db)
    result = await client.get(f"/api/v1/diagrams/{row.id}", headers=headers)
    assert result.status_code == 200
    payload = result.json()
    assert payload["native_access"] == "filtered"
    assert payload["archimate_version"] == "3.2"
    assert payload["name"] == "Restricted diagram"
    assert set(payload["filtered_view"]) == {"nodes", "connections"}
    nodes = payload["filtered_view"]["nodes"]
    assert len(nodes) == 1 and nodes[0]["label"] == visible.name
    assert (nodes[0]["x"], nodes[0]["y"]) == (10, 20)
    assert payload["filtered_view"]["connections"] == []
    assert (
        not {
            "data",
            "content_digest",
            "card_ids",
            "card_refs",
            "card_count",
            "thumbnail",
            "description",
        }
        & payload.keys()
    )
    serialized = json.dumps(payload)
    for secret in (
        str(hidden.id),
        str(visible.id),
        "Protected",
        "Local",
        "node-visible",
        "node-hidden",
        "inactive-view",
    ):
        assert secret not in serialized
    listing = await client.get("/api/v1/diagrams?kind=archimate", headers=headers)
    summary = listing.json()[0]
    assert summary["native_access"] == "filtered"
    assert not {"card_ids", "card_count", "thumbnail", "description"} & summary.keys()
    assert "Protected" not in json.dumps(summary)
    forged = await client.patch(
        f"/api/v1/diagrams/{row.id}",
        headers=headers,
        json={"name": "forged", "expected_digest": digest},
    )
    assert forged.status_code == 404
    assert (
        await client.get("/api/v1/diagrams?kind=archimate&search=Protected", headers=headers)
    ).json() == []
    ct = await db.scalar(select(CardType).where(CardType.key == "Private"))
    ct.role_permissions = {}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    restored = await client.get(f"/api/v1/diagrams/{row.id}", headers=headers)
    assert restored.json()["native_access"] == "full"
    assert restored.json()["content_digest"] == digest


async def test_private_database_only_association_does_not_restrict(client, db, native_env):
    user, visible, hidden, row = native_env
    row.data = {"format": "archimate-exchange-3.1", "xml": linked_xml(visible.id)}
    await db.execute(insert(diagram_cards).values(diagram_id=row.id, card_id=hidden.id))
    await deny_private(db)
    response = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    payload = response.json()
    assert payload["native_access"] == "full"
    assert payload["card_ids"] == []
    assert str(hidden.id) not in json.dumps(payload)
    saved = await client.patch(
        f"/api/v1/diagrams/{row.id}",
        headers=auth_headers(user),
        json={"name": "next", "expected_digest": payload["content_digest"]},
    )
    assert saved.status_code == 200
    assert hidden.id in set(
        await db.scalars(
            select(diagram_cards.c.card_id).where(diagram_cards.c.diagram_id == row.id)
        )
    )


async def test_empty_projection_and_diagram_denial(client, db, native_env):
    user, _, hidden, row = native_env
    row.data = {"format": "archimate-exchange-3.1", "xml": linked_xml(hidden.id)}
    await deny_private(db)
    response = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    assert response.status_code == 200
    assert response.json()["filtered_view"] == {"nodes": [], "connections": []}
    await create_role(db, key="denied", permissions={"diagrams.view": True})
    denied = await create_user(db, role="denied")
    assert (
        await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(denied))
    ).status_code == 403


@pytest.mark.parametrize("reference", ["undrawn", "inactive", "unresolved"])
async def test_off_view_reference_restricts_entire_model(client, db, native_env, reference):
    user, visible, hidden, row = native_env
    xml = row.data["xml"]
    if reference == "undrawn":
        xml = xml.replace('elementRef="e1"', 'elementRef="e0"')
    elif reference == "inactive":
        xml = xml.replace('elementRef="e1"', 'elementRef="e0"', 1)
    else:
        xml = xml.replace(str(hidden.id), "not-a-uuid")
    row.data = row.data | {"xml": xml}
    await deny_private(db)
    response = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    assert response.status_code == 200 and response.json()["native_access"] == "filtered"
    assert "data" not in response.json()


async def test_hidden_card_filter_does_not_confirm_private_link(client, db, native_env):
    user, _, hidden, row = native_env
    await db.execute(insert(diagram_cards).values(diagram_id=row.id, card_id=hidden.id))
    await deny_private(db)
    response = await client.get(
        f"/api/v1/diagrams?kind=archimate&card_id={hidden.id}", headers=auth_headers(user)
    )
    assert response.status_code == 200 and response.json() == []


async def test_large_model_get_does_not_apply_sync_limit(client, db, native_env):
    from tests.services.test_archimate_sync_exchange import MULTIVIEW

    user, _, _, row = native_env
    xml = MULTIVIEW.read_text(encoding="utf-8").replace(
        "</relationships>",
        "".join(
            f'<relationship identifier="large-r{i}" xsi:type="Association" '
            'source="id-multi-actor" target="id-multi-process"/>'
            for i in range(3000)
        )
        + "</relationships>",
    )
    row.data = row.data | {"xml": xml}
    response = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    assert response.status_code == 200 and response.json()["native_access"] == "full"
    assert response.json()["data"]["xml"] == xml


@pytest.mark.parametrize("change", ["xml", "scope", "diagram_permission"])
async def test_native_read_revalidates_after_parse(client, db, native_env, monkeypatch, change):
    from app.models.role import Role
    from app.services.archimate import filtered_view

    user, visible, hidden, row = native_env
    row.data = row.data | {"xml": linked_xml(visible.id)}
    original = filtered_view.run_in_threadpool

    async def concurrent_parse(function, *args):
        assert not db.in_transaction()
        assert all(isinstance(value, str) for value in args[0].values())
        result = await original(function, *args)
        if change == "xml":
            row.data = row.data | {"xml": linked_xml(hidden.id)}
        elif change == "scope":
            await deny_private(db)
        else:
            role = await db.scalar(select(Role).where(Role.key == "reader"))
            role.permissions = {}
            PermissionService.invalidate_role_cache()
        await db.commit()
        return result

    if change == "scope":
        row.data = row.data | {"xml": linked_xml(hidden.id)}
    monkeypatch.setattr(filtered_view, "run_in_threadpool", concurrent_parse)
    response = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    if change == "xml":
        assert response.status_code == 409 and response.json()["detail"] == "diagram_changed"
    elif change == "scope":
        assert response.status_code == 200 and response.json()["native_access"] == "filtered"
    else:
        assert response.status_code == 403


async def test_actual_inventory_endpoint_restricts_visible_drawn_ends(client, db, native_env):
    from app.services.archimate.sync_exchange import SyncLink, parse_sync_snapshot, with_sync_link
    from tests.conftest import create_relation, create_relation_type

    user, visible, hidden, row = native_env
    other = await create_card(db, name="Current other")
    rt = await create_relation_type(
        db, key="serves", source_type_key="Private", target_type_key="Application"
    )
    rt.archimate_type = "Serving"
    relation = await create_relation(db, type_key="serves", source_id=hidden.id, target_id=other.id)
    xml = (
        linked_xml(visible.id, other.id)
        .replace(
            "<propertyDefinitions>",
            '<relationships><relationship identifier="r" xsi:type="Serving" '
            'source="e0" target="e1"/>'
            "</relationships><propertyDefinitions>",
        )
        .replace(
            "</model>",
            """
        <views><diagrams><view identifier="v" xsi:type="Diagram">
        <node identifier="a" xsi:type="Element" elementRef="e0"
          x="10" y="20" w="120" h="60"/>
        <node identifier="b" xsi:type="Element" elementRef="e1" x="200" y="20" w="120" h="60"/>
        <connection identifier="c" xsi:type="Relationship" relationshipRef="r"
          source="a" target="b"/>
        </view></diagrams></views></model>""",
        )
    )
    row.data = row.data | {
        "xml": with_sync_link(
            parse_sync_snapshot(xml), "r", SyncLink("inventory", relation.id, "serves")
        )
    }
    await deny_private(db)
    response = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    assert response.status_code == 200 and response.json()["native_access"] == "filtered"
    assert len(response.json()["filtered_view"]["nodes"]) == 2
    assert response.json()["filtered_view"]["connections"] == []
    assert str(hidden.id) not in json.dumps(response.json())
    # A missing relation with readable drawn ends remains a full-document Sync case.
    await db.delete(relation)
    await db.flush()
    response = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    assert response.json()["native_access"] == "full"


async def test_drawio_list_does_not_parse_native_models_or_commit(client, db, monkeypatch):
    from app.services.archimate import filtered_view

    await create_role(db, key="drawio", permissions={"diagrams.view": True})
    actor = await create_user(db, role="drawio")
    db.add(Diagram(name="DrawIO", data={"xml": "<m/>"}))
    await db.flush()

    async def forbidden(*args, **kwargs):
        raise AssertionError("DrawIO list must not enter native parsing or commit")

    monkeypatch.setattr(db, "commit", forbidden)
    monkeypatch.setattr(filtered_view, "run_in_threadpool", forbidden)
    response = await client.get("/api/v1/diagrams", headers=auth_headers(actor))
    assert response.status_code == 200 and len(response.json()) == 1
    assert "native_access" not in response.json()[0]


async def test_list_rechecks_card_filter_after_parse(client, db, native_env, monkeypatch):
    from app.services.archimate import filtered_view

    user, visible, hidden, row = native_env
    row.data = row.data | {"xml": linked_xml(visible.id)}
    await db.execute(insert(diagram_cards).values(diagram_id=row.id, card_id=hidden.id))
    original = filtered_view.run_in_threadpool

    async def revoke_filter(function, *args):
        result = await original(function, *args)
        await deny_private(db)
        return result

    monkeypatch.setattr(filtered_view, "run_in_threadpool", revoke_filter)
    response = await client.get(
        f"/api/v1/diagrams?kind=archimate&card_id={hidden.id}", headers=auth_headers(user)
    )
    assert response.status_code == 200 and response.json() == []


async def test_invalid_card_filter_is_rejected(client, native_env):
    user, _, _, _ = native_env
    response = await client.get(
        "/api/v1/diagrams?kind=archimate&card_id=invalid", headers=auth_headers(user)
    )
    assert response.status_code == 422


@pytest.mark.parametrize("kind", ["Serving", "Access"])
async def test_filtered_read_keeps_verified_edge_and_drops_incident_edge(
    client, db, native_env, kind
):
    from app.services.archimate.sync_exchange import SyncLink, parse_sync_snapshot, with_sync_link
    from tests.conftest import create_relation, create_relation_type
    from tests.services.test_archimate_filtered_view import A, B, R, projection_fixture

    user, visible, hidden, row = native_env
    other = await create_card(db, name="Current other")
    rt = await create_relation_type(
        db, key="serves", label="Current approved verb", target_type_key="Application"
    )
    rt.archimate_type = kind
    if kind == "Access":
        rt.archimate_access = "Write"
        rt.archimate_reversed = True
        rt.reverse_label = "Dormant inverse"
    private_rt = await create_relation_type(db, key="private-serves", target_type_key="Private")
    private_rt.archimate_type = "Serving"
    safe = await create_relation(db, type_key="serves", source_id=visible.id, target_id=other.id)
    incident = await create_relation(
        db, type_key="private-serves", source_id=visible.id, target_id=hidden.id
    )
    snapshot, _, _ = projection_fixture()
    if kind == "Access":
        from app.services.archimate.exchange_properties import XSI

        snapshot.relationships["r"].xml.set(XSI, kind)
        snapshot.elements["e1"].xml.set(XSI, "DataObject")
    xml = (
        snapshot.to_xml()
        .replace(str(A), str(visible.id))
        .replace(str(B), str(other.id))
        .replace(str(R), str(safe.id))
    )
    # Keep one private definition and its incident line alongside the verified pair.
    snapshot = parse_sync_snapshot(xml)
    from xml.etree.ElementTree import SubElement

    from app.services.archimate.exchange_properties import NS, XSI

    elements = snapshot.root.find(f"{NS}elements")
    element = SubElement(
        elements, f"{NS}element", {"identifier": "private", XSI: "ApplicationComponent"}
    )
    prop = SubElement(
        SubElement(element, f"{NS}properties"),
        f"{NS}property",
        propertyDefinitionRef="propid-turboea-cardId",
    )
    SubElement(prop, f"{NS}value").text = str(hidden.id)
    SubElement(
        snapshot.root.find(f"{NS}relationships"),
        f"{NS}relationship",
        {
            "identifier": "incident",
            XSI: "Serving",
            "source": "e0",
            "target": "private",
        },
    )
    view = snapshot.views["v"]
    SubElement(
        view,
        f"{NS}node",
        {
            "identifier": "h",
            XSI: "Element",
            "elementRef": "private",
            "x": "99999",
            "y": "99999",
            "w": "120",
            "h": "60",
        },
    )
    SubElement(
        view,
        f"{NS}connection",
        {
            "identifier": "hc",
            XSI: "Relationship",
            "relationshipRef": "incident",
            "source": "a",
            "target": "h",
        },
    )
    xml = with_sync_link(
        parse_sync_snapshot(snapshot.to_xml()),
        "incident",
        SyncLink("inventory", incident.id, "private-serves"),
    )
    row.data = row.data | {"xml": xml}
    await deny_private(db)
    response = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    assert response.status_code == 200 and response.json()["native_access"] == "filtered"
    projection = response.json()["filtered_view"]
    assert {node["label"] for node in projection["nodes"]} == {visible.name, other.name}
    assert len(projection["connections"]) == 1
    assert projection["connections"][0]["label"] == "Current approved verb"
    assert {projection["connections"][0][key] for key in ("source_id", "target_id")} == {
        n["id"] for n in projection["nodes"]
    }
