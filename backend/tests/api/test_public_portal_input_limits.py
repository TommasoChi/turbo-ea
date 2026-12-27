"""Bounds on public inputs must not bypass the portal gate or change sort fallbacks."""

from uuid import UUID

import pytest

from app.api.v1 import card_logos
from app.models.app_settings import AppSettings
from app.models.card_logo import CardLogo
from app.models.web_portal import WebPortal
from tests.conftest import create_card, create_card_type

PUBLIC = "/api/v1/web-portals/public"
TAG = str(UUID(int=1))


@pytest.fixture
async def portal(db):
    await create_card_type(db, allow_card_logo=True)
    row = WebPortal(name="Public", slug="apps", card_type="Application", is_published=True)
    db.add(row)
    await db.flush()
    return row


@pytest.mark.parametrize(
    ("route", "name", "at_limit"),
    (
        ("cards", "search", "\u00e9" * 200),
        ("cards", "subtype", "s" * 100),
        ("cards", "related_type", "r" * 100),
        ("cards", "related_id", UUID(int=1).urn),
        ("cards", "tag_ids", "x" * 8192),
        ("relation-options", "type_key", "k" * 100),
    ),
)
async def test_public_query_character_boundaries(client, portal, route, name, at_limit):
    path = f"{PUBLIC}/{portal.slug}/{route}"
    assert (await client.get(path, params={name: at_limit})).status_code == 200
    response = await client.get(path, params={name: at_limit + "x"})
    assert response.status_code == 422
    assert name in response.json()["detail"]


async def test_csv_limit_counts_values_before_deduplication(client, portal):
    path = f"{PUBLIC}/{portal.slug}/cards"
    tags = ",".join([TAG] * 200)
    assert (await client.get(path, params={"tag_ids": tags})).status_code == 200
    response = await client.get(path, params={"tag_ids": tags + "," + TAG})
    assert response.status_code == 422
    assert "tag_ids" in response.json()["detail"]


async def test_portal_access_precedes_size_errors(client, db, portal):
    portal.access_mode = "sso"
    await db.flush()
    for route, params in (
        ("cards", {"search": "x" * 201}),
        ("cards", {"tag_ids": ",".join([TAG] * 201)}),
        ("relation-options", {"type_key": "x" * 101}),
        ("ppm/portfolio", {"group_by": "x" * 109}),
        ("cards/" + "x" * 46 + "/logo", {}),
        ("bpm/processes/" + "x" * 46 + "/flow", {}),
    ):
        locked = await client.get(f"{PUBLIC}/{portal.slug}/{route}", params=params)
        assert locked.status_code == 401, route
        assert locked.json()["detail"] == "portal_locked"
        missing = await client.get(f"{PUBLIC}/missing/{route}", params=params)
        assert missing.status_code == 404, route


async def test_unknown_sort_still_falls_back_to_name_ascending(client, db, portal):
    await create_card(db, name="Zulu", alias="A")
    await create_card(db, name="Alpha", alias="Z")
    path = f"{PUBLIC}/{portal.slug}/cards"
    for params, names in (
        # A real column outside the public allowlist must not influence the order.
        ({"sort_by": "alias", "sort_dir": "unknown"}, ["Alpha", "Zulu"]),
        ({"sort_by": "name", "sort_dir": "desc"}, ["Zulu", "Alpha"]),
    ):
        response = await client.get(path, params=params)
        assert response.status_code == 200
        assert [item["name"] for item in response.json()["items"]] == names


async def test_portfolio_group_by_allows_the_subtype_prefix(client, db, portal):
    path = f"{PUBLIC}/{portal.slug}/ppm/portfolio"
    value = "subtype:" + "s" * 100
    response = await client.get(path, params={"group_by": value + "x"})
    assert response.status_code == 404
    await create_card_type(db, key="Initiative", label="Initiative")
    portal.card_type = "Initiative"
    portal.view = "ppm_portfolio"
    await db.merge(AppSettings(id="default", general_settings={"ppmEnabled": True}))
    await db.flush()
    assert (await client.get(path, params={"group_by": value})).status_code == 200
    response = await client.get(path, params={"group_by": value + "x"})
    assert response.status_code == 422
    assert "group_by" in response.json()["detail"]


async def test_card_logo_and_process_flow_accept_urn_but_hide_longer_ids(client, db, portal):
    card = await create_card(db)
    db.add(CardLogo(card_id=card.id, mime_type="image/png", size=4, data=b"logo"))
    await create_card_type(db, key="BusinessProcess", label="Business process")
    process = await create_card(db, card_type="BusinessProcess")
    db.add(
        WebPortal(
            name="BPM",
            slug="bpm",
            card_type="BusinessProcess",
            view="process_navigator",
            is_published=True,
        )
    )
    await db.flush()

    logo = f"{PUBLIC}/{portal.slug}/cards/{{}}/logo"
    assert (await client.get(logo.format(f"%20{card.id}%20"))).status_code == 200
    assert (await client.get(logo.format(f"%20{card.id.urn}"))).status_code == 404

    for route, uid, detail in (
        (f"{portal.slug}/cards/{{}}/logo", card.id, "Not found"),
        ("bpm/bpm/processes/{}/flow", process.id, "Process not found"),
    ):
        path = f"{PUBLIC}/{route}"
        assert (await client.get(path.format(uid.urn))).status_code == 200
        # The UUID parser discards extra hyphens, so this still names an existing resource.
        longer = uid.urn + "-"
        assert UUID(longer) == uid
        response = await client.get(path.format(longer))
        assert response.status_code == 404
        assert response.json()["detail"] == detail


async def test_brand_icon_limit_applies_to_the_normalized_pack_reference(client, monkeypatch):
    root = "/api/v1/card-logos/brand-icons/"
    slug = "a" * 64

    # A permissive resolver isolates the route's limit from the icon pack's own parser.
    def resolve(ref):
        assert ref == f"simpleicons:{slug}"
        return b"icon", "image/png", {}

    monkeypatch.setattr(card_logos, "resolve_brand_icon", resolve)
    for ref in (f"simpleicons:{slug}", f"%20SIMPLEICONS:{slug}%20"):
        response = await client.get(f"{root}{ref}.png")
        assert response.status_code == 200
        assert response.content == b"icon"
    assert (await client.get(f"{root}simpleicons:{slug}x.png")).status_code == 404
