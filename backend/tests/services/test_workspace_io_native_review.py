"""Review regressions at native transfer's authority and preview boundaries."""

import uuid
from contextlib import contextmanager

import pytest
from sqlalchemy import event, select

from app.models.diagram import Diagram, diagram_cards
from app.services.workspace_io import apply_bundle, diff_bundle
from app.services.workspace_io.bundle import WorkspaceBundle
from tests.conftest import create_card, create_card_type, create_diagram, create_user
from tests.services.test_workspace_io_local_state import native_bundle, provision_native_transfer


@contextmanager
def statements(db):
    recorded = []

    def record(conn, cursor, statement, parameters, context, executemany):
        recorded.append(statement)

    bind = db.sync_session.get_bind()
    event.listen(bind, "before_cursor_execute", record)
    try:
        yield recorded
    finally:
        event.remove(bind, "before_cursor_execute", record)


async def native_destination(db, actor, *, card_id=None, viewpoint="transfer"):
    source = native_bundle(uuid.uuid4(), viewpoint=viewpoint)
    row = await create_diagram(
        db,
        user_id=actor.id,
        data={"xml": source.assets["native.xml"].decode()},
        card_ids=(card_id,) if card_id else (),
    )
    row.kind = "archimate"
    row.archimate_version = "3.2"
    row.viewpoint_key = viewpoint
    await db.flush()
    return row


@pytest.mark.parametrize("incoming_kind", [None, "drawio"])
async def test_native_association_only_bundle_is_refused_after_destination_changes(
    db, incoming_kind
):
    actor = await create_user(db)
    await provision_native_transfer(db)
    await create_card_type(db)
    card = await create_card(db)
    diagram = await native_destination(db, actor)
    source = WorkspaceBundle(
        manifest={},
        sheets={
            "DiagramCards": [
                {
                    "diagram_id": str(diagram.id),
                    "card_id": str(card.id),
                    "card_type": card.type,
                    "card_ref": card.name,
                }
            ]
        },
    )
    if incoming_kind:
        source.sheets["Diagrams"] = [{"id": str(diagram.id), "kind": incoming_kind}]
    preview = await diff_bundle(db, source, actor)
    assert (preview.total_conflict, preview.total_failed) == ((1, 0) if incoming_kind else (0, 1))
    assert ("incompatible destination" if incoming_kind else "Diagrams row") in str(
        preview.as_dict()
    )
    diagram.name = "Changed after preview"
    await db.flush()
    with pytest.raises(ValueError):
        await apply_bundle(db, source, actor, native_revisions=preview.native_revisions)
    assert list(await db.scalars(select(diagram_cards.c.card_id))) == []


@pytest.mark.parametrize("existing", [False, True])
async def test_native_preview_emits_no_diagram_or_link_writes(db, existing):
    actor = await create_user(db)
    await provision_native_transfer(db)
    await create_card_type(db)
    card = await create_card(db)
    row = await native_destination(db, actor) if existing else None
    identifier = row.id if row else uuid.uuid4()
    source = native_bundle(identifier)
    source.sheets["DiagramCards"] = [
        {
            "diagram_id": str(identifier),
            "card_id": str(card.id),
            "card_type": card.type,
            "card_ref": card.name,
        }
    ]
    with statements(db) as queries:
        result = await diff_bundle(db, source, actor)
    assert result.total_failed == 0, result.as_dict()
    diagram_writes = [
        q
        for q in queries
        if q.startswith(("INSERT INTO diagrams ", "UPDATE diagrams ", "INSERT INTO diagram_cards "))
    ]
    assert diagram_writes == []
    counts = {section.sheet: section for section in result.sections}
    assert (counts["Diagrams"].updated if existing else counts["Diagrams"].created) == 1
    assert counts["DiagramCards"].created == 1
    assert await db.get(Diagram, identifier) is row


@pytest.mark.parametrize("carried", [False, True], ids=["missing", "blank"])
async def test_native_import_cannot_clear_a_configured_viewpoint(db, carried):
    actor = await create_user(db)
    await provision_native_transfer(db)
    diagram = await native_destination(db, actor)
    source = native_bundle(diagram.id, viewpoint=None)
    if not carried:
        source.sheets["Diagrams"][0].pop("viewpoint_key")
    preview = await diff_bundle(db, source, actor)
    assert preview.total_failed == 1
    assert "transfer" in str(preview.as_dict())
    with pytest.raises(ValueError, match="configuration"):
        await apply_bundle(db, source, actor, native_revisions=preview.native_revisions)
    await db.refresh(diagram)
    assert diagram.viewpoint_key == "transfer"


async def test_legacy_native_without_viewpoint_remains_importable(db):
    actor = await create_user(db)
    await provision_native_transfer(db)
    identifier = uuid.uuid4()
    source = native_bundle(identifier, viewpoint=None)
    preview = await diff_bundle(db, source, actor)
    assert preview.total_failed == 0
    result = await apply_bundle(db, source, actor, native_revisions=preview.native_revisions)
    assert result.total_failed == 0
    assert (await db.get(Diagram, identifier)).viewpoint_key is None


async def test_native_revision_queries_are_batched_across_diagrams(db):
    from app.services.archimate.exchange_properties import CARD_ID_DEFINITION, replace_properties
    from app.services.archimate.sync_exchange import parse_sync_snapshot
    from app.services.workspace_io.native import destination_revisions

    actor = await create_user(db)
    await provision_native_transfer(db)
    await create_card_type(db)
    card = await create_card(db)
    source = WorkspaceBundle(manifest={}, sheets={"Diagrams": []})
    rows = []
    for _ in range(6):
        diagram = await native_destination(db, actor, card_id=card.id)
        snapshot = parse_sync_snapshot(diagram.data["xml"])
        replace_properties(
            snapshot.root,
            snapshot.elements["id-multi-actor"].xml,
            {CARD_ID_DEFINITION: str(card.id)},
        )
        diagram.data = {"xml": snapshot.to_xml()}
        rows.append({"id": str(diagram.id), "kind": "archimate"})
    await db.flush()
    source.sheets["Diagrams"] = rows[:1]
    with statements(db) as one_queries:
        one = await destination_revisions(db, source, actor)
    source.sheets["Diagrams"] = rows
    with statements(db) as many_queries:
        many = await destination_revisions(db, source, actor)
    assert len(one) == 1 and len(many) == 6
    assert len(many_queries) == len(one_queries)
    assert len(many_queries) <= 12


@pytest.mark.parametrize(
    "constraint, expected",
    [
        ("diagrams_pkey", "preview"),
        ("diagrams_created_by_fkey", "invalid reference"),
        (None, "invalid data"),
    ],
)
async def test_native_integrity_errors_have_safe_constraint_specific_messages(
    db, constraint, expected
):
    from sqlalchemy.exc import IntegrityError

    from app.services.workspace_io.native import _flush_native_diagrams

    def violate(conn, cursor, statement, parameters, context, executemany):
        if not statement.startswith("INSERT INTO diagrams "):
            return
        underlying = Exception("private SQL and XML")
        underlying.constraint_name = constraint
        adapted = Exception("private driver error")
        adapted.__cause__ = underlying
        raise IntegrityError("private insert", {}, adapted)

    db.add(Diagram(name="Invalid insert", kind="archimate", archimate_version="3.2"))
    bind = db.sync_session.get_bind()
    event.listen(bind, "before_cursor_execute", violate)
    try:
        with pytest.raises(ValueError, match=expected) as exc:
            await _flush_native_diagrams(db)
        assert "private" not in str(exc.value)
    finally:
        event.remove(bind, "before_cursor_execute", violate)
        await db.rollback()


@pytest.mark.parametrize("existing_private", [False, True])
async def test_native_import_rejects_reserved_bo_identity_before_writes(db, existing_private):
    from app.models.card import Card
    from app.services.bo_relationship_constants import (
        BO_RELATIONSHIP_DIAGRAM_ID,
        BO_RELATIONSHIP_KIND,
    )

    actor = await create_user(db)
    await provision_native_transfer(db)
    await create_card_type(db)
    if existing_private:
        db.add(
            Diagram(
                id=BO_RELATIONSHIP_DIAGRAM_ID,
                name="Private BO drawing",
                kind=BO_RELATIONSHIP_KIND,
                data={"protected": True},
            )
        )
        await db.flush()
    source = native_bundle(BO_RELATIONSHIP_DIAGRAM_ID)
    source.sheets["Cards"] = [{"type": "Application", "name": "Must not be imported"}]
    with statements(db) as queries:
        preview = await diff_bundle(db, source, actor)
        assert preview.total_failed == 1
        assert "reserved BO diagram id" in str(preview.as_dict())
        with pytest.raises(ValueError, match="configuration"):
            await apply_bundle(db, source, actor, native_revisions=preview.native_revisions)
    assert not any(
        q.startswith(("INSERT INTO diagrams ", "UPDATE diagrams ", "INSERT INTO cards "))
        for q in queries
    )
    assert list(await db.scalars(select(Card))) == []
    current = await db.get(Diagram, BO_RELATIONSHIP_DIAGRAM_ID)
    if existing_private:
        assert current.kind == BO_RELATIONSHIP_KIND
        assert current.data == {"protected": True}
    else:
        assert current is None


@pytest.mark.parametrize("inserted_kind", ["archimate", "drawio"])
async def test_native_association_rechecks_destination_inserted_after_preflight(
    db, monkeypatch, inserted_kind
):
    from app.services.workspace_io import applier

    actor = await create_user(db)
    await provision_native_transfer(db)
    await create_card_type(db)
    card = await create_card(db)
    identifier = uuid.uuid4()
    source = WorkspaceBundle(
        manifest={},
        sheets={
            "DiagramCards": [
                {
                    "diagram_id": str(identifier),
                    "card_id": str(card.id),
                    "card_type": card.type,
                    "card_ref": card.name,
                }
            ]
        },
    )
    preview = await diff_bundle(db, source, actor)
    assert preview.total_failed == 0
    assert preview.native_revisions == {}
    original = applier._prepare_native_transfer

    async def insert_after_preflight(*args, **kwargs):
        result = await original(*args, **kwargs)
        if not kwargs["dry_run"]:
            xml = native_bundle(identifier).assets["native.xml"].decode()
            db.add(
                Diagram(
                    id=identifier,
                    name="Concurrent destination",
                    kind=inserted_kind,
                    archimate_version="3.2" if inserted_kind == "archimate" else None,
                    viewpoint_key="transfer" if inserted_kind == "archimate" else None,
                    data={"xml": xml if inserted_kind == "archimate" else "<mxfile/>"},
                )
            )
            await db.flush()
        return result

    monkeypatch.setattr(applier, "_prepare_native_transfer", insert_after_preflight)
    if inserted_kind == "archimate":
        with pytest.raises(ValueError, match="preview"):
            await apply_bundle(db, source, actor, native_revisions=preview.native_revisions)
        assert list(await db.scalars(select(diagram_cards.c.card_id))) == []
    else:
        result = await apply_bundle(db, source, actor, native_revisions=preview.native_revisions)
        assert result.total_failed == 0
        assert list(await db.scalars(select(diagram_cards.c.card_id))) == [card.id]


@pytest.mark.parametrize(
    "kinds", [("archimate", "archimate"), ("archimate", "drawio"), ("drawio", "archimate")]
)
async def test_duplicate_native_destinations_conflict_in_preflight_without_writes(db, kinds):
    from app.models.card import Card

    actor = await create_user(db)
    await provision_native_transfer(db)
    await create_card_type(db)
    identifier = uuid.uuid4()
    source = native_bundle(identifier)
    template = source.sheets["Diagrams"][0]
    source.sheets["Diagrams"] = [
        dict(template, kind=kind, name=f"Copy {index}") for index, kind in enumerate(kinds)
    ]
    source.sheets["Cards"] = [{"type": "Application", "name": "Must not be written"}]
    with statements(db) as queries:
        preview = await diff_bundle(db, source, actor)
        assert preview.total_conflict == 1
        assert "duplicate" in str(preview.as_dict()).lower()
        with pytest.raises(ValueError, match="duplicate"):
            await apply_bundle(db, source, actor, native_revisions=preview.native_revisions)
    assert not any(
        q.startswith(("INSERT INTO diagrams ", "UPDATE diagrams ", "INSERT INTO cards "))
        for q in queries
    )
    assert await db.get(Diagram, identifier) is None
    assert list(await db.scalars(select(Card))) == []


@pytest.mark.parametrize("existing", [False, True])
async def test_excessively_deep_native_transfer_is_refused_before_any_writes(db, existing):
    from app.models.card import Card
    from tests.services.test_archimate_rewrite_depth import nested_xml

    actor = await create_user(db)
    await provision_native_transfer(db)
    await create_card_type(db)
    destination = await native_destination(db, actor) if existing else None
    identifier = destination.id if destination else uuid.uuid4()
    source = native_bundle(identifier)
    source.assets["native.xml"] = nested_xml(
        source.assets["native.xml"].decode(), "id-multi-actor"
    ).encode()
    source.sheets["Cards"] = [{"type": "Application", "name": "Must not be written"}]
    before = dict(destination.data) if destination else None
    with statements(db) as queries:
        result = await diff_bundle(db, source, actor)
        assert result.total_failed == 1
        assert "depth" in str(result.as_dict())
        with pytest.raises(ValueError, match="configuration"):
            await apply_bundle(db, source, actor, native_revisions=result.native_revisions)
    assert not any(
        query.startswith(("INSERT INTO diagrams ", "UPDATE diagrams ", "INSERT INTO cards "))
        for query in queries
    )
    assert list(await db.scalars(select(Card))) == []
    if destination:
        await db.refresh(destination)
        assert destination.data == before
    else:
        assert await db.get(Diagram, identifier) is None


@pytest.mark.parametrize("carried", [False, True], ids=["missing-column", "empty-cell"])
async def test_profile_preflight_and_apply(db, carried):
    import io

    from openpyxl import Workbook

    from app.services.workspace_io import build_bundle, parse_bundle
    from app.services.workspace_io.bundle import pack
    from app.services.workspace_io.native import transfer_version

    assert transfer_version({"kind": "archimate"}) == "3.2"
    assert transfer_version({"kind": "archimate", "archimate_version": ""}) == "3.2"
    assert transfer_version({"kind": "archimate", "archimate_version": "3.2"}) == "3.2"
    actor = await create_user(db)
    await provision_native_transfer(db)
    original = await native_destination(db, actor)
    identifier = original.id
    with parse_bundle(await build_bundle(db)) as exported_source:
        row = dict(exported_source.rows("Diagrams")[0])
        assets = {key: exported_source.assets.get(key) for key in exported_source.assets.keys()}
    row.pop("archimate_version")
    await db.delete(original)
    await db.flush()
    if carried:
        row["archimate_version"] = None
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Diagrams"
    sheet.append(list(row))
    sheet.append(list(row.values()))
    raw = io.BytesIO()
    workbook.save(raw)
    with parse_bundle(pack({"format_version": "1"}, raw.getvalue(), assets)) as legacy:
        preview = await diff_bundle(db, legacy, actor)
        assert (preview.total_conflict, preview.total_failed) == (0, 0), preview.as_dict()
        result = await apply_bundle(db, legacy, actor, native_revisions=preview.native_revisions)
        assert next(s for s in result.sections if s.sheet == "Diagrams").created == 1
        diagram = await db.get(Diagram, identifier)
        assert diagram.archimate_version == "3.2"
        exported = await build_bundle(db)
        preview = await diff_bundle(db, legacy, actor)
        assert sum(s.created + s.updated + s.failed + s.conflict for s in preview.sections) == 0, (
            preview.as_dict()
        )
        result = await apply_bundle(db, legacy, actor, native_revisions=preview.native_revisions)
        assert sum(s.created + s.updated + s.failed + s.conflict for s in result.sections) == 0, (
            result.as_dict()
        )
        with parse_bundle(exported) as first, parse_bundle(await build_bundle(db)) as second:
            assert first.sheets == second.sheets
            assert {k: first.assets.get(k) for k in first.assets.keys()} == {
                k: second.assets.get(k) for k in second.assets.keys()
            }


@pytest.mark.parametrize(
    "kind,version",
    [
        ("archimate", "4.0"),
        ("archimate", "unknown"),
        ("archimate", 3.2),
        ("drawio", "3.2"),
        ("boRelationship", "4.0"),
    ],
)
async def test_invalid_transfer_profile_is_a_failure_before_writes(db, kind, version):
    actor = await create_user(db)
    await provision_native_transfer(db)
    source = native_bundle(uuid.uuid4())
    source.rows("Diagrams")[0].update(kind=kind, archimate_version=version)
    before = list(await db.scalars(select(Diagram)))
    preview = await diff_bundle(db, source, actor)
    assert (preview.total_conflict, preview.total_failed) == (0, 1), preview.as_dict()
    with pytest.raises(ValueError, match="configuration"):
        await apply_bundle(db, source, actor, native_revisions=preview.native_revisions)
    assert list(await db.scalars(select(Diagram))) == before


@pytest.mark.parametrize("incoming_kind", ["archimate", "drawio"])
@pytest.mark.parametrize("changed", [False, True], ids=["before-preview", "after-preview"])
async def test_transfer_kind_collision_is_one_conflict(db, incoming_kind, changed):
    actor = await create_user(db)
    await provision_native_transfer(db)
    source = native_bundle(uuid.uuid4())
    source.rows("Diagrams")[0]["kind"] = incoming_kind
    if incoming_kind == "drawio":
        source.rows("Diagrams")[0]["viewpoint_key"] = None
    identifier = uuid.UUID(source.rows("Diagrams")[0]["id"])
    preview = await diff_bundle(db, source, actor) if changed else None
    existing_kind = "drawio" if incoming_kind == "archimate" else "archimate"
    diagram = Diagram(
        id=identifier,
        name="Preserve",
        kind=existing_kind,
        archimate_version="3.2" if existing_kind == "archimate" else None,
        data={"xml": source.assets["native.xml"].decode()},
    )
    db.add(diagram)
    await db.flush()
    current = await diff_bundle(db, source, actor)
    assert (current.total_conflict, current.total_failed) == (1, 0), current.as_dict()
    with pytest.raises(ValueError) as exc:
        await apply_bundle(
            db, source, actor, native_revisions=(preview or current).native_revisions
        )
    assert str(exc.value) == (
        "Native destination conflicts with profile or kind; run a new preview"
    )
    await db.refresh(diagram)
    assert diagram.kind == existing_kind and diagram.name == "Preserve"


@pytest.mark.parametrize("version", [None, "3.2", "4.0"])
@pytest.mark.parametrize("changed", [False, True], ids=["before-preview", "after-preview"])
async def test_native_metadata_cannot_carry_a_profile(db, version, changed):
    import json

    actor = await create_user(db)
    await provision_native_transfer(db)
    identifier = uuid.uuid4()
    source = native_bundle(identifier)
    source.rows("Diagrams")[0]["archimate_version"] = "3.2"
    preview = await diff_bundle(db, source, actor) if changed else None
    source.rows("Diagrams")[0]["data__meta"] = json.dumps({"archimate_version": version})
    from app.services.workspace_io.native import _native_values
    from app.services.workspace_io.sections import ENTITY_SECTIONS

    section = next(s for s in ENTITY_SECTIONS if s.sheet == "Diagrams")
    with pytest.raises(ValueError, match="metadata"):
        _native_values(section, source, source.rows("Diagrams")[0], {})
    invalid = await diff_bundle(db, source, actor)
    assert (invalid.total_conflict, invalid.total_failed) == (0, 1)
    with pytest.raises(ValueError, match="configuration"):
        await apply_bundle(
            db, source, actor, native_revisions=(preview or invalid).native_revisions
        )
    assert await db.get(Diagram, identifier) is None


@pytest.mark.parametrize("changed", [False, True], ids=["before-preview", "after-preview"])
async def test_incompatible_stored_profile_is_one_conflict(db, changed):
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    from app.models.archimate_viewpoint import ArchimateViewpoint

    actor = await create_user(db)
    await provision_native_transfer(db)
    diagram = await native_destination(db, actor)
    source = native_bundle(diagram.id)
    preview = await diff_bundle(db, source, actor) if changed else None
    conn = await db.connection()

    def corrupt_stored_profile(connection):
        Operations(MigrationContext.configure(connection)).drop_constraint(
            "ck_diagrams_archimate_version", "diagrams", type_="check"
        )

    await conn.run_sync(corrupt_stored_profile)
    db.add(
        ArchimateViewpoint(
            archimate_version="4.0",
            key=diagram.viewpoint_key,
            name="Transfer 4.0 viewpoint",
            layer="business",
        )
    )
    await db.flush()
    diagram.archimate_version = "4.0"
    await db.flush()
    current = await diff_bundle(db, source, actor)
    assert (current.total_conflict, current.total_failed) == (1, 0), current.as_dict()
    with pytest.raises(ValueError, match="conflict"):
        await apply_bundle(
            db, source, actor, native_revisions=(preview or current).native_revisions
        )
    await db.refresh(diagram)
    assert diagram.archimate_version == "4.0"


async def test_native_profile_roundtrip_after_clearing_inventory(db):
    from app.models.card import Card
    from app.services.archimate.exchange_properties import CARD_ID_DEFINITION, replace_properties
    from app.services.archimate.sync_exchange import parse_sync_snapshot
    from app.services.workspace_io import build_bundle, parse_bundle

    actor = await create_user(db)
    await create_card_type(db)
    await provision_native_transfer(db)
    card = await create_card(db)
    diagram = await native_destination(db, actor, card_id=card.id)
    snapshot = parse_sync_snapshot(diagram.data["xml"])
    replace_properties(
        snapshot.root, snapshot.elements["id-multi-actor"].xml, {CARD_ID_DEFINITION: str(card.id)}
    )
    diagram.data = {"xml": snapshot.to_xml()}
    diagram_id, old_card_id = diagram.id, card.id
    await db.flush()
    with parse_bundle(await build_bundle(db)) as source:
        assert source.rows("Diagrams")[0]["archimate_version"] == "3.2"
        await db.delete(diagram)
        await db.delete(card)
        await db.flush()
        assert list(await db.scalars(select(Card))) == []
        preview = await diff_bundle(db, source, actor)
        assert preview.total_failed == preview.total_conflict == 0, preview.as_dict()
        result = await apply_bundle(db, source, actor, native_revisions=preview.native_revisions)
        assert result.total_failed == result.total_conflict == 0, result.as_dict()
        imported = await db.get(Diagram, diagram_id)
        assert imported.archimate_version == "3.2"
        new_card = await db.scalar(select(Card))
        assert new_card.id != old_card_id
        assert parse_sync_snapshot(imported.data["xml"]).card_ids == {new_card.id}
        assert list(await db.scalars(select(diagram_cards.c.card_id))) == [new_card.id]
        preview = await diff_bundle(db, source, actor)
        assert preview.total_failed == preview.total_conflict == 0, preview.as_dict()
        native = next(s for s in preview.sections if s.sheet == "Diagrams")
        assert (native.created, native.updated, native.skipped) == (0, 0, 1)


async def test_mixed_invalid_profile_and_valid_kind_collision_reports_both(db):
    actor = await create_user(db)
    await provision_native_transfer(db)
    destination = await create_diagram(db, user_id=actor.id)
    source = native_bundle(destination.id)
    invalid_destination = await create_diagram(db, name="Invalid row destination", user_id=actor.id)
    invalid_id = invalid_destination.id
    source.rows("Diagrams").append(
        dict(source.rows("Diagrams")[0], id=str(invalid_id), archimate_version="4.0")
    )
    before = (destination.kind, destination.data.copy(), destination.name)
    with statements(db) as queries:
        preview = await diff_bundle(db, source, actor)
        assert (preview.total_conflict, preview.total_failed) == (1, 1), preview.as_dict()
        with pytest.raises(ValueError):
            await apply_bundle(db, source, actor, native_revisions=preview.native_revisions)
    assert not any(q.startswith(("INSERT INTO diagrams ", "UPDATE diagrams ")) for q in queries)
    await db.refresh(destination)
    assert (destination.kind, destination.data, destination.name) == before
    await db.refresh(invalid_destination)
    assert invalid_destination.kind == "drawio"
    assert invalid_destination.name == "Invalid row destination"


@pytest.mark.parametrize("dry_run", [False, True], ids=["apply", "preview"])
async def test_preflight_classifies_only_the_authorized_destination_snapshot(
    db, monkeypatch, dry_run
):
    from fastapi import HTTPException

    from app.services.archimate.exchange_properties import CARD_ID_DEFINITION, replace_properties
    from app.services.archimate.sync_exchange import parse_sync_snapshot
    from app.services.workspace_io import applier, native
    from tests.conftest import create_role

    await create_role(db, key="importer", permissions={"admin.import_workspace": True})
    actor = await create_user(db, role="importer")
    await create_card_type(db, role_permissions={"importer": {"inventory.view": False}})
    hidden = await create_card(db)
    identifier = uuid.uuid4()
    snapshot = parse_sync_snapshot(native_bundle(identifier).assets["native.xml"].decode())
    replace_properties(
        snapshot.root, snapshot.elements["id-multi-actor"].xml, {CARD_ID_DEFINITION: str(hidden.id)}
    )
    source = WorkspaceBundle(
        manifest={},
        sheets={
            "Diagrams": [{"id": str(identifier), "name": "Incoming standard", "kind": "drawio"}]
        },
    )
    original = native.destination_revisions

    async def insert_after_authorization(*args, **kwargs):
        revisions = await original(*args, **kwargs)
        db.add(
            Diagram(
                id=identifier,
                name="Restricted destination",
                kind="archimate",
                archimate_version="3.2",
                data={"xml": snapshot.to_xml()},
            )
        )
        await db.flush()
        return revisions

    monkeypatch.setattr(native, "destination_revisions", insert_after_authorization)
    result = await applier._prepare_native_transfer(
        db, source, actor, dry_run=dry_run, sheets={"Diagrams"}, expected={}
    )
    assert result.sections == []
    assert result.native_revisions == {}
    with pytest.raises(HTTPException) as exc:
        await applier._prepare_native_transfer(
            db, source, actor, dry_run=dry_run, sheets={"Diagrams"}, expected={}
        )
    assert (exc.value.status_code, exc.value.detail) == (404, "Diagram not found")


@pytest.mark.parametrize("dry_run", [False, True])
async def test_native_preflight_locks_only_apply(db, dry_run):
    from app.services.workspace_io.applier import _prepare_native_transfer

    actor = await create_user(db)
    await provision_native_transfer(db)
    diagram = await native_destination(db, actor)
    source = native_bundle(diagram.id)
    preview = await diff_bundle(db, source, actor)
    with statements(db) as queries:
        await _prepare_native_transfer(
            db, source, actor, dry_run=dry_run, sheets=None, expected=preview.native_revisions
        )
    destination_reads = [q for q in queries if "FROM diagrams" in q]
    assert destination_reads
    assert any("FOR UPDATE" in q for q in destination_reads) is (not dry_run)


@pytest.mark.parametrize("lock", [None, False, True])
async def test_native_association_only_revisions_include_links_and_forward_lock(db, lock):
    from app.services.archimate.sync_revision import content_digest
    from app.services.workspace_io.native import destination_revisions

    actor = await create_user(db)
    await provision_native_transfer(db)
    await create_card_type(db)
    card = await create_card(db)
    diagram = await native_destination(db, actor, card_id=card.id)
    source = WorkspaceBundle(
        manifest={},
        sheets={
            "DiagramCards": [
                {"diagram_id": str(diagram.id), "card_id": str(card.id)},
                {"diagram_id": "", "card_id": str(card.id)},
            ]
        },
    )
    with statements(db) as queries:
        revisions = await destination_revisions(
            db, source, actor, **({} if lock is None else {"lock": lock})
        )
    assert revisions == {str(diagram.id): content_digest(diagram, {card.id})}
    assert any("FOR UPDATE" in q for q in queries) is (lock is True)


@pytest.mark.parametrize("raw", ["[]", "null", "1"])
def test_native_metadata_requires_object_with_exact_error(raw):
    from app.services.workspace_io.native import _native_metadata

    with pytest.raises(ValueError) as exc:
        _native_metadata({"data__meta": raw})
    assert str(exc.value) == "Diagrams: native metadata must be an object"


@pytest.mark.parametrize("raw", [None, "", {"legacy": True}])
def test_native_empty_or_nonserialized_metadata_uses_empty_object(raw):
    from app.services.workspace_io.native import _native_metadata

    assert _native_metadata({"data__meta": raw}) == {}


def test_native_metadata_rejects_profile_carrier_with_exact_error():
    from app.services.workspace_io.native import _native_metadata

    with pytest.raises(ValueError) as exc:
        _native_metadata({"data__meta": '{"archimate_version": "3.2"}'})
    assert str(exc.value) == "Diagrams: archimate_version is not allowed in native metadata"


@pytest.mark.parametrize("kind", ["drawio", "boRelationship"])
def test_non_native_empty_version_is_omitted(kind):
    from app.services.workspace_io.native import transfer_version

    assert transfer_version({"kind": kind, "archimate_version": ""}) is None


@pytest.mark.parametrize("kind,version", [("archimate", "4.0"), ("drawio", "3.2")])
def test_invalid_native_transfer_version_has_exact_error(kind, version):
    from app.services.workspace_io.native import transfer_version

    with pytest.raises(ValueError) as exc:
        transfer_version({"kind": kind, "archimate_version": version})
    assert str(exc.value) == "Diagrams: archimate_version is invalid or unavailable"


async def test_configuration_errors_retain_each_invalid_identity(db):
    from app.services.bo_relationship_constants import BO_RELATIONSHIP_DIAGRAM_ID
    from app.services.workspace_io.native import configuration_errors

    await provision_native_transfer(db)
    ids = [uuid.uuid4() for _ in range(3)]
    source = native_bundle(ids[0])
    template = source.rows("Diagrams")[0]
    source.sheets["Diagrams"] = [
        dict(template, id=str(ids[0]), archimate_version="4.0"),
        dict(template, id=str(ids[1]), viewpoint_key="missing"),
        dict(template, id=str(ids[2]), data__xml__asset="missing.xml"),
    ]
    errors, invalid = await configuration_errors(db, source)
    assert invalid == set(ids)
    assert len(errors) == 3
    source.sheets["Diagrams"].append(dict(template, id=str(BO_RELATIONSHIP_DIAGRAM_ID)))
    errors, invalid = await configuration_errors(db, source)
    assert invalid == {*ids, BO_RELATIONSHIP_DIAGRAM_ID}
    assert "Diagrams: reserved BO diagram id" in errors


async def test_native_mixed_conflicts_do_not_stop_after_absent_or_ignored_rows(db):
    from app.services.workspace_io.native import _local_dependency_errors, destination_conflicts

    actor = await create_user(db)
    await provision_native_transfer(db)
    absent = uuid.uuid4()
    ignored_diagram = await native_destination(db, actor)
    ignored = ignored_diagram.id
    native = await native_destination(db, actor)
    drawio = await create_diagram(db, user_id=actor.id)
    source = WorkspaceBundle(
        manifest={},
        sheets={
            "Diagrams": [
                {"id": str(absent), "kind": "archimate"},
                {"id": str(ignored), "kind": "archimate"},
                {"id": str(drawio.id), "kind": "archimate"},
                {"id": str(native.id), "kind": "drawio"},
            ]
        },
    )
    current = {ignored: ignored_diagram, drawio.id: drawio, native.id: native}
    assert destination_conflicts(source, current, invalid_ids={ignored}) == {drawio.id, native.id}
    assert _local_dependency_errors(source, current, ignored_ids={ignored}) == [
        "Diagrams: a native association requires its verified Diagrams row"
    ]
