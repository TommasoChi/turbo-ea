"""The engine: decides whether a rule fires for a subject and runs its actions inside one
audited batch.

For one ``(rule, subject)``:

1. Evaluate the conditions on the subject (the card plus the tags, stakeholders and
   relations the rule reads, see :mod:`subjects`).
2. Episode (``once_per_subject``): a card the rule already holds is skipped, and a card that
   no longer matches is released, so the rule fires again when it starts matching (see
   ``episodes``).
3. Open a run row and execute the actions in order. The first failing action stops the list
   and the run is ``failed`` with that action's code as its reason; the card is held even so.
   A real run writes inside a mutation batch the Audit Log can roll back: its own, or the
   scan's (:class:`ScanBatches`).
4. Close the run with a summary of codes and references, and hold the card for the episode.

A test run (``dry_run``) goes through the same path with every gateway call in dry-run mode:
no run row, no hold, no batch, no rule outcome.

A card whose survey has not gone out keeps a pending hold: the next scan resumes only the
survey for it. The scan sends one survey for all its cards after the last one.

A rule about surveys walks the active surveys instead: it holds nothing, opens no batch and
reminds once at the end.

A rule does not run on an archived subject (except for the archive trigger itself) or on a
card of a hidden type. The fire key is built here and handed to the actions, which hand it to
the gateway; it is stored nowhere.
"""

from __future__ import annotations

import contextlib
import dataclasses
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from app.database import async_session
from app.services.card_read_scope import CardReadScope

from . import (
    actions,
    batching,
    conditions,
    episodes,
    gateway,
    model,
    notices,
    repository,
    settings,
    survey_batch,
    survey_reminders,
    survey_subject,
    webhook,
)
from .subjects import build_subject, fetch_eol, has_change_rows, metamodel, requirements

logger = logging.getLogger("app.services.automations")

PAGE_SIZE = 100
#: Active surveys one scan of a rule about surveys checks.
SURVEY_SCAN_LIMIT = 200
#: Per-subject reports a scan keeps.
REPORT_LIMIT = 50


@dataclass
class RunOutcome:
    rule_id: str
    subject_id: str | None
    subject_name: str | None
    matched: bool = False
    fired: bool = False
    #: The subject stopped matching and its episode ended.
    released: bool = False
    #: Why the rule did not run: ``conditions_not_met``, ``already_fired``, ``survey_full`` or
    #: ``webhook_paused``.
    skipped_reason: str | None = None
    #: With ``webhook_paused``: the host, read once so that a pause ending meanwhile loses nothing.
    paused_host: str | None = None
    run_id: str | None = None
    state: str = "skipped"
    batch_id: str | None = None
    #: The code of the action that failed.
    error: str | None = None
    actions: list[dict[str, Any]] = field(default_factory=list)
    counters: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


@dataclass
class ScanResult:
    execution_id: str
    scanned: int = 0
    matched: int = 0
    fired: int = 0
    released: int = 0
    failed: int = 0
    counters: dict[str, int] = field(default_factory=dict)
    reports: list[dict[str, Any]] = field(default_factory=list)
    #: A code, never a sentence.
    note: str | None = None
    #: There were more cards than the cap allowed.
    truncated: bool = False
    batch_ids: list[str] = field(default_factory=list)
    #: What the scan sent at its end.
    deliveries: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def _definition(rule: dict) -> dict:
    """The definition with the rule's own name and subject type, which sit in columns."""
    stored = rule.get("definition") or {}
    return {
        **stored,
        "subject_type": rule.get("subject_type") or stored.get("subject_type"),
        "name": rule.get("name"),
    }


def _about_surveys(definition: dict) -> bool:
    return definition.get("subject_type") == model.SURVEY_SUBJECT


def _once(definition: dict) -> bool:
    if _about_surveys(definition):
        return False
    return bool((definition.get("options") or {}).get("once_per_subject", True))


def _action_of(definition: dict, kind: str) -> dict | None:
    return next((a for a in definition.get("actions") or [] if a.get("kind") == kind), None)


def _paused_host(definition: dict) -> str | None:
    """The host a run would call and that is being left alone now."""
    for action in definition.get("actions") or []:
        kind = action.get("kind")
        if kind == "stop":
            break
        if kind == "webhook" and (host := webhook.paused(str(action.get("url")))):
            return host
    return None


async def _store(fn: Callable[..., Awaitable[Any]], *args: Any, **kwargs: Any) -> Any:
    """One repository call in its own short session, committed."""
    async with async_session() as db:
        result = await fn(db, *args, **kwargs)
        await db.commit()
        return result


# ---------------------------------------------------------------------------
# One rule on one subject
# ---------------------------------------------------------------------------


class ScanBatches:
    """The scan's mutation batches: opened lazily on the first run that fires, rotated
    before the write budget, closed by the scan's ``finally`` so a crash mid-scan still
    leaves a batch the Audit Log can roll back. The arithmetic lives in ``batching``."""

    def __init__(self, rule: dict, trigger_kind: str) -> None:
        self.rule = rule
        self.label = batching.label(rule, trigger_kind)
        self.stack = contextlib.AsyncExitStack()
        self.budget = batching.BatchBudget(batching.BATCH_WRITE_BUDGET)
        self.current: gateway.BatchHandle | None = None
        self.ids: list[str] = []
        #: What the next run is expected to write: its action count, until a run has shown
        #: its real figure, then the largest seen.
        self.expected = max(1, len((rule.get("definition") or {}).get("actions") or []))

    async def _open(self) -> gateway.BatchHandle:
        handle = await self.stack.enter_async_context(gateway.batch(self.rule, label=self.label))
        self.current = handle
        self.budget.reset()
        self.ids.append(handle.id)
        return handle

    async def provide(self) -> gateway.BatchHandle:
        """The batch the next run joins, opened or rotated as needed."""
        if self.current is None:
            return await self._open()
        if self.budget.would_exceed(self.expected):
            await self.close()
            return await self._open()
        return self.current

    def account(self, outcome: RunOutcome) -> None:
        n = batching.writes_in(outcome.counters)
        self.budget.add(n)
        self.expected = max(self.expected, n)

    async def close(self) -> None:
        if self.current is None:
            return
        self.current = None
        if gateway.batch_writes() == 0:
            self.ids.pop()  # the gateway drops a batch nothing was written to
        try:
            await self.stack.aclose()
        except Exception:  # noqa: BLE001 - the runs happened; an unclosed batch is logged
            logger.exception("Closing batch %s failed", self.ids[-1:])


def failed_action(kind: str, code: str, params: dict) -> dict[str, Any]:
    return {"kind": kind, "status": "failed", "code": code, "refs": [], "params": params}


async def _execute_actions(
    run: actions.RunContext, definition: dict, outcome: RunOutcome
) -> tuple[str, str | None]:
    for action in definition.get("actions") or []:
        kind = str(action.get("kind"))
        try:
            result = await actions.execute(action, run)
        except actions.ActionError as e:
            outcome.actions.append(failed_action(kind, e.code, e.params))
            return "failed", e.code
        except Exception:  # noqa: BLE001 - a crash fails the run and is logged, never swallowed
            logger.exception("Rule %s crashed on %s", run.rule.get("id"), run.card_id)
            outcome.actions.append(failed_action(kind, "unexpected_error", {}))
            return "failed", "unexpected_error"
        status = "would" if run.dry_run else "done"
        outcome.actions.append({**result.as_dict(), "status": status})
        if result.kind == "stop":
            break
    return "done", None


async def _held(rule_id: str, subject_id: str) -> dict | None:
    hold: dict | None = await _store(repository.get_hold, rule_id, subject_id)
    return hold


async def _current_hold(
    rule_id: str, subject_id: str, *, once: bool, dry_run: bool, held: set[str] | None
) -> dict | None:
    """The hold on the subject, read only when it can have one: a scan's prefetched set of
    held subjects answers without a query for a subject that is not in it."""
    if not once or dry_run or (held is not None and subject_id not in held):
        return None
    return await _held(rule_id, subject_id)


async def _end_episode(
    outcome: RunOutcome,
    rule_id: str,
    group: dict,
    *,
    once: bool,
    dry_run: bool,
    held: set[str] | None,
    in_scan: bool,
) -> None:
    """The subject does not match: end its episode so the rule fires again when it starts
    matching."""
    outcome.skipped_reason = "conditions_not_met"
    subject_id = str(outcome.subject_id)
    if held is not None:
        is_held = subject_id in held
    else:
        is_held = once and not dry_run and await _held(rule_id, subject_id) is not None
    if episodes.should_release(
        once=once,
        dry_run=dry_run,
        subject_id=subject_id,
        held=is_held,
        has_change_rows=has_change_rows(group),
        in_scan=in_scan,
    ):
        outcome.released = await _store(repository.release_hold, rule_id, subject_id)


async def _perform(
    rule: dict,
    definition: dict,
    run: actions.RunContext,
    outcome: RunOutcome,
    *,
    trigger_kind: str,
    execution_id: str,
    batch: ScanBatches | None,
) -> uuid.UUID | None:
    """Open the run row, execute the actions inside a batch, fill the outcome; the run id
    (``None`` for a test run). The batch is opened only now, once the run is about to write."""
    audited = batching.needs_batch(definition)
    run_id: uuid.UUID | None = None
    card = run.card
    # The batch opens before the run row, so a failure opening it leaves no row `running`.
    async with contextlib.AsyncExitStack() as stack:
        handle: gateway.BatchHandle | None = None
        if not run.dry_run and audited:
            if batch is not None:
                handle = await batch.provide()
            else:
                label = batching.label(rule, trigger_kind)
                handle = await stack.enter_async_context(gateway.batch(rule, label=label))
        if not run.dry_run:
            run_id = await _store(
                repository.open_run,
                rule_id=str(rule["id"]),
                execution_id=execution_id,
                subject_id=run.card_id,
                subject_type=card.get("type"),
                subject_name=card.get("name"),
                trigger_kind=trigger_kind,
            )
            outcome.run_id = str(run_id)
        before = gateway.batch_writes()
        outcome.state, outcome.error = await _execute_actions(run, definition, outcome)
        # The run links to its batch only when the gateway really wrote into it: it drops
        # an empty one.
        if handle is not None and gateway.batch_writes() > before:
            outcome.batch_id = handle.id
    outcome.counters = run.counters
    outcome.fired = True
    return run_id


async def run_rule(
    rule: dict,
    subject: conditions.Subject,
    *,
    trigger_kind: str,
    execution_id: str,
    event: dict | None = None,
    dry_run: bool = False,
    force: bool = False,
    batch: ScanBatches | None = None,
    held: set[str] | None = None,
    in_scan: bool = False,
    scope: CardReadScope | None = None,
    collector: notices.Collector | None = None,
    survey_room: bool = True,
) -> RunOutcome:
    """Evaluate and, when matched, execute ``rule`` for ``subject``.

    ``force`` bypasses the episode check (a person's "run now"). ``event`` is the raw bus
    message of an event trigger. ``batch`` is the scan's: a real run joins it instead of
    opening its own. ``held`` is the set of subjects the rule holds, read once by a scan;
    ``in_scan`` says the subject came from a scan, which must not end the episodes of a rule
    whose conditions read a change. ``scope`` is a person's read scope (a test run): the
    related card an action looks for is one that person may read. ``collector`` is a scan's
    too: its notifications wait there instead of going out per card. ``survey_room`` says the
    scan's survey can take one more card.
    """
    definition = _definition(rule)
    rule_id = str(rule["id"])
    subject_id = str(subject.card["id"])
    outcome = RunOutcome(rule_id, subject_id, subject.card.get("name"))
    once = _once(definition)
    group = definition.get("conditions") or {}
    mm = await metamodel()

    if not conditions.evaluate(group, subject, mm):
        await _end_episode(
            outcome, rule_id, group, once=once, dry_run=dry_run, held=held, in_scan=in_scan
        )
        return outcome
    outcome.matched = True

    hold = await _current_hold(rule_id, subject_id, once=once, dry_run=dry_run, held=held)
    survey = _action_of(definition, "send_survey")
    # What a run does: everything, or only the survey a held card is still owed.
    performed = definition
    if hold is not None and not force:
        if survey is None or not hold["survey_pending"]:
            outcome.skipped_reason = "already_fired"
            return outcome
        performed = {**definition, "actions": [survey]}
    if survey is not None and not survey_room:
        outcome.skipped_reason = "survey_full"
        return outcome
    # A scan leaves the cards it cannot call for the next run; an event has no next run.
    if in_scan and not dry_run and (host := _paused_host(performed)):
        outcome.paused_host = host
        outcome.skipped_reason = "webhook_paused"
        return outcome
    fingerprint = conditions.fingerprint(group, subject)
    episode = episodes.episode_for(once=once, fingerprint=fingerprint, fire=hold)
    run = actions.RunContext(
        rule=rule,
        subject=subject,
        mm=mm,
        event=event or {},
        dry_run=dry_run,
        fire_key=episodes.fire_key(rule_id, subject_id, episode),
        scope=scope,
        collector=collector,
    )
    run_id = await _perform(
        rule,
        performed,
        run,
        outcome,
        trigger_kind=trigger_kind,
        execution_id=execution_id,
        batch=batch,
    )
    if run_id is not None:
        await _close_run(
            run_id,
            rule_id,
            outcome,
            hold=(subject_id, fingerprint, episode) if once else None,
            stamp=not in_scan,
        )
    return outcome


async def _close_run(
    run_id: uuid.UUID,
    rule_id: str,
    outcome: RunOutcome,
    *,
    hold: tuple[str, str, str] | None,
    stamp: bool,
) -> None:
    """Close the run row, hold the card and stamp the rule, in one short transaction. A
    scan stamps its rule once at its end instead."""
    async with async_session() as db:
        await repository.close_run(
            db,
            run_id,
            state=outcome.state,
            summary={"actions": outcome.actions, "counters": outcome.counters},
            error=outcome.error,
            batch_id=outcome.batch_id,
        )
        if hold is not None:
            subject_id, fingerprint, episode = hold
            await repository.record_hold(
                db,
                rule_id,
                subject_id,
                fingerprint=fingerprint,
                episode=episode,
                run_id=run_id,
                survey_pending=bool(outcome.counters.get("survey_cards")),
            )
        if stamp:
            await repository.stamp_rule_outcome(db, rule_id, outcome.state)
        await db.commit()


# ---------------------------------------------------------------------------
# Scanning the inventory (schedules, run now, test runs)
# ---------------------------------------------------------------------------


async def _card_subjects(
    definition: dict,
    *,
    need: set[str],
    cap: int,
    scope: CardReadScope | None,
) -> AsyncIterator[tuple[int, int, conditions.Subject | None]]:
    """Every active card of the rule's type, a page at a time, as ``(page, total, subject)``:
    ``total`` is the number of cards there were at the start; the subject is ``None`` for a card
    that could not be read. Pages follow a ``(name, id)``
    cursor, not an offset, so the scan's own archives and renames skip no card. Stops after
    ``cap`` cards."""
    page = 1
    seen: set[str] = set()
    after: tuple[str, str] | None = None
    total = 0
    while True:
        result = await gateway.search_cards(
            definition["subject_type"], page=page, page_size=PAGE_SIZE, scope=scope, after=after
        )
        if not result.items:
            return
        # The count of the first page: the actions archive cards, which must not shrink it.
        total = total or result.total
        eol = await fetch_eol([c.id for c in result.items]) if "eol" in need else None
        for card in result.items:
            # A rename moves a card behind the cursor's name onto a later page, where it must
            # not run twice.
            if card.id in seen:
                continue
            if len(seen) >= cap:
                return
            seen.add(card.id)
            try:
                subject = await build_subject(card, need=need, eol=eol, scope=scope)
            except Exception:  # noqa: BLE001 - one unreadable card must not end the scan
                logger.exception("Scan could not read card %s", card.id)
                subject = None
            yield page, total, subject
        if len(result.items) < PAGE_SIZE:
            return
        last = result.items[-1]
        after = (last.name, last.id)
        page += 1


async def _survey_subjects(
    today: date,
) -> AsyncIterator[tuple[int, int, conditions.Subject]]:
    """Like :func:`_card_subjects`, over one more survey than a scan checks, so it can say
    there were more."""
    surveys = await gateway.active_surveys(SURVEY_SCAN_LIMIT + 1)
    for survey in surveys:
        yield 1, len(surveys), survey_subject.to_subject(survey, today)


async def _scan_cap(max_subjects: int | None) -> int:
    if max_subjects is not None:
        return max_subjects
    return (await settings.load()).max_cards_per_scan


def _emit_progress(
    progress: Callable[[dict], None] | None, result: ScanResult, page: int, total: int
) -> None:
    if progress is None:
        return
    try:
        progress(
            {
                "scanned": result.scanned,
                "total": total,
                "matched": result.matched,
                "fired": result.fired,
                "page": page,
                "note": result.note,
            }
        )
    except Exception:  # noqa: BLE001 - progress is cosmetic, the scan is not
        logger.exception("Scan progress callback failed")


def _tally(
    result: ScanResult,
    outcome: RunOutcome,
    held: set[str] | None,
    batches: ScanBatches,
    survey_cards: list[str],
    reminder_surveys: list[str],
) -> None:
    subject_id = outcome.subject_id
    if outcome.released:
        result.released += 1
        if held is not None and subject_id:
            held.discard(subject_id)
    if outcome.matched:
        result.matched += 1
    if not outcome.fired:
        return
    result.fired += 1
    if outcome.state == "failed":
        result.failed += 1
    if held is not None and subject_id:
        held.add(subject_id)
    batches.account(outcome)
    # Tallied after ``run_rule``: a card whose hold could not be stored is not surveyed.
    if subject_id and outcome.counters.get("survey_cards"):
        survey_cards.append(subject_id)
    if subject_id and outcome.counters.get("reminder_surveys"):
        reminder_surveys.append(subject_id)
    for key, value in outcome.counters.items():
        result.counters[key] = result.counters.get(key, 0) + value


async def _flush_notices(
    collector: notices.Collector, rule: dict, result: ScanResult, *, dry_run: bool
) -> None:
    """One notification per person for the whole scan; a flush for a deleted rule sends
    nothing."""
    result.counters.pop("queued", None)  # the flush sends them: a finished scan holds nothing
    out = await collector.flush(rule, dry_run=dry_run)
    if not out.sent:
        return
    result.counters["notified"] = out.sent
    if dry_run:
        return
    if _about_surveys(_definition(rule)):
        delivery = survey_batch.Delivery(
            "summary", "done", "survey_summary_sent", {"people": out.sent, "surveys": out.cards}
        )
        await survey_batch.record(
            rule["id"], result.execution_id, delivery, subject_type=model.SURVEY_SUBJECT
        )
    else:
        await notices.record_summary(
            rule["id"], result.execution_id, people=out.sent, cards=out.cards
        )


async def _send_survey(
    rule: dict,
    action: dict | None,
    card_ids: list[str],
    result: ScanResult,
    batches: ScanBatches,
    *,
    once: bool,
    dry_run: bool,
) -> None:
    """The scan's one survey, inside its batch so a Rollback of the scan closes it."""
    if action is None or not card_ids:
        return
    if not dry_run and await _store(repository.get_rule, rule["id"]) is None:
        return
    batch_id: str | None = None
    try:
        if not dry_run:
            batch_id = (await batches.provide()).id
        delivery, survey_id = await survey_batch.flush(
            rule,
            action,
            card_ids,
            once=once,
            dry_run=dry_run,
            today=datetime.now(UTC).date(),
        )
    except Exception:  # noqa: BLE001 - no batch: nothing was sent, the holds stay pending
        logger.exception("Rule %s could not open its survey's batch", rule["id"])
        delivery = survey_batch.Delivery("survey", "failed", "unexpected_error")
        survey_id = None
    result.deliveries.append(delivery.as_dict())
    if delivery.state == "failed":
        result.failed += 1
    elif delivery.code == "survey_sent":
        result.counters["surveys"] = 1
    if not dry_run:
        await survey_batch.record(
            rule["id"],
            result.execution_id,
            delivery,
            batch_id=batch_id if survey_id else None,
        )


async def _send_reminders(
    rule: dict,
    action: dict | None,
    survey_ids: list[str],
    result: ScanResult,
    *,
    dry_run: bool,
) -> None:
    """One reminder per person for all the surveys the scan matched."""
    if action is None or not survey_ids:
        return
    if not dry_run and await _store(repository.get_rule, rule["id"]) is None:
        return
    delivery = await survey_reminders.flush(
        rule, action, survey_ids, dry_run=dry_run, now=datetime.now(UTC)
    )
    result.deliveries.append(delivery.as_dict())
    if delivery.state == "failed":
        result.failed += 1
    if delivery.params.get("limited"):
        result.note = "reminder_limit"
    if people := delivery.params.get("people"):
        result.counters["reminded"] = people
    if not dry_run:
        await survey_batch.record(
            rule["id"], result.execution_id, delivery, subject_type=model.SURVEY_SUBJECT
        )


async def _record_paused(
    rule: dict, definition: dict, host: str | None, result: ScanResult
) -> None:
    """For a scan stopped at a paused host, its one failed delivery row, so that it leaves a
    trace even when no card fired."""
    if host is None:
        return
    delivery = survey_batch.Delivery("webhook", "failed", "webhook_host_paused", {"host": host})
    result.note = "webhook_paused"
    result.failed += 1
    result.deliveries.append(delivery.as_dict())
    await survey_batch.record(
        rule["id"],
        result.execution_id,
        delivery,
        subject_type=model.SURVEY_SUBJECT if _about_surveys(definition) else None,
    )


async def scan(
    rule: dict,
    *,
    trigger_kind: str,
    dry_run: bool = False,
    force: bool = False,
    max_subjects: int | None = None,
    scope: CardReadScope | None = None,
    progress: Callable[[dict], None] | None = None,
) -> ScanResult:
    """Evaluate ``rule`` over the active cards of its subject type, or over the active surveys.

    A real scan is ONE execution (every run row carries the same ``execution_id``) and joins
    one mutation batch, rotated before the write budget: one Audit Log row and one Rollback
    for the scan. ``scope`` limits the cards to what a person may read (a run a person
    started); nothing widens it. ``progress`` is called after every card with ``{scanned,
    total, matched, fired, page, note}``; a failure in it is logged and the scan goes on.
    """
    definition = _definition(rule)
    result = ScanResult(execution_id=str(uuid.uuid4()))
    surveys_rule = _about_surveys(definition)
    cap = SURVEY_SCAN_LIMIT if surveys_rule else await _scan_cap(max_subjects)
    held: set[str] | None = None
    if _once(definition) and not dry_run:
        held = await _store(repository.held_subject_ids, rule["id"])
    if has_change_rows(definition.get("conditions") or {}):
        result.note = "change_conditions_need_a_live_update"
    batches = ScanBatches(rule, trigger_kind)
    total = 0
    collector = notices.Collector()
    survey = _action_of(definition, "send_survey")
    survey_cards: list[str] = []
    reminder_surveys: list[str] = []
    paused_host: str | None = None
    subjects = (
        _survey_subjects(datetime.now(UTC).date())
        if surveys_rule
        else _card_subjects(definition, need=requirements(definition), cap=cap, scope=scope)
    )
    try:
        async for page, total, subject in subjects:
            if surveys_rule and result.scanned >= cap:
                result.note = "survey_scan_limit"
                break
            result.scanned += 1
            if subject is None:
                result.failed += 1
                continue
            try:
                outcome = await run_rule(
                    rule,
                    subject,
                    trigger_kind=trigger_kind,
                    execution_id=result.execution_id,
                    dry_run=dry_run,
                    force=force,
                    batch=None if dry_run else batches,
                    held=held,
                    in_scan=True,
                    scope=scope,
                    collector=collector,
                    survey_room=len(survey_cards) < model.MAX_SURVEY_CARDS,
                )
            except Exception:  # noqa: BLE001 - one card's crash must not end the scan
                logger.exception(
                    "Scan of rule %s failed on card %s", rule["id"], subject.card["id"]
                )
                result.failed += 1
                if await _store(repository.get_rule, rule["id"]) is None:
                    break  # the rule was deleted mid-scan: nothing is left to run
                continue
            if outcome.skipped_reason in ("survey_full", "webhook_paused"):
                result.note = outcome.skipped_reason  # this card and the rest wait
                paused_host = outcome.paused_host
                break
            _tally(result, outcome, held, batches, survey_cards, reminder_surveys)
            if outcome.matched and len(result.reports) < REPORT_LIMIT:
                result.reports.append(outcome.as_dict())
            _emit_progress(progress, result, page, min(total, cap))
        await _send_survey(
            rule, survey, survey_cards, result, batches, once=_once(definition), dry_run=dry_run
        )
        await _send_reminders(
            rule,
            _action_of(definition, "remind_survey"),
            reminder_surveys,
            result,
            dry_run=dry_run,
        )
        await _record_paused(rule, definition, paused_host, result)
    finally:
        await batches.close()
        await _flush_notices(collector, rule, result, dry_run=dry_run)
    result.truncated = total > cap and not surveys_rule  # surveys say so in the note
    result.batch_ids = batches.ids
    if not dry_run and (result.fired or paused_host):
        await _store(
            repository.stamp_rule_outcome, rule["id"], "failed" if result.failed else "done"
        )
    return result


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------


def _event_card_ids(event_type: str, message: dict) -> list[str]:
    """The card ids a delivery is about, read off the message: no card is read to decide
    that there is nothing to do."""
    data = message.get("data") or {}
    if event_type.startswith("card."):
        cid = data.get("id") or message.get("card_id")
        return [str(cid)] if cid else []
    if event_type.startswith("relation."):
        return [str(data[end]) for end in ("source_id", "target_id") if data.get(end)]
    if event_type == "todo.completed":
        cid = data.get("card_id")
        return [str(cid)] if cid else []
    return []


Subjects = list[tuple[gateway.CardData, dict | None]]


async def _event_subjects(
    event_type: str, message: dict, card_ids: list[str]
) -> tuple[Subjects, set[str]]:
    """The cards a delivery is about, each with the change payload a rule may read (only a
    ``card.updated`` carries one), and the ids of every card that exists for a rule (an
    archived one among them). A card of a hidden type is not read; an archived card is kept
    as a subject only for the archive trigger."""
    changes = (message.get("data") or {}).get("changes") if event_type == "card.updated" else None
    cards = await gateway.get_cards(card_ids, include_archived=True)
    subjects = [
        (card, changes)
        for card in cards
        if card.status != "ARCHIVED" or event_type == "card.archived"
    ]
    return subjects, {card.id for card in cards}


def _relation_ends_exist(event_type: str, message: dict, existing: set[str]) -> bool:
    """A relation to a card of a hidden type does not exist for a rule: its event runs none."""
    if not event_type.startswith("relation."):
        return True
    data = message.get("data") or {}
    ends = [str(data[end]) for end in ("source_id", "target_id") if data.get(end)]
    return all(end in existing for end in ends)


async def _release_pass(
    subjects: Subjects,
    rules: list[dict],
    *,
    dispatched: set[str],
    holding: dict[str, set[str]],
) -> None:
    """End the episode of every held card this delivery took out of its rule's conditions.

    An episode does not only end on the rule's own trigger: re-approving a card publishes an
    event that is no trigger kind, and a rule triggered on ``card.created`` is satisfied by a
    later ``relation.created``. So every delivery re-checks the rules holding the card.
    """
    for card, changes in subjects:
        held = holding.get(card.id)
        if not held:
            continue
        for rule in episodes.release_candidates(
            rules, fired_rule_ids=held, card_type=card.type, dispatched=dispatched
        ):
            group = rule["definition"].get("conditions") or {}
            if has_change_rows(group) and changes is None:
                continue  # a change cannot be judged from a delivery that carries none
            try:
                subject = await build_subject(
                    card, need=requirements(rule["definition"]), changes=changes
                )
                if not conditions.evaluate(group, subject, await metamodel()):
                    await _store(repository.release_hold, rule["id"], card.id)
            except Exception:  # noqa: BLE001 - a release is housekeeping, never fatal
                logger.exception("Release check failed for rule %s on %s", rule["id"], card.id)


def _wants(rule: dict, card: gateway.CardData, event_type: str, message: dict) -> bool:
    """Is the rule about this card and, for a relation event, this relation type?"""
    definition = rule["definition"]
    if definition.get("subject_type") != card.type:
        return False
    wanted = (definition.get("trigger") or {}).get("relation_type")
    return not (
        event_type.startswith("relation.")
        and wanted
        and (message.get("data") or {}).get("type") != wanted
    )


def _without_hidden_ends(message: dict, subjects: Subjects) -> dict:
    """The event with the name of a relation end no subject was read for left out: a card of
    a hidden type does not exist for a rule, so its name reaches no template."""
    data = message.get("data") or {}
    seen = {card.id for card, _ in subjects}
    blank = {
        f"{end}_name": ""
        for end in ("source", "target")
        if data.get(f"{end}_id") and str(data[f"{end}_id"]) not in seen
    }
    return {**message, "data": {**data, **blank}} if blank else message


async def _dispatch(rules: list[dict], subjects: Subjects, event_type: str, message: dict) -> None:
    """One execution per rule and delivery: a relation event runs the rule on both ends
    under the same one."""
    message = _without_hidden_ends(message, subjects)
    executions = {r["id"]: str(uuid.uuid4()) for r in rules}
    for card, changes in subjects:
        for rule in rules:
            if not _wants(rule, card, event_type, message):
                continue
            try:
                subject = await build_subject(
                    card, need=requirements(rule["definition"]), changes=changes
                )
                await run_rule(
                    rule,
                    subject,
                    trigger_kind=event_type,
                    execution_id=executions[rule["id"]],
                    event=message,
                )
            except Exception:  # noqa: BLE001 - one rule's crash must not stop the others
                logger.exception("Event dispatch failed for rule %s", rule["id"])


def _is_delivery_for_rules(event_type: str, data: dict) -> bool:
    """A card, relation or completed-to-do delivery that no rule itself caused."""
    if data.get("origin") == gateway.ORIGIN:
        return False
    return event_type.startswith(("card.", "relation.")) or event_type == "todo.completed"


async def handle_event(message: dict) -> None:
    """Entry point for ``card.*``, ``relation.*`` and ``todo.completed`` deliveries.

    A delivery dispatches the rules triggered on its kind and re-checks the episodes of the
    rules holding the cards it touched. An event a rule itself caused is ignored.
    """
    event_type = str(message.get("event") or "")
    if not _is_delivery_for_rules(event_type, message.get("data") or {}):
        return
    stored: list[dict] = await _store(repository.list_rules, enabled=True)
    card_ids = _event_card_ids(event_type, message)
    if not stored or not card_ids:
        return
    all_rules = [{**r, "definition": _definition(r)} for r in stored]
    rules = [
        r
        for r in all_rules
        if (r["definition"].get("trigger") or {}).get("kind") == event_type
        and event_type in model.RELEASED_TRIGGERS
    ]
    holding: dict[str, set[str]] = {}
    if any(_once(r["definition"]) for r in all_rules):
        for cid in card_ids:
            holding[cid] = await _store(repository.holding_rule_ids, cid)
    if not rules and not any(holding.values()):
        return
    subjects, existing = await _event_subjects(event_type, message, card_ids)
    if _relation_ends_exist(event_type, message, existing):
        await _dispatch(rules, subjects, event_type, message)
    await _release_pass(subjects, all_rules, dispatched={r["id"] for r in rules}, holding=holding)
