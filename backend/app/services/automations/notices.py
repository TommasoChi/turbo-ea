"""The only path a rule's notification takes: one per person, rule and delivery, never one
per card.

A scan collects what its actions want to say (:class:`Collector`) and sends it once at its
end. An event sends the first notification of a quiet period at once and queues what follows
within the grouping window; :func:`flush_queue` sends the queue as one summary per person and
rule. A person is told only about cards they can read, checked when the notification is sent.

Delivery is at most once: the queue and the quiet period are committed before the send, so a
crash in between loses the notification and never doubles it.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session

from . import gateway, repository, settings, templating

logger = logging.getLogger("app.services.automations")

MAX_TITLE = 200
MAX_MESSAGE = 2000
MAX_LINES = 10  # per-card detail lines in a summary
FIRST_LINE_BUDGET = 90  # what the bell shows of the message
# shortcut: count may exceed the ids; a card hidden past the cap is counted, not named (PR plan)
MAX_LISTED_IDS = 50

#: A line break in a title fails the e-mail that uses it as its subject.
_BREAKS = re.compile(r"[\s\x00-\x1f\x7f-\x9f]+")

#: Which delivery path a notification comes by.
_Path = Literal["event", "tick", "scan"]


@dataclass(frozen=True)
class Notice:
    """What a rule wants to tell one person about one card."""

    user_id: str
    card_id: str
    card_name: str
    title: str
    message: str
    summary_title: str | None = None


@dataclass(frozen=True)
class SurveyNotice:
    """What a rule about surveys wants to tell one person about one survey."""

    user_id: str
    survey_id: str
    survey_name: str
    title: str
    message: str
    summary_title: str | None = None


@dataclass(frozen=True)
class Composed:
    title: str
    message: str
    link: str | None
    #: ``None`` for a summary of several cards.
    card_id: str | None
    data: dict[str, Any]


@dataclass(frozen=True)
class Sent:
    #: People a notification was handed over for.
    sent: int = 0
    #: People who will get it in a later summary.
    queued: int = 0
    #: Cards the sent notifications cover (surveys, for a rule about surveys).
    cards: int = 0


@dataclass(frozen=True)
class Flushed:
    rule_id: str
    people: int
    cards: int


@dataclass(frozen=True)
class _Outcome:
    cards: frozenset[str] = frozenset()  # of the notification sent, if one was
    queued: bool = False


def _unbroken(text: str) -> str:
    return _BREAKS.sub(" ", text).strip()


def one_line(title: str) -> str:
    return _unbroken(title)[:MAX_TITLE]


def names_line(names: list[str]) -> str:
    names = [_unbroken(name) for name in names]
    shown = names[:1]
    for name in names[1:]:
        if len(", ".join([*shown, name])) > FIRST_LINE_BUDGET:
            break
        shown.append(name)
    rest = len(names) - len(shown)
    return ", ".join(shown) + (f" +{rest}" if rest else "")


def _line(item: Notice) -> str:
    title, name = _unbroken(item.title), _unbroken(item.card_name)
    if not title:
        return f"• {name}"
    if name.lower() in title.lower():
        return f"• {title}"
    return f"• {name} — {title}"


def _summary(
    rule_name: str, template: str | None, placeholder: str, names: list[str], lines: list[str]
) -> tuple[str, str]:
    """A summary's title and message: the names, as many whole ``lines`` as fit, then ``+N``."""
    first = names_line(names)
    title = templating.render(
        template or "", {"rule": {"name": rule_name}, "count": len(names), placeholder: first}
    ).strip()
    lines = lines[:MAX_LINES]

    def body() -> str:
        hidden = len(names) - len(lines)
        return "\n".join([first, *lines, *([f"+{hidden}"] if hidden else [])])

    while len(body()) > MAX_MESSAGE and lines:
        lines.pop()
    return one_line(title or f"{rule_name} ({len(names)})"), body()[:MAX_MESSAGE]


def compose(rule: dict, notices: list[Notice]) -> Composed:
    """Everything one person is owed for ``rule`` as one notification: a single card keeps its
    own title, message and link; several become a summary."""
    items = list({n.card_id: n for n in notices}.values())  # newest text, first position
    if not items:
        raise ValueError("nothing to compose")
    rule_id, rule_name = str(rule["id"]), str(rule.get("name") or "")
    if len(items) == 1:
        one = items[0]
        return Composed(
            title=one_line(one.title) or one_line(rule_name),
            message=one.message[:MAX_MESSAGE],
            link=f"/cards/{one.card_id}",
            card_id=one.card_id,
            # The bell's read filter needs the id: deleting the card nulls ``card_id``.
            data={"rule_id": rule_id, "card_ids": [one.card_id]},
        )

    title, message = _summary(
        rule_name,
        next((n.summary_title for n in items if n.summary_title), None),
        "cards",
        [n.card_name for n in items],
        [_line(n) for n in items],
    )
    return Composed(
        title=title,
        message=message,
        link=f"/admin/automations/activity?rule={rule_id}",
        card_id=None,
        data={
            "open": "detail",
            "rule_id": rule_id,
            "rule_name": rule_name,
            "count": len(items),
            "card_ids": [n.card_id for n in items[:MAX_LISTED_IDS]],
        },
    )


def compose_surveys(rule: dict, notices: list[SurveyNotice]) -> Composed:
    """Everything one person is owed about surveys as one notification."""
    items = list({n.survey_id: n for n in notices}.values())
    rule_id, rule_name = str(rule["id"]), str(rule.get("name") or "")
    ids = [n.survey_id for n in items]
    data: dict[str, Any] = {"rule_id": rule_id, "survey_ids": ids}
    if len(items) == 1:
        one = items[0]
        data["survey_id"] = one.survey_id  # deleting the survey finds its notifications by this
        return Composed(
            title=one_line(one.title) or one_line(rule_name),
            message=one.message[:MAX_MESSAGE],
            link=f"/admin/surveys/{one.survey_id}/results",
            card_id=None,
            data=data,
        )
    title, message = _summary(
        rule_name,
        next((n.summary_title for n in items if n.summary_title), None),
        "surveys",
        [n.survey_name for n in items],
        [f"• {_unbroken(n.title) or _unbroken(n.survey_name)}" for n in items],
    )
    return Composed(
        title=title,
        message=message,
        link="/admin/surveys",
        card_id=None,
        data=data,
    )


async def _tell_about_surveys(rule: dict, owed: list[SurveyNotice], *, dry_run: bool) -> Sent:
    """One notification per person who can manage surveys, never queued."""
    sent = 0
    surveys: set[str] = set()
    for user_id, mine in _by_user(owed).items():
        try:
            async with async_session() as db:
                if not dry_run and await repository.get_rule(db, rule["id"]) is None:
                    break
                if not await gateway.can_manage_surveys(db, user_id):
                    continue
            if not dry_run:
                composed = compose_surveys(rule, mine)
                await gateway.send_notices([{"user_id": user_id, **asdict(composed)}])
            sent += 1
            surveys.update(n.survey_id for n in mine)
        except Exception:  # noqa: BLE001 - logged; the next person is still owed theirs
            logger.exception("Notification of rule %s to %s failed", rule["id"], user_id)
    return Sent(sent=sent, cards=len(surveys))


def _by_user[N: (Notice, SurveyNotice)](notices: Sequence[N]) -> dict[str, list[N]]:
    out: dict[str, list[N]] = {}
    for n in notices:
        out.setdefault(n.user_id, []).append(n)
    return out


def _clipped(rule: dict, n: Notice) -> Notice:
    title = one_line(n.title) or one_line(str(rule.get("name") or ""))
    return replace(n, title=title, message=n.message[:MAX_MESSAGE])


async def _window() -> timedelta:
    async with async_session() as db:
        return timedelta(minutes=(await settings.load(db)).notify_window_minutes)


async def _enqueue(db: AsyncSession, rule_id: str, notices: list[Notice]) -> None:
    for n in notices:
        await repository.enqueue_notice(db, rule_id=rule_id, **asdict(n))


async def _deliver_one(
    rule_id: str,
    user_id: str,
    new: list[Notice],
    *,
    kind: _Path,
    window: timedelta,
    now: datetime,
) -> _Outcome:
    """One person's delivery: queue, or take what is queued with the new notices, check what
    they can read, take the quiet period, commit, and only then send."""
    async with async_session() as db:
        rule = await repository.get_rule(db, rule_id)
        if rule is None:
            return _Outcome()
        new = [_clipped(rule, n) for n in new]
        if kind == "event" and window:
            last = await repository.last_notice_sent(db, rule_id, user_id)
            if last is not None and last > now - window:
                await _enqueue(db, rule_id, new)
                await db.commit()
                return _Outcome(queued=True)
        rows = await repository.lock_queued(db, rule_id, user_id)
        owed = [
            Notice(
                user_id,
                r["card_id"],
                r["card_name"],
                r["title"],
                r["message"],
                r["summary_title"],
            )
            for r in rows
        ] + new
        if not owed:
            return _Outcome()
        readable = await gateway.readable_for(db, user_id, [n.card_id for n in owed]) or set()
        keep = [n for n in owed if n.card_id in readable]
        if keep:
            # A scan never claims: a nightly one would push the queued rows back every night.
            if kind == "scan" or not window:
                await repository.stamp_notice_sent(db, rule_id, user_id, now=now)
            elif not await repository.claim_quiet_period(
                db, rule_id, user_id, now=now, sent_before=now - window
            ):
                await _enqueue(db, rule_id, new)
                await db.commit()
                return _Outcome(queued=bool(new))
        await repository.delete_queued(db, [r["id"] for r in rows])
        owing = compose(rule, keep) if keep else None
        # A summary links to the Activity page, which the e-mail would offer to anybody.
        if owing and owing.card_id is None:
            if not await gateway.can_see_automations(db, user_id):
                owing = replace(owing, link=None)
        await db.commit()
    if owing is None:
        return _Outcome()
    await gateway.send_notices([{"user_id": user_id, **asdict(owing)}])
    return _Outcome(cards=frozenset(n.card_id for n in keep))


async def _attempt(
    rule_id: str,
    user_id: str,
    new: list[Notice],
    *,
    kind: _Path,
    window: timedelta,
    now: datetime,
) -> _Outcome:
    """:func:`_deliver_one`, where one person's failure does not stop the others."""
    try:
        return await _deliver_one(rule_id, user_id, new, kind=kind, window=window, now=now)
    except Exception:  # noqa: BLE001 - logged; the next person is still owed theirs
        logger.exception("Notification of rule %s to %s failed", rule_id, user_id)
        return _Outcome()


def _sent(outcomes: list[_Outcome]) -> Sent:
    return Sent(
        sent=sum(bool(o.cards) for o in outcomes),
        queued=sum(o.queued for o in outcomes),
        cards=len(frozenset().union(*(o.cards for o in outcomes))),
    )


async def _deliver_all(rule: dict, people: dict[str, list[Notice]], *, kind: _Path) -> Sent:
    window, now = await _window(), datetime.now(UTC)
    return _sent(
        [
            await _attempt(str(rule["id"]), user_id, owed, kind=kind, window=window, now=now)
            for user_id, owed in people.items()
        ]
    )


async def send_or_queue(rule: dict, notices: list[Notice]) -> Sent:
    """The event path: send now, or queue inside the person's quiet period."""
    return await _deliver_all(rule, _by_user(notices), kind="event")


class Collector:
    """The scan path: one notification per person once the scan has seen every card."""

    def __init__(self) -> None:
        self._notices: list[Notice] = []
        self._surveys: list[SurveyNotice] = []

    def add(self, notice: Notice | SurveyNotice) -> None:
        if isinstance(notice, SurveyNotice):
            self._surveys.append(notice)
        else:
            self._notices.append(notice)

    async def flush(self, rule: dict, *, dry_run: bool) -> Sent:
        """A dry run counts who would be told and takes, stamps and sends nothing; its rule
        may be a draft with no row."""
        if self._surveys:  # a rule is about cards or about surveys, never both
            return await _tell_about_surveys(rule, self._surveys, dry_run=dry_run)
        people = _by_user(self._notices)
        if not people:
            return Sent()
        if not dry_run:
            return await _deliver_all(rule, people, kind="scan")
        outcomes = []
        for user_id, owed in people.items():
            try:
                async with async_session() as db:
                    ids = await gateway.readable_for(db, user_id, [n.card_id for n in owed])
                outcomes.append(_Outcome(cards=frozenset(ids or ())))
            except Exception:  # noqa: BLE001 - as in a real flush
                logger.exception("Test notification count for %s failed", user_id)
        return _sent(outcomes)


async def flush_queue(now: datetime) -> list[Flushed]:
    """The minute tick: one summary per person and rule whose quiet period has ended. One
    entry per rule that sent something."""
    window = await _window()
    async with async_session() as db:
        pairs = await repository.queued_pairs(db, sent_before=now - window)
    by_rule: dict[str, list[_Outcome]] = {}
    for rule_id, user_id in pairs:
        outcome = await _attempt(rule_id, user_id, [], kind="tick", window=window, now=now)
        if outcome.cards:
            by_rule.setdefault(rule_id, []).append(outcome)
    flushed = []
    for rule_id, outcomes in by_rule.items():
        total = _sent(outcomes)
        flushed.append(Flushed(rule_id, people=total.sent, cards=total.cards))
    return flushed


async def record_summary(
    rule_id: str, execution_id: str | uuid.UUID, *, people: int, cards: int
) -> None:
    """The Activity row of a grouped delivery. Never raises: the notifications are already
    out, and the rule may have been deleted since."""
    try:
        async with async_session() as db:
            await repository.record_summary_run(
                db, rule_id=rule_id, execution_id=execution_id, people=people, cards=cards
            )
            await db.commit()
    except Exception:  # noqa: BLE001 - logged; the next rule still gets its row
        logger.exception("No summary row for rule %s", rule_id)
