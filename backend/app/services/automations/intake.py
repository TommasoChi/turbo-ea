"""Event intake: bus events to the rule engine, off the writer's request.

Topology: ``relay`` (never blocks, so the bus never drops it for falling behind) feeds a
bounded in-memory queue and ``worker`` drains it one message at a time. A restart loses
what was queued and the bus is at-most-once, so rules that opt in are scanned again every
night (``schedule``). An event whose change is not there to read after one more try is
given up on; a read-back cannot tell a change that was rolled back from one that committed
and was overwritten on the same key before the worker read it, so the second is dropped too.
"""

from __future__ import annotations

import asyncio
import contextvars
import dataclasses
import logging
from collections import deque
from collections.abc import AsyncIterator
from typing import Any

from app.services.event_bus import event_bus

from . import engine, gateway

logger = logging.getLogger("app.services.automations")

QUEUE_SIZE = 5000
#: A delivery whose card read does not show the change yet waits this long, once.
RETRY_DELAY_SECONDS = 2
POLL_SECONDS = 0.1
_PREFIXES = ("card.", "relation.", "todo.")
_CARD_FIELDS = frozenset(f.name for f in dataclasses.fields(gateway.CardData))

_queue: deque[dict[str, Any]] = deque(maxlen=QUEUE_SIZE)
_overflowing = False


def accepts(message: dict[str, Any]) -> bool:
    """Runs inside ``event_bus.publish``: in memory, never raises. A card, relation or to-do
    event that no rule itself wrote."""
    try:
        event = message.get("event")
        data = message.get("data") or {}
        return (
            isinstance(event, str)
            and event.startswith(_PREFIXES)
            and data.get("origin") != gateway.ORIGIN
        )
    except Exception:  # noqa: BLE001 - a filter must never fail a publish
        return False


def enqueue(message: dict[str, Any]) -> None:
    global _overflowing
    if len(_queue) == QUEUE_SIZE and not _overflowing:
        _overflowing = True
        logger.warning("Automation intake queue full: dropping the oldest events")
    _queue.append(message)


async def _bus_messages() -> AsyncIterator[dict[str, Any]]:
    """The accepted bus messages, for as long as the relay runs: a subscription the bus
    dropped for falling behind is logged and taken again."""
    while True:
        async for message in event_bus.subscribe(accepts=accepts):
            yield message
        logger.warning(
            "Automation intake fell behind on the event bus and missed events — resubscribing"
        )


async def relay() -> None:
    async for message in _bus_messages():
        enqueue(message)


def _read_back(stored: Any, change: Any) -> bool:
    """Does the stored value carry what the write changed? A dict (attributes, lifecycle)
    is judged on the keys the write moved only: the same write also recalculates others."""
    if not isinstance(change, dict):
        return True
    new, old = change.get("new"), change.get("old")
    if new is None and isinstance(stored, dict):
        new = {}  # a dict field set to null is stored, and read back, as empty
    if not isinstance(new, dict):
        return bool(stored == new)
    old = old if isinstance(old, dict) else {}
    stored = stored if isinstance(stored, dict) else {}
    return all(
        stored.get(k) == new.get(k) for k in new.keys() | old.keys() if new.get(k) != old.get(k)
    )


async def _shows_change(message: dict[str, Any]) -> bool:
    """Is what the event announces there to read? The event is published before the commit
    that carries it: a card (or the ends of a new relation, or the card of a completed
    to-do) may not exist yet, and an update may not show. A card of a hidden type exists."""
    event = message.get("event")
    data = message.get("data") or {}
    if event in ("card.created", "card.updated"):
        card_id = data.get("id") or message.get("card_id")
        if not card_id:
            return True
        card = await gateway.get_card(str(card_id))
        if card is None:
            return False
        changes = data.get("changes") if event == "card.updated" else None
        return all(
            _read_back(getattr(card, key), change)
            for key, change in (changes or {}).items()
            if key in _CARD_FIELDS
        )
    if event in ("relation.created", "relation.updated"):
        ids = [data[k] for k in ("source_id", "target_id") if data.get(k)]
    elif event == "todo.completed":
        ids = [data["card_id"]] if data.get("card_id") else []
    elif event == "relation.deleted":
        if not data.get("id") or not data.get("source_id"):
            return True
        # Still listed on the source card: the delete has not committed.
        listed = await gateway.get_relations(str(data["source_id"]))
        return all(r.id != str(data["id"]) for r in listed)
    else:
        return True
    return all([await gateway.get_card(str(i)) is not None for i in ids])


def _ids(message: dict[str, Any]) -> str:
    """The ids an event is about, for a log line: ids only, never a name."""
    data = message.get("data") or {}
    ids = [str(data[k]) for k in ("id", "card_id", "source_id", "target_id") if data.get(k)]
    if not ids and message.get("card_id"):
        ids = [str(message["card_id"])]
    return ", ".join(ids)


async def _handle(message: dict[str, Any]) -> None:
    if not await _shows_change(message):
        await asyncio.sleep(RETRY_DELAY_SECONDS)
        if not await _shows_change(message):
            logger.info(
                "Automation intake gave up on %s (%s): not readable after %s s",
                message.get("event"),
                _ids(message),
                RETRY_DELAY_SECONDS,
            )
            return
    await engine.handle_event(message)


async def worker() -> None:
    """Drain the queue; each message runs in a context of its own, and a failure is logged,
    never fatal."""
    global _overflowing
    while True:
        if not _queue:
            _overflowing = False
            await asyncio.sleep(POLL_SECONDS)
            continue
        message = _queue.popleft()
        try:
            task = asyncio.create_task(_handle(message), context=contextvars.Context())
            await task
        except Exception:
            logger.exception("Automation intake failed on %s", message.get("event"))
