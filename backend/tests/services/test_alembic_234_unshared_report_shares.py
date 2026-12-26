"""Migration 234 deletes the shares of reports that are no longer shared."""

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import insert, select

from app.models.saved_report import SavedReport, saved_report_shares
from tests.conftest import create_user


def _migration():
    path = Path(__file__).parents[2] / "alembic/versions/234_drop_unshared_report_shares.py"
    spec = importlib.util.spec_from_file_location("migration_234", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def test_only_the_shares_of_shared_reports_survive(db):
    module = _migration()
    assert (module.down_revision, module.revision) == ("233", "234")
    owner = await create_user(db, email="owner@test.com", role="member")
    member = await create_user(db, email="member@test.com", role="member")
    reports = {
        visibility: SavedReport(
            owner_id=owner.id, name=visibility, report_type="matrix", visibility=visibility
        )
        for visibility in ("shared", "private", "public")
    }
    db.add_all(reports.values())
    await db.flush()
    await db.execute(
        insert(saved_report_shares),
        [{"saved_report_id": r.id, "user_id": member.id} for r in reports.values()],
    )

    def run(conn):
        module.op = Operations(MigrationContext.configure(conn))
        module.upgrade()

    await (await db.connection()).run_sync(run)

    rows = await db.execute(select(saved_report_shares.c.saved_report_id))
    assert rows.scalars().all() == [reports["shared"].id]
