"""The scheduler: once a minute, scan the rules that are due.

A ``schedule`` rule is due when its cron (UTC) matches the minute. At 03:00 UTC every
``card.created`` / ``card.updated`` rule that keeps ``reconcile`` on is scanned too, so an
event the bus dropped is made up within a day. A scan here acts for no person.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping
from datetime import datetime, timedelta

from app.database import async_session

from . import cron, engine, jobs, notices, repository, scan_jobs

logger = logging.getLogger("app.services.automations")

RECONCILE_CRON = "0 3 * * *"
_RECONCILED_TRIGGERS = ("card.created", "card.updated")
#: rule id -> the minute it was last scanned, so a late or doubled tick never scans twice.
_last_fired: dict[str, str] = {}
#: The last minute a tick evaluated; a tick that ran long leaves minutes the next one makes up.
_last_checked: datetime | None = None
#: Rules whose due scan found the rule already being scanned: tried again at every tick until
#: the slot is free, so a once-a-day rule is not lost.
_deferred: set[str] = set()
MAX_CATCH_UP = timedelta(hours=24)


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


def minutes_to_check(last: datetime | None, now_utc: datetime) -> list[datetime]:
    """Every minute after ``last`` up to ``now_utc``'s, at most a day of them; just the
    current minute when nothing was checked yet."""
    now = now_utc.replace(second=0, microsecond=0)
    start = (
        now
        if last is None
        else max(last + timedelta(minutes=1), now - MAX_CATCH_UP + timedelta(minutes=1))
    )
    count = int((now - start) / timedelta(minutes=1)) + 1
    return [start + timedelta(minutes=i) for i in range(max(count, 0))]


async def _flush_notices(now_utc: datetime) -> None:
    """Send the queued notifications whose quiet period has ended, one Activity row per rule."""
    try:
        sent = await notices.flush_queue(now_utc)
    except Exception:
        logger.exception("Sending the queued notifications failed")
        return
    for flushed in sent:
        try:
            async with async_session() as db:
                await repository.record_summary_run(
                    db,
                    rule_id=flushed.rule_id,
                    execution_id=uuid.uuid4(),
                    people=flushed.people,
                    cards=flushed.cards,
                )
                await db.commit()
        except Exception:  # the rule may have been deleted since the flush
            logger.exception("No summary row for rule %s", flushed.rule_id)


async def tick(now_utc: datetime) -> None:
    """Send the queued notifications that are due, then scan the rules due in every minute
    since the last tick, each once however many of those minutes it was due in; the scans run
    one after another."""
    global _last_checked
    await _flush_notices(now_utc)
    async with async_session() as db:
        rules = await repository.list_rules(db, enabled=True)
    due: dict[str, dict] = {}
    for minute in minutes_to_check(_last_checked, now_utc):
        for rule in due_rules(rules, minute, _last_fired):
            _last_fired[str(rule["id"])] = _minute_key(minute)
            due.setdefault(str(rule["id"]), rule)
    now = now_utc.replace(second=0, microsecond=0)
    if _last_checked is None or now > _last_checked:
        _last_checked = now
    ids = {str(r["id"]) for r in rules}
    for stale in set(_last_fired) - ids:
        del _last_fired[stale]
    _deferred.intersection_update(ids)
    for rule in rules:
        if str(rule["id"]) in _deferred:
            due.setdefault(str(rule["id"]), rule)
    for rule_id, rule in due.items():
        await _scan_unless_busy(rule_id, rule)


async def _scan_unless_busy(rule_id: str, rule: dict) -> None:
    """Scan under the rule's job slot, the one Run now takes, so the two never run together. A
    busy slot defers the scan to the next tick."""
    kind = (rule["definition"].get("trigger") or {}).get("kind")
    try:
        job = scan_jobs.reserve(
            rule, kind=scan_jobs.KIND_RUN, slot=rule_id, owner=None, rule_id=rule_id
        )
    except jobs.JobBusy:
        _deferred.add(rule_id)
        logger.info("Rule %s is being scanned already; its scheduled scan waits", rule["name"])
        return
    _deferred.discard(rule_id)
    try:
        result = await engine.scan(
            rule, trigger_kind="schedule" if kind == "schedule" else "reconcile"
        )
    except Exception:
        logger.exception("Scheduled scan failed for rule %s", rule_id)
        jobs.registry.fail(job.id, "scan_failed")
        return
    jobs.registry.finish(job.id, result.as_dict())
    logger.info(
        "Rule %s scanned %s, matched %s, fired %s, released %s",
        rule["name"],
        result.scanned,
        result.matched,
        result.fired,
        result.released,
    )
