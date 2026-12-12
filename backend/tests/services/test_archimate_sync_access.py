"""Complete-reference authorization includes undrawn and actual inventory ends."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.services.archimate.sync_access import (
    authorize_snapshot,
    load_snapshot_references,
    snapshot_readable,
)
from app.services.card_read_scope import CardReadScope
from tests.conftest import (
    create_card,
    create_card_type,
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


async def test_actual_inventory_endpoint_is_authorized_even_with_readable_drawn_ends(db):
    actor, source, target, hidden = await environment(db)
    relation = await create_relation(db, type_key="links", source_id=source.id, target_id=hidden.id)
    proposed = snapshot(source, target, relation.id)
    with pytest.raises(HTTPException) as exc:
        await authorize_snapshot(db, actor, proposed)
    assert exc.value.status_code == 404
    assert exc.value.detail == "Diagram not found"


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
