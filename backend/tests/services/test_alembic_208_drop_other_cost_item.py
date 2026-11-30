"""Migration 208 removes the cost item type ``other`` unless a card records an amount on it."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import select

from app.models.card_cost import CardCost
from app.models.cost_item_type import CostItemType
from tests.conftest import create_card


def _migration():
    path = Path(__file__).resolve().parents[2] / "alembic/versions/208_drop_other_cost_item.py"
    spec = importlib.util.spec_from_file_location("drop_other_208", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def _run(db, step: str) -> None:
    migration = _migration()
    connection = await db.connection()

    def go(sync_connection):
        original = migration.op
        migration.op = Operations(MigrationContext.configure(sync_connection))
        try:
            getattr(migration, step)()
        finally:
            migration.op = original

    await connection.run_sync(go)
    db.expire_all()


async def _keys(db) -> list[str]:
    rows = await db.scalars(select(CostItemType.key).order_by(CostItemType.sort_order))
    return list(rows)


async def _seed(db) -> None:
    for order, key in enumerate(["licences", "other", "support"]):
        db.add(CostItemType(key=key, label=key.title(), sort_order=order))
    await db.flush()


def test_revision_chain():
    migration = _migration()
    assert (migration.revision, migration.down_revision) == ("208", "207")


async def test_unused_other_is_deleted_and_the_rest_kept(db):
    await _seed(db)
    await _run(db, "upgrade")
    assert await _keys(db) == ["licences", "support"]


async def test_used_other_is_kept(db):
    await _seed(db)
    card = await create_card(db)
    db.add(CardCost(card_id=card.id, fiscal_year=2026, items={"other": {"amount": 5}}))
    await db.flush()
    await _run(db, "upgrade")
    assert await _keys(db) == ["licences", "other", "support"]


async def test_other_unused_by_a_row_that_names_other_keys_is_deleted(db):
    await _seed(db)
    card = await create_card(db)
    db.add(CardCost(card_id=card.id, fiscal_year=2026, items={"licences": {"amount": 5}}))
    await db.flush()
    await _run(db, "upgrade")
    assert await _keys(db) == ["licences", "support"]


async def test_downgrade_restores_other_once_at_the_end(db):
    await _seed(db)
    await _run(db, "upgrade")
    await _run(db, "downgrade")
    await _run(db, "downgrade")
    rows = (await db.scalars(select(CostItemType).order_by(CostItemType.sort_order))).all()
    assert [(r.key, r.sort_order) for r in rows] == [("licences", 0), ("support", 2), ("other", 3)]
    other = rows[-1]
    assert (other.label, other.archived, other.translations) == ("Other costs", False, {})


async def test_downgrade_on_an_empty_catalogue_starts_at_zero(db):
    await _run(db, "downgrade")
    rows = (await db.scalars(select(CostItemType))).all()
    assert [(r.key, r.sort_order) for r in rows] == [("other", 0)]
