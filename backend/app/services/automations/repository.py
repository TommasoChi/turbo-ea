"""The only module that reads and writes the Automations tables.

Every function takes the caller's session first, flushes and never commits or rolls back: the
caller owns the transaction. Rules and runs come back as plain dicts (ids as strings, timestamps as
ISO strings) so the engine and the routes read the same keys.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import (
    ColumnElement,
    String,
    and_,
    cast,
    delete,
    distinct,
    exists,
    func,
    not_,
    or_,
    select,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.automation_hold import AutomationHold
from app.models.automation_notify_queue import AutomationNotifyQueue
from app.models.automation_notify_state import AutomationNotifyState
from app.models.automation_rule import AutomationRule
from app.models.automation_run import AutomationRun
from app.models.automation_survey_reminder import AutomationSurveyReminder
from app.models.card import Card
from app.models.survey import Survey, SurveyResponse
from app.models.user import User
from app.services.card_read_scope import CardReadScope

from . import model

_RULE_FIELDS = ("name", "description", "subject_type", "enabled", "definition", "template_key")
_RULE_COLS = (
    AutomationRule.id,
    AutomationRule.name,
    AutomationRule.description,
    AutomationRule.subject_type,
    AutomationRule.enabled,
    AutomationRule.definition,
    AutomationRule.template_key,
    AutomationRule.last_run_at,
    AutomationRule.last_outcome,
    AutomationRule.created_at,
    AutomationRule.updated_at,
    AutomationRule.created_by,
    AutomationRule.updated_by,
)
_RUN_COLS = (
    AutomationRun.id,
    AutomationRun.rule_id,
    AutomationRule.name.label("rule_name"),
    AutomationRun.subject_id,
    AutomationRun.subject_type,
    AutomationRun.subject_name,
    AutomationRun.trigger_kind,
    AutomationRun.state,
    AutomationRun.batch_id,
    AutomationRun.execution_id,
    AutomationRun.summary,
    AutomationRun.error,
    AutomationRun.started_at,
    AutomationRun.finished_at,
)
_MAX_RUNS = 500
RUN_RETENTION_DAYS = 90
# Runs that record a delivery, not an execution: counted only when they failed.
DELIVERY_KINDS = ("summary", "survey", "survey_reminder", "webhook")


def _clamp_limit(limit: int) -> int:
    return max(1, min(limit, _MAX_RUNS))


def _uid(value: uuid.UUID | str | None) -> uuid.UUID | None:
    return None if value is None else uuid.UUID(str(value))


def _out(value: Any) -> Any:
    """Ids and timestamps as the strings the routes and the engine already use."""
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _dict(row: Any) -> dict:
    return {key: _out(value) for key, value in row._mapping.items()}


def _visible_subjects(scope: CardReadScope | None) -> list[ColumnElement[bool]]:
    """Keep the rows whose card the scope reads. A row about no card (a summary) is for an
    unrestricted reader only: its card count includes cards a restricted one may not see.

    A card that was deleted answers by the type the run recorded, the way event feeds do.
    """
    if scope is None:
        return []
    card = aliased(Card)
    card_ok = scope.clause(card, mode="module")
    deleted_ok = scope.ref_clause(
        AutomationRun.subject_type, cast(AutomationRun.subject_id, String), mode="module"
    )
    if card_ok is None or deleted_ok is None:  # unrestricted
        return []
    exists_card = exists().where(card.id == AutomationRun.subject_id)
    return [
        or_(
            AutomationRun.subject_id.in_(select(card.id).where(card_ok)),
            # A NULL recorded type would pass ref_clause (it means "names no card"): fail closed.
            and_(not_(exists_card), AutomationRun.subject_type.is_not(None), deleted_ok),
        )
    ]


def _survey_rows(scope: CardReadScope | None, surveys: bool) -> list[ColumnElement[bool]]:
    """Rows about surveys (one survey, or a delivery of a rule about surveys) are only for a
    caller who asks for them (``surveys.manage``) and reads every card."""
    if surveys and (scope is None or scope.is_unrestricted(mode="module")):
        return []
    return [AutomationRun.subject_type.is_distinct_from(model.SURVEY_SUBJECT)]


# --- rules -------------------------------------------------------------------


async def list_rules(db: AsyncSession, *, enabled: bool | None = None) -> list[dict]:
    query = select(*_RULE_COLS).order_by(AutomationRule.name, AutomationRule.id)
    if enabled is not None:
        query = query.where(AutomationRule.enabled.is_(enabled))
    return [_dict(r) for r in (await db.execute(query)).all()]


async def get_rule(db: AsyncSession, rule_id: uuid.UUID | str) -> dict | None:
    row = (await db.execute(select(*_RULE_COLS).where(AutomationRule.id == _uid(rule_id)))).first()
    return _dict(row) if row else None


async def insert_rule(db: AsyncSession, *, data: dict, user_id: uuid.UUID | str | None) -> dict:
    rule = AutomationRule(
        **{k: data[k] for k in _RULE_FIELDS if k in data},
        created_by=_uid(user_id),
        updated_by=_uid(user_id),
    )
    db.add(rule)
    await db.flush()
    return await get_rule(db, rule.id) or {}


async def update_rule(
    db: AsyncSession, rule_id: uuid.UUID | str, *, data: dict, user_id: uuid.UUID | str | None
) -> dict | None:
    values = {k: data[k] for k in _RULE_FIELDS if k in data}
    updated = await db.execute(
        update(AutomationRule)
        .where(AutomationRule.id == _uid(rule_id))
        .values(**values, updated_by=_uid(user_id))
        .returning(AutomationRule.id)
        .execution_options(synchronize_session=False)
    )
    if updated.first() is None:
        return None
    return await get_rule(db, rule_id)


async def set_enabled(
    db: AsyncSession, rule_id: uuid.UUID | str, enabled: bool, user_id: uuid.UUID | str | None
) -> dict | None:
    return await update_rule(db, rule_id, data={"enabled": enabled}, user_id=user_id)


async def delete_rule(db: AsyncSession, rule_id: uuid.UUID | str) -> bool:
    """Its runs and holds go with it, through the foreign keys' cascade."""
    deleted = await db.execute(
        delete(AutomationRule)
        .where(AutomationRule.id == _uid(rule_id))
        .returning(AutomationRule.id)
        .execution_options(synchronize_session=False)
    )
    return deleted.first() is not None


async def stamp_rule_outcome(
    db: AsyncSession, rule_id: uuid.UUID | str, outcome: str, at: datetime | None = None
) -> None:
    await db.execute(
        update(AutomationRule)
        .where(AutomationRule.id == _uid(rule_id))
        .values(
            last_run_at=at or func.now(),
            last_outcome=outcome,
            updated_at=AutomationRule.updated_at,  # a run is not an edit
        )
        .execution_options(synchronize_session=False)
    )


# --- runs --------------------------------------------------------------------


async def open_run(
    db: AsyncSession,
    *,
    rule_id: uuid.UUID | str,
    execution_id: uuid.UUID | str,
    subject_id: uuid.UUID | str | None,
    subject_type: str | None,
    subject_name: str | None,
    trigger_kind: str,
) -> uuid.UUID:
    if subject_id is not None and not subject_type:
        raise ValueError("subject_type is required with a subject_id")
    run = AutomationRun(
        rule_id=_uid(rule_id),
        execution_id=_uid(execution_id),
        subject_id=_uid(subject_id),
        subject_type=subject_type,
        subject_name=(subject_name or "")[:500] or None,
        trigger_kind=trigger_kind,
        state="running",
    )
    db.add(run)
    await db.flush()
    return run.id


async def close_run(
    db: AsyncSession,
    run_id: uuid.UUID | str,
    *,
    state: str,
    summary: dict,
    error: str | None,
    batch_id: uuid.UUID | str | None,
) -> None:
    await db.execute(
        update(AutomationRun)
        .where(AutomationRun.id == _uid(run_id))
        .values(
            state=state,
            summary=summary,
            error=(error or "")[:4000] or None,
            batch_id=_uid(batch_id),
            finished_at=datetime.now(UTC),
        )
        .execution_options(synchronize_session=False)
    )


async def fail_interrupted_runs(db: AsyncSession) -> int:
    """Close the runs still ``running`` as failed, and mark their rules failed: a run lives in
    this process only, so one that is open at start-up was cut off by the restart. Returns how
    many were closed."""
    closed = await db.execute(
        update(AutomationRun)
        .where(AutomationRun.state == "running")
        .values(state="failed", error="unexpected_error", finished_at=datetime.now(UTC))
        .returning(AutomationRun.rule_id)
        .execution_options(synchronize_session=False)
    )
    rule_ids = list(closed.scalars())
    for rule_id in set(rule_ids):
        await stamp_rule_outcome(db, rule_id, "failed")
    return len(rule_ids)


async def record_delivery_run(
    db: AsyncSession,
    *,
    rule_id: uuid.UUID | str,
    execution_id: uuid.UUID | str,
    trigger_kind: str,
    state: str,
    summary: dict,
    subject_type: str | None = None,
    error: str | None = None,
    batch_id: str | None = None,
) -> None:
    """One closed run about no single subject."""
    db.add(
        AutomationRun(
            rule_id=_uid(rule_id),
            execution_id=_uid(execution_id),
            subject_type=subject_type,
            trigger_kind=trigger_kind,
            state=state,
            summary=summary,
            error=(error or "")[:4000] or None,
            batch_id=_uid(batch_id),
            finished_at=datetime.now(UTC),
        )
    )
    await db.flush()


async def record_summary_run(
    db: AsyncSession,
    *,
    rule_id: uuid.UUID | str,
    execution_id: uuid.UUID | str,
    people: int,
    cards: int,
) -> None:
    """The delivery row of a summary of queued notifications."""
    await record_delivery_run(
        db,
        rule_id=rule_id,
        execution_id=execution_id,
        trigger_kind="summary",
        state="done",
        summary={"code": "summary_sent", "people": people, "cards": cards},
    )


async def purge_runs(db: AsyncSession, *, now: datetime) -> int:
    """Delete the runs past retention; a run still ``running`` stays."""
    purged = await db.execute(
        delete(AutomationRun)
        .where(
            AutomationRun.started_at < now - timedelta(days=RUN_RETENTION_DAYS),
            AutomationRun.state != "running",
        )
        .returning(AutomationRun.id)
        .execution_options(synchronize_session=False)
    )
    return len(purged.all())


async def card_runs(db: AsyncSession, card_id: uuid.UUID, *, now: datetime) -> dict:
    """How many runs about the card are within retention, and the newest one. The caller has
    checked that the reader may read the card."""
    kept = (
        AutomationRun.subject_id == card_id,
        AutomationRun.started_at >= now - timedelta(days=RUN_RETENTION_DAYS),
    )
    count = (
        await db.execute(select(func.count()).select_from(AutomationRun).where(*kept))
    ).scalar_one()
    last = (
        await db.execute(
            _runs_query(None)
            .where(*kept)
            .order_by(AutomationRun.started_at.desc(), AutomationRun.id.desc())
            .limit(1)
        )
    ).first()
    shown = _dict(last) if last else {}
    return {
        "count": count,
        "last_state": shown.get("state"),
        "last_rule_name": shown.get("rule_name"),
        "last_started_at": shown.get("started_at"),
    }


def _runs_query(scope: CardReadScope | None, surveys: bool = False):
    return (
        select(*_RUN_COLS)
        .outerjoin(AutomationRule, AutomationRule.id == AutomationRun.rule_id)
        .where(*_visible_subjects(scope), *_survey_rows(scope, surveys))
    )


async def list_runs(
    db: AsyncSession,
    *,
    rule_id: uuid.UUID | str | None = None,
    subject_id: uuid.UUID | str | None = None,
    state: str | None = None,
    limit: int = 200,
    scope: CardReadScope | None = None,
    surveys: bool = False,
) -> list[dict]:
    query = _runs_query(scope, surveys)
    if rule_id is not None:
        query = query.where(AutomationRun.rule_id == _uid(rule_id))
    if subject_id is not None:
        query = query.where(AutomationRun.subject_id == _uid(subject_id))
    if state is not None:
        query = query.where(AutomationRun.state == state)
    query = query.order_by(AutomationRun.started_at.desc(), AutomationRun.id.desc()).limit(
        _clamp_limit(limit)
    )
    return [_dict(r) for r in (await db.execute(query)).all()]


async def get_run(
    db: AsyncSession,
    run_id: uuid.UUID | str,
    *,
    scope: CardReadScope | None = None,
    surveys: bool = False,
) -> dict | None:
    query = _runs_query(scope, surveys).where(AutomationRun.id == _uid(run_id))
    row = (await db.execute(query)).first()
    return _dict(row) if row else None


async def run_counts(
    db: AsyncSession,
    *,
    days: int = 30,
    scope: CardReadScope | None = None,
    surveys: bool = False,
) -> dict[str, int]:
    """Executions of the last ``days`` days; a failed one has at least one failed row. A
    delivery row counts only when it failed."""
    cutoff = datetime.now(UTC) - timedelta(days=days)
    row = (
        await db.execute(
            select(
                func.count(distinct(AutomationRun.execution_id)),
                func.count(distinct(AutomationRun.execution_id)).filter(
                    AutomationRun.state == "failed"
                ),
            ).where(
                AutomationRun.started_at > cutoff,
                or_(
                    AutomationRun.trigger_kind.not_in(DELIVERY_KINDS),
                    AutomationRun.state == "failed",
                ),
                *_visible_subjects(scope),
                *_survey_rows(scope, surveys),
            )
        )
    ).one()
    return {"executions": row[0], "failed": row[1]}


# --- holds -------------------------------------------------------------------


async def get_hold(
    db: AsyncSession, rule_id: uuid.UUID | str, subject_id: uuid.UUID | str
) -> dict | None:
    row = (
        await db.execute(
            select(
                AutomationHold.fingerprint,
                AutomationHold.episode,
                AutomationHold.run_id,
                AutomationHold.fired_at,
                AutomationHold.survey_pending,
            ).where(
                AutomationHold.rule_id == _uid(rule_id),
                AutomationHold.subject_id == _uid(subject_id),
            )
        )
    ).first()
    return _dict(row) if row else None


async def record_hold(
    db: AsyncSession,
    rule_id: uuid.UUID | str,
    subject_id: uuid.UUID | str,
    *,
    fingerprint: str,
    episode: str,
    run_id: uuid.UUID | str | None,
    survey_pending: bool = False,
) -> None:
    """Hold the card for the rule. A second call inside one episode keeps the episode's token."""
    stmt = insert(AutomationHold).values(
        rule_id=_uid(rule_id),
        subject_id=_uid(subject_id),
        fingerprint=fingerprint,
        episode=episode,
        run_id=_uid(run_id),
        survey_pending=survey_pending,
    )
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=[AutomationHold.rule_id, AutomationHold.subject_id],
            set_={
                "fingerprint": stmt.excluded.fingerprint,
                "run_id": stmt.excluded.run_id,
                "fired_at": func.now(),
                "survey_pending": stmt.excluded.survey_pending,
            },
        )
    )


async def settle_holds(
    db: AsyncSession, rule_id: uuid.UUID | str, subject_ids: Sequence[str]
) -> None:
    """The survey owed on these cards has gone out."""
    await db.execute(
        update(AutomationHold)
        .where(
            AutomationHold.rule_id == _uid(rule_id),
            AutomationHold.subject_id.in_([_uid(i) for i in subject_ids]),
        )
        .values(survey_pending=False)
        .execution_options(synchronize_session=False)
    )


async def release_hold(
    db: AsyncSession, rule_id: uuid.UUID | str, subject_id: uuid.UUID | str
) -> bool:
    released = await db.execute(
        delete(AutomationHold)
        .where(
            AutomationHold.rule_id == _uid(rule_id),
            AutomationHold.subject_id == _uid(subject_id),
        )
        .returning(AutomationHold.rule_id)
        .execution_options(synchronize_session=False)
    )
    return released.first() is not None


async def clear_holds(db: AsyncSession, rule_id: uuid.UUID | str) -> int:
    cleared = await db.execute(
        delete(AutomationHold)
        .where(AutomationHold.rule_id == _uid(rule_id))
        .returning(AutomationHold.rule_id)
        .execution_options(synchronize_session=False)
    )
    return len(cleared.all())


async def held_subject_ids(db: AsyncSession, rule_id: uuid.UUID | str) -> set[str]:
    rows = await db.execute(
        select(AutomationHold.subject_id).where(AutomationHold.rule_id == _uid(rule_id))
    )
    return {str(i) for i in rows.scalars()}


async def holding_rule_ids(db: AsyncSession, subject_id: uuid.UUID | str) -> set[str]:
    rows = await db.execute(
        select(AutomationHold.rule_id).where(AutomationHold.subject_id == _uid(subject_id))
    )
    return {str(i) for i in rows.scalars()}


# --- notifications -----------------------------------------------------------


async def enqueue_notice(
    db: AsyncSession,
    *,
    rule_id: uuid.UUID | str,
    user_id: uuid.UUID | str,
    card_id: uuid.UUID | str,
    card_name: str,
    title: str,
    message: str,
    summary_title: str | None,
) -> None:
    db.add(
        AutomationNotifyQueue(
            rule_id=_uid(rule_id),
            user_id=_uid(user_id),
            card_id=_uid(card_id),
            card_name=card_name[:500],
            title=title[:200],
            message=message,
            summary_title=summary_title,
        )
    )
    await db.flush()


async def queued_pairs(db: AsyncSession, *, sent_before: datetime) -> list[tuple[str, str]]:
    """(rule, person) with something queued and no notification after ``sent_before``,
    oldest first."""
    queue, state = AutomationNotifyQueue, AutomationNotifyState
    rows = await db.execute(
        select(queue.rule_id, queue.user_id)
        .outerjoin(state, and_(state.rule_id == queue.rule_id, state.user_id == queue.user_id))
        .where(or_(state.last_sent_at.is_(None), state.last_sent_at <= sent_before))
        .group_by(queue.rule_id, queue.user_id)
        .order_by(func.min(queue.created_at), queue.rule_id, queue.user_id)
    )
    return [(str(rule_id), str(user_id)) for rule_id, user_id in rows.all()]


async def lock_queued(
    db: AsyncSession, rule_id: uuid.UUID | str, user_id: uuid.UUID | str
) -> list[dict]:
    """The pair's queued rows, oldest first, locked; rows another sender holds are skipped."""
    queue = AutomationNotifyQueue
    rows = await db.execute(
        select(*queue.__table__.columns)
        .where(queue.rule_id == _uid(rule_id), queue.user_id == _uid(user_id))
        .order_by(queue.created_at, queue.id)
        .with_for_update(skip_locked=True)
    )
    return [_dict(r) for r in rows.all()]


async def delete_queued(db: AsyncSession, ids: Sequence[str]) -> None:
    await db.execute(
        delete(AutomationNotifyQueue)
        .where(AutomationNotifyQueue.id.in_([_uid(i) for i in ids]))
        .execution_options(synchronize_session=False)
    )


async def last_notice_sent(
    db: AsyncSession, rule_id: uuid.UUID | str, user_id: uuid.UUID | str
) -> datetime | None:
    return (
        await db.execute(
            select(AutomationNotifyState.last_sent_at).where(
                AutomationNotifyState.rule_id == _uid(rule_id),
                AutomationNotifyState.user_id == _uid(user_id),
            )
        )
    ).scalar_one_or_none()


async def _write_notice_sent(
    db: AsyncSession,
    rule_id: uuid.UUID | str,
    user_id: uuid.UUID | str,
    now: datetime,
    *where: ColumnElement[bool],
) -> bool:
    stmt = insert(AutomationNotifyState).values(
        rule_id=_uid(rule_id), user_id=_uid(user_id), last_sent_at=now
    )
    written = await db.execute(
        stmt.on_conflict_do_update(
            index_elements=[AutomationNotifyState.rule_id, AutomationNotifyState.user_id],
            set_={"last_sent_at": stmt.excluded.last_sent_at, "updated_at": func.now()},
            where=and_(*where) if where else None,
        ).returning(AutomationNotifyState.rule_id)
    )
    return written.first() is not None


async def claim_quiet_period(
    db: AsyncSession,
    rule_id: uuid.UUID | str,
    user_id: uuid.UUID | str,
    *,
    now: datetime,
    sent_before: datetime,
) -> bool:
    """Stamp ``now`` only if nothing was sent after ``sent_before``; of two concurrent
    callers exactly one gets True."""
    return await _write_notice_sent(
        db, rule_id, user_id, now, AutomationNotifyState.last_sent_at <= sent_before
    )


async def stamp_notice_sent(
    db: AsyncSession, rule_id: uuid.UUID | str, user_id: uuid.UUID | str, *, now: datetime
) -> None:
    await _write_notice_sent(db, rule_id, user_id, now)


# --- survey reminders --------------------------------------------------------


async def due_survey_requests(
    db: AsyncSession,
    survey_ids: Sequence[str],
    *,
    before: datetime,
    now: datetime,
    max_reminders: int,
    after: tuple[datetime, str] | None,
    limit: int,
) -> list[dict]:
    """A page of the unanswered requests a reminder may still go to, oldest survey first.
    ``after`` is the (``sent_at``, ``response_id``) of the previous page's last row. Whoever can
    no longer be reminded is left out here, so that they never fill a page."""
    counts = AutomationSurveyReminder
    query = (
        select(
            SurveyResponse.id.label("response_id"),
            Survey.sent_at,
            Survey.id.label("survey_id"),
            Survey.name.label("survey_name"),
            SurveyResponse.card_id,
            SurveyResponse.user_id,
        )
        .join(Survey, Survey.id == SurveyResponse.survey_id)
        .join(Card, Card.id == SurveyResponse.card_id)
        .join(User, User.id == SurveyResponse.user_id)
        .outerjoin(
            counts,
            and_(
                counts.survey_id == SurveyResponse.survey_id,
                counts.user_id == SurveyResponse.user_id,
            ),
        )
        .where(
            Survey.id.in_([_uid(i) for i in survey_ids]),
            Survey.status == "active",
            Survey.sent_at < before,
            SurveyResponse.status == "pending",
            Card.status == "ACTIVE",
            User.is_active.is_(True),
            or_(User.access_expires_at.is_(None), User.access_expires_at >= now),
            or_(
                counts.user_id.is_(None),
                and_(counts.last_sent_at < before, counts.reminders < max_reminders),
            ),
        )
        .order_by(Survey.sent_at, SurveyResponse.id)
        .limit(limit)
    )
    if after is not None:
        sent_at, response_id = after
        query = query.where(
            tuple_(Survey.sent_at, SurveyResponse.id) > tuple_(sent_at, _uid(response_id))
        )
    return [
        {key: str(v) if isinstance(v, uuid.UUID) else v for key, v in row._mapping.items()}
        for row in (await db.execute(query)).all()
    ]


async def claim_reminders(
    db: AsyncSession,
    user_id: uuid.UUID | str,
    survey_ids: Sequence[str],
    *,
    now: datetime,
    before: datetime,
    max_reminders: int,
) -> set[str]:
    """Count one reminder of the person for each survey still owed one, and return those
    surveys: of two concurrent callers only one gets a given survey."""
    if not survey_ids:
        return set()
    counts = AutomationSurveyReminder
    # In survey order, so that two callers lock the rows alike and cannot deadlock.
    stmt = insert(counts).values(
        [
            {"survey_id": survey_id, "user_id": _uid(user_id), "reminders": 1, "last_sent_at": now}
            for survey_id in sorted({uuid.UUID(str(i)) for i in survey_ids})
        ]
    )
    claimed = await db.execute(
        stmt.on_conflict_do_update(
            index_elements=[counts.survey_id, counts.user_id],
            set_={
                "reminders": counts.reminders + 1,
                "last_sent_at": stmt.excluded.last_sent_at,
                "updated_at": func.now(),
            },
            where=and_(counts.last_sent_at < before, counts.reminders < max_reminders),
        ).returning(counts.survey_id)
    )
    return {str(i) for i in claimed.scalars()}
