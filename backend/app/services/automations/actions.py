"""Action executors: one coroutine per released action kind, all driven by one
:class:`RunContext` and all honouring ``dry_run`` by calling the gateway's dry run.

Every card, relation, person, to-do, risk and decision goes through
:mod:`gateway`; nothing here opens a session of its own.

A result carries a ``code`` and ``params`` for the client to turn into a sentence in
the reader's language, and ``refs``: structured references ``{"id", "name", "type"}``,
the only way a card is named, so a reader who may not see it can have it removed.
A result never holds a field's value (a cost, free text): it says which field
changed. A refusal of the write path becomes :class:`ActionError` with the refusal's code;
anything else is unexpected and propagates to the engine.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from app.services.card_costs import DERIVED_KEY
from app.services.card_read_scope import CardReadScope
from app.services.cost_event_redaction import LICENSE_KEYS
from app.services.cost_field_filter import COST_ITEMS_KEY, strip_change_keys

from . import (
    conditions,
    gateway,
    model,
    notices,
    settings,
    templating,
    webhook,
    webhook_body,
    webhook_secrets,
    webhook_url,
)


class ActionError(Exception):
    """An action that could not run; ``code`` is the run's reason."""

    def __init__(self, code: str, params: dict[str, Any] | None = None):
        super().__init__(code)
        self.code = code
        self.params = dict(params or {})


@dataclass
class ActionResult:
    kind: str
    code: str
    refs: list[dict[str, str]] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "code": self.code,
            "refs": [dict(r) for r in self.refs],
            "params": dict(self.params),
        }


def _without_cost_values(changes: dict, cost_keys: frozenset[str]) -> dict:
    """``changes`` as a template may read it: an entry of a cost field keeps its name and
    loses its old and new values, and the whole-attributes entry loses the cost keys."""
    kept = (strip_change_keys({"changes": changes}, cost_keys) or {}).get("changes") or {}
    return {k: (kept[k] if k in kept else {}) for k in changes}


@dataclass
class RunContext:
    rule: dict
    subject: conditions.Subject
    mm: model.Metamodel
    event: dict
    dry_run: bool
    #: ``<rule id>:<card id>:<episode>``: hashed by the gateway, never stored.
    fire_key: str
    #: a person's read scope (a test run); ``None`` for the scheduler and events.
    scope: CardReadScope | None = None
    counters: dict[str, int] = field(default_factory=dict)
    #: A scan's (and a test run's) notifications, sent once when it ends; ``None`` for an event.
    collector: notices.Collector | None = None
    _template_ctx: dict | None = None
    _parent_holders: dict[str, list[dict[str, str]]] = field(default_factory=dict)

    def count(self, what: str, n: int = 1) -> None:
        self.counters[what] = self.counters.get(what, 0) + n

    def writes(self) -> int:
        """The gateway's write count so far; two readings tell whether a call wrote (or, in a
        test run, would write)."""
        return gateway.write_count(dry_run=self.dry_run)

    def wrote_since(self, before: int) -> bool:
        return self.writes() > before

    @property
    def card(self) -> dict:
        return self.subject.card

    @property
    def card_id(self) -> str:
        return str(self.card["id"])

    @property
    def cost_keys(self) -> frozenset[str]:
        """The card type's cost fields, which no text and no call carries."""
        # shortcut: the other cost keys follow the metamodel snapshot (60 s), so a field
        # retyped to cost renders until it refreshes, upgrade by invalidating it on type writes.
        info = self.mm.card_types.get(self.card.get("type", ""), {})
        return frozenset(info.get("cost_fields", ())) | {DERIVED_KEY}

    async def template_context(self) -> dict:
        if self._template_ctx is None:
            actor: dict[str, Any] = {"name": ""}
            uid = self.event.get("user_id")
            user = await gateway.get_user(str(uid)) if uid else None
            if user is not None:
                actor = {"id": user.id, "name": user.display_name}
            cost_keys = self.cost_keys
            changes = _without_cost_values(self.subject.changes or {}, cost_keys)
            first = next(iter(changes.items()), None)
            data = self.event.get("data") or {}
            phase = conditions.current_phase(self.card.get("lifecycle"), self.subject.today)
            self._template_ctx = {
                "card": {
                    **self.card,
                    "phase": phase,
                    "attributes": {
                        k: v
                        for k, v in (self.card.get("attributes") or {}).items()
                        if k not in cost_keys
                    },
                },
                "change": (
                    {"field": first[0], **(first[1] if isinstance(first[1], dict) else {})}
                    if first
                    else {}
                ),
                "changes": changes,
                "actor": actor,
                "today": self.subject.today,
                "rule": {"name": self.rule.get("name"), "id": self.rule.get("id")},
                "trigger": {
                    "relation_type": data.get("type"),
                    "source_name": data.get("source_name"),
                    "target_name": data.get("target_name"),
                    "todo": data.get("description"),
                },
            }
        return self._template_ctx

    def survey_context(self) -> dict:
        """What a text of a rule about surveys may name."""
        return {
            "survey": {k: v for k, v in self.card.items() if k in model.SURVEY_FIELDS},
            "rule": {"name": self.rule.get("name")},
            "today": self.subject.today,
        }

    async def notice_context(self) -> dict:
        """A copy of the template context in which no other card is named: a notification
        may reach people who cannot read it."""
        full = await self.template_context()
        change = full["change"]
        return {
            **full,
            "card": {**full["card"], "parent_id": ""},
            "trigger": {**full["trigger"], "source_name": "", "target_name": ""},
            "change": {"field": "parent_id"} if change.get("field") == "parent_id" else change,
            "changes": {k: ({} if k == "parent_id" else v) for k, v in full["changes"].items()},
        }

    async def render(self, template: Any, context: dict | None = None) -> str:
        if template is None:
            return ""
        try:
            return templating.render(str(template), context or await self.template_context())
        except ValueError as e:
            raise ActionError("template_too_long", {"max": templating.MAX_TEMPLATE_LENGTH}) from e

    def adopt(self, card: gateway.CardData) -> None:
        """Later actions of the run read the card as the write left it."""
        self.card.update(dataclasses.asdict(card))


def _ref(id_: str, name: str, type_: str) -> dict[str, str]:
    return {"id": id_, "name": name, "type": type_}


def _subject_ref(ctx: RunContext) -> dict[str, str]:
    return _ref(ctx.card_id, str(ctx.card.get("name") or ""), str(ctx.card.get("type") or ""))


def _card_ref(card: gateway.CardData) -> dict[str, str]:
    return _ref(card.id, card.name, card.type)


# ---------------------------------------------------------------------------
# Reference resolution
# ---------------------------------------------------------------------------


async def resolve_people(ctx: RunContext, ref: dict | None) -> list[str]:
    """User ids for a person reference; ``[]`` when nobody matches."""
    if not isinstance(ref, dict):
        return []
    kind = ref.get("kind")
    if kind == "user":
        uid = model.canonical_user_id(ref.get("user_id"))
        return [uid] if uid else []
    if kind == "actor":
        uid = ctx.event.get("user_id")
        return [str(uid)] if uid else []
    if kind == "role_holder":
        return [s["user_id"] for s in ctx.subject.stakeholders if s.get("role") == ref.get("role")]
    if kind == "parent_role_holder":
        parent = ctx.card.get("parent_id")
        if not parent:
            return []
        if parent not in ctx._parent_holders:
            rows = await gateway.get_stakeholders_for([str(parent)])
            ctx._parent_holders[parent] = [{"user_id": r.user_id, "role": r.role} for r in rows]
        return [s["user_id"] for s in ctx._parent_holders[parent] if s["role"] == ref.get("role")]
    return []


async def resolve_people_with_fallback(ctx: RunContext, ref: dict | None) -> list[str]:
    people = list(dict.fromkeys(await resolve_people(ctx, ref)))
    if not people:
        fallback = (await settings.load()).fallback_user_id
        if fallback:
            people.append(fallback)
    return people


def _card_candidates(ctx: RunContext, ref: dict) -> list[str]:
    kind = ref.get("kind")
    if kind == "card":
        return [str(ref["card_id"])] if ref.get("card_id") else []
    if kind == "parent":
        return [str(ctx.card["parent_id"])] if ctx.card.get("parent_id") else []
    if kind == "trigger_card":
        data = ctx.event.get("data") or {}
        src, tgt = data.get("source_id"), data.get("target_id")
        if src and tgt:
            return [str(tgt) if str(src) == ctx.card_id else str(src)]
        return []
    if kind == "related":
        return [
            r["target_id"] if r.get("source_id") == ctx.card_id else r["source_id"]
            for r in ctx.subject.relations
            if r.get("type") == ref.get("relation_type")
        ]
    return []


async def resolve_card(ctx: RunContext, ref: dict | None) -> dict[str, str] | None:
    """The card a reference names, as a reference ``{"id", "name", "type"}``.

    Read through :func:`gateway.get_cards`, so a card of a hidden type or an archived one is
    no card; the first of several related cards, by name, is the one.
    """
    if not isinstance(ref, dict):
        return None
    if ref.get("kind") == "subject":
        return _subject_ref(ctx)
    ids = _card_candidates(ctx, ref)
    cards = await gateway.get_cards(ids) if ids else []
    return _card_ref(cards[0]) if cards else None


def relative_date(spec: Any, today: date) -> date | None:
    """``{"kind": "today"|"today_plus"|"fixed", "days"?, "date"?}`` or an ISO date."""
    if spec is None or spec == "":
        return None
    if isinstance(spec, str):
        try:
            return date.fromisoformat(spec[:10])
        except ValueError:
            return None
    kind = spec.get("kind", "fixed")
    if kind == "today":
        return today
    if kind == "today_plus":
        return today + timedelta(days=int(spec.get("days") or 0))
    if kind == "fixed" and spec.get("date"):
        try:
            return date.fromisoformat(str(spec["date"])[:10])
        except ValueError:
            return None
    return None


def coerce_value(ctx: RunContext, field_key: str, value: Any) -> Any:
    ftype = ctx.mm.card_types.get(ctx.card.get("type", ""), {}).get("fields", {}).get(field_key)
    if ftype in ("number", "cost"):
        try:
            return float(value)
        except (TypeError, ValueError) as e:
            raise ActionError("value_not_a_number", {"field": field_key}) from e
    if isinstance(value, (list, dict)) and ftype not in ("date", "multiple_select"):
        raise ActionError("value_invalid", {"field": field_key})
    if ftype == "boolean":
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in ("true", "yes", "1", "on")
    if ftype == "date":
        if value is None or value == "":
            return None  # the author asked to empty the field
        d = relative_date(value, ctx.subject.today)
        if d is None:
            raise ActionError("date_missing", {"field": field_key})
        return d.isoformat()
    return value


# ---------------------------------------------------------------------------
# Executors
# ---------------------------------------------------------------------------


async def _update(ctx: RunContext, patch: dict) -> None:
    before = ctx.writes()
    card = await gateway.update_card(ctx.card_id, patch, dry_run=ctx.dry_run)
    ctx.adopt(card)
    if ctx.wrote_since(before):
        ctx.count("cards_updated")


async def act_set_field(a: dict, ctx: RunContext) -> ActionResult:
    key = a["field"]
    raw = a.get("value")
    if isinstance(raw, str) and "{{" in raw:
        raw = await ctx.render(raw)
    value = coerce_value(ctx, key, raw)
    params = {"field": key}
    if (ctx.card.get("attributes") or {}).get(key) == value:
        return ActionResult("set_field", "field_unchanged", params=params)
    await _update(ctx, {"attributes": {key: value}})
    return ActionResult("set_field", "field_set", params=params)


async def act_clear_field(a: dict, ctx: RunContext) -> ActionResult:
    key = a["field"]
    if key not in (ctx.card.get("attributes") or {}):
        return ActionResult("clear_field", "field_already_empty", params={"field": key})
    await _update(ctx, {"attributes": {key: None}})
    return ActionResult("clear_field", "field_cleared", params={"field": key})


async def act_set_lifecycle_date(a: dict, ctx: RunContext) -> ActionResult:
    phase = a["phase"]
    d = relative_date(a.get("date"), ctx.subject.today)
    if d is None:
        raise ActionError("date_missing", {"phase": phase})
    params = {"phase": phase, "date": d.isoformat()}
    lifecycle = dict(ctx.card.get("lifecycle") or {})
    if lifecycle.get(phase) == d.isoformat():
        return ActionResult("set_lifecycle_date", "lifecycle_unchanged", params=params)
    lifecycle[phase] = d.isoformat()
    await _update(ctx, {"lifecycle": lifecycle})
    return ActionResult("set_lifecycle_date", "lifecycle_set", params=params)


async def act_set_subtype(a: dict, ctx: RunContext) -> ActionResult:
    params = {"subtype": a["subtype"]}
    if ctx.card.get("subtype") == a["subtype"]:
        return ActionResult("set_subtype", "subtype_unchanged", params=params)
    await _update(ctx, {"subtype": a["subtype"]})
    return ActionResult("set_subtype", "subtype_set", params=params)


async def act_set_parent(a: dict, ctx: RunContext) -> ActionResult:
    target = await resolve_card(ctx, a.get("target"))
    if target is None:
        raise ActionError("card_ref_unresolved")
    if target["id"] == ctx.card_id:
        raise ActionError("card_is_its_own_parent")
    if ctx.card.get("parent_id") == target["id"]:
        return ActionResult("set_parent", "parent_unchanged", refs=[target])
    await _update(ctx, {"parent_id": target["id"]})
    return ActionResult("set_parent", "parent_set", refs=[target])


async def act_set_name(a: dict, ctx: RunContext) -> ActionResult:
    text = await ctx.render(a.get("template"))
    current = ctx.card.get("name") or ""
    new = {"prefix": text + current, "suffix": current + text}.get(a.get("mode", "replace"), text)
    new = new.strip()
    if not new:
        raise ActionError("name_empty")
    if new == current:
        return ActionResult("set_name", "name_unchanged")
    await _update(ctx, {"name": new})
    return ActionResult("set_name", "name_set")


async def act_set_description(a: dict, ctx: RunContext) -> ActionResult:
    text = await ctx.render(a.get("template"))
    mode = a.get("mode", "replace")
    current = ctx.card.get("description") or ""
    if mode == "append":
        new = (current + ("\n" if current else "") + text) if text else current
    elif mode == "prepend":
        new = (text + ("\n" if current else "") + current) if text else current
    else:
        new = text
    if new == current:
        return ActionResult("set_description", "description_unchanged")
    await _update(ctx, {"description": new})
    return ActionResult("set_description", "description_set")


async def act_set_tags(a: dict, ctx: RunContext) -> ActionResult:
    mode = a.get("mode", "add")
    tag_ids = a.get("tag_ids") or []
    before = ctx.writes()
    tags = await gateway.set_card_tags(
        ctx.card_id, tag_ids if isinstance(tag_ids, list) else [tag_ids], mode, dry_run=ctx.dry_run
    )
    if ctx.wrote_since(before):
        ctx.count("cards_updated")
    return ActionResult("set_tags", "tags_set", params={"mode": mode, "count": len(tags)})


def _relation_ends(ctx: RunContext, relation_type: str, other: str) -> tuple[str, str]:
    return (ctx.card_id, other) if _subject_is_source(ctx, relation_type) else (other, ctx.card_id)


def _subject_is_source(ctx: RunContext, relation_type: str) -> bool:
    rt = ctx.mm.relation_types.get(relation_type) or {}
    return rt.get("source") == ctx.card.get("type")


async def act_create_related_card(a: dict, ctx: RunContext) -> ActionResult:
    name = (await ctx.render(a.get("name_template"))).strip()
    if not name:
        raise ActionError("name_empty")
    description = await ctx.render(a.get("description_template"))
    created, is_new = await gateway.create_related_card(
        subject_id=ctx.card_id,
        subject_is_source=_subject_is_source(ctx, a["relation_type"]),
        relation_type=a["relation_type"],
        type=a["card_type"],
        name=name,
        subtype=a.get("subtype") or None,
        description=description or None,
        dry_run=ctx.dry_run,
        scope=ctx.scope,
    )
    params = {"relation_type": a["relation_type"]}
    if not is_new:
        ref = _ref(created.id, created.name, created.type)
        return ActionResult("create_related_card", "related_card_exists", refs=[ref], params=params)
    ctx.count("cards_created")
    ctx.count("relations_created")
    ref = _ref("" if ctx.dry_run else created.id, created.name, created.type)
    return ActionResult("create_related_card", "related_card_created", refs=[ref], params=params)


async def act_link_relation(a: dict, ctx: RunContext) -> ActionResult:
    target = await resolve_card(ctx, a.get("target"))
    if target is None:
        raise ActionError("card_ref_unresolved")
    src, tgt = _relation_ends(ctx, a["relation_type"], target["id"])
    before = ctx.writes()
    await gateway.upsert_relation(
        type=a["relation_type"], source_id=src, target_id=tgt, dry_run=ctx.dry_run
    )
    if ctx.wrote_since(before):
        ctx.count("relations_created")
    return ActionResult(
        "link_relation",
        "relation_linked",
        refs=[target],
        params={"relation_type": a["relation_type"]},
    )


async def act_archive_card(a: dict, ctx: RunContext) -> ActionResult:
    if a.get("confirm") is not True:
        raise ActionError("archive_not_confirmed")
    await gateway.archive_card(
        ctx.card_id, cascade_children=bool(a.get("cascade_children")), dry_run=ctx.dry_run
    )
    ctx.count("cards_archived")
    return ActionResult("archive_card", "card_archived", refs=[_subject_ref(ctx)])


async def act_assign_stakeholder(a: dict, ctx: RunContext) -> ActionResult:
    people = await resolve_people_with_fallback(ctx, a.get("assignee"))
    if not people:
        return ActionResult("assign_stakeholder", "nobody_to_assign", params={"role": a["role"]})
    for uid in people:
        before = ctx.writes()
        await gateway.assign_stakeholder(ctx.card_id, uid, a["role"], dry_run=ctx.dry_run)
        if ctx.wrote_since(before):
            ctx.count("stakeholders_assigned")
    return ActionResult(
        "assign_stakeholder",
        "stakeholder_assigned",
        params={"role": a["role"], "count": len(people)},
    )


async def act_remove_stakeholder(a: dict, ctx: RunContext) -> ActionResult:
    removed = 0
    for uid in await resolve_people(ctx, a.get("assignee")):
        if await gateway.remove_stakeholder(ctx.card_id, uid, a["role"], dry_run=ctx.dry_run):
            removed += 1
    ctx.count("stakeholders_removed", removed)
    return ActionResult(
        "remove_stakeholder",
        "stakeholder_removed",
        params={"role": a["role"], "count": removed},
    )


async def act_create_todo(a: dict, ctx: RunContext) -> ActionResult:
    people = await resolve_people_with_fallback(ctx, a.get("assignee"))
    if not people:
        return ActionResult("create_todo", "nobody_to_assign")
    description = (await ctx.render(a.get("description_template"))).strip()
    if not description:
        raise ActionError("description_empty")
    due = relative_date(a.get("due"), ctx.subject.today)
    made = 0
    for uid in people:
        key = f"{ctx.fire_key}:{uid}"
        existing = await gateway.find_todo(key)
        if existing is not None and existing.status != "done":
            continue
        await gateway.create_todo(
            description=description,
            card_id=ctx.card_id,
            assigned_to=uid,
            due_date=due.isoformat() if due else None,
            link=f"/cards/{ctx.card_id}",
            fire_key=key,
            dry_run=ctx.dry_run,
        )
        made += 1
    ctx.count("todos_created", made)
    return ActionResult("create_todo", "todos_created", params={"count": made})


async def act_notify(a: dict, ctx: RunContext) -> ActionResult:
    found: list[str] = []
    for ref in a.get("recipients") or []:
        found += await resolve_people(ctx, ref)
    people = list(dict.fromkeys(found))
    if not people:
        people = await resolve_people_with_fallback(ctx, None)
    if not people:
        return ActionResult("notify", "nobody_to_notify")
    about_survey = ctx.card.get("type") == model.SURVEY_SUBJECT
    context = ctx.survey_context() if about_survey else await ctx.notice_context()
    title = await ctx.render(a.get("title_template"), context)
    message = await ctx.render(a.get("message_template"), context)
    summary_title = a.get("summary_title_template") or None
    name = str(ctx.card.get("name") or "")
    owed: list[Any] = [
        notices.SurveyNotice(uid, ctx.card_id, name, title, message, summary_title)
        if about_survey
        else notices.Notice(uid, ctx.card_id, name, title, message, summary_title)
        for uid in people
    ]
    if ctx.collector is not None:
        for notice in owed:
            ctx.collector.add(notice)
    # A test run never sends, with a collector or without.
    if ctx.collector is not None or ctx.dry_run:
        sent, queued = 0, len(owed)
    else:
        out = await notices.send_or_queue(ctx.rule, owed)
        sent, queued = out.sent, out.queued
    if queued:
        ctx.count("queued", queued)
    if sent:
        ctx.count("notified", sent)
        return ActionResult("notify", "notified", params={"count": sent, "queued": queued})
    if queued:
        return ActionResult("notify", "notice_queued", params={"count": queued})
    return ActionResult("notify", "nobody_to_notify")


def _reference(value: str) -> dict[str, str]:
    return {"reference": value} if value else {}


async def act_create_risk(a: dict, ctx: RunContext) -> ActionResult:
    existing = await gateway.find_risk_by_source_ref(ctx.fire_key)
    if existing is not None:
        return ActionResult("create_risk", "risk_exists", params=_reference(existing.reference))
    title = (await ctx.render(a.get("title_template"))).strip()
    if not title:
        raise ActionError("title_empty")
    owners = await resolve_people_with_fallback(ctx, a["owner"]) if a.get("owner") else []
    target = relative_date(a.get("target"), ctx.subject.today)
    risk = await gateway.create_risk(
        title=title[:500],
        description=await ctx.render(a.get("description_template")),
        category=a.get("category", "operational"),
        probability=a.get("probability", "medium"),
        impact=a.get("impact", "medium"),
        owner_id=owners[0] if owners else None,
        target_resolution_date=target.isoformat() if target else None,
        card_ids=[ctx.card_id],
        fire_key=ctx.fire_key,
        dry_run=ctx.dry_run,
    )
    ctx.count("risks_created")
    return ActionResult("create_risk", "risk_raised", params=_reference(risk.reference))


async def act_update_risk(a: dict, ctx: RunContext) -> ActionResult:
    key = (await ctx.render(a.get("source_ref_template"))).strip() or ctx.fire_key
    risk = await gateway.find_risk_by_source_ref(key)
    if risk is None:
        return ActionResult("update_risk", "risk_not_found")
    owners = await resolve_people(ctx, a["owner"]) if a.get("owner") else []
    target = relative_date(a.get("target"), ctx.subject.today)
    before = ctx.writes()
    await gateway.update_risk(
        risk.id,
        title=(await ctx.render(a.get("title_template"))).strip() or None,
        description=(await ctx.render(a.get("description_template"))) or None,
        owner_id=owners[0] if owners else None,
        target_resolution_date=target.isoformat() if target else None,
        dry_run=ctx.dry_run,
    )
    if ctx.wrote_since(before):
        ctx.count("risks_updated")
    return ActionResult("update_risk", "risk_updated", params=_reference(risk.reference))


async def act_create_decision(a: dict, ctx: RunContext) -> ActionResult:
    existing = await gateway.find_decision(ctx.fire_key)
    if existing is not None:
        return ActionResult(
            "create_decision", "decision_exists", params=_reference(existing.reference_number)
        )
    title = (await ctx.render(a.get("title_template"))).strip()
    if not title:
        raise ActionError("title_empty")
    decision = await gateway.create_decision(
        title=title[:500],
        context=(await ctx.render(a.get("context_template"))) or None,
        linked_card_ids=[ctx.card_id],
        fire_key=ctx.fire_key,
        dry_run=ctx.dry_run,
        rule_id=str(ctx.rule.get("id") or ""),
    )
    ctx.count("decisions_created")
    return ActionResult(
        "create_decision", "decision_filed", params=_reference(decision.reference_number)
    )


async def act_stop(a: dict, ctx: RunContext) -> ActionResult:
    return ActionResult("stop", "stopped")


async def act_send_survey(a: dict, ctx: RunContext) -> ActionResult:
    """The scan sends one survey for its cards after the last one; here the card is counted."""
    if ctx.collector is None:
        raise ActionError("action_not_available", {"kind": "send_survey"})
    ctx.count("survey_cards")
    return ActionResult("send_survey", "survey_card_added")


async def act_remind_survey(a: dict, ctx: RunContext) -> ActionResult:
    """The scan reminds once for all its surveys after the last one; here the survey is counted."""
    if ctx.collector is None:
        raise ActionError("action_not_available", {"kind": "remind_survey"})
    ctx.count("reminder_surveys")
    return ActionResult("remind_survey", "survey_reminder_added")


async def act_webhook(a: dict, ctx: RunContext) -> ActionResult:
    """Call another system. The settings and the secret are read in short sessions of their own,
    so none is open during the call; a test run checks everything and calls nobody."""
    url = a["url"]
    hosts = (await settings.load()).webhook_allow_hosts
    secret = None
    if (name := a.get("secret")) is not None:
        secret = await webhook_secrets.read(name)
        if secret is None:  # never send unsigned
            raise ActionError("webhook_secret_missing", {"name": name})
    event = ctx.event.get("event")
    body = webhook_body.build(
        trigger=event or "schedule",
        rule=ctx.rule,
        fire_key=ctx.fire_key,
        timestamp=ctx.event.get("timestamp") or datetime.now(UTC).isoformat(),
        subject=ctx.card,
        survey=ctx.card.get("type") == model.SURVEY_SUBJECT,
        changes=(ctx.subject.changes or None) if event == "card.updated" else None,
        drop=ctx.cost_keys | {COST_ITEMS_KEY} | LICENSE_KEYS,
    )
    try:
        if ctx.dry_run:
            params: dict[str, Any] = {"host": webhook.check(url, body, hosts)}
        else:
            status = await webhook.send(url, body, allow_hosts=hosts, secret=secret)
            params = {"host": webhook_url.host_of(url), "status": status}
    except webhook.WebhookError as e:
        raise ActionError(e.code, e.params) from None
    ctx.count("webhooks")
    return ActionResult("webhook", "webhook_sent", params=params)


Executor = Callable[[dict, RunContext], Awaitable[ActionResult]]

EXECUTORS: dict[str, Executor] = {
    "set_field": act_set_field,
    "clear_field": act_clear_field,
    "set_lifecycle_date": act_set_lifecycle_date,
    "set_subtype": act_set_subtype,
    "set_parent": act_set_parent,
    "set_name": act_set_name,
    "set_description": act_set_description,
    "set_tags": act_set_tags,
    "create_related_card": act_create_related_card,
    "link_relation": act_link_relation,
    "archive_card": act_archive_card,
    "assign_stakeholder": act_assign_stakeholder,
    "remove_stakeholder": act_remove_stakeholder,
    "create_todo": act_create_todo,
    "notify": act_notify,
    "create_risk": act_create_risk,
    "update_risk": act_update_risk,
    "create_decision": act_create_decision,
    "send_survey": act_send_survey,
    "remind_survey": act_remind_survey,
    "stop": act_stop,
    "webhook": act_webhook,
}


async def execute(action: dict, run: RunContext) -> ActionResult:
    """Run one action. A refusal of the write path is an :class:`ActionError`; any
    other exception is not a refusal and passes through."""
    kind = str(action.get("kind"))
    fn = EXECUTORS.get(kind) if kind in model.RELEASED_ACTIONS else None
    if fn is None:
        raise ActionError("action_not_available", {"kind": kind})
    try:
        return await fn(action, run)
    except gateway.Refused as e:
        raise ActionError(e.code) from e
