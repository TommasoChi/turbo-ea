"""Keep a permanent administrator across local and directory account changes."""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


async def lock_changes(db: AsyncSession) -> None:
    """Serialize decisions before locking individual accounts, until commit or rollback."""
    # The two-integer namespace is separate from registration and relation locks.
    await db.execute(select(func.pg_advisory_xact_lock(0x41524541, 1)))


async def allows_removal(db: AsyncSession, targets: Sequence[User], *, remove_role: bool) -> bool:
    """Called under lock_changes for deletion, demotion or deactivation.

    Only protect the permanent floor when the change would lower it. An account
    with an expiry can always be disabled, even on an installation in recovery.
    Deleting or demoting the last admin record would also remove the recovery path.
    """
    admins = [u for u in targets if u.role == "admin"]
    permanent = any(u.is_active and u.access_expires_at is None for u in admins)
    if not admins or (not permanent and not remove_role):
        return True
    remaining = select(User.id).where(User.role == "admin", User.id.not_in([u.id for u in admins]))
    if permanent:
        remaining = remaining.where(User.is_active.is_(True), User.access_expires_at.is_(None))
    return await db.scalar(remaining.limit(1)) is not None
