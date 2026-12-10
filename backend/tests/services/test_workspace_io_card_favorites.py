"""Card favorites travel by user email and card reference, never local UUIDs."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, select

from app.models.card import Card
from app.models.user import User
from app.models.user_favorite import UserFavorite
from app.services.workspace_io import apply_bundle, build_bundle, parse_bundle
from tests.conftest import create_card, create_card_type, create_user


@pytest.mark.parametrize("status", ["ACTIVE", "ARCHIVED"])
async def test_favorites_round_trip_remaps_users_cards_and_preserves_existing_pair(db, status):
    actor = await create_user(db)
    owner = await create_user(db, email="favorites@example.com", role="member")
    await create_card_type(db)
    cards = [await create_card(db, name=name, status=status) for name in ("New", "Existing")]
    source_created = datetime(2024, 1, 2, tzinfo=UTC)
    target_created = datetime(2025, 3, 4, tzinfo=UTC)
    favorites = [
        UserFavorite(user_id=owner.id, card_id=card.id, created_at=source_created) for card in cards
    ]
    db.add_all(favorites)
    await db.flush()
    source_user_id = owner.id
    source_card_ids = {card.id for card in cards}
    source_favorite_ids = {row.card_id: row.id for row in favorites}
    raw = await build_bundle(db, include_archived=True)
    with parse_bundle(raw) as bundle:
        rows = bundle.sheets["CardFavorites"]
        assert {row["user_id__email"] for row in rows} == {owner.email}
        assert {row["card_id__ref"] for row in rows} == {"New", "Existing"}
        assert {row["card_id__type"] for row in rows} == {"Application"}
        assert all("user_id" not in row and "card_id" not in row for row in rows)

    await db.execute(delete(UserFavorite))
    await db.execute(delete(Card))
    await db.execute(delete(User).where(User.id == source_user_id))
    target_owner = await create_user(db, email="favorites@example.com", role="member")
    target_cards = [await create_card(db, name=name, status=status) for name in ("New", "Existing")]
    assert target_owner.id != source_user_id
    assert source_card_ids.isdisjoint(card.id for card in target_cards)
    existing = UserFavorite(
        user_id=target_owner.id, card_id=target_cards[1].id, created_at=target_created
    )
    db.add(existing)
    await db.flush()
    existing_id = existing.id
    new_id = source_favorite_ids[cards[0].id]

    for expected in [(1, 1), (0, 2)]:
        with parse_bundle(raw) as bundle:
            result = await apply_bundle(db, bundle, actor)
        assert result.total_failed == 0, result.as_dict()
        section = next(s for s in result.sections if s.sheet == "CardFavorites")
        assert (section.created, section.skipped, section.updated, section.conflict) == (
            *expected,
            0,
            0,
        )
        stored = (await db.scalars(select(UserFavorite))).all()
        assert {(row.id, row.user_id, row.card_id) for row in stored} == {
            (new_id, target_owner.id, target_cards[0].id),
            (existing_id, target_owner.id, target_cards[1].id),
        }
        assert {row.id: row.created_at for row in stored} == {
            new_id: source_created,
            existing_id: target_created,
        }


@pytest.mark.parametrize("include_archived", [False, True])
async def test_favorites_export_obeys_include_archived(db, include_archived):
    owner = await create_user(db)
    await create_card_type(db)
    active = await create_card(db, name="Active")
    archived = await create_card(db, name="Archived", status="ARCHIVED")
    db.add_all(UserFavorite(user_id=owner.id, card_id=card.id) for card in (active, archived))
    await db.flush()

    with parse_bundle(await build_bundle(db, include_archived=include_archived)) as bundle:
        expected = {"Active", "Archived"} if include_archived else {"Active"}
        assert {row["card_id__ref"] for row in bundle.sheets["CardFavorites"]} == expected
        assert bundle.manifest["sections"]["CardFavorites"] == len(expected)


async def test_legacy_bundle_without_favorites_preserves_destination_favorites(db):
    actor = await create_user(db)
    await create_card_type(db)
    card = await create_card(db)
    favorite = UserFavorite(user_id=actor.id, card_id=card.id)
    db.add(favorite)
    await db.flush()
    favorite_id = favorite.id

    with parse_bundle(await build_bundle(db)) as bundle:
        bundle.sheets.pop("CardFavorites", None)
        result = await apply_bundle(db, bundle, actor)
    assert result.total_failed == 0, result.as_dict()
    stored = (await db.scalars(select(UserFavorite))).one()
    assert (stored.id, stored.user_id, stored.card_id) == (favorite_id, actor.id, card.id)
