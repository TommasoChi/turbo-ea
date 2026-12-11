"""Workspace transfer leaves card favorites local, including archived cards."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.models.user_favorite import UserFavorite
from app.services.workspace_io import apply_bundle, build_bundle, diff_bundle, parse_bundle
from app.services.workspace_io.bundle import WorkspaceBundle
from tests.conftest import create_card, create_card_type, create_user


@pytest.mark.parametrize("status", ["ACTIVE", "ARCHIVED"])
@pytest.mark.parametrize("dry_run", [False, True], ids=["apply", "preview"])
async def test_legacy_favorites_preserve_existing_pair_and_do_not_create_new(db, status, dry_run):
    actor = await create_user(db)
    owner = await create_user(db, email="favorites@example.com", role="member")
    await create_card_type(db)
    cards = [await create_card(db, name=name, status=status) for name in ("New", "Existing")]
    target_created = datetime(2025, 3, 4, tzinfo=UTC)
    existing = UserFavorite(user_id=owner.id, card_id=cards[1].id, created_at=target_created)
    db.add(existing)
    await db.flush()
    existing_id = existing.id
    expected = (existing_id, owner.id, cards[1].id, target_created)
    rows = [
        {
            "id": str(card.id),
            "user_id__email": owner.email,
            "card_id__ref": card.name,
            "card_id__type": "Application",
            "created_at": "2024-01-02T00:00:00+00:00",
        }
        for card in cards
    ]
    bundle = WorkspaceBundle(manifest={}, sheets={"CardFavorites": rows}, assets={})
    for _ in range(2):
        result = await (diff_bundle if dry_run else apply_bundle)(db, bundle, actor)
        assert result.total_failed == 0, result.as_dict()
        section = next(s for s in result.sections if s.sheet == "CardFavorites")
        assert (section.created, section.skipped, section.updated, section.conflict) == (0, 2, 0, 0)
        assert section.skip_reasons == {"instance_local": 2}
        stored = (await db.scalars(select(UserFavorite))).one()
        assert (stored.id, stored.user_id, stored.card_id, stored.created_at) == expected


@pytest.mark.parametrize("include_archived", [False, True])
async def test_favorites_never_export_with_either_archive_option(db, include_archived):
    owner = await create_user(db)
    await create_card_type(db)
    active = await create_card(db, name="Active")
    archived = await create_card(db, name="Archived", status="ARCHIVED")
    db.add_all(UserFavorite(user_id=owner.id, card_id=card.id) for card in (active, archived))
    await db.flush()

    with parse_bundle(await build_bundle(db, include_archived=include_archived)) as bundle:
        assert "CardFavorites" not in bundle.sheets
        assert "CardFavorites" not in bundle.manifest["sections"]
        assert {row["name"] for row in bundle.rows("Cards")} == (
            {"Active", "Archived"} if include_archived else {"Active"}
        )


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
