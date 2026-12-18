"""Migration 226: the three Automations tables match their models.

No DB: the migration module is loaded off disk and its ``op`` calls recorded.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa

from app.core.permissions import (
    ADMIN_PERMISSIONS,
    ALL_APP_PERMISSION_KEYS,
    BPM_ADMIN_PERMISSIONS,
    MEMBER_PERMISSIONS,
    VIEWER_PERMISSIONS,
)
from app.models.automation_hold import AutomationHold
from app.models.automation_rule import AutomationRule
from app.models.automation_run import AutomationRun

_MIG_PATH = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "226_automations_core.py"
_spec = importlib.util.spec_from_file_location("mig226", _MIG_PATH)
mig = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(mig)

MODELS = {
    "automations_rules": AutomationRule,
    "automations_runs": AutomationRun,
    "automations_holds": AutomationHold,
}


@pytest.fixture
def recorded(monkeypatch):
    tables: dict[str, list] = {}
    indexes: list[tuple[str, str, tuple[str, ...]]] = []
    dropped: list[str] = []
    monkeypatch.setattr(
        mig.op, "create_table", lambda name, *items, **kw: tables.update({name: list(items)})
    )
    monkeypatch.setattr(
        mig.op,
        "create_index",
        lambda name, table, cols, **kw: indexes.append((name, table, tuple(cols))),
    )
    monkeypatch.setattr(mig.op, "drop_table", dropped.append)
    return tables, indexes, dropped


def test_revision_chain():
    assert (mig.revision, mig.down_revision) == ("226", "225")


def test_upgrade_creates_the_three_tables(recorded):
    tables, _, _ = recorded
    mig.upgrade()
    assert set(tables) == set(MODELS)


def test_columns_match_the_models(recorded):
    tables, _, _ = recorded
    mig.upgrade()
    for name, model in MODELS.items():
        cols = {i.name for i in tables[name] if isinstance(i, sa.Column)}
        assert cols == {c.name for c in model.__table__.columns}, name


def test_timestamps_carry_a_server_default(recorded):
    tables, _, _ = recorded
    mig.upgrade()
    for name in ("automations_rules",):
        stamps = [i for i in tables[name] if isinstance(i, sa.Column) and i.name.endswith("_at")]
        assert {c.name for c in stamps} >= {"created_at", "updated_at"}
        assert all(c.server_default is not None for c in stamps if c.name != "last_run_at")


def test_indexes(recorded):
    _, indexes, _ = recorded
    mig.upgrade()
    assert {(t, c) for _, t, c in indexes} == {
        ("automations_runs", ("rule_id", "started_at")),
        ("automations_runs", ("subject_id", "started_at")),
        ("automations_holds", ("subject_id",)),
    }
    model_cols = {
        (idx.table.name, tuple(c.name for c in idx.columns))
        for m in MODELS.values()
        for idx in m.__table__.indexes
    }
    assert {(t, c) for _, t, c in indexes} == model_cols


def test_downgrade_drops_children_before_the_rules(recorded):
    _, _, dropped = recorded
    mig.downgrade()
    assert dropped == ["automations_holds", "automations_runs", "automations_rules"]


def test_only_admin_holds_the_automations_keys():
    keys = {"automations.view", "automations.manage", "automations.grant_roles"}
    assert keys <= ALL_APP_PERMISSION_KEYS
    assert ADMIN_PERMISSIONS == {"*": True}
    for perms in (BPM_ADMIN_PERMISSIONS, MEMBER_PERMISSIONS, VIEWER_PERMISSIONS):
        assert not any(perms.get(k) for k in keys)
