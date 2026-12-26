"""The EOL product limit covers the complete reference after the access check."""

from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from app.api.v1 import eol

_PATH = "/api/v1/eol/products/{product}"
_EXTERNAL = "os-1.0_" + "x" * 193
_CUSTOM = "custom:" + "x" * 193


@pytest.fixture
def api():
    app = FastAPI()
    app.include_router(eol.router, prefix="/api/v1")
    return app


def test_product_limit_in_openapi(api):
    params = api.openapi()["paths"][_PATH]["get"]["parameters"]
    product = next(p for p in params if p["in"] == "path" and p["name"] == "product")
    assert product["schema"]["maxLength"] == 200


@pytest.mark.parametrize(
    ("product", "status"),
    (
        (_EXTERNAL, 200),
        (_CUSTOM, 200),
        ("custom:acme-erp", 200),
        (_EXTERNAL + "x", 400),
        (_CUSTOM + "x", 400),
        ("invalid name", 400),
        (_EXTERNAL + "x", 403),
        (_CUSTOM + "x", 403),
    ),
    ids=(
        "external",
        "custom",
        "custom-key",
        "long",
        "long-custom",
        "syntax",
        "deny",
        "deny-custom",
    ),
)
async def test_product_lookup_after_permission_check(api, monkeypatch, product, status):
    db, user = object(), object()
    api.dependency_overrides[eol.get_db] = lambda: db
    api.dependency_overrides[eol.get_current_user] = lambda: user
    require = AsyncMock(side_effect=HTTPException(403) if status == 403 else None)
    monkeypatch.setattr(eol.PermissionService, "require_permission", require)
    custom_cycles = AsyncMock(return_value=[{"cycle": "internal"}])
    monkeypatch.setattr(eol.custom, "product_cycles", custom_cycles)
    upstream = AsyncMock()
    reply = Mock(status_code=200)
    reply.json.return_value = [{"cycle": "external"}]
    upstream.get.return_value = reply
    get_client = AsyncMock(return_value=upstream)
    monkeypatch.setattr(eol, "_get_client", get_client)

    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        response = await client.get(_PATH.format(product=product))

    require.assert_awaited_once_with(db, user, "eol.view")
    assert response.status_code == status
    if status != 200:
        custom_cycles.assert_not_awaited()
        get_client.assert_not_awaited()
        if status == 400:
            assert response.json() == {"detail": "Invalid product name"}
    elif product.startswith("custom:"):
        custom_cycles.assert_awaited_once_with(db, product.removeprefix("custom:"))
        get_client.assert_not_awaited()
        assert response.json()[0]["cycle"] == "internal"
    else:
        custom_cycles.assert_not_awaited()
        upstream.get.assert_awaited_once_with(f"{eol.EOL_BASE}/{product}.json")
        assert response.json()[0]["cycle"] == "external"
