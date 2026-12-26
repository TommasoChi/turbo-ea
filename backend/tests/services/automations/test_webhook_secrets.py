"""Named signing secrets: stored encrypted, limited, and never lost to a second writer."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.encryption import decrypt_value, is_encrypted
from app.models.app_settings import AppSettings
from app.services import general_settings
from app.services.automations import webhook_secrets

VALUE = "v" * 32


async def stored(db) -> dict:
    found = await general_settings.get_keys(db, [webhook_secrets.KEY])
    return found.get(webhook_secrets.KEY, {})


async def test_a_secret_is_stored_encrypted(db):
    assert await webhook_secrets.put(db, "ci", VALUE) is True
    token = (await stored(db))["ci"]
    assert is_encrypted(token) and VALUE not in token
    assert decrypt_value(token) == VALUE


async def test_replacing_says_it_is_not_new_and_stores_the_new_value(db):
    await webhook_secrets.put(db, "ci", VALUE)
    assert await webhook_secrets.put(db, "ci", "w" * 32) is False
    assert decrypt_value((await stored(db))["ci"]) == "w" * 32


async def test_names_are_sorted_and_delete_says_whether_it_knew_the_name(db):
    assert await webhook_secrets.names(db) == []
    for name in ("b", "a"):
        await webhook_secrets.put(db, name, VALUE)
    assert await webhook_secrets.names(db) == ["a", "b"]
    assert await webhook_secrets.delete(db, "a") is True
    assert await webhook_secrets.delete(db, "a") is False
    assert await webhook_secrets.names(db) == ["b"]


async def test_read_returns_the_value(db, rules_env):
    await webhook_secrets.put(db, "ci", VALUE)
    assert await webhook_secrets.read("ci") == VALUE
    assert await webhook_secrets.read("unknown") is None


async def test_a_secret_that_no_longer_decrypts_is_missing(db, rules_env):
    await general_settings.set_keys(db, {webhook_secrets.KEY: {"ci": "enc:not-a-token"}})
    assert await webhook_secrets.read("ci") is None


async def test_put_and_delete_never_commit(db, monkeypatch):
    commits: list[int] = []

    async def spy():
        commits.append(1)

    monkeypatch.setattr(db, "commit", spy)
    await webhook_secrets.put(db, "ci", VALUE)
    await webhook_secrets.delete(db, "ci")
    assert commits == []


@pytest.mark.parametrize("name", ["a", "0_-", "a" * 50])
@pytest.mark.parametrize("length", [16, 500])
async def test_the_limits_are_accepted(db, name, length):
    assert await webhook_secrets.put(db, name, "v" * length) is True


@pytest.mark.parametrize(
    ("name", "length", "path"),
    [
        ("A b", 32, "name"),
        ("-a", 32, "name"),
        ("", 32, "name"),
        ("a" * 51, 32, "name"),
        ("ci\n", 32, "name"),
        ("ci", 15, "value"),
        ("ci", 501, "value"),
    ],
)
async def test_a_bad_name_or_value_is_refused_and_not_stored(db, name, length, path):
    with pytest.raises(webhook_secrets.SecretRefusedError) as refused:
        await webhook_secrets.put(db, name, "v" * length)
    assert refused.value.problem.as_dict() == {
        "code": "webhook_secret_invalid",
        "path": path,
        "params": {"min": 16, "max": 500},
    }
    assert await stored(db) == {}


async def test_a_21st_secret_is_refused_but_one_of_the_20_may_be_replaced(db):
    for i in range(20):
        await webhook_secrets.put(db, f"s{i}", VALUE)
    with pytest.raises(webhook_secrets.SecretRefusedError) as refused:
        await webhook_secrets.put(db, "one-more", VALUE)
    assert refused.value.problem.as_dict() == {
        "code": "webhook_too_many_secrets",
        "path": "name",
        "params": {"max": 20},
    }
    assert await webhook_secrets.put(db, "s0", "w" * 32) is False


async def test_two_secrets_written_at_once_are_both_kept(test_engine):
    """Real sessions and real commits, so it removes what it wrote."""
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with sessions() as setup:
        existed = await setup.scalar(select(AppSettings.id).where(AppSettings.id == "default"))
        # The row is there beforehand: inserting it would serialise the writers by itself.
        await general_settings.set_keys(setup, {"currency": "EUR"})
        await setup.commit()
    try:
        async with sessions() as first, sessions() as second:
            await webhook_secrets.put(first, "one", VALUE)

            async def write_second() -> None:
                await webhook_secrets.put(second, "two", VALUE)
                await second.commit()

            waiting = asyncio.create_task(write_second())
            await asyncio.sleep(0.5)
            await first.commit()
            await asyncio.wait_for(waiting, 30)
        async with sessions() as check:
            assert await webhook_secrets.names(check) == ["one", "two"]
    finally:
        async with sessions() as cleanup:
            await general_settings.set_keys(cleanup, {webhook_secrets.KEY: None, "currency": None})
            if not existed:
                await cleanup.execute(delete(AppSettings).where(AppSettings.id == "default"))
            await cleanup.commit()
