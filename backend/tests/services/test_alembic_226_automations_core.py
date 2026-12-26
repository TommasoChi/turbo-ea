"""Migration 226 builds the three Automations tables exactly as the models declare them.

An upgraded install must get the same columns, types, nullability, keys and defaults a
fresh ``create_all`` does. No DB: read off the models and the migration module.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from app.models.automation_hold import AutomationHold
from app.models.automation_rule import AutomationRule
from app.models.automation_run import AutomationRun

_MIG_PATH = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "226_automations_core.py"
_spec = importlib.util.spec_from_file_location("mig226", _MIG_PATH)
mig = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(mig)
SOURCE = _MIG_PATH.read_text()

MODELS = {
    "automations_rules": AutomationRule.__table__,
    "automations_runs": AutomationRun.__table__,
    "automations_holds": AutomationHold.__table__,
}
# Added by a later migration, whose own test compares them with the model.
ADDED_LATER = {("automations_holds", "survey_pending")}


def test_revision_chain():
    assert (mig.revision, mig.down_revision) == ("226", "225")


def test_the_migration_imports_no_app_code():
    assert "from app" not in SOURCE
    assert "import app" not in SOURCE


@pytest.fixture
def upgraded(monkeypatch) -> tuple[dict[str, dict[str, sa.Column]], list[tuple]]:
    tables: dict[str, dict[str, sa.Column]] = {}
    indexes: list[tuple] = []
    monkeypatch.setattr(
        mig.op,
        "create_table",
        lambda name, *cols, **kw: tables.update(
            {name: {c.name: c for c in cols if isinstance(c, sa.Column)}}
        ),
    )
    monkeypatch.setattr(
        mig.op,
        "create_index",
        lambda name, table, cols, **kw: indexes.append((name, table, tuple(cols), kw)),
    )
    mig.upgrade()
    return tables, indexes


def test_upgrade_creates_the_three_tables(upgraded):
    tables, _ = upgraded
    assert set(tables) == set(MODELS)


@pytest.mark.parametrize("table", sorted(MODELS))
def test_the_columns_are_the_models(upgraded, table):
    created = upgraded[0][table]
    model = MODELS[table]
    assert set(created) == {n for n in model.columns.keys() if (table, n) not in ADDED_LATER}
    for name, column in created.items():
        model_column = model.columns[name]
        assert type(column.type) is type(model_column.type), name
        assert column.nullable == model_column.nullable, name
        assert column.primary_key == model_column.primary_key, name
        assert getattr(column.type, "length", None) == getattr(model_column.type, "length", None), (
            name
        )
        assert getattr(column.type, "timezone", None) == getattr(
            model_column.type, "timezone", None
        ), name


def test_foreign_keys_are_the_models_and_only_those(upgraded):
    tables, _ = upgraded
    expected = {
        ("automations_rules", "created_by"): ("users.id", "SET NULL"),
        ("automations_rules", "updated_by"): ("users.id", "SET NULL"),
        ("automations_runs", "rule_id"): ("automations_rules.id", "CASCADE"),
        ("automations_holds", "rule_id"): ("automations_rules.id", "CASCADE"),
    }
    found = {
        (table, name): (fk.target_fullname, fk.ondelete)
        for table, cols in tables.items()
        for name, col in cols.items()
        for fk in col.foreign_keys
    }
    assert found == expected
    assert {
        (table.name, col.name): (fk.target_fullname, fk.ondelete)
        for table in MODELS.values()
        for col in table.columns
        for fk in col.foreign_keys
    } == expected
    # Batches are deleted after 15 days, so batch_id (and the plain ids) carry no FK.
    for table, name in (
        ("automations_runs", "batch_id"),
        ("automations_runs", "execution_id"),
        ("automations_runs", "subject_id"),
        ("automations_holds", "subject_id"),
        ("automations_holds", "run_id"),
    ):
        assert not tables[table][name].foreign_keys, (table, name)


def test_primary_keys(upgraded):
    tables, _ = upgraded
    for table, cols in tables.items():
        keys = {name for name, col in cols.items() if col.primary_key}
        assert keys == {c.name for c in MODELS[table].primary_key.columns}, table
    assert {n for n, c in tables["automations_holds"].items() if c.primary_key} == {
        "rule_id",
        "subject_id",
    }
    for table in ("automations_rules", "automations_runs"):
        assert isinstance(tables[table]["id"].type, postgresql.UUID)


def test_server_defaults(upgraded):
    tables, _ = upgraded
    defaulted = {
        (table, name)
        for table, cols in tables.items()
        for name, col in cols.items()
        if col.server_default is not None
    }
    assert defaulted == {
        ("automations_rules", "enabled"),
        ("automations_rules", "created_at"),
        ("automations_rules", "updated_at"),
        ("automations_runs", "summary"),
        ("automations_runs", "started_at"),
        ("automations_holds", "fired_at"),
    }
    assert (
        defaulted
        == {
            (table, col.name)
            for table, model in MODELS.items()
            for col in model.columns
            if col.server_default is not None
        }
        - ADDED_LATER
    )
    for table, name in defaulted:
        assert str(tables[table][name].server_default.arg) == str(
            MODELS[table].columns[name].server_default.arg
        ), (table, name)
    assert str(tables["automations_runs"]["summary"].server_default.arg) == "{}"
    assert str(tables["automations_rules"]["enabled"].server_default.arg) == "false"
    for table, name in defaulted & {
        ("automations_rules", "created_at"),
        ("automations_rules", "updated_at"),
        ("automations_runs", "started_at"),
        ("automations_holds", "fired_at"),
    }:
        assert isinstance(tables[table][name].server_default.arg, sa.sql.functions.now), name
        assert isinstance(MODELS[table].columns[name].server_default.arg, sa.sql.functions.now)
    for table, name in (("automations_rules", "enabled"), ("automations_runs", "summary")):
        assert MODELS[table].columns[name].server_default is not None, name


def test_the_indexes_are_the_models(upgraded):
    _, indexes = upgraded
    assert all(kw == {} for *_, kw in indexes)
    migrated = {(name, table, cols) for name, table, cols, _ in indexes}
    assert migrated == {
        ("ix_automations_runs_rule_started", "automations_runs", ("rule_id", "started_at")),
        ("ix_automations_runs_subject_started", "automations_runs", ("subject_id", "started_at")),
        ("ix_automations_holds_subject_id", "automations_holds", ("subject_id",)),
    }
    assert migrated == {
        (ix.name, table, tuple(c.name for c in ix.columns))
        for table, model in MODELS.items()
        for ix in model.indexes
    }


def test_downgrade_drops_children_before_the_rules(monkeypatch):
    dropped: list[str] = []
    monkeypatch.setattr(mig.op, "drop_table", dropped.append)
    mig.downgrade()
    assert dropped == ["automations_holds", "automations_runs", "automations_rules"]
