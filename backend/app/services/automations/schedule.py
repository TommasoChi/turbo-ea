"""The scheduler: once a minute, scan the rules that are due.

A ``schedule`` rule is due when its cron (UTC) matches the minute. At 03:00 UTC every
``card.created`` / ``card.updated`` rule that keeps ``reconcile`` on is scanned too, so an
event the bus dropped is made up within a day. A scan here acts for no person.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import datetime

from app.database import async_session

from . import cron, engine, repository

logger = logging.getLogger("app.services.automations")

RECONCILE_CRON = "0 3 * * *"
_RECONCILED_TRIGGERS = ("card.created", "card.updated")
#: rule id -> the minute it was last scanned, so a late or doubled tick never scans twice.
_last_fired: dict[str, str] = {}


def _minute_key(at: datetime) -> str:
    return at.strftime("%Y-%m-%dT%H:%M")


def _is_due(rule: dict, now_utc: datetime) -> bool:
    definition = rule.get("definition") or {}
    trigger = definition.get("trigger") or {}
    kind = trigger.get("kind")
    if kind == "schedule":
        expr = trigger.get("cron") or ""
        try:
            return cron.matches(expr, now_utc)
        except cron.CronError:
            logger.warning("Rule %s has an invalid cron %r", rule.get("id"), expr)
            return False
    if kind in _RECONCILED_TRIGGERS and (definition.get("options") or {}).get("reconcile", True):
        return cron.matches(RECONCILE_CRON, now_utc)
    return False


def due_rules(
    rules: list[dict], now_utc: datetime, fired: Mapping[str, str] | None = None
) -> list[dict]:
    """The rules to scan in this minute, leaving out those ``fired`` says ran in it."""
    key = _minute_key(now_utc)
    return [r for r in rules if _is_due(r, now_utc) and (fired or {}).get(str(r["id"])) != key]


def seconds_until_next_minute(now_utc: datetime) -> float:
    """Until half a second past the next minute, so a tick never lands before it."""
    return 60 - now_utc.second - now_utc.microsecond / 1_000_000 + 0.5


async def tick(now_utc: datetime) -> None:
    async with async_session() as db:
        rules = await repository.list_rules(db, enabled=True)
    key = _minute_key(now_utc)
    for rule in due_rules(rules, now_utc, _last_fired):
        _last_fired[str(rule["id"])] = key
        kind = (rule["definition"].get("trigger") or {}).get("kind")
        try:
            result = await engine.scan(
                rule, trigger_kind="schedule" if kind == "schedule" else "reconcile"
            )
            logger.info(
                "Rule %s scanned %s, matched %s, fired %s, released %s",
                rule["name"],
                result.scanned,
                result.matched,
                result.fired,
                result.released,
            )
        except Exception:
            logger.exception("Scheduled scan failed for rule %s", rule["id"])
