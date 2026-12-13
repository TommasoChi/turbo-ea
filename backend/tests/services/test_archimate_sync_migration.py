"""Exercise receipt constraints and upgrade/downgrade on disposable test data."""

import importlib
import importlib.util
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.exc import IntegrityError

from tests.conftest import create_diagram, create_user


def migration():
    path = (
        Path(__file__).resolve().parents[2] / "alembic/versions/224_archimate_sync_submissions.py"
    )
    spec = importlib.util.spec_from_file_location("sync_migration_224", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("populated", [False, True])
async def test_upgrade_backfills_false_and_downgrade_removes_local_authority(db, populated):
    revision = migration()
    user = await create_user(db)
    diagram = await create_diagram(db, user_id=user.id) if populated else None
    await db.flush()
    connection = await db.connection()

    def cycle(sync_connection):
        with Operations.context(MigrationContext.configure(sync_connection)):
            revision.downgrade()
            revision.upgrade()
        columns = {c["name"]: c for c in sa.inspect(sync_connection).get_columns("diagrams")}
        assert columns["archimate_sync_enabled"]["nullable"] is False
        if diagram:
            diagrams = sa.table("diagrams", sa.column("id"), sa.column("archimate_sync_enabled"))
            assert (
                sync_connection.scalar(
                    sa.select(diagrams.c.archimate_sync_enabled).where(diagrams.c.id == diagram.id)
                )
                is False
            )
        receipts = sa.inspect(sync_connection).get_foreign_keys("archimate_sync_submissions")
        for name in ("actor_id", "effective_actor_id", "diagram_id"):
            fk = next(f for f in receipts if f["constrained_columns"] == [name])
            assert fk["options"]["ondelete"] == "CASCADE"
        timestamp = next(
            c
            for c in sa.inspect(sync_connection).get_columns("archimate_sync_submissions")
            if c["name"] == "created_at"
        )
        assert "now()" in timestamp["default"]

    await connection.run_sync(cycle)


async def test_receipt_identity_role_timestamp_uniqueness_and_diagram_cascade(db):
    model = importlib.import_module("app.models.archimate_sync_submission").ArchimateSyncSubmission
    actor = await create_user(db)
    effective = await create_user(db)
    diagram = await create_diagram(db, user_id=actor.id)
    submission = uuid.uuid4()
    values = dict(
        actor_id=actor.id,
        effective_actor_id=effective.id,
        effective_role_key="member",
        diagram_id=diagram.id,
        submission_uuid=submission,
        request_fingerprint="a" * 64,
        result_digest="b" * 64,
        operation_results=[],
        mutation_batch_id=None,
    )
    row = model(**values)
    db.add(row)
    await db.flush()
    assert row.created_at is not None
    assert row.effective_role_key == "member"
    with pytest.raises(IntegrityError):
        async with db.begin_nested():
            db.add(model(**values))
            await db.flush()
    other = await create_diagram(db, user_id=actor.id)
    db.add(model(**(values | {"diagram_id": other.id})))
    await db.flush()
    await db.delete(diagram)
    await db.flush()
    assert (
        await db.scalar(
            sa.select(sa.func.count()).select_from(model).where(model.diagram_id == diagram.id)
        )
        == 0
    )
