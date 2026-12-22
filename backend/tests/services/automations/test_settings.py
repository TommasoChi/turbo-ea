"""The rules engine settings: a write handed a session is part of the caller's transaction."""

from __future__ import annotations

import pytest

from app.services import general_settings
from app.services.automations import settings as automation_settings


async def test_save_with_a_session_stores_in_it_and_never_commits_it(db, monkeypatch):
    commits: list[int] = []
    real_commit = db.commit

    async def spy():
        commits.append(1)
        await real_commit()

    monkeypatch.setattr(db, "commit", spy)
    saved = await automation_settings.save({"max_cards_per_scan": 300}, db=db)
    assert saved.max_cards_per_scan == 300
    assert commits == []
    stored = await general_settings.get_keys(db, ["automations.max_cards_per_scan"])
    assert stored["automations.max_cards_per_scan"] == 300


async def test_save_with_a_session_still_refuses_an_unknown_name(db):
    with pytest.raises(ValueError):
        await automation_settings.save({"nope": 1}, db=db)


async def test_the_grouping_window_defaults_to_15_minutes(db):
    assert (await automation_settings.load(db)).notify_window_minutes == 15


@pytest.mark.parametrize(("given", "kept"), [(-1, 0), (0, 0), (1440, 1440), (5000, 1440)])
async def test_the_grouping_window_is_clamped(db, given, kept):
    saved = await automation_settings.save({"notify_window_minutes": given}, db=db)
    assert saved.notify_window_minutes == kept
    stored = await general_settings.get_keys(db, ["automations.notify_window_minutes"])
    assert stored["automations.notify_window_minutes"] == kept
    assert (await automation_settings.load(db)).notify_window_minutes == kept
