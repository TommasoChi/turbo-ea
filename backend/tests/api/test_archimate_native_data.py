"""Derived native data never outlives the authorized Exchange document."""

import json

import pytest

from tests.api.test_archimate_filtered_view import deny_private
from tests.api.test_archimate_filtered_view import native_env as native_env
from tests.api.test_archimate_sync import preview_env as preview_env
from tests.api.test_archimate_sync import sync_sessions as sync_sessions
from tests.api.test_diagrams_archimate_kind import linked_xml
from tests.conftest import auth_headers, create_role, create_user


async def test_sync_and_replay_never_return_stale_derived_references(
    client, db, preview_env, sync_sessions
):
    from tests.api.test_archimate_sync import apply_body, apply_request

    diagram = preview_env[1]
    stale_id = "12345678-1234-1234-1234-123456789abc"
    diagram.data = diagram.data | {"card_refs": [stale_id]}
    await db.flush()
    body = await apply_body(client, preview_env)
    for replayed in (False, True):
        response = await apply_request(client, preview_env, body)
        assert response.status_code == 200, response.text
        assert response.json()["replayed"] is replayed
        assert stale_id not in json.dumps(response.json()["data"])


async def test_new_thumbnail_survives_unchanged_xml_and_fresh_replacement(client, db, native_env):
    user, visible, _, row = native_env
    thumbnail = "Current thumbnail"
    data = {
        "format": "archimate-exchange-3.1",
        "xml": linked_xml(visible.id),
        "thumbnail": thumbnail,
        "zoom": 1.5,
    }
    for submitted in (data, data | {"xml": data["xml"] + " "}, data):
        # A fresh render differs from an echoed old thumbnail on XML changes.
        if submitted["xml"] != data["xml"]:
            submitted["thumbnail"] = "Fresh replacement"
        before = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
        response = await client.patch(
            f"/api/v1/diagrams/{row.id}",
            headers=auth_headers(user),
            json={"data": submitted, "expected_digest": before.json()["content_digest"]},
        )
        assert response.status_code == 200, response.text
        detail = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
        assert detail.json()["data"]["thumbnail"] == submitted["thumbnail"]
        assert detail.json()["data"]["zoom"] == 1.5
        assert set(detail.json()["data"]) == set(data)
        gallery = await client.get("/api/v1/diagrams?kind=archimate", headers=auth_headers(user))
        assert gallery.json()[0]["thumbnail"] == submitted["thumbnail"]


async def test_transfer_then_unlink_removes_old_references_and_thumbnail(client, db, native_env):
    from app.services.workspace_io.remap import CARDS, IdMap, RemapContext, rewrite_native_diagram

    user, visible, hidden, row = native_env
    await create_role(db, key="admin", permissions={"*": True})
    author = await create_user(db, role="admin")
    source_visible = "12345678-1234-1234-1234-123456789abc"
    source_hidden = "12345678-1234-1234-1234-123456789def"
    ids = IdMap()
    ids.record(CARDS, source_visible, str(visible.id))
    ids.record(CARDS, source_hidden, str(hidden.id))
    imported = {"data": row.data | {"xml": linked_xml(source_visible, source_hidden)}}
    rewrite_native_diagram(imported, RemapContext(ids=ids))
    # Legacy clients may still echo these transfer-derived references after an unlink.
    row.data = imported["data"] | {"card_refs": [str(visible.id), str(hidden.id)]}
    await db.flush()
    before = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(author))
    response = await client.patch(
        f"/api/v1/diagrams/{row.id}",
        headers=auth_headers(author),
        json={
            "data": row.data | {"xml": linked_xml(visible.id)},
            "card_ids": [str(visible.id)],
            "expected_digest": before.json()["content_digest"],
        },
    )
    assert response.status_code == 200, response.text
    await deny_private(db)
    detail = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    assert detail.status_code == 200 and detail.json()["native_access"] == "full"
    assert str(hidden.id) not in json.dumps(detail.json())
    assert "Protected old thumbnail" not in json.dumps(detail.json())
    gallery = await client.get("/api/v1/diagrams?kind=archimate", headers=auth_headers(user))
    assert gallery.json()[0]["thumbnail"] is None
    assert gallery.json()[0]["card_count"] == 1


async def test_legacy_full_response_hides_stale_derived_data(client, db, native_env):
    user, visible, hidden, row = native_env
    row.data = row.data | {"xml": linked_xml(visible.id), "card_refs": [str(hidden.id)]}
    await deny_private(db)
    detail = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    assert detail.status_code == 200 and detail.json()["native_access"] == "full"
    assert str(hidden.id) not in json.dumps(detail.json())
    assert "Protected old thumbnail" not in json.dumps(detail.json())
    gallery = await client.get("/api/v1/diagrams?kind=archimate", headers=auth_headers(user))
    assert gallery.json()[0]["thumbnail"] is None


async def test_xml_change_cannot_reuse_previously_trusted_thumbnail(client, db, native_env):
    from app.services.archimate.native_data import prepare_native_data

    user, visible, _, row = native_env
    row.data = prepare_native_data(row.data)
    await db.flush()
    before = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    assert before.json()["data"]["thumbnail"] == "Protected old thumbnail"
    response = await client.patch(
        f"/api/v1/diagrams/{row.id}",
        headers=auth_headers(user),
        json={
            "data": before.json()["data"] | {"xml": linked_xml(visible.id)},
            "expected_digest": before.json()["content_digest"],
        },
    )
    assert response.status_code == 200, response.text
    after = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    assert "thumbnail" not in after.json()["data"]


async def test_client_cannot_attest_an_echoed_legacy_thumbnail(client, db, native_env):
    import hashlib

    user, _, _, row = native_env
    before = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    submitted = row.data | {
        "_thumbnail_xml_sha256": hashlib.sha256(row.data["xml"].encode()).hexdigest()
    }
    response = await client.patch(
        f"/api/v1/diagrams/{row.id}",
        headers=auth_headers(user),
        json={"data": submitted, "expected_digest": before.json()["content_digest"]},
    )
    assert response.status_code == 200, response.text
    detail = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    assert "thumbnail" not in detail.json()["data"]
    assert "_thumbnail_xml_sha256" not in detail.json()["data"]


@pytest.mark.parametrize("subject", ["model", "view", "relationship", "node"])
async def test_misplaced_card_property_never_returns_raw_xml(client, db, native_env, subject):
    from xml.etree.ElementTree import SubElement, tostring

    from defusedxml.ElementTree import fromstring

    from app.services.archimate.exchange_properties import CARD_ID_DEFINITION, NS

    user, visible, hidden, row = native_env
    root = fromstring(linked_xml(visible.id), forbid_dtd=True)
    if subject == "model":
        target = root
    elif subject == "relationship":
        target = SubElement(
            SubElement(root, f"{NS}relationships"),
            f"{NS}relationship",
            identifier="r",
            source="e0",
            target="e0",
        )
        target.set("{http://www.w3.org/2001/XMLSchema-instance}type", "Association")
    else:
        view = SubElement(
            SubElement(SubElement(root, f"{NS}views"), f"{NS}diagrams"), f"{NS}view", identifier="v"
        )
        target = (
            view
            if subject == "view"
            else SubElement(view, f"{NS}node", identifier="n", elementRef="e0")
        )
    prop = SubElement(
        SubElement(target, f"{NS}properties"),
        f"{NS}property",
        propertyDefinitionRef=CARD_ID_DEFINITION,
    )
    SubElement(prop, f"{NS}value").text = str(hidden.id)
    row.data = row.data | {"xml": tostring(root, encoding="unicode")}
    await deny_private(db)
    response = await client.get(f"/api/v1/diagrams/{row.id}", headers=auth_headers(user))
    assert response.status_code == 200
    assert response.json()["native_access"] == "filtered"
    assert str(hidden.id) not in json.dumps(response.json())
