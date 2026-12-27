"""Account eligibility for sessions and stakeholder assignments."""

from datetime import UTC, datetime

from sqlalchemy import and_, or_
from sqlalchemy.sql.elements import ColumnElement

from app.models.user import User


def session_block(user: User) -> tuple[str, str] | None:
    """Why ``user`` may not be handed a session: ``(reason, detail)``, or None.

    The reason is the audit log's code; the detail is the 403 body. Shared by
    ``_issue_session`` and the routes that record the refusal before calling it.
    """
    if not user.is_active:
        return "inactive", "Account disabled"
    expires = user.access_expires_at
    now = datetime.now(UTC)
    if expires is not None and expires < now:
        return "expired", "Account access has expired"
    return None


def eligible_stakeholder_user(now: datetime) -> ColumnElement[bool]:
    return and_(
        User.is_active.is_(True),
        or_(User.access_expires_at.is_(None), User.access_expires_at > now),
    )
