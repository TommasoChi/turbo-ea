"""Root review validates the locked database row, not an earlier ORM snapshot."""

import pytest
from fastapi import HTTPException
from sqlalchemy import select, update

from app.models.card import Card
from app.models.event import Event
from app.services.card_write_service import WriteActor, update_card
from tests.conftest import create_card, create_card_type, create_user


@pytest.mark.parametrize("changed", ["parent", "state", "status", "type"])
async def test_confirmation_reloads_persisted_root_before_changing_state(db, changed):
    await create_card_type(db, key="Organization", has_hierarchy=True)
    await create_card_type(db, key="Application")
    admin = await create_user(db)
    parent = await create_card(db, card_type="Organization", name="Parent")
    root = await create_card(db, card_type="Organization", name="Stale candidate")
    root.organization_cone_state = "unconfirmed_root"
    await db.flush()
    changed_values = {
        "parent": {"parent_id": parent.id},
        "state": {"organization_cone_state": "orphaned"},
        "status": {"status": "ARCHIVED"},
        "type": {"type": "Application"},
    }[changed]
    await db.execute(
        update(Card)
        .where(Card.id == root.id)
        .values(**changed_values)
        .execution_options(synchronize_session=False)
    )
    assert root.organization_cone_state == "unconfirmed_root"
    assert root.parent_id is None
    assert root.status == "ACTIVE"
    assert root.type == "Organization"
    with pytest.raises(HTTPException) as exc:
        await update_card(
            db, WriteActor.from_user(admin), root, {"confirm_organization_root": True}
        )
    assert exc.value.status_code == 400
    await db.refresh(root)
    assert root.organization_cone_state == (
        "orphaned" if changed == "state" else "unconfirmed_root"
    )
    assert list((await db.scalars(select(Event).where(Event.card_id == root.id))).all()) == []
