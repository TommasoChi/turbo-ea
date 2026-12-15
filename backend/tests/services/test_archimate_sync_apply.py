"""Sync keeps XML semantics, geometry and receipt identities together."""

from copy import deepcopy
from dataclasses import replace
from uuid import UUID

import pytest

from app.models.user import User
from app.schemas.archimate_sync import ArchimateSyncApplyRequest, SyncChoice, SyncOperation
from app.services.archimate.appearance import Appearance, NodeAppearance, ViewAppearance
from app.services.archimate.exchange_properties import NS, XSI
from app.services.archimate.sync_apply import (
    _apply_meaning,
    _rename_occurrence,
    _results,
    _summary,
    request_fingerprint,
)
from app.services.archimate.sync_exchange import parse_sync_snapshot
from app.services.archimate.sync_preview import PlannedRelation, SyncPlan
from tests.services.test_archimate_sync_preview import CARD, XML, relation_env


@pytest.mark.parametrize("directed", [True, False])
@pytest.mark.parametrize("access", ["Read", "Write", None])
def test_remapping_relationship_reverses_all_occurrences_and_bends(directed, access):
    snapshot, _ = relation_env(shared=True)
    from xml.etree.ElementTree import SubElement

    for connection in snapshot.connections.values():
        SubElement(connection.xml, f"{NS}bendpoint", {"x": "10", "y": "20"})
        SubElement(connection.xml, f"{NS}bendpoint", {"x": "30", "y": "40"})
    native = snapshot.relationships["r"]
    native.xml.set("accessType", "ReadWrite")
    native.xml.set("isDirected", "true")
    before = {
        key: (row.xml.get("source"), row.xml.get("target"))
        for key, row in snapshot.connections.items()
    }
    _apply_meaning(
        snapshot,
        native,
        dict(
            relationship_type="Association",
            source="target",
            target="e",
            access_type=access,
            is_directed=directed,
        ),
    )
    assert native.xml.get(XSI) == "Association"
    assert native.xml.get("source") == "target"
    assert native.xml.get("target") == "e"
    assert native.xml.get("accessType") == access
    assert native.xml.get("isDirected") == ("true" if directed else None)
    for key, row in snapshot.connections.items():
        assert (row.xml.get("source"), row.xml.get("target")) == before[key][::-1]
        assert [bend.attrib for bend in row.xml.findall(f"{NS}bendpoint")] == [
            {"x": "30", "y": "40"},
            {"x": "10", "y": "20"},
        ]


def test_meaning_remap_preserves_unrelated_connection_and_unreversed_bends():
    snapshot, _ = relation_env()
    from xml.etree.ElementTree import SubElement

    native = snapshot.relationships["r"]
    connection = snapshot.connections["c"]
    SubElement(connection.xml, f"{NS}bendpoint", {"x": "10", "y": "20"})
    unrelated = replace(connection, subject_id="other", xml=deepcopy(connection.xml))
    snapshot.connections["other"] = unrelated
    before = deepcopy(unrelated.xml.attrib)
    _apply_meaning(
        snapshot,
        native,
        dict(relationship_type="Serving", source="e", target="target", is_directed=False),
    )
    assert connection.xml.get("source") == "n"
    assert connection.xml.get("target") == "nt"
    assert connection.xml.find(f"{NS}bendpoint").attrib == {"x": "10", "y": "20"}
    _apply_meaning(
        snapshot,
        native,
        dict(relationship_type="Serving", source="target", target="e", is_directed=False),
    )
    assert unrelated.xml.attrib == before
    assert unrelated.xml.find(f"{NS}bendpoint").attrib == {"x": "10", "y": "20"}


@pytest.mark.parametrize("name,expected", [("Old", None), ("Current", "Current")])
def test_name_refresh_clears_redundant_local_name_and_keeps_formatting(name, expected):
    snapshot = parse_sync_snapshot(XML)
    appearance = Appearance(
        v=1,
        views={
            "v": ViewAppearance(
                nodes={"n": NodeAppearance(font="Georgia", size=16, localName="Local")}
            )
        },
    )
    op = SyncOperation(
        operation_id="op",
        subject_id="n",
        action="refresh_name",
        before={"name": "Local"},
        proposed={"name": name},
    )
    assert _rename_occurrence(snapshot, appearance, op) is True
    assert appearance.views["v"].nodes["n"].local_name == expected
    assert appearance.views["v"].nodes["n"].font == "Georgia"
    assert appearance.views["v"].nodes["n"].size == 16
    assert snapshot.elements["e"].name == "Old"
    assert "n2" not in appearance.views["v"].nodes


def test_name_refresh_rejects_a_node_without_element_reference():
    snapshot = parse_sync_snapshot(XML)
    snapshot.nodes["n"] = replace(snapshot.nodes["n"], subject_id=None)
    operation = SyncOperation(
        operation_id="op",
        subject_id="n",
        action="refresh_name",
        before={"name": "Old"},
        proposed={"name": "New"},
    )
    with pytest.raises(ValueError, match="^Invalid name occurrence$"):
        _rename_occurrence(snapshot, Appearance(v=1, views={}), operation)


def test_results_count_created_tuples_once_and_mark_existing_links_reused():
    created, existing = UUID(int=45), UUID(int=46)
    operations = [
        SyncOperation(operation_id=s, subject_id=s, action=action, selected=selected)
        for s, action, selected in [
            ("a", "create_relation", True),
            ("b", "create_relation", True),
            ("c", "link_existing", True),
            ("n", "refresh_name", True),
            ("skip", "link_existing", False),
        ]
    ]
    from app.schemas.archimate_sync import SyncSummary

    plan = SyncPlan(
        operations,
        [],
        SyncSummary(),
        "a" * 64,
        (
            PlannedRelation(("a", "b"), "uses", CARD, UUID(int=22), {}, None),
            PlannedRelation(("c",), "uses", CARD, UUID(int=23), {}, existing),
        ),
    )
    results = _results(plan, {"a": created, "b": created, "c": existing})
    assert [(r.subject_id, r.relation_id, r.created, r.reused) for r in results] == [
        ("a", created, True, False),
        ("b", created, True, False),
        ("c", existing, False, True),
        ("n", None, False, False),
    ]
    assert _summary(results).model_dump() == dict(
        selected=4, blocked=0, creations=1, links=1, diagram_changes=0
    )


def receipt_request():
    return ArchimateSyncApplyRequest(
        expected_digest="a" * 64,
        review_fingerprint="b" * 64,
        snapshot_xml=XML,
        choices=[
            SyncChoice(subject_id="n", action="refresh_name"),
            SyncChoice(subject_id="e", action="remap_element", element_type="Node"),
        ],
        selected_operation_ids=["name", "shape"],
        submission_uuid=UUID(int=77),
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("expected_digest", "c" * 64),
        ("review_fingerprint", "d" * 64),
        ("snapshot_xml", XML.replace("Old", "New")),
        ("selected_operation_ids", ["name"]),
        ("choices", [SyncChoice(subject_id="e", action="remap_element", element_type="Device")]),
    ],
)
def test_receipt_identity_changes_when_reviewed_request_changes(field, value):
    user = User(id=UUID(int=1), display_name="Editor", role="editor")
    body = receipt_request()
    assert request_fingerprint(user, UUID(int=2), body) != request_fingerprint(
        user, UUID(int=2), body.model_copy(update={field: value})
    )


def test_receipt_identity_is_order_independent_but_bound_to_actor_role_and_diagram():
    user = User(id=UUID(int=1), display_name="Editor", role="editor")
    body = receipt_request()
    digest = request_fingerprint(user, UUID(int=2), body)
    reordered = body.model_copy(
        update={
            "choices": body.choices[::-1],
            "selected_operation_ids": body.selected_operation_ids[::-1],
            "submission_uuid": UUID(int=99),
        }
    )
    assert request_fingerprint(user, UUID(int=2), reordered) == digest
    assert request_fingerprint(user, UUID(int=3), body) != digest
    assert (
        request_fingerprint(
            User(id=UUID(int=4), display_name="Editor", role="editor"), UUID(int=2), body
        )
        != digest
    )
    user.role = "admin"
    assert request_fingerprint(user, UUID(int=2), body) != digest


@pytest.mark.parametrize("can_read_costs", [True, False])
async def test_replayed_results_use_current_and_receipt_schemas_to_hide_costs(
    db, monkeypatch, can_read_costs
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from app.services.archimate.sync_apply import _shape_replay_costs
    from app.services.permission_service import PermissionService
    from tests.conftest import create_card_type, create_relation_type, create_user

    await create_card_type(db)
    await create_relation_type(
        db,
        key="uses",
        attributes_schema=[
            {"key": "currentCost", "type": "cost"},
            {"key": "note", "type": "text"},
        ],
    )
    user = await create_user(db)
    access = AsyncMock(return_value={CARD} if can_read_costs else set())
    monkeypatch.setattr(PermissionService, "card_ids_with_cost_access", access)
    schema = [{"key": "historicCost", "type": "cost"}, {"key": "note", "type": "text"}]
    attrs = {"currentCost": 100, "historicCost": 200, "note": "Public"}
    candidate = SimpleNamespace(
        relation_type_key="uses", source_id=CARD, attributes_schema=schema, attributes=dict(attrs)
    )
    op = SimpleNamespace(
        relation_id=UUID(int=99),
        relation_candidates=[candidate],
        before={"attributes": dict(attrs)},
        proposed={"attributes": dict(attrs)},
    )
    relation = SimpleNamespace(source_id=CARD, target_id=UUID(int=22), type="uses")
    await _shape_replay_costs(db, user, [op], {op.relation_id: relation})
    expected = attrs if can_read_costs else {"note": "Public"}
    assert op.before["attributes"] == expected
    assert op.proposed["attributes"] == expected
    assert candidate.attributes == expected
    assert candidate.attributes_schema == (
        schema if can_read_costs else [{"key": "note", "type": "text"}]
    )
    access.assert_awaited_once_with(db, user, {CARD, UUID(int=22)})


@pytest.mark.parametrize(
    "failure,status,detail",
    [
        ("hidden", 404, "Diagram not found"),
        ("missing", 404, "Diagram not found"),
        ("request", 409, "sync_submission_changed"),
        ("result", 409, "sync_result_superseded"),
        (None, None, None),
    ],
)
async def test_receipt_replay_reauthorizes_endpoints_and_current_request_before_returning(
    monkeypatch, failure, status, detail
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from fastapi import HTTPException

    from app.models.diagram import Diagram
    from app.schemas.archimate_sync import SyncOperationResult
    from app.services.archimate import sync_apply

    db = object()
    user = User(id=UUID(int=1), display_name="Editor", role="editor")
    body = receipt_request()
    diagram = Diagram(
        id=UUID(int=2),
        name="Native",
        kind="archimate",
        archimate_version="3.2",
        data={"xml": XML},
    )
    rid = UUID(int=99)
    operation = SyncOperationResult(
        operation_id="c",
        subject_id="r",
        action="link_existing",
        selected=True,
        relation_id=rid,
        reused=True,
    )
    stored = [operation.model_dump(mode="json")]
    receipt = SimpleNamespace(
        operation_results=stored,
        request_fingerprint="changed"
        if failure == "request"
        else request_fingerprint(user, diagram.id, body),
        result_digest="changed" if failure == "result" else "c" * 64,
    )
    snapshot = object()
    scope = SimpleNamespace(
        readable_card_ids=AsyncMock(
            return_value={CARD} if failure == "hidden" else {CARD, UUID(int=22)}
        )
    )
    monkeypatch.setattr(sync_apply.CardReadScope, "load", AsyncMock(return_value=scope))
    authorization = AsyncMock()
    monkeypatch.setattr(sync_apply, "authorize_snapshot", authorization)
    relations = (
        {}
        if failure == "missing"
        else {rid: SimpleNamespace(source_id=CARD, target_id=UUID(int=22))}
    )
    references = AsyncMock(return_value=SimpleNamespace(relations=relations))
    monkeypatch.setattr(sync_apply, "load_snapshot_references", references)
    shape = AsyncMock()
    monkeypatch.setattr(sync_apply, "_shape_replay_costs", shape)
    if failure:
        with pytest.raises(HTTPException) as error:
            await sync_apply._replay(db, user, diagram, body, receipt, "c" * 64, snapshot)
        assert error.value.status_code == status
        assert error.value.detail == detail
        shape.assert_not_awaited()
    else:
        result = await sync_apply._replay(db, user, diagram, body, receipt, "c" * 64, snapshot)
        assert result.replayed is True
        assert result.diagram_id == diagram.id
        assert result.submission_uuid == body.submission_uuid
        assert result.operations == [operation]
        assert result.summary.links == 1
        assert result.content_digest == "c" * 64
        assert result.data == {"xml": XML}
        shape.assert_awaited_once_with(db, user, result.operations, relations)
        result.operations[0].before["changed"] = True
        assert "changed" not in stored[0]["before"]
    authorization.assert_awaited_once_with(db, user, snapshot, scope=scope)
    references.assert_awaited_once_with(db, [], extra_relation_ids={rid})
