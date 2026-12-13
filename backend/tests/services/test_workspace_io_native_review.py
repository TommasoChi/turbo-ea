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
    assert preview.total_failed == 1
    assert "Diagrams row" in str(preview.as_dict())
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

    db.add(Diagram(name="Invalid insert", kind="archimate"))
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
