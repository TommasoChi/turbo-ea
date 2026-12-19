"""Integrated metamodel edits compare only the scopes the administrator edited."""

import pytest
from sqlalchemy import func, select

from app.models.app_settings import AppSettings
from app.models.audit_log import AuditLogEntry
from app.models.card_type import CardType
from app.models.enterprise_object import EnterpriseObject
from app.services.archimate.drawio4 import seed_notation
from tests.conftest import auth_headers, create_card_type, create_relation_type

BASE = "/api/v1/metamodel"
TYPE = BASE + "/types/Widget"
REL = BASE + "/relation-types/uses"
SHAPE = dict(element_key="Node", subtype_key=None, expected_default_mapping_id=None)
NATIVE = dict(archimate_type=None, archimate_access=None, archimate_reversed=False)
DRAW = dict(archimate_relationship=None, archimate_access_mode=None, archimate_inverse=False)
BOTH = {
    "archimate_type": "Access",
    "archimate_access": "crud",
    "archimate_reversed": True,
    "archimate_relationship": "access",
    "archimate_inverse": True,
    "archimate_access_mode": "Read",
    "expected_mappings": {"3.2": {"relation": NATIVE}, "4.0": {"relation": DRAW}},
}
TYPE_EDIT = {
    "archimate_shape_choice": SHAPE,
    "archimate_element": "device",
    "expected_mappings": {
        "3.2": {"type": {"default_mapping_id": None}},
        "4.0": {"type": {"archimate_element": None}},
    },
    "label": "Changed",
    "expected_fields": {"label": "Widget"},
}


@pytest.fixture
async def headers(db, admin_user):
    db.add(AppSettings(id="default", general_settings={"archimateEnabled": True}))
    db.add(EnterpriseObject(key="Node", name="Node"))
    await seed_notation(db, [], [])
    await create_card_type(db, key="Widget", label="Widget")
    await create_relation_type(db, key="uses", source_type_key="Widget", target_type_key="Widget")
    await db.commit()
    return auth_headers(admin_user)


async def audits(db):
    return await db.scalar(select(func.count()).select_from(AuditLogEntry))


@pytest.mark.parametrize(
    "concurrent",
    [
        {"archimate_type": "Flow"},
        {"archimate_relationship": "flow"},
        {"archimate_reversed": True},
        {"archimate_inverse": True},
    ],
)
async def test_stale_second_profile(client, db, headers, concurrent):
    saved = await client.patch(REL, headers=headers, json=concurrent)
    assert saved.status_code == 200
    concurrent_snapshot = saved.json()
    before = await audits(db)
    request = dict(BOTH, description="Not saved", expected_fields={"description": None})
    response = await client.patch(REL, headers=headers, json=request)
    await db.rollback()
    after = (await client.get(REL, headers=headers)).json()
    audit_delta = await audits(db) - before
    assert response.status_code == 409 and after == concurrent_snapshot and audit_delta == 0


async def test_combined_relation_and_legacy_access_transitions(client, db, headers):
    result = await client.patch(REL, headers=headers, json=BOTH)
    assert result.status_code == 200, result.text
    for field in NATIVE | DRAW:
        assert result.json()[field] == BOTH[field]
    assert await audits(db) == 1
    for body, mode in [
        ({"archimate_relationship": "access"}, "Read"),
        ({"archimate_inverse": False}, "Read"),
        ({"archimate_relationship": "flow"}, None),
        ({"archimate_relationship": "access"}, "Access"),
        ({"archimate_access_mode": "Write"}, "Write"),
        ({"archimate_access_mode": "ReadWrite"}, "ReadWrite"),
        ({"archimate_access_mode": "crud"}, "crud"),
        ({"archimate_relationship": None}, None),
    ]:
        response = await client.patch(REL, headers=headers, json=body)
        assert response.status_code == 200, response.text
        assert response.json()["archimate_access_mode"] == mode
        assert (
            response.json()["archimate_reversed"] and response.json()["archimate_access"] == "crud"
        )
    assert (await client.get(REL, headers=headers)).json()["archimate_relationship"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"archimate_type": "Flow", "archimate_relationship": "flow"},
        dict(BOTH, expected_mappings={"4.0": {"relation": DRAW}}),
        dict(
            BOTH,
            expected_mappings={
                "3.2": {"relation": NATIVE},
                "4.0": {"relation": {"archimate_relationship": None}},
            },
        ),
        dict(BOTH, label="Oops"),
        dict(BOTH, expected_fields={"label": None}),
        {"archimate_inverse": 1},
        {"archimate_inverse": None},
        {"archimate_relationship": "Access"},
        {"archimate_relationship": "flow", "archimate_access_mode": "Read"},
        {"archimate_relationship": "access", "archimate_access_mode": "CRUD"},
        {"archimate_element": "node"},
    ],
)
async def test_invalid_relation_changes_are_atomic(client, db, headers, body):
    before = (await client.get(REL, headers=headers)).json()
    response = await client.patch(REL, headers=headers, json=body)
    assert response.status_code in (400, 422)
    await db.rollback()
    assert (await client.get(REL, headers=headers)).json() == before
    assert await audits(db) == 0


async def test_concurrent_clear_beats_integrated_type_edit(client, db, headers):
    assert (
        await client.patch(TYPE, headers=headers, json={"archimate_element": "node"})
    ).status_code == 200
    assert (
        await client.patch(TYPE, headers=headers, json={"archimate_element": None})
    ).status_code == 200
    before = await audits(db)
    assert before == 2
    request = dict(
        TYPE_EDIT,
        expected_mappings={
            "3.2": TYPE_EDIT["expected_mappings"]["3.2"],
            "4.0": {"type": {"archimate_element": "node"}},
        },
    )
    response = await client.patch(TYPE, headers=headers, json=request)
    assert response.status_code == 409
    await db.rollback()
    assert (await client.get(TYPE, headers=headers)).json()["label"] == "Widget"
    assert (await client.get(BASE + "/archimate-ldv/scopes", headers=headers)).json() == []
    assert await audits(db) == before


@pytest.mark.parametrize(
    "edit",
    [
        {"expected_mappings": {}},
        {"expected_mappings": {"4.0": {"type": {"archimate_element": None}}}},
        {
            "expected_mappings": {
                "3.2": {"type": {"default_mapping_id": None}},
                "4.0": {"subtype:x": {"archimate_element": None}},
            }
        },
        {"expected_fields": {}},
        {"archimate_element": "Device"},
        {"archimate_relationship": "access"},
    ],
)
async def test_reject_incomplete_type_expectations(client, db, headers, edit):
    response = await client.patch(TYPE, headers=headers, json=TYPE_EDIT | edit)
    assert response.status_code in (400, 422)
    await db.rollback()
    assert await audits(db) == 0


async def test_guard_type_and_subtype_independently(client, db, headers):
    response = await client.patch(TYPE, headers=headers, json=TYPE_EDIT)
    assert response.status_code == 200, response.text
    assert response.json()["archimate_element"] == "device"
    scopes = (await client.get(BASE + "/archimate-ldv/scopes", headers=headers)).json()
    assert scopes[0]["default_mapping_id"]
    stale = dict(
        TYPE_EDIT,
        expected_fields={"label": "Changed"},
        expected_mappings={
            "3.2": TYPE_EDIT["expected_mappings"]["3.2"],
            "4.0": {"type": {"archimate_element": "device"}},
        },
        archimate_element="node",
    )
    assert (await client.patch(TYPE, headers=headers, json=stale)).status_code == 409
    await db.rollback()
    stale_parent = dict(
        archimate_element="node",
        label="Lost",
        expected_fields={"label": "Widget"},
        expected_mappings={"4.0": {"type": {"archimate_element": "device"}}},
    )
    assert (await client.patch(TYPE, headers=headers, json=stale_parent)).status_code == 409
    await db.rollback()
    assert (await client.get(TYPE, headers=headers)).json()["archimate_element"] == "device"
    sub = {"key": "hardware", "label": "Hardware"}
    patch = dict(
        subtypes=[dict(sub, archimate_element="node")],
        expected_fields={"subtypes": []},
        expected_mappings={"4.0": {"subtype:hardware": {"archimate_element": None}}},
    )
    for body, override in [
        (patch, "node"),
        ({"subtypes": [sub]}, "node"),
        ({"subtypes": [dict(sub, archimate_element=None)]}, None),
    ]:
        response = await client.patch(TYPE, headers=headers, json=body)
        assert response.status_code == 200, response.text
        assert response.json()["subtypes"][0].get("archimate_element") == override
        assert response.json()["archimate_element"] == "device"
    assert (await client.get(BASE + "/archimate-ldv/scopes", headers=headers)).json() == scopes
    assert (await db.scalar(select(CardType).where(CardType.key == "Widget"))).subtypes == [sub]


async def test_creation_and_read_paths(client, headers):
    body = dict(
        key="Thing",
        label="Thing",
        archimate_element="goal",
        archimate_shape_choice=SHAPE,
        subtypes=[dict(key="sub", label="Sub", archimate_element="device")],
    )
    result = await client.post(BASE + "/types", headers=headers, json=body)
    assert result.status_code == 201, result.text
    listing = (await client.get(BASE + "/types", headers=headers)).json()
    row = next(item for item in listing if item["key"] == "Thing")
    assert row == result.json()
    assert row["archimate_element"] == "goal" and row["subtypes"] == body["subtypes"]
    relation = dict(
        key="relThingSuccessor",
        label="uses",
        source_type_key="Thing",
        target_type_key="Thing",
        archimate_relationship="access",
        archimate_type="Serving",
    )
    created = await client.post(BASE + "/relation-types", headers=headers, json=relation)
    assert created.status_code == 201
    assert created.json()["archimate_access_mode"] == "Access"
    assert not created.json()["archimate_inverse"] and created.json()["archimate_type"] == "Serving"


async def test_protect_contributed_subtype(client, db, headers):
    item = await db.scalar(select(CardType).where(CardType.key == "Widget"))
    item.subtypes = [dict(key="owned", label="Owned", ext="example")]
    await db.commit()
    patch = dict(
        label="Lost", subtypes=[dict(key="owned", label="Owned", archimate_element="goal")]
    )
    response = await client.patch(TYPE, headers=headers, json=patch)
    assert response.status_code == 403
    await db.rollback()
    assert (await client.get(TYPE, headers=headers)).json()["label"] == "Widget"


@pytest.mark.parametrize(
    "url,body",
    [
        (TYPE, {"subtypes": [{"key": "x", "archimate_relationship": "flow"}]}),
        (TYPE, {"subtypes": [{"key": "x", "archimate_version": "4.0"}]}),
        (REL + "?archimate_version=4.0", {"archimate_type": "Serving"}),
        (REL, {"archimate_version": "4.0", "archimate_type": "Serving"}),
    ],
)
async def test_misplaced_profile_fields(client, db, headers, url, body):
    response = await client.patch(url, headers=headers, json=body)
    assert response.status_code == 422
    await db.rollback()
    assert await audits(db) == 0


async def test_legacy_successor_has_no_inferred_mapping(client, db, headers):
    # T13 owns the importer. Model the pre-existing row left by a legacy bundle.
    await create_relation_type(
        db, key="relWidgetSuccessor", source_type_key="Widget", target_type_key="Widget"
    )
    await db.commit()
    assert (
        await client.patch(TYPE, headers=headers, json={"has_successors": True})
    ).status_code == 200
    rt = (await client.get(BASE + "/relation-types/relWidgetSuccessor", headers=headers)).json()
    assert rt["archimate_relationship"] is None and rt["archimate_inverse"] is False


@pytest.mark.parametrize("url,body", [(REL, BOTH), (TYPE, TYPE_EDIT)])
async def test_viewer_cannot_edit_profiles(client, db, headers, viewer_user, url, body):
    response = await client.patch(url, headers=auth_headers(viewer_user), json=body)
    assert response.status_code == 403
    assert await audits(db) == 0


async def test_reject_ineligible_shape_before_audit(client, db, headers):
    bad = dict(TYPE_EDIT, archimate_shape_choice=dict(SHAPE, element_key="Missing"))
    response = await client.patch(TYPE, headers=headers, json=bad)
    assert response.status_code == 422
    assert await audits(db) == 0
    await db.rollback()
    current = (await client.get(TYPE, headers=headers)).json()
    assert current["archimate_element"] is None and current["label"] == "Widget"


async def test_integrated_subtype_edit_preserves_unedited_scope(client, db, headers):
    sub = {"key": "hardware", "label": "Hardware"}
    saved = await client.patch(TYPE, headers=headers, json={"subtypes": [sub]})
    assert saved.status_code == 200
    assert (
        await client.patch(TYPE, headers=headers, json={"archimate_element": "goal"})
    ).status_code == 200
    patch = dict(
        archimate_shape_choice=dict(SHAPE, subtype_key="hardware"),
        subtypes=[dict(sub, archimate_element="device")],
        expected_fields={"subtypes": [sub]},
        expected_mappings={
            "3.2": {"subtype:hardware": {"default_mapping_id": None}},
            "4.0": {"subtype:hardware": {"archimate_element": None}},
        },
    )
    response = await client.patch(TYPE, headers=headers, json=patch)
    assert response.status_code == 200, response.text
    assert response.json()["archimate_element"] == "goal"
    assert response.json()["subtypes"] == patch["subtypes"]
    assert (await client.get(BASE + "/archimate-ldv/scopes", headers=headers)).json()[0][
        "card_subtype_key"
    ] == "hardware"
    before = await audits(db)
    stale = dict(patch, subtypes=[dict(sub, archimate_element=None)])
    response = await client.patch(TYPE, headers=headers, json=stale)
    assert response.status_code == 409 and "4.0" in response.json()["detail"]
    assert await audits(db) == before


@pytest.mark.parametrize(
    "endpoint, update, changes",
    [
        (TYPE, {"archimate_shape_choice": SHAPE}, {"archimate_element": "goal"}),
        (
            TYPE,
            {"archimate_shape_choice": SHAPE},
            {"subtypes": [{"key": "pc", "label": "PC", "archimate_element": "device"}]},
        ),
        (REL, {"archimate_type": "Serving"}, {"archimate_relationship": "flow"}),
        (REL, {"archimate_relationship": "flow"}, {"archimate_type": "Serving"}),
    ],
)
async def test_legacy_read_modify_write(client, headers, endpoint, update, changes):
    initial = await client.patch(endpoint, headers=headers, json=changes)
    assert initial.status_code == 200
    old = (await client.get(endpoint, headers=headers)).json()
    response = await client.patch(
        endpoint, headers=headers, json={**old, **update, "description": "Edited"}
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["description"] == "Edited"
    for field, value in changes.items():
        assert result[field] == value
    if endpoint == TYPE:
        [scope] = (await client.get(BASE + "/archimate-ldv/scopes", headers=headers)).json()
        assert scope["default_mapping_id"]
    else:
        for field, value in update.items():
            assert result[field] == value


async def test_guarded_clear_stays_stale_when_already_cleared(client, headers, db):
    # The current value already matches the draft, but no longer matches the original.
    stale = dict(
        TYPE_EDIT,
        archimate_element=None,
        expected_mappings={
            "3.2": TYPE_EDIT["expected_mappings"]["3.2"],
            "4.0": {"type": {"archimate_element": "node"}},
        },
    )
    response = await client.patch(TYPE, headers=headers, json=stale)
    assert response.status_code == 409
    assert await audits(db) == 0


@pytest.mark.parametrize("native", [False, True])
async def test_suppressed_inverse(client, headers, native):
    initial = await client.patch(REL, headers=headers, json=BOTH)
    assert initial.status_code == 200
    if native:
        retained = await client.patch(REL, headers=headers, json={"archimate_access": "Read"})
        assert retained.json()["archimate_reversed"] is True
        changed = await client.patch(REL, headers=headers, json={"archimate_type": "Serving"})
        assert changed.json()["archimate_reversed"] is False
        assert changed.json()["archimate_access"] is None
        assert changed.json()["archimate_inverse"] is True
        assert changed.json()["archimate_access_mode"] == "Read"
    else:
        await client.patch(
            REL,
            headers=headers,
            json={"archimate_relationship": "triggering", "archimate_inverse": True},
        )
        cleared = await client.patch(REL, headers=headers, json={"archimate_relationship": None})
        assert cleared.json()["archimate_inverse"] is False
        changed = await client.patch(REL, headers=headers, json={"archimate_relationship": "flow"})
        assert changed.json()["archimate_inverse"] is False
        assert changed.json()["archimate_reversed"] is True
        assert changed.json()["archimate_access"] == "crud"


@pytest.mark.parametrize("stale", [False, True])
async def test_reintroduced_subtype(client, headers, db, stale):
    sub = {"key": "hardware", "label": "Hardware"}
    for rows in ([dict(sub, archimate_element="node")], []):
        response = await client.patch(TYPE, headers=headers, json={"subtypes": rows})
        assert response.status_code == 200
    before = await audits(db)
    if stale:
        patch = dict(
            subtypes=[dict(sub, archimate_element="device")],
            expected_fields={"subtypes": []},
            expected_mappings={"4.0": {"subtype:hardware": {"archimate_element": None}}},
        )
        response = await client.patch(TYPE, headers=headers, json=patch)
        assert response.status_code == 409
        assert await audits(db) == before
    else:
        response = await client.patch(
            TYPE, headers=headers, json={"subtypes": [dict(sub, archimate_element=None)]}
        )
        assert response.status_code == 200
        assert response.json()["subtypes"] == [sub]
