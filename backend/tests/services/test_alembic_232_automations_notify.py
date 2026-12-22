"""Migration 232 builds the two notification tables as the models declare them, and
takes them away again."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.models.automation_notify_queue import AutomationNotifyQueue
from app.models.automation_notify_state import AutomationNotifyState

TABLES = (AutomationNotifyQueue.__table__, AutomationNotifyState.__table__)


def _migration():
    path = Path(__file__).parents[2] / "alembic/versions/232_automations_notify.py"
    spec = importlib.util.spec_from_file_location("mig232", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _assert_matches_the_model(conn, table):
    inspector = sa.inspect(conn)
    columns = {c["name"]: c for c in inspector.get_columns(table.name)}
    assert set(columns) == set(table.columns.keys())
    for name, column in columns.items():
        model = table.columns[name]
        assert column["nullable"] == model.nullable, name
        assert column["type"].compile(conn.dialect) == model.type.compile(conn.dialect), name
        assert (column["default"] is not None) == (model.server_default is not None), name
    assert columns["created_at"]["default"] == columns["updated_at"]["default"] == "now()"
    assert set(inspector.get_pk_constraint(table.name)["constrained_columns"]) == {
        c.name for c in table.primary_key.columns
    }
    assert {
        (fk["constrained_columns"][0], fk["referred_table"], fk["options"]["ondelete"])
        for fk in inspector.get_foreign_keys(table.name)
    } == {(fk.parent.name, fk.column.table.name, fk.ondelete) for fk in table.foreign_keys}
    assert {(i["name"], tuple(i["column_names"])) for i in inspector.get_indexes(table.name)} == {
        (i.name, tuple(c.name for c in i.columns)) for i in table.indexes
    }


async def test_up_down_up(db):
    module = _migration()
    assert (module.down_revision, module.revision) == ("231", "232")

    def cycle(conn):
        module.op = Operations(MigrationContext.configure(conn))
        module.downgrade()
        assert not any(sa.inspect(conn).has_table(t.name) for t in TABLES)
        module.upgrade()
        for table in TABLES:
            _assert_matches_the_model(conn, table)
        module.downgrade()
        assert not any(sa.inspect(conn).has_table(t.name) for t in TABLES)
        module.upgrade()

    await (await db.connection()).run_sync(cycle)
