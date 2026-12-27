"""Issue and redeem single-use password links for local accounts."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.password_links import generate_setup_token, setup_token_is_current, token_digest
from app.core.user_eligibility import session_block
from app.models.user import User


def invalidate(user: User) -> None:
    user.password_setup_token = None
    user.password_reset_token = None
    user.password_reset_expires_at = None


def rotate_setup_token(user: User) -> str:
    token = generate_setup_token()
    user.password_setup_token = token_digest(token)
    return token


async def _local_account(
    db: AsyncSession, match: ColumnElement[bool], *, redeem: bool
) -> User | None:
    stmt = select(User).where(User.auth_provider == "local", match)
    if redeem:
        # A concurrent redemption waits for the winner, then no longer matches the digest.
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return (await db.execute(stmt)).scalar_one_or_none()


async def reset_account(db: AsyncSession, token: str, *, redeem: bool = False) -> User | None:
    return await _local_account(db, User.password_reset_token == token_digest(token), redeem=redeem)


async def setup_account(db: AsyncSession, token: str, *, redeem: bool = False) -> User | None:
    if not setup_token_is_current(token):
        return None
    user = await _local_account(db, User.password_setup_token == token_digest(token), redeem=redeem)
    if not user or session_block(user) or not setup_token_is_current(token):
        return None
    return user
