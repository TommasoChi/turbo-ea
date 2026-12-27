from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import UUID, ColumnElement, case, cast, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, path_uuid_or_404
from app.database import get_db
from app.models.card import Card
from app.models.notification import Notification
from app.models.survey import Survey, SurveyResponse
from app.models.todo import Todo
from app.models.user import User
from app.schemas.uuid_path import UUIDPath
from app.services import notification_service
from app.services.card_read_scope import CANONICAL_UUID, CardReadScope
from app.services.card_scope import MAX_PAGE
from app.services.permission_service import PermissionService

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _notif_to_dict(n: Notification) -> dict:
    return {
        "id": str(n.id),
        "user_id": str(n.user_id),
        "type": n.type,
        "title": n.title,
        "message": n.message,
        "link": n.link,
        "is_read": n.is_read,
        "data": n.data or {},
        "card_id": str(n.card_id) if n.card_id else None,
        "actor_id": str(n.actor_id) if n.actor_id else None,
        "actor_name": n.actor.display_name if n.actor else None,
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


def _summary_names_unreadable_card(clause: ColumnElement[bool] | None) -> ColumnElement[bool]:
    """An automation summary has no ``card_id``: it names the cards in ``data.card_ids``."""
    listed = func.jsonb_array_elements_text(Notification.data["card_ids"]).table_valued("value")
    # CASE guards the cast: a malformed stored id matches no card instead of raising.
    card_id = cast(case((listed.c.value.op("~*")(CANONICAL_UUID), listed.c.value)), UUID)
    readable = exists().where(Card.id == card_id, *(() if clause is None else (clause,)))
    return exists(select(listed.c.value).where(~readable))


async def _readable_notifications(db: AsyncSession, user: User) -> tuple[ColumnElement[bool], ...]:
    """Keep notifications about a card hidden from the user out of the bell.

    The rows stay: they come back if the card-type View deny is lifted.
    """
    read_scope = await CardReadScope.load(db, user)
    clause = read_scope.clause(Card, mode="module")
    # A deleted card is unreadable too, so a summary is checked for unrestricted readers as well.
    summaries = or_(
        Notification.type != "automation_notice",
        ~_summary_names_unreadable_card(clause),
    )
    conditions = [summaries]
    if clause is not None:
        conditions.append(
            or_(
                Notification.card_id.is_(None),
                Notification.card_id.in_(select(Card.id).where(clause)),
            )
        )
    return tuple(conditions)


@router.get("")
async def list_notifications(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    is_read: bool | None = Query(None),
    page: int = Query(1, ge=1, le=MAX_PAGE),
    page_size: int = Query(50, ge=1, le=200),
):
    """List notifications for the current user."""
    await PermissionService.require_permission(db, user, "notifications.manage")
    readable = await _readable_notifications(db, user)
    q = (
        select(Notification)
        .where(Notification.user_id == user.id, *readable)
        .options(selectinload(Notification.actor))
        .order_by(Notification.created_at.desc())
    )
    if is_read is not None:
        q = q.where(Notification.is_read == is_read)

    # Count
    count_q = select(func.count(Notification.id)).where(Notification.user_id == user.id, *readable)
    if is_read is not None:
        count_q = count_q.where(Notification.is_read == is_read)
    total = (await db.execute(count_q)).scalar() or 0

    # Paginate
    q = q.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(q)
    items = [_notif_to_dict(n) for n in result.scalars().all()]

    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/unread-count")
async def unread_count(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await PermissionService.require_permission(db, user, "notifications.manage")
    count = (
        await db.execute(
            select(func.count(Notification.id)).where(
                Notification.user_id == user.id,
                Notification.is_read == False,  # noqa: E712
                *await _readable_notifications(db, user),
            )
        )
    ).scalar() or 0
    return {"count": count}


@router.get("/badge-counts")
async def badge_counts(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Return counts for nav-bar badge dots: open todos and pending surveys."""
    await PermissionService.require_permission(db, user, "notifications.manage")
    # Count only open todos *assigned to* the user — the badge represents
    # "things I need to do". Todos the user created for someone else live on
    # the "Created by me" tab but must not inflate this actionable count.
    # Scheduled (dormant recurring) occurrences are excluded by the open
    # filter and surface under the Tasks page's "Upcoming" filter instead.
    # Matches the dashboard's open-todos list (also assigned-only).
    open_todos = (
        await db.execute(
            select(func.count(Todo.id)).where(
                Todo.status == "open",
                Todo.assigned_to == user.id,
            )
        )
    ).scalar() or 0

    pending_surveys = (
        await db.execute(
            select(func.count(SurveyResponse.id))
            .join(Survey, SurveyResponse.survey_id == Survey.id)
            .where(
                SurveyResponse.user_id == user.id,
                SurveyResponse.status == "pending",
                Survey.status == "active",
            )
        )
    ).scalar() or 0

    return {"open_todos": open_todos, "pending_surveys": pending_surveys}


@router.patch("/{notification_id}/read")
async def mark_read(
    notification_id: UUIDPath,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await PermissionService.require_permission(db, user, "notifications.manage")
    ok = await notification_service.mark_as_read(db, path_uuid_or_404(notification_id), user.id)
    if not ok:
        raise HTTPException(404, "Notification not found")
    await db.commit()
    return {"ok": True}


@router.post("/mark-all-read")
async def mark_all_read(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await PermissionService.require_permission(db, user, "notifications.manage")
    count = await notification_service.mark_all_as_read(db, user.id)
    await db.commit()
    return {"marked": count}
