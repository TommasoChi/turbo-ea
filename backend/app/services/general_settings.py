"""Key-scoped reads and writes of ``app_settings.general_settings``.

The blob is shared by many features, so a writer never reads it whole and writes
it back: ``set_keys`` merges only its own keys, server-side, in one statement.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import cast, func, literal, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.models.app_settings import AppSettings


async def get_keys(db: AsyncSession, names: Sequence[str]) -> dict[str, Any]:
    """The named top-level keys that are set; a missing key is absent."""
    if not names:
        return {}
    columns = [AppSettings.general_settings[name] for name in names]
    row = (await db.execute(select(*columns).where(AppSettings.id == "default"))).one_or_none()
    if row is None:
        return {}
    return {name: value for name, value in zip(names, row, strict=True) if value is not None}


async def set_keys(db: AsyncSession, values: Mapping[str, Any]) -> None:
    """Set the keys of ``values``; a ``None`` value removes its key. Flushes
    only: the caller owns the commit."""
    if not values:
        return
    removed = [key for key, value in values.items() if value is None]
    kept = {key: value for key, value in values.items() if value is not None}
    await db.execute(
        pg_insert(AppSettings)
        .values(id="default", general_settings={}, email_settings={})
        .on_conflict_do_nothing(index_elements=["id"])
    )
    current: ColumnElement[Any] = func.coalesce(
        AppSettings.general_settings, cast(literal({}, JSONB), JSONB)
    )
    for key in removed:
        current = current.op("-")(key)
    await db.execute(
        update(AppSettings)
        .where(AppSettings.id == "default")
        .values(general_settings=current.op("||")(literal(kept, JSONB)))
    )
    await db.flush()
