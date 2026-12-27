from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, path_uuid_or_404
from app.database import get_db
from app.models.card import Card
from app.models.user import User
from app.models.user_favorite import UserFavorite
from app.schemas.uuid_path import UUIDPath
from app.services.card_read_scope import CardReadScope, require_card_readable

router = APIRouter(prefix="/favorites", tags=["favorites"])


@router.get("")
async def list_favorites(
    type: str | None = Query(None, max_length=100, description="Filter by card type key"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """List current user's favorite cards."""
    # A favourite on a card now hidden from the user (a View deny added after
    # it was starred) is left out rather than deleted — it reappears if the
    # deny is lifted.
    read_scope = await CardReadScope.load(db, user)
    stmt = (
        select(UserFavorite)
        .join(Card, UserFavorite.card_id == Card.id)
        .where(UserFavorite.user_id == user.id, *read_scope.where(Card, mode="module"))
        .order_by(UserFavorite.created_at.desc())
    )

    if type:
        stmt = stmt.where(Card.type == type)

    result = await db.execute(stmt)
    favorites = result.scalars().all()

    return [
        {
            "id": str(f.id),
            "card_id": str(f.card_id),
            "created_at": f.created_at.isoformat() if f.created_at else None,
        }
        for f in favorites
    ]


@router.post("/{card_id}", status_code=201)
async def add_favorite(
    card_id: UUIDPath,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Add a card to favorites. Idempotent — returns 200 if already favorited."""
    cid = path_uuid_or_404(card_id)

    # Verify the card exists and is visible to the caller
    await require_card_readable(db, user, cid, mode="module")

    # Check if already favorited
    existing = await db.execute(
        select(UserFavorite).where(
            UserFavorite.user_id == user.id,
            UserFavorite.card_id == cid,
        )
    )
    if existing.scalar_one_or_none():
        return {"status": "already_favorited"}

    fav = UserFavorite(user_id=user.id, card_id=cid)
    db.add(fav)
    await db.commit()

    return {
        "id": str(fav.id),
        "card_id": str(fav.card_id),
        "created_at": fav.created_at.isoformat() if fav.created_at else None,
    }


@router.delete("/{card_id}", status_code=204)
async def remove_favorite(
    card_id: UUIDPath,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Remove a card from favorites."""
    cid = path_uuid_or_404(card_id)
    result = await db.execute(
        select(UserFavorite).where(
            UserFavorite.user_id == user.id,
            UserFavorite.card_id == cid,
        )
    )
    fav = result.scalar_one_or_none()
    if not fav:
        raise HTTPException(404, "Favorite not found")

    await db.delete(fav)
    await db.commit()
