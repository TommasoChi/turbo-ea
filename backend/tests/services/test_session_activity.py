"""The rule that moves ``users.last_login`` while a session is used (#1537)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy import select

from app.models.user import User
from app.services.session_activity import TOUCH_INTERVAL, is_due, touch_last_login
from tests.conftest import create_user

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


def test_the_interval_is_five_minutes():
    assert TOUCH_INTERVAL == timedelta(minutes=5)


class TestIsDue:
    def test_never_set_is_due(self):
        assert is_due(None, NOW) is True

    def test_exactly_one_interval_old_is_due(self):
        assert is_due(NOW - TOUCH_INTERVAL, NOW) is True

    def test_one_microsecond_younger_is_not_due(self):
        assert is_due(NOW - TOUCH_INTERVAL + timedelta(microseconds=1), NOW) is False

    def test_just_now_is_not_due(self):
        assert is_due(NOW, NOW) is False

    def test_a_value_in_the_future_is_not_due(self):
        assert is_due(NOW + timedelta(hours=1), NOW) is False

    def test_days_old_is_due(self):
        assert is_due(NOW - timedelta(days=3), NOW) is True


class TestTouchLastLogin:
    async def test_a_stale_value_is_replaced_by_now(self, db):
        stale = datetime.now(UTC) - timedelta(days=3)
        user = await create_user(db)
        user.last_login = stale
        await db.flush()
        before = datetime.now(UTC)

        assert await touch_last_login(db, user, {"sub": "u"}) is True

        after = datetime.now(UTC)
        assert before <= user.last_login <= after
        assert user.last_login.tzinfo is not None

    async def test_never_set_is_set(self, db):
        user = await create_user(db)
        before = datetime.now(UTC)

        assert await touch_last_login(db, user, {"sub": "u"}) is True

        assert user.last_login is not None
        assert user.last_login >= before
        assert not db.is_modified(user)
        assert await db.scalar(select(User.last_login).where(User.id == user.id)) == user.last_login

    async def test_a_fresh_value_is_left_alone(self):
        fresh = datetime.now(UTC) - timedelta(minutes=1)
        user = SimpleNamespace(last_login=fresh)

        assert await touch_last_login(None, user, {"sub": "u"}) is False

        assert user.last_login == fresh

    async def test_an_mcp_connection_token_writes_nothing_even_when_due(self):
        stale = datetime.now(UTC) - timedelta(days=3)
        user = SimpleNamespace(last_login=stale)

        assert await touch_last_login(None, user, {"sub": "u", "msid": "s"}) is False

        assert user.last_login == stale

    async def test_an_mcp_connection_token_leaves_a_never_set_value_unset(self):
        user = SimpleNamespace(last_login=None)

        assert await touch_last_login(None, user, {"msid": "s"}) is False

        assert user.last_login is None

    async def test_the_session_is_neither_committed_nor_rolled_back(self, db, monkeypatch):
        user = await create_user(db)
        monkeypatch.setattr(db, "commit", AsyncMock())
        monkeypatch.setattr(db, "rollback", AsyncMock())
        assert await touch_last_login(db, user, {}) is True
        db.commit.assert_not_awaited()
        db.rollback.assert_not_awaited()

    async def test_exact_boundary_only_updates_the_authenticated_account(self, db, monkeypatch):
        from app.services import session_activity

        class Frozen(datetime):
            @classmethod
            def now(cls, tz=None):
                return NOW

        monkeypatch.setattr(session_activity, "datetime", Frozen)
        user = await create_user(db)
        other = await create_user(db)
        user.last_login = NOW - TOUCH_INTERVAL
        await db.flush()
        assert await touch_last_login(db, user, {}) is True
        assert await db.scalar(select(User.last_login).where(User.id == user.id)) == NOW
        assert await db.scalar(select(User.last_login).where(User.id == other.id)) is None
