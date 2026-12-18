"""Cards a rule's definition names, as a reader who may not read them sees them.

A rule can name a card: an action's card reference (``{"kind": "card", "card_id"}``) or a card id
used as a condition value. A reader of a definition never learns the id of a card they cannot read,
or of one that no longer exists: it is replaced by an opaque token, a keyed hash of the rule id and
the card id (stable for one rule, useless anywhere else, not checkable against a guessed id).

On a write the token is turned back into the id the rule being updated already holds; a token that
matches nothing that rule stores is a problem (``card_ref_unknown``).
"""

from __future__ import annotations

import copy
import hashlib
import hmac
import uuid
from collections.abc import Callable, Iterable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.card import Card
from app.services.card_read_scope import CardReadScope

from .model import Problem, unknown_card_ref

VALUE_PREFIX = "hidden:"
#: Condition fields whose value is a card id.
_CARD_FIELDS = frozenset({"parent_id", "change.parent_id"})

RefFn = Callable[[dict, str], dict]
ValueFn = Callable[[str, str], str]


def token(rule_id: str, card_id: str) -> str:
    key = settings.SECRET_KEY.encode()
    message = f"automation-card-ref:{rule_id}:{card_id}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()[:32]


def _rewrite_value(value: Any, path: str, fn: ValueFn) -> Any:
    if isinstance(value, str):
        return fn(value, path)
    if isinstance(value, list):
        return [
            fn(item, f"{path}[{i}]") if isinstance(item, str) else item
            for i, item in enumerate(value)
        ]
    return value


def _rewrite_group(group: dict, path: str, fn: ValueFn) -> None:
    for i, member in enumerate(group.get("members") or []):
        if not isinstance(member, dict):
            continue
        where = f"{path}.members[{i}]"
        if "members" in member:
            _rewrite_group(member, where, fn)
        elif member.get("field") in _CARD_FIELDS and "value" in member:
            member["value"] = _rewrite_value(member["value"], f"{where}.value", fn)


def _rewrite(definition: dict, on_ref: RefFn, on_value: ValueFn) -> dict:
    """A copy of ``definition`` with every card reference and card condition value rewritten."""
    out = copy.deepcopy(definition)
    if isinstance(out.get("conditions"), dict):
        _rewrite_group(out["conditions"], "conditions", on_value)
    for i, action in enumerate(out.get("actions") or []):
        if not isinstance(action, dict):
            continue
        for key, value in action.items():
            if isinstance(value, dict) and value.get("kind") == "card":
                action[key] = on_ref(value, f"actions[{i}].{key}")
    return out


def raw_refs(definition: dict) -> list[tuple[str, str]]:
    """``(card id, path)`` of every card the definition names by its id (not through a token)."""
    found: list[tuple[str, str]] = []

    def on_ref(ref: dict, path: str) -> dict:
        if ref.get("card_id") is not None:
            found.append((str(ref["card_id"]), path))
        return ref

    def on_value(value: str, path: str) -> str:
        if not value.startswith(VALUE_PREFIX):
            found.append((value, path))
        return value

    _rewrite(definition, on_ref, on_value)
    return found


def card_ids(definition: dict) -> set[str]:
    """The ids of the cards the definition names."""
    return {card_id for card_id, _ in raw_refs(definition)}


def mask(definition: dict, rule_id: str, visible: Iterable[str]) -> dict:
    """``definition`` with every card outside ``visible`` replaced by its token."""
    readable = set(visible)

    def on_ref(ref: dict, path: str) -> dict:
        card_id = ref.get("card_id")
        if card_id is None or str(card_id) in readable:
            return ref
        return {"kind": "card", "hidden": token(rule_id, str(card_id))}

    def on_value(value: str, path: str) -> str:
        if value in readable or value.startswith(VALUE_PREFIX):
            return value
        return f"{VALUE_PREFIX}{token(rule_id, value)}"

    return _rewrite(definition, on_ref, on_value)


def unmask(
    definition: dict, rule_id: str | None, stored: dict | None
) -> tuple[dict, list[Problem]]:
    """``definition`` with each token turned back into the id ``stored`` holds, and a problem for
    each token that stands for none (every token, when there is no stored rule)."""
    known = (
        {token(rule_id, card_id): card_id for card_id in card_ids(stored)}
        if rule_id and stored
        else {}
    )
    problems: list[Problem] = []

    def on_ref(ref: dict, path: str) -> dict:
        if "hidden" not in ref:
            return ref
        card_id = known.get(str(ref["hidden"]))
        if card_id is None:
            problems.append(unknown_card_ref(path))
            return ref
        return {"kind": "card", "card_id": card_id}

    def on_value(value: str, path: str) -> str:
        if not value.startswith(VALUE_PREFIX):
            return value
        card_id = known.get(value.removeprefix(VALUE_PREFIX))
        if card_id is None:
            problems.append(unknown_card_ref(path))
            return value
        return card_id

    return _rewrite(definition, on_ref, on_value), problems


async def visible_ids(db: AsyncSession, scope: CardReadScope, ids: Iterable[str]) -> set[str]:
    """The ids among ``ids`` of cards that exist and that ``scope`` may read."""
    parsed: list[uuid.UUID] = []
    for raw in ids:
        try:
            parsed.append(uuid.UUID(str(raw)))
        except ValueError:
            continue
    if not parsed:
        return set()
    rows = await db.scalars(
        select(Card.id).where(Card.id.in_(parsed), *scope.where(Card, mode="module"))
    )
    return {str(i) for i in rows}
