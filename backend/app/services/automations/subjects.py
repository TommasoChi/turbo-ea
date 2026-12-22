"""What a rule reads about a card: the metamodel snapshot, the extras a rule asks for
(tags, stakeholders, relations, end of life) and the :class:`conditions.Subject` built from
them. Everything comes through :mod:`gateway`."""

from __future__ import annotations

import dataclasses
import json
import time
from datetime import UTC, date, datetime
from typing import Any

from app.services.card_read_scope import CardReadScope

from . import conditions, gateway, model

SNAPSHOT_TTL = 60.0

_snapshot: dict[str, Any] = {"at": 0.0, "mm": None}


async def metamodel(*, force: bool = False) -> model.Metamodel:
    """Card types, relation types and tags as the gateway reads them, cached for a minute."""
    now = time.monotonic()
    if not force and _snapshot["mm"] is not None and now - _snapshot["at"] < SNAPSHOT_TTL:
        cached: model.Metamodel = _snapshot["mm"]
        return cached
    built = build_metamodel(
        await gateway.card_types(), await gateway.relation_types(), await gateway.tag_groups()
    )
    _snapshot.update({"at": now, "mm": built})
    return built


def invalidate_snapshot() -> None:
    _snapshot.update({"at": 0.0, "mm": None})


def build_metamodel(
    card_types: list[dict], relation_types: list[dict], tag_groups: list[dict]
) -> model.Metamodel:
    types: dict[str, dict] = {}
    roles: dict[str, list[str]] = {}
    for ct in card_types:
        fields = {
            f["key"]: f["type"]
            for section in ct.get("fields_schema") or []
            for f in section.get("fields") or []
            if f.get("key") and f.get("type")
        }
        options = {
            f["key"]: [{"key": o["key"]} for o in f.get("options") or [] if o.get("key")]
            for section in ct.get("fields_schema") or []
            for f in section.get("fields") or []
            if f.get("key") and f.get("options")
        }
        types[ct["key"]] = {
            "options": options,
            "subtypes": [s.get("key") for s in (ct.get("subtypes") or []) if s.get("key")],
            "fields": fields,
            "cost_fields": frozenset(ct.get("cost_fields") or ()),
            "has_hierarchy": bool(ct.get("has_hierarchy")),
        }
        roles[ct["key"]] = [r["key"] for r in ct.get("stakeholder_roles") or []]
    return model.Metamodel(
        card_types=types,
        relation_types={
            rt["key"]: {"source": rt["source_type_key"], "target": rt["target_type_key"]}
            for rt in relation_types
        },
        stakeholder_roles=roles,
        tags={t["id"]: g["id"] for g in tag_groups for t in g.get("tags") or []},
    )


def has_change_rows(group: dict) -> bool:
    """Does a condition read what an edit changed (``change.*``)?"""
    for m in group.get("members", []) or []:
        if "members" in m:
            if has_change_rows(m):
                return True
        elif str(m.get("field", "")).startswith("change."):
            return True
    return False


def _condition_needs(group: dict) -> set[str]:
    need: set[str] = set()
    for m in group.get("members", []) or []:
        if "members" in m:
            need |= _condition_needs(m)
            continue
        path = str(m.get("field", "")).removeprefix("change.")
        head = path.split(".")[0]
        if head in ("tags", "stakeholders", "relations", "eol"):
            need.add(head)
    return need


def _action_needs(actions: list[dict]) -> set[str]:
    need: set[str] = set()
    if "card.eol." in json.dumps(actions, default=str):
        need.add("eol")
    for a in actions:
        recipients = a.get("recipients")
        people = [
            a.get("assignee"),
            a.get("owner"),
            *(recipients if isinstance(recipients, list) else []),
        ]
        if any(
            isinstance(r, dict) and r.get("kind") in ("role_holder", "parent_role_holder")
            for r in people
        ):
            need.add("stakeholders")
        target = a.get("target")
        if isinstance(target, dict) and target.get("kind") == "related":
            need.add("relations")
    return need


def requirements(definition: dict) -> set[str]:
    """Which extras a rule reads: ``tags`` / ``stakeholders`` / ``relations`` / ``eol`` (the
    last is an outbound lookup, so only a rule that reads ``eol.*`` or renders
    ``{{card.eol.…}}`` pays for it)."""
    return _condition_needs(definition.get("conditions") or {}) | _action_needs(
        definition.get("actions") or []
    )


async def fetch_eol(card_ids: list[str]) -> dict[str, dict]:
    """The resolved end-of-life entries of ``card_ids``; a card with none is absent."""
    if not card_ids:
        return {}
    resolved = await gateway.get_eol_status(card_ids)
    return {cid: dataclasses.asdict(entry) for cid, entry in resolved.items()}


async def _visible_relations(card_id: str, scope: CardReadScope | None) -> list[dict[str, str]]:
    """The card's relations whose far end the card read path returns: a card of a hidden
    type does not exist for a rule, and neither does a relation to it. In a run a person
    started, a card outside the person's ``scope`` does not exist either. One read for all
    the far ends."""
    rows = await gateway.get_relations(card_id)

    def far_end(r: gateway.RelationData) -> str:
        return r.target_id if r.source_id == card_id else r.source_id

    ends = sorted({far_end(r) for r in rows})
    visible = {c.id for c in await gateway.get_cards(ends, scope=scope)} if ends else set()
    return [
        {"type": r.type, "source_id": r.source_id, "target_id": r.target_id}
        for r in rows
        if far_end(r) in visible
    ]


async def build_subject(
    card: gateway.CardData,
    *,
    need: set[str],
    changes: dict | None = None,
    today: date | None = None,
    eol: dict[str, dict] | None = None,
    scope: CardReadScope | None = None,
) -> conditions.Subject:
    """``eol`` is an optional prefetched ``{card_id: entry}`` map (a scan resolves a page in
    one call); without it a rule that needs it resolves the one card. ``scope`` limits the
    relations and the parent to cards a person may read (a run a person started)."""
    data = dataclasses.asdict(card)
    cid = card.id
    if scope is not None and data.get("parent_id"):
        if not await gateway.get_cards([data["parent_id"]], include_archived=True, scope=scope):
            data["parent_id"] = data["parent_label"] = None
    tags = await gateway.get_card_tags(cid) if "tags" in need else []
    stakeholders = (
        [{"user_id": s.user_id, "role": s.role} for s in await gateway.get_stakeholders_for([cid])]
        if "stakeholders" in need
        else []
    )
    relations = await _visible_relations(cid, scope) if "relations" in need else []
    entry: dict = {}
    if "eol" in need:
        entry = (eol if eol is not None else await fetch_eol([cid])).get(cid) or {}
        data["eol"] = {**entry, "date": entry.get("eol_date")}
    return conditions.Subject(
        card=data,
        tags=tags,
        stakeholders=stakeholders,
        relations=relations,
        changes=changes or {},
        today=today or datetime.now(UTC).date(),
        eol=entry,
    )
