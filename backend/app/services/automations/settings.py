"""The instance settings of the rules engine, kept under
``automations.<name>`` in ``app_settings.general_settings``.

All are instance-local (``INSTANCE_LOCAL_GENERAL_KEYS``): a user id of this
instance must not reach another one through a workspace transfer.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.models.user import User
from app.services import general_settings
from app.services.automations import model, webhook_url

NAMES = (
    "fallback_user_id",
    "max_cards_per_scan",
    "notify_window_minutes",
    "webhook_allow_hosts",
)

DEFAULT_MAX_CARDS_PER_SCAN = 2000
MIN_MAX_CARDS_PER_SCAN = 100
MAX_MAX_CARDS_PER_SCAN = 20000
DEFAULT_NOTIFY_WINDOW_MINUTES = 15
MAX_NOTIFY_WINDOW_MINUTES = 1440
MAX_WEBHOOK_HOSTS = 50


@dataclass(frozen=True)
class AutomationSettings:
    fallback_user_id: str | None
    max_cards_per_scan: int
    # 0 = send at once
    notify_window_minutes: int = DEFAULT_NOTIFY_WINDOW_MINUTES
    # empty = webhooks are off
    webhook_allow_hosts: tuple[str, ...] = ()


def clean_hosts(raw: Sequence[str]) -> tuple[list[str], list[model.Problem]]:
    """The hosts normalised and without duplicates, and what is wrong with the list."""
    hosts: dict[str, None] = {}
    problems = []
    for i, text in enumerate(raw):
        host = webhook_url.normalise_host(text)
        if host is None:
            problems.append(model.webhook_host_problem(i))
        else:
            hosts[host] = None
    if len(hosts) > MAX_WEBHOOK_HOSTS:
        problems.append(model.webhook_too_many_hosts_problem(MAX_WEBHOOK_HOSTS))
    return list(hosts), problems


def _key(name: str) -> str:
    return f"automations.{name}"


_BOUNDS = {
    "max_cards_per_scan": (MIN_MAX_CARDS_PER_SCAN, MAX_MAX_CARDS_PER_SCAN),
    "notify_window_minutes": (0, MAX_NOTIFY_WINDOW_MINUTES),
}


def _clamped(name: str, value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a whole number")
    try:
        number = int(value)
    except (TypeError, ValueError) as e:
        raise ValueError(f"{name} must be a whole number") from e
    low, high = _BOUNDS[name]
    return max(low, min(high, number))


def _number(stored: Mapping[str, Any], name: str, default: int) -> int:
    raw = stored.get(_key(name))
    return default if raw is None else _clamped(name, raw)


def _build(stored: Mapping[str, Any]) -> AutomationSettings:
    fallback = stored.get(_key("fallback_user_id"))
    return AutomationSettings(
        fallback_user_id=str(fallback) if fallback else None,
        max_cards_per_scan=_number(stored, "max_cards_per_scan", DEFAULT_MAX_CARDS_PER_SCAN),
        notify_window_minutes=_number(
            stored, "notify_window_minutes", DEFAULT_NOTIFY_WINDOW_MINUTES
        ),
        webhook_allow_hosts=tuple(stored.get(_key("webhook_allow_hosts")) or ()),
    )


async def load(db: AsyncSession | None = None) -> AutomationSettings:
    """The settings; reads through ``db`` when given, else in a short session of its own."""
    if db is not None:
        return _build(await general_settings.get_keys(db, [_key(n) for n in NAMES]))
    async with async_session() as own:
        return _build(await general_settings.get_keys(own, [_key(n) for n in NAMES]))


async def _store(db: AsyncSession, values: Mapping[str, Any]) -> AutomationSettings:
    unknown = sorted(set(values) - set(NAMES))
    if unknown:
        raise ValueError(f"Unknown setting: {', '.join(unknown)}")
    stored: dict[str, Any] = {}
    for name in _BOUNDS:
        if name in values:
            stored[_key(name)] = _clamped(name, values[name])
    if "webhook_allow_hosts" in values:
        hosts, problems = clean_hosts(values["webhook_allow_hosts"])
        if problems:
            raise ValueError(problems[0].code)
        stored[_key("webhook_allow_hosts")] = hosts
    if "fallback_user_id" in values:
        raw = values["fallback_user_id"]
        if not raw:
            stored[_key("fallback_user_id")] = None
        else:
            try:
                user_id = uuid.UUID(str(raw))
            except ValueError as e:
                raise ValueError("fallback_user_id must be a user id") from e
            active = (
                await db.execute(select(User.is_active).where(User.id == user_id))
            ).scalar_one_or_none()
            if not active:
                raise ValueError("The fallback user must be an active user")
            stored[_key("fallback_user_id")] = str(user_id)
    await general_settings.set_keys(db, stored)
    return _build(await general_settings.get_keys(db, [_key(n) for n in NAMES]))


async def save(values: Mapping[str, Any], db: AsyncSession | None = None) -> AutomationSettings:
    """Store the named settings and return the result. Raises ``ValueError``
    for an unknown name, a value that is not a number, a bad host list or a fallback user who
    is not an active user. Given a session, the write is part of its transaction and is not
    committed here; without one it commits in a session of its own."""
    if db is not None:
        return await _store(db, values)
    async with async_session() as own:
        saved = await _store(own, values)
        await own.commit()
        return saved
