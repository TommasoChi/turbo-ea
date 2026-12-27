"""Integration tests for the /eol (End-of-Life) endpoints.

These endpoints proxy the endoflife.date API. External HTTP calls are mocked
to avoid real network requests during tests.
"""

from __future__ import annotations

import uuid
from difflib import SequenceMatcher
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.api.v1 import eol
from app.core.security import create_access_token
from app.models.event import Event
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_user,
)

PRODUCTS_CACHE = ["python", "nodejs", "java", "ruby", "go", "nginx", "postgresql"]


# ---------------------------------------------------------------
# GET /eol/products  (list products)
# ---------------------------------------------------------------


class TestListProducts:
    @patch("app.api.v1.eol._products_cache", PRODUCTS_CACHE)
    @patch("app.api.v1.eol._products_cache_time", 9999999999.0)
    async def test_list_products(self, client, db):
        """List all products returns cached product names."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        resp = await client.get(
            "/api/v1/eol/products",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        names = [p["name"] for p in data]
        assert "python" in names
        assert "nodejs" in names

    @patch("app.api.v1.eol._products_cache", PRODUCTS_CACHE)
    @patch("app.api.v1.eol._products_cache_time", 9999999999.0)
    async def test_list_products_with_search(self, client, db):
        """Searching with ?search=py should filter to products containing 'py'."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        resp = await client.get(
            "/api/v1/eol/products?search=py",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        names = [p["name"] for p in data]
        assert "python" in names
        # nodejs should not match 'py'
        assert "nodejs" not in names

    @patch("app.api.v1.eol._products_cache", PRODUCTS_CACHE)
    @patch("app.api.v1.eol._products_cache_time", 9999999999.0)
    async def test_list_products_empty_search(self, client, db):
        """Empty search string returns all products."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        resp = await client.get(
            "/api/v1/eol/products?search=",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert len(resp.json()) == len(PRODUCTS_CACHE)


# ---------------------------------------------------------------
# GET /eol/products/fuzzy  (fuzzy search)
# ---------------------------------------------------------------


class TestFuzzySearchProducts:
    @patch("app.api.v1.eol._products_cache", PRODUCTS_CACHE)
    @patch("app.api.v1.eol._products_cache_time", 9999999999.0)
    async def test_fuzzy_search(self, client, db):
        """Fuzzy search for 'python' should return python with a high score."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        resp = await client.get(
            "/api/v1/eol/products/fuzzy?search=python",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1
        assert data[0]["name"] == "python"
        assert data[0]["score"] >= 0.9

    @patch("app.api.v1.eol._products_cache", PRODUCTS_CACHE)
    @patch("app.api.v1.eol._products_cache_time", 9999999999.0)
    async def test_fuzzy_search_partial(self, client, db):
        """Fuzzy search for 'node' should find 'nodejs'."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        resp = await client.get(
            "/api/v1/eol/products/fuzzy?search=node",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        names = [p["name"] for p in data]
        assert "nodejs" in names


# ---------------------------------------------------------------
# GET /eol/products/{product}  (get product cycles)
# ---------------------------------------------------------------


class TestGetProductCycles:
    async def test_get_product_cycles(self, client, db):
        """Fetching cycles for a valid product should return cycle data."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        mock_cycles = [
            {"cycle": "3.12", "releaseDate": "2023-10-02", "eol": "2028-10-02", "lts": False},
            {"cycle": "3.11", "releaseDate": "2022-10-24", "eol": "2027-10-24", "lts": False},
        ]

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = mock_cycles
        mock_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client.is_closed = False

        with patch("app.api.v1.eol._client", mock_client):
            resp = await client.get(
                "/api/v1/eol/products/python",
                headers=auth_headers(admin),
            )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        assert data[0]["cycle"] == "3.12"

    async def test_get_product_invalid_name_characters(self, client, db):
        """Product names with invalid characters (SSRF prevention) should return 400."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        resp = await client.get(
            "/api/v1/eol/products/../../etc/passwd",
            headers=auth_headers(admin),
        )
        # Path traversal chars will either hit 400 from our validation
        # or 404/422 from the router depending on the slash handling
        assert resp.status_code in (400, 404, 422)

    async def test_get_product_special_chars(self, client, db):
        """Product name with spaces or special chars should be rejected."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        resp = await client.get(
            "/api/v1/eol/products/bad%20name!",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400


# ---------------------------------------------------------------
# POST /eol/mass-search  (mass EOL search)
# ---------------------------------------------------------------


class TestMassEolSearch:
    @patch("app.api.v1.eol._products_cache", PRODUCTS_CACHE)
    @patch("app.api.v1.eol._products_cache_time", 9999999999.0)
    async def test_mass_search_application(self, client, db):
        """Mass search for Application type cards returns fuzzy matches."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")
        await create_card_type(db, key="Application", label="Application")
        await create_card(
            db,
            card_type="Application",
            name="Python Service",
            user_id=admin.id,
        )

        resp = await client.post(
            "/api/v1/eol/mass-search?type_key=Application",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        assert data[0]["card_name"] == "Python Service"
        assert data[0]["card_type"] == "Application"
        # Should have candidate matches
        assert len(data[0]["candidates"]) >= 1

    async def test_mass_search_invalid_type(self, client, db):
        """Mass search with an invalid type_key should return 400."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        resp = await client.post(
            "/api/v1/eol/mass-search?type_key=Invalid",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400
        assert resp.json()["detail"] == "This card type does not track End of Life"

    @patch("app.api.v1.eol._products_cache", PRODUCTS_CACHE)
    @patch("app.api.v1.eol._products_cache_time", 9999999999.0)
    async def test_mass_search_no_cards(self, client, db):
        """Mass search with no cards of that type returns empty list."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")
        await create_card_type(db, key="Application", label="Application")

        resp = await client.post(
            "/api/v1/eol/mass-search?type_key=Application",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert resp.json() == []

    @patch("app.api.v1.eol._products_cache", PRODUCTS_CACHE)
    @patch("app.api.v1.eol._products_cache_time", 9999999999.0)
    async def test_mass_search_itcomponent(self, client, db):
        """Mass search also works for ITComponent type."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")
        await create_card_type(db, key="ITComponent", label="IT Component")
        await create_card(
            db,
            card_type="ITComponent",
            name="Nginx LB",
            user_id=admin.id,
        )

        resp = await client.post(
            "/api/v1/eol/mass-search?type_key=ITComponent",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1
        assert data[0]["card_name"] == "Nginx LB"


# ---------------------------------------------------------------
# GET /eol/card-status  (resolved status per card, for the inventory)
# ---------------------------------------------------------------


def _cycles(product: str):
    """One upstream cycle list per product, keyed like endoflife.date."""
    return {
        "nginx": [{"cycle": "1.25", "eol": "2020-01-01", "support": "2019-06-01"}],
    }.get(product)


class TestEolCardStatus:
    async def test_resolves_linked_manual_and_omits_uncovered(self, client, db):
        """Linked cards resolve upstream, manual dates classify locally, and a
        card with neither is absent — never present with a null status."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")
        await create_card_type(db, key="ITComponent", label="IT Component")
        linked = await create_card(
            db,
            card_type="ITComponent",
            name="Nginx LB",
            attributes={"eol_product": "nginx", "eol_cycle": "1.25"},
            user_id=admin.id,
        )
        manual = await create_card(
            db,
            card_type="ITComponent",
            name="In-house Broker",
            lifecycle={"endOfLife": "2020-03-01"},
            user_id=admin.id,
        )
        bare = await create_card(db, card_type="ITComponent", name="Unknown Box", user_id=admin.id)

        with patch(
            "app.services.eol_service.fetch_product_cycles",
            new=AsyncMock(side_effect=lambda _client, product: _cycles(product)),
        ):
            resp = await client.get(
                "/api/v1/eol/card-status?type=ITComponent",
                headers=auth_headers(admin),
            )

        assert resp.status_code == 200
        items = resp.json()["items"]
        assert items[str(linked.id)]["status"] == "eol"
        assert items[str(linked.id)]["source"] == "api"
        assert items[str(linked.id)]["eol_date"] == "2020-01-01"
        assert items[str(manual.id)]["status"] == "eol"
        assert items[str(manual.id)]["source"] == "manual"
        assert items[str(manual.id)]["eol_date"] == "2020-03-01"
        assert str(bare.id) not in items

    async def test_upstream_failure_degrades_to_unknown(self, client, db):
        """A dead endoflife.date must not 500 the grid — the row reads unknown."""
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")
        await create_card_type(db, key="ITComponent", label="IT Component")
        card = await create_card(
            db,
            card_type="ITComponent",
            name="Nginx LB",
            attributes={"eol_product": "nginx", "eol_cycle": "1.25"},
            user_id=admin.id,
        )

        with patch(
            "app.services.eol_service.fetch_product_cycles",
            new=AsyncMock(return_value=None),
        ):
            resp = await client.get(
                "/api/v1/eol/card-status?type=ITComponent",
                headers=auth_headers(admin),
            )

        assert resp.status_code == 200
        assert resp.json()["items"][str(card.id)]["status"] == "unknown"

    async def test_rejects_a_type_that_carries_no_eol(self, client, db):
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")

        resp = await client.get(
            "/api/v1/eol/card-status?type=BusinessCapability",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400

    async def test_requires_eol_view(self, client, db):
        await create_role(db, key="nobody", label="Nobody", permissions={})
        user = await create_user(db, email="nobody@test.com", role="nobody")

        resp = await client.get(
            "/api/v1/eol/card-status?type=ITComponent",
            headers=auth_headers(user),
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------
# POST /eol/mass-link  (bulk-link cards to EOL products/cycles)
# ---------------------------------------------------------------


class TestMassEolLink:
    @pytest.mark.parametrize("impersonated", [False, True])
    async def test_organization_denial_precedes_every_batch_write(self, client, db, impersonated):
        await create_role(
            db, key="eol_manager", permissions={"eol.manage": True, "inventory.view": True}
        )
        await create_role(db, key="admin", permissions={"*": True})
        actor = await create_user(db, role="admin" if impersonated else "eol_manager")
        await create_card_type(db, key="Application")
        await create_card_type(db, key="Organization", built_in=True)
        ordinary = await create_card(db, name="First ordinary card", attributes={"keep": "first"})
        organization = await create_card(
            db, card_type="Organization", name="Protected position", attributes={"keep": "second"}
        )
        headers = auth_headers(actor)
        if impersonated:
            token = create_access_token(actor.id, actor.role, impersonated_role="eol_manager")
            headers = {"Authorization": f"Bearer {token}"}
        response = await client.post(
            "/api/v1/eol/mass-link",
            headers=headers,
            json=[
                {"card_id": str(card.id), "eol_product": "nginx", "eol_cycle": "1.25"}
                for card in (ordinary, organization)
            ],
        )
        assert response.status_code == 403
        await db.refresh(ordinary)
        await db.refresh(organization)
        assert ordinary.attributes == {"keep": "first"}
        assert organization.attributes == {"keep": "second"}
        assert not list(
            await db.scalars(select(Event).where(Event.card_id.in_([ordinary.id, organization.id])))
        )

    async def test_mass_link_handles_large_candidate_list_and_preserves_duplicate_order(
        self, client, db
    ):
        await create_role(db, key="admin", permissions={"*": True})
        admin = await create_user(db, role="admin")
        await create_card_type(db, key="Application")
        card = await create_card(db, name="Large batch target")
        links = [
            {"card_id": str(uuid.UUID(int=index)), "eol_product": "nginx", "eol_cycle": "1.25"}
            for index in range(1, 32769)
        ]
        links.extend(
            [
                {"card_id": str(card.id), "eol_product": "nginx", "eol_cycle": cycle}
                for cycle in ("1.25", "1.26", "1.26")
            ]
        )
        response = await client.post(
            "/api/v1/eol/mass-link", headers=auth_headers(admin), json=links
        )
        assert response.status_code == 200
        assert response.json() == {"updated": [str(card.id), str(card.id)], "count": 2}
        await db.refresh(card)
        assert card.attributes == {"eol_product": "nginx", "eol_cycle": "1.26"}
        events = list(
            await db.scalars(
                select(Event).where(Event.card_id == card.id).order_by(Event.created_at)
            )
        )
        assert [row.data["changes"]["attributes"]["new"]["eol_cycle"] for row in events] == [
            "1.25",
            "1.26",
        ]

    async def test_mass_link_records_attributes_only(self, client, db):
        """Mass-link records eol_product/eol_cycle but never touches lifecycle.

        The vendor's End-of-Life date must not be written into the card's
        lifecycle (the End of Life phase represents the decommission date, a
        manual decision — not the vendor end-of-support date).
        """
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")
        await create_card_type(db, key="ITComponent", label="IT Component")
        # Pre-existing, manually-owned lifecycle dates that must survive linking.
        initial_lifecycle = {"active": "2019-01-01", "endOfLife": "2035-12-31"}
        card = await create_card(
            db,
            card_type="ITComponent",
            name="Nginx LB",
            user_id=admin.id,
            lifecycle=dict(initial_lifecycle),
        )

        resp = await client.post(
            "/api/v1/eol/mass-link",
            json=[{"card_id": str(card.id), "eol_product": "nginx", "eol_cycle": "1.25"}],
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["count"] == 1
        assert body["updated"] == [str(card.id)]

        await db.refresh(card)
        assert card.attributes.get("eol_product") == "nginx"
        assert card.attributes.get("eol_cycle") == "1.25"
        # Lifecycle must be left exactly as it was — no EOL-driven sync.
        assert card.lifecycle == initial_lifecycle

    async def test_mass_link_requires_manage_permission(self, client, db):
        """Users without eol.manage cannot mass-link."""
        await create_role(db, key="viewer", label="Viewer", permissions={"eol.view": True})
        viewer = await create_user(db, email="viewer@test.com", role="viewer")
        await create_card_type(db, key="ITComponent", label="IT Component")
        card = await create_card(db, card_type="ITComponent", name="Nginx LB", user_id=viewer.id)

        resp = await client.post(
            "/api/v1/eol/mass-link",
            json=[{"card_id": str(card.id), "eol_product": "nginx", "eol_cycle": "1.25"}],
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------
# Permission checks
# ---------------------------------------------------------------


class TestEolPermissions:
    @patch("app.api.v1.eol._products_cache", PRODUCTS_CACHE)
    @patch("app.api.v1.eol._products_cache_time", 9999999999.0)
    async def test_unauthenticated_rejected(self, client, db):
        """EOL endpoints require authentication."""
        resp = await client.get("/api/v1/eol/products")
        assert resp.status_code == 401


# ---------------------------------------------------------------
# Which types track End of Life: the type's own End of Life section toggle
# ---------------------------------------------------------------


class TestEolTypesFollowTheSectionToggle:
    async def _types(self, db):
        await create_card_type(db, key="Application", label="Application")
        await create_card_type(
            db, key="ITComponent", label="IT Component", section_config={"eol": {"hidden": True}}
        )
        await create_card_type(
            db, key="Platform", label="Platform", section_config={"eol": {"hidden": False}}
        )
        await create_card_type(db, key="Gizmo", label="Gizmo")

    async def test_lists_the_types_that_track_eol(self, client, db):
        await self._types(db)
        await create_role(db, key="viewer", label="Viewer", permissions={"eol.view": True})
        viewer = await create_user(db, email="viewer@test.com", role="viewer")
        resp = await client.get("/api/v1/eol/types", headers=auth_headers(viewer))
        assert resp.status_code == 200
        assert resp.json() == ["Application", "Platform"]

    async def test_needs_eol_view(self, client, db):
        await create_role(db, key="nobody", label="Nobody", permissions={})
        user = await create_user(db, email="nobody@test.com", role="nobody")
        resp = await client.get("/api/v1/eol/types", headers=auth_headers(user))
        assert resp.status_code == 403

    async def test_card_status_and_mass_search_follow_the_toggle(self, client, db):
        await self._types(db)
        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        admin = await create_user(db, email="admin@test.com", role="admin")
        card = await create_card(
            db,
            card_type="Platform",
            name="Platform A",
            attributes={"eol_product": "custom:x", "eol_cycle": "1"},
        )
        with (
            patch("app.api.v1.eol._products_cache", PRODUCTS_CACHE),
            patch("app.api.v1.eol._products_cache_time", 9999999999.0),
        ):
            ok = await client.get(
                "/api/v1/eol/card-status?type=Platform", headers=auth_headers(admin)
            )
            searched = await client.post(
                "/api/v1/eol/mass-search?type_key=Platform", headers=auth_headers(admin)
            )
            hidden = await client.get(
                "/api/v1/eol/card-status?type=ITComponent", headers=auth_headers(admin)
            )
            hidden_search = await client.post(
                "/api/v1/eol/mass-search?type_key=Gizmo", headers=auth_headers(admin)
            )
        assert ok.status_code == 200
        assert ok.json()["items"][str(card.id)]["source"] == "custom"
        assert searched.status_code == 200
        assert [r["card_name"] for r in searched.json()] == ["Platform A"]
        assert hidden.status_code == 400
        assert hidden_search.status_code == 400


# ---------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------

ALL_URL = "https://endoflife.date/api/all.json"


def _upstream(response=None, error=None):
    """A fake HTTP client, and the patch that hands it to the routes."""
    client = SimpleNamespace(get=AsyncMock(return_value=response, side_effect=error))
    return client, patch.object(eol, "_get_client", AsyncMock(return_value=client))


def _response(status, body=None, url=ALL_URL):
    return httpx.Response(status, json=body, request=httpx.Request("GET", url))


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "turboea.eol"]


class TestHttpClient:
    async def test_one_client_is_reused_until_closed(self, monkeypatch):
        monkeypatch.setattr(eol, "_client", None)
        first = await eol._get_client()
        assert first.timeout == httpx.Timeout(15.0)
        assert await eol._get_client() is first
        await first.aclose()
        second = await eol._get_client()
        assert second is not first and not second.is_closed
        await second.aclose()


class TestProductList:
    @pytest.fixture
    def cache(self, monkeypatch):
        def prime(products, age):
            monkeypatch.setattr(eol, "_products_cache", products)
            monkeypatch.setattr(eol, "_products_cache_time", 10_000.0 - age)
            monkeypatch.setattr("time.time", lambda: 10_000.0)

        return prime

    async def test_a_fresh_cache_answers_without_a_request(self, cache):
        cache(["old"], 1799.5)
        client, patched = _upstream(_response(200, ["new"]))
        with patched:
            assert await eol._get_all_products() == ["old"]
        client.get.assert_not_awaited()

    @pytest.mark.parametrize(("cached", "age"), [(["old"], 1800), (None, 0)])
    async def test_a_stale_or_empty_cache_is_refetched_and_stored(self, cache, cached, age):
        cache(cached, age)
        client, patched = _upstream(_response(200, ["new"]))
        with patched:
            assert await eol._get_all_products() == ["new"]
        client.get.assert_awaited_once_with(ALL_URL)
        assert (eol._products_cache, eol._products_cache_time) == (["new"], 10_000.0)

    async def test_an_error_status_serves_the_stale_copy(self, cache, caplog):
        cache(["old"], 5000)
        _client, patched = _upstream(_response(500, ["junk"]))
        with patched:
            assert await eol._get_all_products() == ["old"]
        assert _warnings(caplog) == []
        assert eol._products_cache == ["old"]

    async def test_an_error_without_a_copy_is_502(self, cache, caplog):
        cache(None, 0)
        error = httpx.ConnectError("boom")
        _client, patched = _upstream(error=error)
        with patched, pytest.raises(HTTPException) as raised:
            await eol._get_all_products()
        assert (raised.value.status_code, raised.value.detail) == (
            502,
            "endoflife.date API is unavailable",
        )
        assert raised.value.__cause__ is error
        assert _warnings(caplog) == ["endoflife.date API error: boom"]


class TestFuzzyScoring:
    def test_separators_are_dropped_or_split_on(self):
        assert eol._normalize("SAP HANA_x-1./y") == "saphanax1y"
        assert eol._tokenize(" Node.js_Server-x/y ") == ["node", "js", "server", "x", "y"]

    @pytest.mark.parametrize(
        ("query", "product", "score"),
        [
            (" - ", "python", 0.0),
            (" ", "", 0.0),
            ("Node.js", "nodejs", 1.0),
            ("go", "golang", 0.9 + 0.1 * (2 / 6)),
            ("python3", "python", 0.85),
        ],
    )
    def test_the_fixed_tiers(self, query, product, score):
        assert eol._fuzzy_score(query, product) == pytest.approx(score)

    @pytest.mark.parametrize(
        ("query", "product", "a", "b", "token_score"),
        [
            # one of two query words is in the product
            ("apache web", "apache-zzzzzzzzzzzzzzzz", "apacheweb", "apachezzzzzzzzzzzzzzzz", 0.5),
            # a word matching two product words counts once
            ("ab zz", "ab-abc-yy", "abzz", "ababcyy", 0.5),
            # a product word inside a query word matches too
            ("xpython qq", "python-zzzzzzzzzzzzzzzz", "xpythonqq", "pythonzzzzzzzzzzzzzzzz", 0.5),
        ],
    )
    def test_shared_words_lift_the_score(self, query, product, a, b, token_score):
        ratio = SequenceMatcher(None, a, b).ratio()
        assert ratio < token_score
        assert eol._fuzzy_score(query, product) == pytest.approx(token_score * 0.7 + ratio * 0.3)

    def test_the_spelling_ratio_wins_without_a_shared_word(self):
        ratio = SequenceMatcher(None, "postgersql", "postgresql").ratio()
        assert eol._fuzzy_score("postgersql", "postgresql") == pytest.approx(ratio)


class TestFuzzyRanking:
    def test_threshold_is_inclusive_and_best_comes_first(self, monkeypatch):
        scores = {"a": 0.29, "b": 0.3, "c": 0.9, "d": 0.5}
        seen = []

        def fake(query, product):
            seen.append(query)
            return scores[product]

        monkeypatch.setattr(eol, "_fuzzy_score", fake)
        assert eol._fuzzy_search("q", list(scores)) == [("c", 0.9), ("d", 0.5), ("b", 0.3)]
        assert seen == ["q"] * 4
        assert eol._fuzzy_search("q", list(scores), limit=1) == [("c", 0.9)]
        assert eol._fuzzy_search("q", list(scores), threshold=0.5) == [("c", 0.9), ("d", 0.5)]

    def test_twenty_results_by_default(self, monkeypatch):
        monkeypatch.setattr(eol, "_fuzzy_score", lambda q, p: 0.5)
        names = [f"p{i}" for i in range(25)]
        assert eol._fuzzy_search("q", names) == [(n, 0.5) for n in names[:20]]

    def test_a_custom_product_takes_its_best_of_title_and_key(self, monkeypatch):
        scores = {"Title A": 0.2, "a": 0.6, "Title B": 0.9, "b": 0.1, "Title C": 0.4, "c": 0.3}
        scores |= {"Title D": 0.39, "d": 0.0}
        monkeypatch.setattr(eol, "_fuzzy_score", lambda q, p: scores[p] if q == "q" else 0.0)
        products = [(k, f"Title {k.upper()}") for k in "abcd"]
        assert eol._custom_fuzzy("q", products, 5, 0.4) == [
            ("b", "Title B", 0.9),
            ("a", "Title A", 0.6),
            ("c", "Title C", 0.4),
        ]
        assert eol._custom_fuzzy("q", products, 1, 0.4) == [("b", "Title B", 0.9)]

    def test_custom_substring_matches_title_or_key_sorted_by_title(self):
        products = [("zed", "beta Tool"), ("acme-erp", "Alpha"), ("other", "Gamma")]
        assert eol._custom_substring("", products) == [
            ("acme-erp", "Alpha"),
            ("zed", "beta Tool"),
            ("other", "Gamma"),
        ]
        assert eol._custom_substring("TOOL", products) == [("zed", "beta Tool")]
        assert eol._custom_substring("ACME", products) == [("acme-erp", "Alpha")]
        assert eol._custom_substring("nothing", products) == []


class TestProductAndCycleLookup:
    async def test_product_out_reads_in_the_callers_scope(self, monkeypatch):
        scope = object()
        wanted = {"key": "b"}
        load = AsyncMock(return_value=scope)
        listing = AsyncMock(return_value=[{"key": "a"}, wanted])
        monkeypatch.setattr(eol.CardReadScope, "load", load)
        monkeypatch.setattr(eol.custom, "list_products", listing)
        assert await eol._product_out("db", "user", "b") is wanted
        load.assert_awaited_once_with("db", "user")
        listing.assert_awaited_once_with("db", scope)
        with pytest.raises(HTTPException) as raised:
            await eol._product_out("db", "user", "c")
        assert (raised.value.status_code, raised.value.detail) == (
            404,
            "Custom EOL product not found",
        )

    def test_cycle_out_finds_the_id_in_any_spelling(self):
        first = {"id": "00000000-0000-0000-0000-00000000000a"}
        second = {"id": "00000000-0000-0000-0000-00000000000b"}
        product = {"cycles": [first, second]}
        assert eol._cycle_out(product, second["id"].upper()) is second

    @pytest.mark.parametrize("cycle_id", ["nope", "00000000-0000-0000-0000-00000000000c"])
    def test_cycle_out_404(self, cycle_id):
        product = {"cycles": [{"id": "00000000-0000-0000-0000-00000000000a"}]}
        with pytest.raises(HTTPException) as raised:
            eol._cycle_out(product, cycle_id)
        assert (raised.value.status_code, raised.value.detail) == (404, "Cycle not found")


# ---------------------------------------------------------------
# Routes: upstream answers, refusals and permissions
# ---------------------------------------------------------------


async def _user(db, role, permissions):
    await create_role(db, key=role, label=role, permissions=permissions)
    return await create_user(db, email=f"{role}@test.com", role=role)


class TestProductRoutes:
    @pytest.mark.parametrize(
        "path",
        [
            "/eol/products",
            "/eol/products/fuzzy?search=py",
            "/eol/products/python",
            "/eol/custom-products",
            "/eol/custom-products/upstream-matches",
        ],
    )
    async def test_needs_eol_view(self, client, db, path):
        nobody = await _user(db, "nobody", {})
        resp = await client.get(f"/api/v1{path}", headers=auth_headers(nobody))
        assert resp.status_code == 403

    @pytest.mark.parametrize(
        ("upstream", "status", "detail"),
        [
            (404, 404, "Product 'thing' not found"),
            (500, 502, "endoflife.date API is unavailable"),
            (None, 502, "endoflife.date API is unavailable"),
        ],
    )
    async def test_cycle_errors(self, client, db, caplog, upstream, status, detail):
        admin = await _user(db, "admin", {"*": True})
        url = "https://endoflife.date/api/thing.json"
        if upstream is None:
            fake, patched = _upstream(error=httpx.ConnectError("down\nforged"))
        else:
            fake, patched = _upstream(_response(upstream, {}, url))
        with patched:
            resp = await client.get("/api/v1/eol/products/thing", headers=auth_headers(admin))
        assert (resp.status_code, resp.json()["detail"]) == (status, detail)
        fake.get.assert_awaited_once_with(url)
        warnings = _warnings(caplog)
        if status == 404:
            assert warnings == []
        else:
            (warning,) = warnings
            assert warning.startswith("endoflife.date API error for product 'thing': ")
            assert "\n" not in warning

    async def test_a_404_raised_by_raise_for_status_is_still_a_404(self, client, db):
        admin = await _user(db, "admin", {"*": True})
        request = httpx.Request("GET", "https://endoflife.date/api/thing.json")
        error = httpx.HTTPStatusError(
            "gone", request=request, response=httpx.Response(404, request=request)
        )
        _fake, patched = _upstream(error=error)
        with patched:
            resp = await client.get("/api/v1/eol/products/thing", headers=auth_headers(admin))
        assert (resp.status_code, resp.json()["detail"]) == (404, "Product 'thing' not found")

    async def test_the_list_is_502_when_down_and_capped_at_100(self, client, db):
        admin = await _user(db, "admin", {"*": True})
        headers = auth_headers(admin)
        down = AsyncMock(side_effect=HTTPException(502, "down"))
        with patch.object(eol, "_get_all_products", down):
            resp = await client.get("/api/v1/eol/products", headers=headers)
        assert (resp.status_code, resp.json()["detail"]) == (502, "down")
        many = AsyncMock(return_value=[f"p{i}" for i in range(150)])
        with patch.object(eol, "_get_all_products", many):
            resp = await client.get("/api/v1/eol/products", headers=headers)
        assert [p["name"] for p in resp.json()] == [f"p{i}" for i in range(100)]

    async def test_mass_search_and_link_need_eol_manage(self, client, db):
        viewer = await _user(db, "viewer", {"eol.view": True})
        headers = auth_headers(viewer)
        search = await client.post("/api/v1/eol/mass-search?type_key=Application", headers=headers)
        link = await client.post("/api/v1/eol/mass-link", json=[], headers=headers)
        assert (search.status_code, link.status_code) == (403, 403)


class TestMassLinkSkips:
    async def test_incomplete_unknown_and_unchanged_links_write_nothing(self, client, db):
        admin = await _user(db, "admin", {"*": True})
        await create_card_type(db, key="Application", label="Application")
        same = await create_card(
            db,
            card_type="Application",
            name="Same",
            attributes={"eol_product": "python", "eol_cycle": "3"},
        )
        moved = await create_card(
            db,
            card_type="Application",
            name="Moved",
            attributes={"eol_product": "python", "eol_cycle": "2", "other": 1},
        )
        links = [
            {"eol_product": "python", "eol_cycle": "3"},
            {"card_id": str(moved.id), "eol_cycle": "3"},
            {"card_id": str(moved.id), "eol_product": "python"},
            {"card_id": str(uuid.uuid4()), "eol_product": "python", "eol_cycle": "3"},
            {"card_id": str(same.id), "eol_product": "python", "eol_cycle": "3"},
            {"card_id": str(moved.id), "eol_product": "python", "eol_cycle": "3"},
        ]
        resp = await client.post("/api/v1/eol/mass-link", json=links, headers=auth_headers(admin))
        assert resp.status_code == 200
        assert resp.json() == {"updated": [str(moved.id)], "count": 1}
        await db.refresh(moved)
        assert moved.attributes == {"eol_product": "python", "eol_cycle": "3", "other": 1}
        events = await db.execute(select(Event).where(Event.card_id.in_([same.id, moved.id])))
        (event,) = events.scalars().all()
        assert (event.event_type, event.card_id, event.user_id) == (
            "card.updated",
            moved.id,
            admin.id,
        )
        assert event.data["source"] == "eol_mass_link"
        assert event.data["id"] == str(moved.id)
        assert event.data["changes"]["attributes"] == {
            "old": {"eol_product": "python", "eol_cycle": "2", "other": 1},
            "new": {"eol_product": "python", "eol_cycle": "3", "other": 1},
        }
