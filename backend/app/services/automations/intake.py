"""Event intake: bus events to the rule engine, off the writer's request.

Topology: ``relay`` (never blocks, so the bus never drops it for falling behind) feeds a
bounded in-memory queue and ``worker`` drains it one message at a time. A restart loses
what was queued and the bus is at-most-once, so rules that opt in are scanned again every
night (``schedule``).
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


async def _shows_change(message: dict[str, Any]) -> bool:
    """Does a read of the card already show what a ``card.created`` / ``card.updated``
    announces? The event is published before the commit that carries it."""
    event = message.get("event")
    if event not in ("card.created", "card.updated"):
        return True
    data = message.get("data") or {}
    card_id = data.get("id") or message.get("card_id")
    if not card_id:
        return True
    card = await gateway.get_card(str(card_id))
    if card is None:
        return False
    changes = data.get("changes") if event == "card.updated" else None
    return all(
        not isinstance(change, dict) or getattr(card, key) == change.get("new")
        for key, change in (changes or {}).items()
        if key in _CARD_FIELDS
    )


async def _handle(message: dict[str, Any]) -> None:
    if not await _shows_change(message):
        await asyncio.sleep(RETRY_DELAY_SECONDS)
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
            await asyncio.create_task(_handle(message), context=contextvars.Context())
        except Exception:
            logger.exception("Automation intake failed on %s", message.get("event"))
