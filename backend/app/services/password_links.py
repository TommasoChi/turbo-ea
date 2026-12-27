"""Issue and redeem single-use password setup links."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.password_links import generate_setup_token, setup_token_is_current, token_digest
from app.core.user_eligibility import session_block
from app.models.user import User


def rotate_setup_token(user: User) -> str:
    token = generate_setup_token()
    user.password_setup_token = token_digest(token)
    return token


async def setup_account(db: AsyncSession, token: str, *, redeem: bool = False) -> User | None:
    if not setup_token_is_current(token):
        return None
    stmt = select(User).where(User.password_setup_token == token_digest(token))
    if redeem:
        # A concurrent redemption waits for the winner, then no longer matches the digest.
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    user = (await db.execute(stmt)).scalar_one_or_none()
    if not user or session_block(user) or not setup_token_is_current(token):
        return None
    return user
