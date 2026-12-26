"""Migration 233 builds the survey reminder counts as the model declares them, adds the
pending flag to the holds, and takes both away again."""

from __future__ import annotations

import importlib.util
import uuid
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.models.automation_hold import AutomationHold
from app.models.automation_survey_reminder import AutomationSurveyReminder
from app.services.automations import repository as repo


def _migration():
    path = Path(__file__).parents[2] / "alembic/versions/233_automations_surveys.py"
    spec = importlib.util.spec_from_file_location("mig233", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _assert_matches_the_model(conn):
    table = AutomationSurveyReminder.__table__
    inspector = sa.inspect(conn)
    columns = {c["name"]: c for c in inspector.get_columns(table.name)}
    assert set(columns) == set(table.columns.keys())
    for name, column in columns.items():
        model = table.columns[name]
        assert column["nullable"] == model.nullable, name
        assert column["type"].compile(conn.dialect) == model.type.compile(conn.dialect), name
        assert (column["default"] is not None) == (model.server_default is not None), name
    assert columns["created_at"]["default"] == columns["updated_at"]["default"] == "now()"
    assert inspector.get_pk_constraint(table.name)["constrained_columns"] == [
        "survey_id",
        "user_id",
    ]
    assert {
        (fk["constrained_columns"][0], fk["referred_table"], fk["options"]["ondelete"])
        for fk in inspector.get_foreign_keys(table.name)
    } == {("survey_id", "surveys", "CASCADE"), ("user_id", "users", "CASCADE")}
    assert not inspector.get_indexes(table.name)


def _holds_columns(conn):
    return {c["name"]: c for c in sa.inspect(conn).get_columns(AutomationHold.__tablename__)}


def test_the_pending_flag_is_the_models():
    column = AutomationHold.__table__.columns["survey_pending"]
    assert (column.nullable, str(column.type), str(column.server_default.arg)) == (
        False,
        "BOOLEAN",
        "false",
    )


async def test_up_down_up(db):
    module = _migration()
    assert (module.down_revision, module.revision) == ("232", "233")
    rule = await repo.insert_rule(
        db,
        data={"name": "r", "description": "", "subject_type": "Application", "definition": {}},
        user_id=None,
    )
    subject = uuid.uuid4()
    await repo.record_hold(db, rule["id"], subject, fingerprint="f", episode="e", run_id=None)

    def cycle(conn):
        module.op = Operations(MigrationContext.configure(conn))
        name = AutomationSurveyReminder.__tablename__

        def gone():
            assert not sa.inspect(conn).has_table(name)
            assert "survey_pending" not in _holds_columns(conn)

        module.downgrade()
        gone()
        module.upgrade()
        _assert_matches_the_model(conn)
        column = _holds_columns(conn)["survey_pending"]
        assert (column["nullable"], str(column["type"]), column["default"]) == (
            False,
            "BOOLEAN",
            "false",
        )
        module.downgrade()
        gone()
        module.upgrade()

    await (await db.connection()).run_sync(cycle)
    # The hold that existed before the upgrade is not waiting for any survey.
    assert (await repo.get_hold(db, rule["id"], subject))["survey_pending"] is False
