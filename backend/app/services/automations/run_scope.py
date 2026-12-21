"""Run summaries and job results as a reader behind a ``CardReadScope`` may see them.

A run's summary and a test run's report name the cards an action touched as structured references
``{"id", "name", "type"}`` (under ``refs``), and a report names its subject. They were produced by
an unscoped read, so before they reach a caller every reference to a card the caller cannot read is
removed, and a report about such a card is dropped.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.card_read_scope import CardReadScope


def _named_ids(node: Any, found: set[str]) -> None:
    if isinstance(node, dict):
        if isinstance(node.get("subject_id"), str):
            found.add(node["subject_id"])
        for key, value in node.items():
            if key == "refs" and isinstance(value, list):
                found.update(str(r["id"]) for r in value if isinstance(r, dict) and r.get("id"))
            else:
                _named_ids(value, found)
    elif isinstance(node, list):
        for value in node:
            _named_ids(value, found)


def _keep(node: Any, readable: set[str]) -> Any:
    if isinstance(node, dict):
        return {
            key: (
                [
                    r
                    for r in value
                    if isinstance(r, dict) and (not r.get("id") or str(r["id"]) in readable)
                ]
                if key == "refs" and isinstance(value, list)
                else _keep(value, readable)
            )
            for key, value in node.items()
        }
    if isinstance(node, list):
        return [
            _keep(item, readable)
            for item in node
            if not (isinstance(item, dict) and isinstance(item.get("subject_id"), str))
            or item["subject_id"] in readable
        ]
    return node


async def scrub(db: AsyncSession, scope: CardReadScope, *payloads: Any) -> list[Any]:
    """Each payload without its unreadable card references (and reports on unreadable cards)."""
    if scope.is_unrestricted(mode="module"):
        return list(payloads)
    named: set[str] = set()
    for payload in payloads:
        _named_ids(payload, named)
    ids = set()
    for raw in named:
        try:
            ids.add(uuid.UUID(raw))
        except ValueError:
            continue
    readable = {str(i) for i in await scope.readable_card_ids(db, ids, mode="module")}
    return [_keep(payload, readable) for payload in payloads]
