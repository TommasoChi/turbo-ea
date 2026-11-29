"""Root management revalidates locked rows and never owns its caller's transaction."""

from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy import select, update

from app.models.card import Card
from app.models.event import Event
from app.services.card_read_scope import CardReadScope
from tests.conftest import create_card, create_card_type, create_role, create_user


@pytest.fixture
async def root_management(db):
    await create_role(db, key="admin", permissions={"*": True})
    admin = await create_user(db)
    await create_card_type(db, key="Organization", has_hierarchy=True)
    source = await create_card(db, card_type="Organization", name="Source")
    target = await create_card(db, card_type="Organization", name="Target")
    source.organization_cone_state = "connected"
    target.organization_cone_state = "unconfirmed_root"
    await db.flush()
    return admin, source, target


@pytest.mark.parametrize("changed", ["parent", "state", "status", "type"])
async def test_replacement_reloads_persisted_target_before_revoking_source(
    db, root_management, changed
):
    from app.schemas.organization_cone_settings import OrganizationConeRootUpdate
    from app.services.organization_cone_settings import update_root

    admin, source, target = root_management
    await create_card_type(db, key="Application")
    values = {
        "parent": {"parent_id": source.id},
        "state": {"organization_cone_state": "orphaned"},
        "status": {"status": "ARCHIVED"},
        "type": {"type": "Application"},
    }[changed]
    await db.execute(
        update(Card)
        .where(Card.id == target.id)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    assert target.parent_id is None
    assert target.organization_cone_state == "unconfirmed_root"
    assert target.status == "ACTIVE"
    assert target.type == "Organization"
    with pytest.raises(HTTPException) as exc:
        await update_root(
            db,
            admin,
            source.id,
            OrganizationConeRootUpdate(confirmed=False, replacement_root_id=target.id),
        )
    assert exc.value.status_code == 400
    await db.refresh(source)
    assert source.organization_cone_state == "connected"
    assert list((await db.scalars(select(Event))).all()) == []


async def test_replacement_reloads_stale_source_and_returns_conflict(db, root_management):
    from app.schemas.organization_cone_settings import OrganizationConeRootUpdate
    from app.services.organization_cone_settings import update_root

    admin, source, target = root_management
    await db.execute(
        update(Card)
        .where(Card.id == source.id)
        .values(organization_cone_state="unconfirmed_root")
        .execution_options(synchronize_session=False)
    )
    assert source.organization_cone_state == "connected"
    with pytest.raises(HTTPException) as exc:
        await update_root(
            db,
            admin,
            source.id,
            OrganizationConeRootUpdate(confirmed=False, replacement_root_id=target.id),
        )
    assert exc.value.status_code == 409
    await db.refresh(target)
    assert target.organization_cone_state == "unconfirmed_root"
    assert list((await db.scalars(select(Event))).all()) == []


async def test_hidden_replacement_is_404_without_revoking_visible_source(
    db, root_management, monkeypatch
):
    from app.schemas.organization_cone_settings import OrganizationConeRootUpdate
    from app.services.organization_cone_settings import update_root

    admin, source, target = root_management
    modes = []

    def only_source(self, model, *, mode):
        modes.append(mode)
        return (model.id == source.id,)

    monkeypatch.setattr(CardReadScope, "where", only_source)
    with pytest.raises(HTTPException) as exc:
        await update_root(
            db,
            admin,
            source.id,
            OrganizationConeRootUpdate(confirmed=False, replacement_root_id=target.id),
        )
    assert exc.value.status_code == 404
    assert modes and set(modes) == {"module"}
    await db.refresh(source)
    assert source.organization_cone_state == "connected"
    assert list((await db.scalars(select(Event))).all()) == []


async def test_root_service_preserves_callers_transaction_and_sets_actor(
    db, root_management, monkeypatch
):
    from app.schemas.organization_cone_settings import OrganizationConeRootUpdate
    from app.services.organization_cone_settings import update_root

    admin, source, target = root_management
    commit = AsyncMock()
    rollback = AsyncMock()
    monkeypatch.setattr(db, "commit", commit)
    monkeypatch.setattr(db, "rollback", rollback)
    await update_root(
        db,
        admin,
        source.id,
        OrganizationConeRootUpdate(confirmed=False, replacement_root_id=target.id),
    )
    await db.flush()
    assert source.updated_by == target.updated_by == admin.id
    assert source.organization_cone_state == "unconfirmed_root"
    assert target.organization_cone_state == "connected"
    assert {event.card_id for event in (await db.scalars(select(Event))).all()} == {
        source.id,
        target.id,
    }
    commit.assert_not_awaited()
    rollback.assert_not_awaited()
