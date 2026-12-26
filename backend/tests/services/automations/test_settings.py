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


async def test_no_host_is_allowed_by_default(db):
    assert (await automation_settings.load(db)).webhook_allow_hosts == ()


async def test_hosts_are_stored_as_a_normalised_list(db):
    saved = await automation_settings.save(
        {"webhook_allow_hosts": ["B.example.", "a.example", "b.example"]}, db=db
    )
    assert saved.webhook_allow_hosts == ("b.example", "a.example")
    stored = await general_settings.get_keys(db, ["automations.webhook_allow_hosts"])
    assert stored["automations.webhook_allow_hosts"] == ["b.example", "a.example"]
    emptied = await automation_settings.save({"webhook_allow_hosts": []}, db=db)
    assert emptied.webhook_allow_hosts == ()


async def test_save_refuses_a_bad_host_and_keeps_the_list(db):
    await automation_settings.save({"webhook_allow_hosts": ["a.example"]}, db=db)
    with pytest.raises(ValueError):
        await automation_settings.save({"webhook_allow_hosts": ["10.0.0.1"]}, db=db)
    assert (await automation_settings.load(db)).webhook_allow_hosts == ("a.example",)


def test_clean_hosts_names_every_bad_host_by_its_index():
    hosts, problems = automation_settings.clean_hosts(["A.example", "10.0.0.1", "a.example", "x:1"])
    assert hosts == ["a.example"]
    assert [p.as_dict() for p in problems] == [
        {"code": "webhook_host_invalid", "path": f"webhook_allow_hosts[{i}]", "params": {}}
        for i in (1, 3)
    ]


def test_clean_hosts_allows_50_different_hosts_and_no_more():
    fifty = [f"h{i}.example" for i in range(50)]
    assert automation_settings.clean_hosts(fifty + ["h0.example"]) == (fifty, [])
    _, problems = automation_settings.clean_hosts(fifty + ["one-more.example"])
    assert [p.as_dict() for p in problems] == [
        {"code": "webhook_too_many_hosts", "path": "webhook_allow_hosts", "params": {"max": 50}}
    ]
