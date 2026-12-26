"""Query integer limits are enforced by FastAPI and published in OpenAPI."""

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.dependencies.utils import request_params_to_args
from fastapi.openapi.utils import get_openapi
from httpx import ASGITransport, AsyncClient
from starlette.datastructures import QueryParams

from app.api.deps import get_current_user
from app.api.v1 import (
    audit_log,
    bookmarks,
    cards,
    custom_locales,
    document_history,
    events,
    migration,
    mutation_batches,
    notifications,
    ppm,
    resources,
    risks,
    settings,
    web_portals,
)
from app.database import get_db
from app.services.card_scope import MAX_PAGE

_PAGES = (
    (audit_log, "/admin/audit-log"),
    (document_history, "/adr/{adr_id}/history"),
    (bookmarks, "/bookmarks/{bm_id}/odata"),
    (cards, "/cards"),
    (cards, "/cards/{card_id}/descendant-relations"),
    (cards, "/cards/{card_id}/history"),
    (events, "/events"),
    (mutation_batches, "/mutation-batches"),
    (notifications, "/notifications"),
    (ppm, "/ppm/initiatives/{initiative_id}/budgets/{budget_id}/provider-children"),
    (resources, "/resources"),
    (risks, "/risks"),
    (document_history, "/soaw/{soaw_id}/history"),
    (web_portals, "/web-portals/public/{slug}/cards"),
)
_OFFSETS = (
    (cards, "/cards/my-created"),
    (custom_locales, "/custom-locales/{code}/strings"),
    (migration, "/migration/{migration_id}/preview"),
    (settings, "/settings/organization-visibility-cones"),
)


@pytest.mark.parametrize(
    ("module", "path", "name"),
    [
        *((module, path, "page") for module, path in _PAGES),
        *((module, path, "offset") for module, path in _OFFSETS),
        (mutation_batches, "/mutation-batches", "row_count"),
    ],
)
def test_integer_query_contract(module, path, name):
    method = "POST" if name == "row_count" else "GET"
    route = next(r for r in module.router.routes if r.path == path and method in r.methods)
    field = next(f for f in route.dependant.query_params if f.name == name)
    low, high = (1, MAX_PAGE) if name == "page" else (0, 2**31 - 1)
    defaults, errors = request_params_to_args([field], QueryParams())
    assert not errors
    assert defaults == {name: low}
    for value in (low, high):
        parsed, errors = request_params_to_args([field], QueryParams({name: str(value)}))
        assert not errors
        assert parsed == {name: value}
    for value, code in ((low - 1, "greater_than_equal"), (high + 1, "less_than_equal")):
        _, errors = request_params_to_args([field], QueryParams({name: str(value)}))
        assert len(errors) == 1, (name, value)
        assert errors[0]["loc"] == ("query", name)
        assert errors[0]["type"] == code

    spec = get_openapi(title="Test", version="1", routes=[route])
    params = spec["paths"][path][method.lower()]["parameters"]
    param = next(p for p in params if p["in"] == "query" and p["name"] == name)
    assert not param["required"]
    assert param["schema"]["minimum"] == param["schema"]["default"] == low
    assert param["schema"]["maximum"] == high


async def test_page_bounds_keep_authentication_and_permission_checks(monkeypatch):
    api = FastAPI()
    api.include_router(resources.router)
    api.dependency_overrides[get_db] = lambda: object()
    denied = AsyncMock(side_effect=HTTPException(403))
    monkeypatch.setattr(resources.PermissionService, "require_permission", denied)
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        assert (await client.get("/resources", params={"page": MAX_PAGE + 1})).status_code == 401
        api.dependency_overrides[get_current_user] = lambda: object()
        assert (await client.get("/resources", params={"page": MAX_PAGE})).status_code == 403
        assert (await client.get("/resources", params={"page": MAX_PAGE + 1})).status_code == 422
    denied.assert_awaited_once()
