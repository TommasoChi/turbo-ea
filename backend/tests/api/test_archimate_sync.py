"""Native Sync preview is read-only and rechecks the complete model boundary."""

from copy import deepcopy
from uuid import UUID

import pytest
from sqlalchemy import event, select

from app.models.app_settings import AppSettings
from app.models.archimate_sync_submission import ArchimateSyncSubmission
from app.models.card_type import CardType
from app.models.diagram import Diagram
from app.models.event import Event
from app.models.relation import Relation
from app.services.archimate.sync_revision import content_digest
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_relation,
    create_relation_type,
    create_role,
    create_user,
)
from tests.services.test_archimate_sync_preview import CARD, XML, relation_env


@pytest.fixture
async def preview_env(db, admin_user):
    db.add(AppSettings(id="default", general_settings={"archimateEnabled": True}))
    await create_card_type(db, key="ITComponent")
    card = await create_card(db, card_type="ITComponent", name="Current", subtype="Hardware")
    diagram = Diagram(
        name="Native",
        kind="archimate",
        data={"format": "archimate-exchange-3.1", "xml": XML.replace(str(CARD), str(card.id))},
    )
    db.add(diagram)
    await db.flush()
    return admin_user, diagram, card


def request(diagram, **changes):
    return (
        dict(
            expected_digest=content_digest(diagram, []),
            snapshot_xml=diagram.data["xml"],
            choices=[],
        )
        | changes
    )


async def preview(client, env, **changes):
    user, diagram, _ = env
    return await client.post(
        f"/api/v1/archimate/diagrams/{diagram.id}/sync/preview",
        headers=auth_headers(user),
        json=request(diagram, **changes),
    )


async def test_preview_no_writes(client, db, preview_env):
    _, diagram, card = preview_env
    data = deepcopy(diagram.data)
    writes = []

    def record(session, flush_context, instances):
        writes.extend([*session.new, *session.dirty, *session.deleted])

    event.listen(db.sync_session, "before_flush", record)
    try:
        response = await preview(client, preview_env)
    finally:
        event.remove(db.sync_session, "before_flush", record)
    assert response.status_code == 200, response.text
    assert response.json()["summary"]["selected"] == 0
    assert writes == []
    await db.refresh(diagram)
    await db.refresh(card)
    assert diagram.data == data
    assert card.name == "Current"
    assert not diagram.archimate_sync_enabled
    for model in (Relation, Event, ArchimateSyncSubmission):
        assert list(await db.scalars(select(model))) == []


@pytest.mark.parametrize(
    "choices",
    [
        [{"subject_id": "missing", "action": "refresh_name"}],
        [{"subject_id": "e", "action": "refresh_name"}],
        [
            {"subject_id": "n", "action": "refresh_name"},
            {"subject_id": "n", "action": "refresh_name"},
        ],
        [{"subject_id": "n", "action": "refresh_name", "name": "client label"}],
    ],
)
async def test_preview_rejects_invalid_selection(client, preview_env, choices):
    assert (await preview(client, preview_env, choices=choices)).status_code == 422


async def test_preview_rejects_bad_xml_and_stale_digest(client, preview_env):
    assert (await preview(client, preview_env, snapshot_xml="<broken")).status_code == 422
    assert (await preview(client, preview_env, expected_digest="0" * 64)).status_code == 409


async def test_preview_rejects_different_valid_xml_with_current_digest(client, preview_env):
    diagram = preview_env[1]
    changed = diagram.data["xml"].replace("<name>Old</name>", "<name>Not saved</name>")
    response = await preview(client, preview_env, snapshot_xml=changed)
    assert response.status_code == 422
    assert response.json()["detail"] == "sync_invalid_reference"


async def test_preview_missing_module_and_grants(client, db, preview_env):
    await create_role(
        db, key="preview_reader", permissions={"archimatediagrams.business.view": True}
    )
    user = await create_user(db, role="preview_reader")
    assert (await preview(client, (user, *preview_env[1:]))).status_code == 403
    settings = await db.get(AppSettings, "default")
    settings.general_settings = {"archimateEnabled": False}
    await db.flush()
    assert (await preview(client, preview_env)).status_code == 403


async def test_preview_hidden_subject_returns_generic_404(client, db, preview_env):
    await create_role(
        db,
        key="preview_manager",
        permissions={
            "archimatediagrams.business.view": True,
            "archimatediagrams.business.manage": True,
        },
    )
    user = await create_user(db, role="preview_manager")
    card_type = await db.scalar(select(CardType).where(CardType.key == "ITComponent"))
    card_type.role_permissions = {"preview_manager": {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    response = await preview(client, (user, *preview_env[1:]))
    assert response.status_code == 404
    assert response.json() == {"detail": "Diagram not found"}


async def test_preview_manager_without_relation_rights_sees_rename(client, db, preview_env):
    await create_role(
        db,
        key="native_only",
        permissions={
            "archimatediagrams.business.view": True,
            "archimatediagrams.business.manage": True,
        },
    )
    user = await create_user(db, role="native_only")
    response = await preview(
        client, (user, *preview_env[1:]), choices=[{"subject_id": "n", "action": "refresh_name"}]
    )
    assert response.status_code == 200, response.text
    assert response.json()["summary"]["selected"] == 1
    assert response.json()["issues"] == []


@pytest.mark.parametrize("count,kind", [(1001, "cards"), (3001, "relations")])
async def test_preview_whole_review_limits(client, db, preview_env, count, kind):
    diagram = preview_env[1]
    xml = diagram.data["xml"]
    if kind == "cards":
        extra_ids = [(await create_card(db, card_type="ITComponent")).id for _ in range(count - 1)]
        xml = xml.replace(
            "</elements>",
            "".join(
                f'<element identifier="extra{i}" xsi:type="Device"><properties>'
                '<property propertyDefinitionRef="propid-turboea-cardId">'
                f"<value>{card_id}</value></property></properties></element>"
                for i, card_id in enumerate(extra_ids)
            )
            + "</elements>",
        )
    else:
        xml = xml.replace(
            "</elements>",
            "</elements><relationships>"
            + "".join(
                f'<relationship identifier="extra{i}" xsi:type="Association" '
                'source="e" target="e"/>'
                for i in range(count)
            )
            + "</relationships>",
        )
    diagram.data = diagram.data | {"xml": xml}
    await db.flush()
    response = await preview(client, preview_env)
    assert response.status_code == 422, response.text
    assert response.json()["detail"]["code"] == "sync_limit_exceeded"


async def test_preview_parse_outside_transaction_and_only_once(
    client, db, preview_env, monkeypatch
):
    from app.services.archimate import sync_save

    original = sync_save.parse_sync_snapshot
    calls = []

    def parse(xml):
        assert not db.in_transaction()
        calls.append(xml)
        return original(xml)

    monkeypatch.setattr(sync_save, "parse_sync_snapshot", parse)
    assert (await preview(client, preview_env)).status_code == 200
    assert len(calls) == 1


async def test_preview_permitted_attribute_values_and_fingerprint_ignore_protected_costs(
    client, db, preview_env
):
    _, diagram, source = preview_env
    target = await create_card(db, card_type="ITComponent", name="Target")
    snapshot, _ = relation_env()
    xml = (
        snapshot.to_xml()
        .replace(str(CARD), str(source.id))
        .replace(str(UUID(int=22)), str(target.id))
    )
    diagram.data = diagram.data | {"xml": xml}
    rt = await create_relation_type(
        db,
        key="uses",
        source_type_key="ITComponent",
        target_type_key="ITComponent",
        attributes_schema=[
            {"key": "mode", "type": "text"},
            {"key": "privateAmount", "type": "cost"},
        ],
    )
    rt.archimate_type = "Serving"
    relation = await create_relation(
        db,
        type_key="uses",
        source_id=source.id,
        target_id=target.id,
        attributes={"mode": "readable", "privateAmount": 678123},
    )
    await create_role(
        db,
        key="no_cost_reader",
        permissions={
            "archimatediagrams.business.view": True,
            "archimatediagrams.business.manage": True,
        },
    )
    user = await create_user(db, role="no_cost_reader")
    env = (user, diagram, source)
    await db.flush()
    choices = [{"subject_id": "r", "action": "link_existing", "relation_type_key": "uses"}]
    first = await preview(client, env, choices=choices)
    assert first.status_code == 200, first.text
    selected = next(o for o in first.json()["operations"] if o["selected"])
    assert selected["proposed"]["attributes"] == {"mode": "readable"}
    assert selected["relation_candidates"][0]["attributes_schema"] == [
        {"key": "mode", "type": "text"}
    ]
    assert "privateAmount" not in first.text
    assert "678123" not in first.text.replace(str(relation.id), "")
    relation.attributes = {"mode": "readable", "privateAmount": 987654}
    await db.flush()
    second = await preview(client, env, choices=choices)
    assert second.json()["review_fingerprint"] == first.json()["review_fingerprint"]


async def test_preview_malformed_legacy_and_hidden_precedence(client, db, preview_env):
    diagram = preview_env[1]
    diagram.data = diagram.data | {"xml": "<broken"}
    await db.flush()
    response = await preview(client, preview_env, snapshot_xml=XML)
    assert response.status_code == 404
    assert response.json() == {"detail": "Diagram not found"}


async def test_preview_creation_needs_global_grant_even_with_endpoint_stakeholder_grants(
    client, db, preview_env
):
    from app.models.stakeholder import Stakeholder
    from tests.conftest import create_stakeholder_role_def

    _, diagram, source = preview_env
    target = await create_card(db, card_type="ITComponent", name="Target")
    snapshot, _ = relation_env()
    diagram.data = diagram.data | {
        "xml": snapshot.to_xml()
        .replace(str(CARD), str(source.id))
        .replace(str(UUID(int=22)), str(target.id))
    }
    rt = await create_relation_type(
        db, key="uses", source_type_key="ITComponent", target_type_key="ITComponent"
    )
    rt.archimate_type = "Serving"
    await create_role(
        db,
        key="stakeholder_native_manager",
        permissions={
            "archimatediagrams.business.view": True,
            "archimatediagrams.business.manage": True,
        },
    )
    user = await create_user(db, role="stakeholder_native_manager")
    await create_stakeholder_role_def(
        db,
        card_type_key="ITComponent",
        key="writer",
        permissions={"card.view": True, "card.manage_relations": True},
    )
    db.add_all(
        [Stakeholder(user_id=user.id, card_id=card.id, role="writer") for card in (source, target)]
    )
    await db.flush()
    response = await preview(
        client,
        (user, diagram, source),
        choices=[{"subject_id": "r", "action": "create_relation", "relation_type_key": "uses"}],
    )
    assert response.status_code == 200, response.text
    op = next(o for o in response.json()["operations"] if o["selected"])
    assert op["blocked_reason"] == "relation_permission_denied"


async def test_preview_reads_only_relevant_relation_details_and_narrow_external_slots(
    client, db, preview_env
):
    _, diagram, source = preview_env
    target, undrawn, external = [await create_card(db, card_type="ITComponent") for _ in range(3)]
    snapshot, _ = relation_env()
    xml = (
        snapshot.to_xml()
        .replace(str(CARD), str(source.id))
        .replace(str(UUID(int=22)), str(target.id))
    )
    xml = xml.replace(
        "</ns0:elements>",
        '<ns0:element identifier="extra" xsi:type="Device">'
        '<ns0:properties><ns0:property propertyDefinitionRef="propid-turboea-cardId">'
        f"<ns0:value>{undrawn.id}</ns0:value></ns0:property></ns0:properties>"
        "</ns0:element></ns0:elements>",
    )
    diagram.data = diagram.data | {"xml": xml}
    rt = await create_relation_type(
        db,
        key="uses",
        source_type_key="ITComponent",
        target_type_key="ITComponent",
        cardinality="1:n",
    )
    rt.archimate_type = "Serving"
    unrelated = [
        await create_relation(
            db,
            type_key="uses",
            source_id=source.id,
            target_id=c.id,
            attributes={"large": "private" * 1000},
        )
        for c in (undrawn, external)
    ]
    ids = {row.id for row in unrelated}
    for row in unrelated:
        db.expunge(row)
    loaded = set()

    def record(session, instance):
        if isinstance(instance, Relation):
            loaded.add(instance.id)

    event.listen(db.sync_session, "loaded_as_persistent", record)
    try:
        response = await preview(
            client,
            preview_env,
            choices=[{"subject_id": "r", "action": "create_relation", "relation_type_key": "uses"}],
        )
    finally:
        event.remove(db.sync_session, "loaded_as_persistent", record)
    assert response.status_code == 200, response.text
    assert loaded.isdisjoint(ids)
    selected = next(o for o in response.json()["operations"] if o["selected"])
    assert selected["blocked_reason"] == "cardinality_exceeded"
