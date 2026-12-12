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

    from app.services.workspace_io.entities import _flush_entity_section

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
            await _flush_entity_section(db, native=True)
        assert "private" not in str(exc.value)
    finally:
        event.remove(bind, "before_cursor_execute", violate)
        await db.rollback()
