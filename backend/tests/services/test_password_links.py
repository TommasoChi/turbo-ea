"""Account and token eligibility at the time a setup link is redeemed."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest

from app.services import password_links
from tests.conftest import create_user


@pytest.mark.parametrize("blocked", ["inactive", "expired"])
async def test_setup_token_cannot_grant_access_to_a_blocked_account(db, blocked):
    user = await create_user(db)
    if blocked == "inactive":
        user.is_active = False
    else:
        user.access_expires_at = datetime.now(UTC) - timedelta(minutes=1)
    token = password_links.rotate_setup_token(user)
    await db.flush()

    assert await password_links.setup_account(db, token) is None
    assert await password_links.setup_account(db, token, redeem=True) is None


async def test_setup_token_can_expire_while_waiting_for_the_row_lock(db, monkeypatch):
    user = await create_user(db)
    token = password_links.rotate_setup_token(user)
    await db.flush()
    monkeypatch.setattr(password_links, "setup_token_is_current", Mock(side_effect=[True, False]))

    assert await password_links.setup_account(db, token, redeem=True) is None
