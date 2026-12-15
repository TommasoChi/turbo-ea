"""Contracts missed by the native Sync mutation run."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException

from app.models.diagram import Diagram
from app.models.user import User
from app.services import card_write_service as writes
from app.services.extensions import bridges
from app.services.relation_cardinality import CapacityTuple, occupied_slots, validate_capacity
from app.services.workspace_io import applier, native
from app.services.workspace_io.bundle import WorkspaceBundle
from app.services.workspace_io.sections import SHEET_DIAGRAM_CARDS
from tests.conftest import create_card, create_card_type, create_relation, create_relation_type


@pytest.mark.parametrize("cardinality", ["1:1", "1:n", "n:m"])
async def test_occupied_slots_filter_type_endpoint_and_effective_lifecycle(db, cardinality):
    await create_card_type(db)
    rt = await create_relation_type(
        db,
        key="slots",
        source_type_key="Application",
        target_type_key="Application",
        cardinality=cardinality,
    )
    await create_relation_type(
        db,
        key="other_slots",
        source_type_key="Application",
        target_type_key="Application",
    )
    source, target, other_source, other_target = [
        await create_card(db, name=name)
        for name in ("source", "target", "other source", "other target")
    ]
    links = [
        ("slots", source.id, other_target.id, {}),
        ("slots", other_source.id, target.id, {}),
        ("slots", other_source.id, other_target.id, {}),
        ("other_slots", source.id, target.id, {}),
        ("slots", source.id, target.id, {"endOfLife": "2000-01-01"}),
        ("slots", source.id, target.id, {"active": "2999-01-01"}),
    ]
    for key, left, right, lifecycle in links:
        await create_relation(
            db, type_key=key, source_id=left, target_id=right, lifecycle=lifecycle
        )
    actual = await occupied_slots(db, rt, source.id, target.id)
    expected = (
        []
        if cardinality == "n:m"
        else [CapacityTuple("slots", source.id, other_target.id, cardinality)]
    )
    if cardinality == "1:1":
        expected.append(CapacityTuple("slots", other_source.id, target.id, cardinality))
    assert set(actual) == set(expected)


def test_capacity_counts_each_new_link_once_and_keeps_types_separate():
    a, b, c = UUID(int=1), UUID(int=2), UUID(int=3)
    existing = CapacityTuple("owns", a, b, "1:1")
    new = CapacityTuple("owns", a, c, "1:1")
    other = CapacityTuple("uses", a, b, "1:1")
    assert validate_capacity([existing], [existing, new, new, other]) == [new]
    assert existing.identity == ("owns", a, b)


@pytest.mark.parametrize("missing", ["tuple", "endpoint"])
async def test_sync_upsert_requires_both_reviewed_tuple_and_locked_endpoints(monkeypatch, missing):
    source, target = UUID(int=1), UUID(int=2)
    identity = ("owns", source, target)
    context = writes._RelationWriteLocks(
        tuples=frozenset() if missing == "tuple" else frozenset({identity}),
        endpoint_ids=frozenset({source}) if missing == "endpoint" else frozenset({source, target}),
        relation_ids=frozenset(),
    )
    lock = AsyncMock()
    monkeypatch.setattr(writes, "lock_bo_relation_writes", lock)
    token = writes._relation_write_locks.set(context)
    try:
        with pytest.raises(HTTPException) as exc:
            await writes._lock_upsert(object(), *identity)
    finally:
        writes._relation_write_locks.reset(token)
    assert (exc.value.status_code, exc.value.detail) == (409, "sync_review_stale")
    lock.assert_not_awaited()


async def test_ordinary_upsert_requires_both_endpoints_after_tuple_lock(monkeypatch):
    db = object()
    source, target = UUID(int=1), UUID(int=2)
    calls = []

    async def lock_tuple(database, pairs):
        assert database is db
        assert pairs == [("owns", source, target)]
        calls.append("tuple")

    async def lock_endpoints(database, ids):
        assert database is db
        assert ids == {source, target}
        calls.append("endpoints")
        return {source}

    monkeypatch.setattr(writes, "lock_bo_relation_writes", lock_tuple)
    monkeypatch.setattr(writes, "lock_relation_endpoints", lock_endpoints)
    with pytest.raises(HTTPException) as exc:
        await writes._lock_upsert(db, "owns", source, target)
    assert (exc.value.status_code, exc.value.detail) == (404, "Card not found")
    assert calls == ["tuple", "endpoints"]


@pytest.mark.parametrize("sheets", [{"Diagrams"}, {SHEET_DIAGRAM_CARDS}, None])
async def test_native_preview_reports_duplicate_diagram_ids(monkeypatch, sheets):
    bundle = WorkspaceBundle(manifest={}, sheets={}, assets={})
    monkeypatch.setattr(native, "duplicate_native_ids", lambda value: {"z", "a"})
    revisions = AsyncMock()
    monkeypatch.setattr(native, "destination_revisions", revisions)
    result = await applier._prepare_native_transfer(
        object(),
        bundle,
        object(),
        dry_run=True,
        sheets=sheets,
        expected=None,
    )
    assert result.dry_run is True
    assert len(result.sections) == 1
    section = result.sections[0]
    assert section.sheet == "Diagrams"
    assert section.conflict == 2
    assert section.failed == 0
    assert section.errors == [
        "Diagrams: duplicate destination id a",
        "Diagrams: duplicate destination id z",
    ]
    revisions.assert_not_awaited()
    with pytest.raises(ValueError) as exc:
        await applier._prepare_native_transfer(
            object(),
            bundle,
            object(),
            dry_run=False,
            sheets=sheets,
            expected=None,
        )
    assert str(exc.value) == "Native import has duplicate destination IDs; run a new preview"


async def test_native_transfer_does_not_inspect_unselected_diagrams(monkeypatch):
    duplicates = Mock(side_effect=AssertionError("Unselected diagrams must not block other sheets"))
    monkeypatch.setattr(native, "duplicate_native_ids", duplicates)
    result = await applier._prepare_native_transfer(
        object(),
        WorkspaceBundle(manifest={}, sheets={}, assets={}),
        object(),
        dry_run=False,
        sheets={"Cards"},
        expected=None,
    )
    assert result.sections == []
    assert result.native_revisions == {}
    duplicates.assert_not_called()


async def test_native_configuration_errors_keep_preview_section_and_block_apply(monkeypatch):
    db, user = object(), object()
    bundle = WorkspaceBundle(manifest={}, sheets={}, assets={})
    monkeypatch.setattr(native, "duplicate_native_ids", lambda value: set())
    revisions = AsyncMock(return_value={"diagram": "revision"})
    monkeypatch.setattr(native, "destination_revisions", revisions)
    monkeypatch.setattr(
        native, "configuration_errors", AsyncMock(return_value=(["Bad mapping"], set()))
    )
    check = Mock()
    monkeypatch.setattr(native, "check_preview", check)
    result = await applier._prepare_native_transfer(
        db,
        bundle,
        user,
        dry_run=True,
        sheets={"Diagrams"},
        expected=None,
    )
    revisions.assert_awaited_once_with(db, bundle, user, lock=False, current={})
    assert result.native_revisions == {"diagram": "revision"}
    assert [(s.sheet, s.failed, s.errors) for s in result.sections] == [
        ("Diagrams", 1, ["Bad mapping"])
    ]
    with pytest.raises(ValueError) as exc:
        await applier._prepare_native_transfer(
            db,
            bundle,
            user,
            dry_run=False,
            sheets={"Diagrams"},
            expected={},
        )
    assert str(exc.value) == "Native destination configuration is incompatible; run a new preview"
    check.assert_not_called()


@pytest.mark.parametrize(
    "state,status,detail",
    [
        ("missing", 401, "User not found or inactive"),
        ("inactive", 401, "User not found or inactive"),
        ("expired", 401, "Account access has expired"),
        ("denied", 403, "Insufficient permissions"),
    ],
)
async def test_native_bridge_rechecks_account_and_reports_denial(
    monkeypatch, state, status, detail
):
    actor = SimpleNamespace(id=uuid4())
    current = SimpleNamespace(
        id=actor.id,
        is_active=state != "inactive",
        access_expires_at=datetime.now(UTC) - timedelta(days=1) if state == "expired" else None,
    )
    db = SimpleNamespace(get=AsyncMock(return_value=None if state == "missing" else current))
    generic = AsyncMock(return_value=state != "denied")
    native_gate = AsyncMock()
    monkeypatch.setattr(bridges.PermissionService, "has_app_permission", generic)
    monkeypatch.setattr(bridges, "require_archimate_permission", native_gate)
    gateway = bridges._DiagramArtifactBridge(db, actor)
    diagram = SimpleNamespace(viewpoint_key="application_usage")
    with pytest.raises(HTTPException) as exc:
        await gateway._require_native_access(diagram, "manage")
    assert (exc.value.status_code, exc.value.detail) == (status, detail)
    db.get.assert_awaited_once_with(User, actor.id, populate_existing=True)
    native_gate.assert_not_awaited()
    if state == "denied":
        generic.assert_awaited_once_with(db, current, "diagrams.manage", fresh=True)
    else:
        generic.assert_not_awaited()


async def test_native_bridge_checks_current_user_and_requested_viewpoint(monkeypatch):
    old = SimpleNamespace(id=uuid4())
    current = SimpleNamespace(id=old.id, is_active=True, access_expires_at=None)
    db = SimpleNamespace(get=AsyncMock(return_value=current))
    generic = AsyncMock(return_value=True)
    native_gate = AsyncMock()
    monkeypatch.setattr(bridges.PermissionService, "has_app_permission", generic)
    monkeypatch.setattr(bridges, "require_archimate_permission", native_gate)
    gateway = bridges._DiagramArtifactBridge(db, old)
    diagram = SimpleNamespace(viewpoint_key="application_usage")
    await gateway._require_native_access(diagram, ("view", "manage"))
    native_gate.assert_awaited_once_with(db, current, "application_usage", ("view", "manage"))
    assert gateway._user is current


async def test_native_rename_reports_disappearance_after_preparation(monkeypatch):
    diagram = SimpleNamespace(id=uuid4(), kind="archimate", name="Original")
    db = SimpleNamespace(get=AsyncMock(return_value=diagram), flush=AsyncMock())
    gateway = bridges._DiagramArtifactBridge(db, SimpleNamespace(id=uuid4()))
    monkeypatch.setattr(gateway, "_require_manage", AsyncMock())
    monkeypatch.setattr(gateway, "_prepare_native_write", AsyncMock(return_value=None))
    with pytest.raises(bridges.ExtensionBridgeError) as exc:
        await gateway.rename_diagram(diagram.id, "New", expected_digest="reviewed")
    assert exc.value.code == "diagram_not_found"
    assert str(exc.value) == "Diagram was not found"
    assert diagram.name == "Original"
    db.flush.assert_not_awaited()


async def test_native_bridge_retry_exhaustion_releases_each_attempt(monkeypatch):
    diagram = SimpleNamespace(id=uuid4(), archimate_version="3.2", data={"xml": "<model/>"})
    preparation = SimpleNamespace(rollback=AsyncMock())
    transaction = MagicMock()
    transaction.__aenter__ = AsyncMock(return_value=preparation)
    transaction.__aexit__ = AsyncMock(return_value=False)
    db = SimpleNamespace(
        begin_nested=Mock(return_value=transaction), get=AsyncMock(return_value=diagram)
    )
    gateway = bridges._DiagramArtifactBridge(db, SimpleNamespace(id=uuid4()))
    gate = AsyncMock()
    monkeypatch.setattr(gateway, "_require_native_access", gate)
    monkeypatch.setattr(bridges, "native_card_ids", AsyncMock(return_value=[]))
    monkeypatch.setattr(bridges, "acquire_diagram_lock", AsyncMock(return_value=diagram))
    monkeypatch.setattr(bridges, "run_in_threadpool", AsyncMock(return_value=object()))
    digests = iter(["before", "after"] * 4)
    monkeypatch.setattr(bridges, "content_digest", lambda *_args: next(digests))
    with pytest.raises(HTTPException) as exc:
        await gateway._prepare_native_write(diagram)
    assert (exc.value.status_code, exc.value.detail) == (503, "sync_retry_later")
    assert preparation.rollback.await_count == 3
    assert db.get.await_count == 3
    db.get.assert_awaited_with(Diagram, diagram.id, populate_existing=True)
    assert gate.await_count == 3
    gate.assert_awaited_with(diagram, "manage")


async def test_native_bridge_changed_snapshot_requires_new_review(monkeypatch):
    diagram = SimpleNamespace(id=uuid4(), archimate_version="3.2", data={"xml": "<model/>"})
    preparation = SimpleNamespace(rollback=AsyncMock())
    transaction = MagicMock()
    transaction.__aenter__ = AsyncMock(return_value=preparation)
    transaction.__aexit__ = AsyncMock(return_value=False)
    db = SimpleNamespace(
        begin_nested=Mock(return_value=transaction), get=AsyncMock(return_value=diagram)
    )
    actor, snapshot = SimpleNamespace(id=uuid4()), object()
    gateway = bridges._DiagramArtifactBridge(db, actor)
    monkeypatch.setattr(gateway, "_require_native_access", AsyncMock())
    monkeypatch.setattr(bridges, "native_card_ids", AsyncMock(return_value=[]))
    monkeypatch.setattr(bridges, "acquire_diagram_lock", AsyncMock(return_value=diagram))
    monkeypatch.setattr(bridges, "run_in_threadpool", AsyncMock(return_value=snapshot))
    authorize = AsyncMock()
    monkeypatch.setattr(bridges, "authorize_snapshot", authorize)
    digests = iter(["old", "changed", "current", "current"])
    monkeypatch.setattr(bridges, "content_digest", lambda *_args: next(digests))
    with pytest.raises(HTTPException) as exc:
        await gateway._prepare_native_write(diagram)
    assert (exc.value.status_code, exc.value.detail) == (409, "diagram_changed")
    authorize.assert_awaited_once_with(db, actor, snapshot)
    preparation.rollback.assert_awaited_once()


async def test_non_native_bridge_reference_has_no_native_digest(monkeypatch):
    diagram = SimpleNamespace(id=uuid4(), name="Standard", kind="drawio")
    cards = SimpleNamespace(all=lambda: [(UUID(int=2),), (UUID(int=1),)])
    groups = SimpleNamespace(all=lambda: [(UUID(int=9),)])
    db = SimpleNamespace(execute=AsyncMock(side_effect=[cards, groups]))
    digest = Mock(side_effect=AssertionError("Standard diagrams have no native digest"))
    monkeypatch.setattr(bridges, "content_digest", digest)
    result = await bridges._DiagramArtifactBridge(db, object())._diagram_ref(diagram)
    assert result.card_ids == (UUID(int=2), UUID(int=1))
    assert result.group_ids == (UUID(int=9),)
    assert result.content_digest is None
    digest.assert_not_called()


async def test_bridge_preserves_profile(db):
    from sqlalchemy import insert
    from sqlalchemy.orm.attributes import set_committed_value

    from app.models.diagram import diagram_cards
    from app.services.archimate.sync_revision import content_digest
    from tests.api.test_archimate_filtered_view import deny_private
    from tests.api.test_diagrams_archimate_kind import linked_xml
    from tests.conftest import create_role, create_user

    await create_role(
        db,
        key="reader",
        permissions={
            "diagrams.manage": True,
            "archimatediagrams.business.view": True,
            "archimatediagrams.business.manage": True,
        },
    )
    user = await create_user(db, role="reader")
    await create_card_type(db)
    await create_card_type(db, key="Private")
    visible = await create_card(db, name="Visible")
    hidden = await create_card(db, card_type="Private", name="Hidden")
    row = Diagram(
        name="Native",
        kind="archimate",
        archimate_version="3.2",
        data={"format": "archimate-exchange-3.1", "xml": linked_xml(visible.id)},
    )
    db.add(row)
    await db.flush()
    await db.execute(
        insert(diagram_cards),
        [{"diagram_id": row.id, "card_id": card.id} for card in (visible, hidden)],
    )
    await deny_private(db)
    gateway = bridges._DiagramArtifactBridge(db, user)
    before = content_digest(row, {visible.id, hidden.id})
    reference = await gateway._diagram_ref(row)
    assert reference.card_ids == (visible.id,)
    assert reference.content_digest == before
    renamed = await gateway.rename_diagram(row.id, "Renamed", expected_digest=before)
    assert row.archimate_version == "3.2" and row.name == "Renamed"
    assert renamed.content_digest == content_digest(row, {visible.id, hidden.id})
    assert renamed.content_digest != before
    with pytest.raises(TypeError):
        await gateway.rename_diagram(row.id, "Forbidden", archimate_version="4.0")
    set_committed_value(row, "archimate_version", "4.0")
    for operation in (gateway._diagram_ref, gateway._prepare_native_write):
        with pytest.raises(HTTPException) as unavailable:
            await operation(row)
        assert (unavailable.value.status_code, unavailable.value.detail) == (
            409,
            "archimate_version_unavailable",
        )
    original_data = row.data
    set_committed_value(row, "data", original_data | {"xml": linked_xml(hidden.id)})
    for operation in (gateway._diagram_ref, gateway._prepare_native_write):
        with pytest.raises(HTTPException) as concealed:
            await operation(row)
        assert concealed.value.status_code == 404
        assert str(hidden.id) not in str(concealed.value.detail)
    set_committed_value(row, "archimate_version", "3.2")
    set_committed_value(row, "data", original_data)
    group = await gateway.create_group("Extension")
    created = await gateway.create_diagram("Standard", {}, (), group.id)
    standard = await db.get(Diagram, created.id)
    assert standard.kind == "drawio" and standard.archimate_version is None


async def test_bridge_changed_locked_profile_checks_current_xml(db, monkeypatch):
    from sqlalchemy import event
    from sqlalchemy.orm.attributes import set_committed_value

    from tests.api.test_diagrams_archimate_kind import linked_xml
    from tests.conftest import create_role, create_user

    await create_role(
        db,
        key="bridge_profile",
        permissions={"diagrams.manage": True, "archimatediagrams.business.manage": True},
    )
    user = await create_user(db, role="bridge_profile")
    await create_card_type(db)
    await create_card_type(
        db, key="Private", role_permissions={"bridge_profile": {"inventory.view": False}}
    )
    visible = await create_card(db)
    hidden = await create_card(db, card_type="Private")
    row = Diagram(
        name="Unchanged",
        kind="archimate",
        archimate_version="3.2",
        data={"format": "archimate-exchange-3.1", "xml": linked_xml(visible.id)},
    )
    db.add(row)
    await db.flush()
    original_data = row.data
    changed = False
    original_lock = bridges.acquire_diagram_lock

    def unsupported_current(target, *_args):
        if changed and target.id == row.id:
            set_committed_value(target, "archimate_version", "4.0")
            set_committed_value(target, "data", original_data | {"xml": linked_xml(hidden.id)})

    async def lock_then_change(session, diagram_id):
        nonlocal changed
        locked = await original_lock(session, diagram_id)
        changed = True
        unsupported_current(locked)
        return locked

    event.listen(Diagram, "refresh", unsupported_current)
    monkeypatch.setattr(bridges, "acquire_diagram_lock", lock_then_change)
    try:
        gateway = bridges._DiagramArtifactBridge(db, user)
        with pytest.raises(HTTPException) as unavailable:
            await gateway._prepare_native_write(row)
        assert unavailable.value.status_code == 404
        assert str(hidden.id) not in str(unavailable.value.detail)
        assert row.name == "Unchanged" and not db.dirty
    finally:
        event.remove(Diagram, "refresh", unsupported_current)
        set_committed_value(row, "archimate_version", "3.2")
        set_committed_value(row, "data", original_data)
