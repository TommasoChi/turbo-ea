"""Complete-reference authorization includes undrawn and actual inventory ends."""

from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException

from app.models.diagram import Diagram
from app.services.archimate.filtered_view import classify_native_reads
from app.services.archimate.sync_access import (
    authorize_snapshot,
    load_snapshot_references,
    snapshot_readable,
)
from app.services.card_read_scope import CardReadScope
from tests.api.test_diagrams_archimate_kind import linked_xml
from tests.conftest import (
    create_card,
    create_card_type,
    create_diagram,
    create_relation,
    create_relation_type,
    create_role,
    create_user,
)


async def environment(db):
    await create_role(db, key="restricted", permissions={"archimatediagrams.business.manage": True})
    actor = await create_user(db, role="restricted")
    await create_card_type(db)
    await create_card_type(
        db,
        key="Private",
        role_permissions={
            "restricted": {
                "inventory.view": False,
                "inventory.edit": False,
            }
        },
    )
    source = await create_card(db, name="Source")
    target = await create_card(db, name="Target")
    hidden = await create_card(db, name="Hidden", card_type="Private")
    await create_relation_type(
        db, key="links", source_type_key="Application", target_type_key="Application"
    )
    return actor, source, target, hidden


def snapshot(source, target, relation_id):
    rel = SimpleNamespace(relation_id=relation_id, source="s", target="t")
    return SimpleNamespace(
        card_ids=frozenset({source.id, target.id}),
        invalid_card_references=frozenset(),
        inventory_relation_ids=frozenset({relation_id}),
        elements={"s": SimpleNamespace(card_id=source.id), "t": SimpleNamespace(card_id=target.id)},
        relationships={"rel": rel},
    )


@pytest.mark.parametrize("lifecycle", [{}, {"active": "2999-01-01"}, {"endOfLife": "1900-01-01"}])
async def test_actual_inventory_endpoint_is_authorized_even_with_readable_drawn_ends(db, lifecycle):
    actor, source, target, hidden = await environment(db)
    relation = await create_relation(db, type_key="links", source_id=source.id, target_id=hidden.id)
    relation.lifecycle = lifecycle
    await db.flush()
    proposed = snapshot(source, target, relation.id)
    references = await load_snapshot_references(db, [proposed])
    assert relation.id in references.relations
    assert hidden.id in references.cards
    with pytest.raises(HTTPException) as exc:
        await authorize_snapshot(db, actor, proposed)
    assert exc.value.status_code == 404
    assert exc.value.detail == "Diagram not found"


@pytest.mark.parametrize(
    "lifecycle,effective",
    [
        ({"active": "2030-01-02"}, False),
        ({"endOfLife": "2030-01-01"}, False),
        ({"active": "2030-01-01"}, True),
    ],
)
async def test_reference_query_projects_effective_state_without_filtering_persisted_rows(
    db, lifecycle, effective
):
    from datetime import date

    from app.services.archimate.sync_access import snapshot_relation_query

    _, source, target, _ = await environment(db)
    relation = await create_relation(db, type_key="links", source_id=source.id, target_id=target.id)
    relation.lifecycle = lifecycle
    await db.flush()
    plain = snapshot_relation_query({relation.id})
    assert "in_effect" not in plain.selected_columns
    assert (await db.scalars(plain)).one().id == relation.id
    result = (
        await db.execute(
            snapshot_relation_query(
                {relation.id}, include_effective_state=True, today=date(2030, 1, 1)
            )
        )
    ).one()
    assert result[0].id == relation.id
    assert result.in_effect is effective


async def test_removed_relation_stays_readable_when_both_native_ends_resolve(db):
    actor, source, target, _ = await environment(db)
    proposed = snapshot(source, target, uuid4())
    references = await load_snapshot_references(db, [proposed])
    scope = await CardReadScope.load(db, actor)
    assert snapshot_readable(proposed, references, scope)
    assert await authorize_snapshot(db, actor, proposed) == {source.id, target.id}


async def test_removed_relation_with_unresolved_native_endpoint_is_not_readable(db):
    actor, source, target, _ = await environment(db)
    proposed = snapshot(source, target, uuid4())
    proposed.elements.pop("t")
    references = await load_snapshot_references(db, [proposed])
    scope = await CardReadScope.load(db, actor)
    assert not snapshot_readable(proposed, references, scope)


async def test_gallery_classification_handles_combined_card_references_above_driver_limit(db):
    actor, source, _, _ = await environment(db)
    diagrams = []
    for start in range(1, 34001, 1000):
        diagram = await create_diagram(
            db,
            data={"xml": linked_xml(source.id, *(UUID(int=i) for i in range(start, start + 1000)))},
        )
        diagram.kind = "archimate"
        diagram.archimate_version = "3.2"
        diagrams.append(diagram)
    readable = await create_diagram(db, data={"xml": linked_xml(source.id)})
    readable.kind = "archimate"
    readable.archimate_version = "3.2"
    diagrams.append(readable)
    await db.flush()
    classified, references, _ = await classify_native_reads(db, actor, diagrams)
    assert set(classified) == {diagram.id for diagram in diagrams}
    assert classified[readable.id].full
    assert all(not classified[diagram.id].full for diagram in diagrams[:-1])
    assert references.card_ids == {source.id}


async def test_gallery_revalidation_handles_many_diagram_ids(db):
    actor, _, _, _ = await environment(db)
    diagrams = [
        Diagram(id=UUID(int=i), kind="archimate", data={"xml": ""}) for i in range(1, 32769)
    ]
    with pytest.raises(HTTPException) as exc:
        await classify_native_reads(db, actor, diagrams)
    assert (exc.value.status_code, exc.value.detail) == (409, "diagram_changed")


async def test_combined_relation_references_above_driver_limit_include_actual_ends(db):
    _, source, target, _ = await environment(db)
    relation = await create_relation(db, type_key="links", source_id=source.id, target_id=target.id)
    proposed = SimpleNamespace(
        card_ids=frozenset(),
        inventory_relation_ids=frozenset({UUID(int=i) for i in range(1, 32769)} | {relation.id}),
    )
    references = await load_snapshot_references(db, [proposed])
    assert set(references.relations) == {relation.id}
    assert references.card_ids == {source.id, target.id}


async def test_large_candidate_grant_lookup_preserves_restricted_scope(db):
    actor, source, _, hidden = await environment(db)
    scope = await CardReadScope.load(db, actor)
    candidates = {UUID(int=i) for i in range(1, 32769)} | {source.id, hidden.id}
    enriched = await scope.with_candidate_grants(db, candidates, mode="module")
    assert enriched.readable(source.id, source.type, subtype=source.subtype, mode="module")
    assert not enriched.readable(hidden.id, hidden.type, subtype=hidden.subtype, mode="module")


@pytest.mark.parametrize("lookup", ["readable_card_ids", "hidden_card_ids"])
async def test_large_linked_card_scope_lookup_for_restricted_reader(db, lookup):
    actor, source, _, hidden = await environment(db)
    scope = await CardReadScope.load(db, actor)
    candidates = {UUID(int=i) for i in range(1, 32769)} | {source.id, hidden.id}
    actual = await getattr(scope, lookup)(db, candidates, mode="module")
    assert actual == ({source.id} if lookup == "readable_card_ids" else {hidden.id})


async def test_classification_reauthenticates_after_parse_before_database_reads(db, monkeypatch):
    actor, _, _, _ = await environment(db)
    diagram = await create_diagram(db, data={"xml": linked_xml()})
    diagram.kind = "archimate"
    diagram.archimate_version = "3.2"
    await db.flush()

    async def revoked():
        raise HTTPException(401, "Revoked after parsing")

    async def forbidden_query(*args, **kwargs):
        raise AssertionError("Database read before reauthentication")

    monkeypatch.setattr(db, "scalars", forbidden_query)
    with pytest.raises(HTTPException) as exc:
        await classify_native_reads(db, actor, [diagram], after_parse=revoked)
    assert (exc.value.status_code, exc.value.detail) == (401, "Revoked after parsing")
