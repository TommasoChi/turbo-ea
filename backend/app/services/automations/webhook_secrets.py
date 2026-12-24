"""The named signing secrets of webhooks, stored encrypted under one settings key.

They are deliberately no field of ``AutomationSettings``, so no settings payload can carry them.
"""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import decrypt_value, encrypt_value
from app.database import async_session
from app.models.app_settings import AppSettings
from app.services import general_settings
from app.services.automations import model

KEY = "automations.webhook_secrets"
MIN_VALUE_LENGTH = 16
MAX_VALUE_LENGTH = 500
MAX_SECRETS = 20
_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,49}")


class SecretRefusedError(ValueError):
    """``problem`` says why; neither it nor the message holds the value."""

    def __init__(self, problem: model.Problem) -> None:
        super().__init__(problem.code)
        self.problem = problem


async def _stored(db: AsyncSession) -> dict[str, str]:
    return dict((await general_settings.get_keys(db, [KEY])).get(KEY) or {})


async def _locked(db: AsyncSession) -> dict[str, str]:
    """The stored map, with the settings row locked until the caller commits: the key is
    replaced whole, so two unlocked writers would lose a secret."""
    await db.execute(
        pg_insert(AppSettings)
        .values(id="default", general_settings={}, email_settings={})
        .on_conflict_do_nothing(index_elements=["id"])
    )
    await db.execute(select(AppSettings.id).where(AppSettings.id == "default").with_for_update())
    return await _stored(db)


async def names(db: AsyncSession) -> list[str]:
    return sorted(await _stored(db))


async def put(db: AsyncSession, name: str, value: str) -> bool:
    """Add or replace a secret; true when the name is new. Flushes, never commits."""
    for path, ok in (
        ("name", _NAME.fullmatch(name)),
        ("value", MIN_VALUE_LENGTH <= len(value) <= MAX_VALUE_LENGTH),
    ):
        if not ok:
            raise SecretRefusedError(
                model.webhook_secret_problem(path, MIN_VALUE_LENGTH, MAX_VALUE_LENGTH)
            )
    stored = await _locked(db)
    added = name not in stored
    if added and len(stored) >= MAX_SECRETS:
        raise SecretRefusedError(model.webhook_too_many_secrets_problem(MAX_SECRETS))
    stored[name] = encrypt_value(value)
    await general_settings.set_keys(db, {KEY: stored})
    return added


async def delete(db: AsyncSession, name: str) -> bool:
    """Remove a secret; false when there is none of that name. Flushes, never commits."""
    stored = await _locked(db)
    if stored.pop(name, None) is None:
        return False
    await general_settings.set_keys(db, {KEY: stored})
    return True


async def read(name: str) -> str | None:
    """The value, read in a short session of its own; ``None`` for an unknown name and for a
    value that no longer decrypts."""
    async with async_session() as db:
        token = (await _stored(db)).get(name)
    return (decrypt_value(token) or None) if token else None
