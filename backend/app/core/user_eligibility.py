"""The shared account eligibility cutoff for stakeholder assignments."""

from datetime import datetime

from sqlalchemy import and_, or_
from sqlalchemy.sql.elements import ColumnElement

from app.models.user import User


def eligible_stakeholder_user(now: datetime) -> ColumnElement[bool]:
    return and_(
        User.is_active.is_(True),
        or_(User.access_expires_at.is_(None), User.access_expires_at > now),
    )
