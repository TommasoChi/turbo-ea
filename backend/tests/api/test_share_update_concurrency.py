"""A PATCH that races an unshare must not leave a share row on a private item.

Two real sessions with committed writes: the savepoint fixture cannot show this.
"""

import asyncio

import pytest
from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.v1.bookmarks import update_bookmark
from app.api.v1.saved_reports import update_saved_report
from app.models.base import Base
from app.models.bookmark import Bookmark, bookmark_shares
from app.models.saved_report import SavedReport, saved_report_shares
from app.models.user import User
from app.schemas.common import BookmarkUpdate, SavedReportUpdate
from tests.conftest import create_role, create_user
from tests.services.legacy_archimate_schema import isolated_schema


@pytest.mark.parametrize("kind", ["saved_report", "bookmark"])
async def test_patch_waits_for_a_concurrent_unshare(test_engine, kind):
    model, shares, item_column = (
        (SavedReport, saved_report_shares, "saved_report_id")
        if kind == "saved_report"
        else (Bookmark, bookmark_shares, "bookmark_id")
    )
    async with isolated_schema(test_engine) as engine:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory.begin() as db:
            await create_role(db, key="admin", permissions={"*": True})
            owner = await create_user(db, email="owner@race.test", role="admin")
            kept = await create_user(db, email="kept@race.test", role="admin")
            added = await create_user(db, email="added@race.test", role="admin")
            row = (
                SavedReport(owner_id=owner.id, name="r", report_type="cost", config={})
                if model is SavedReport
                else Bookmark(user_id=owner.id, name="b")
            )
            row.visibility = "shared"
            db.add(row)
            await db.flush()
            await db.execute(shares.insert().values({item_column: row.id, "user_id": kept.id}))

        async with factory() as first, factory() as second:
            owner = await second.get(User, owner.id)
            locked = await first.scalar(select(model).where(model.id == row.id).with_for_update())
            locked.visibility = "private"
            await first.execute(shares.delete())
            await first.flush()

            # ``kept`` stays in the list so the unlocked code only inserts ``added``.
            recipients = [str(kept.id), str(added.id)]
            if model is SavedReport:
                call = update_saved_report(
                    str(row.id), SavedReportUpdate(shared_with=recipients), second, owner
                )
            else:
                request = Request(
                    {
                        "type": "http",
                        "method": "PATCH",
                        "path": "/api/v1/bookmarks",
                        "scheme": "http",
                        "server": ("test", 80),
                        "query_string": b"",
                        "headers": [],
                    }
                )
                body = BookmarkUpdate(shared_with=[{"user_id": uid} for uid in recipients])
                call = update_bookmark(str(row.id), body, request, second, owner)
            pending = asyncio.create_task(call)
            try:
                with pytest.raises(TimeoutError):
                    await asyncio.wait_for(asyncio.shield(pending), 0.5)
                await first.commit()
                result = await asyncio.wait_for(pending, 5)
            finally:
                if not pending.done():
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)

        assert result["visibility"] == "private"
        async with factory() as db:
            assert (await db.execute(select(shares))).all() == []
