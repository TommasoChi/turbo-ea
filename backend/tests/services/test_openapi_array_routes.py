"""List limits apply per repeated query key and to the direct card tag body."""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.dependencies.utils import request_body_to_args, request_params_to_args
from fastapi.openapi.utils import get_openapi
from httpx import ASGITransport, AsyncClient
from starlette.datastructures import QueryParams

from app.api.deps import get_current_user
from app.api.v1 import cards, reports, resources, risk_mitigation_tasks, risks, tags
from app.database import get_db
from app.schemas.common import MAX_TAGS_PER_OPERATION

_RESOURCE = ("kind", "card_type", "category", "mime_type")
_RISK = ("status", "category", "level", "card_id", "card_type", "source_type")
_FILTERS = (
    (cards.router, "/cards/{card_id}/display-attributes", ("fields",)),
    (reports.router, "/reports/matrix", ("attr",)),
    (resources.router, "/resources", _RESOURCE),
    (resources.router, "/resources/stats", _RESOURCE),
    (risks.router, "/risks", _RISK),
    (risks.router, "/risks/metrics", _RISK),
    (risk_mitigation_tasks.risks_router, "/risks/mitigation-tasks/export", _RISK),
)
_TAGS = "/cards/{card_id}/tags"


def _route(router, path, method):
    return next(r for r in router.routes if r.path == path and method in r.methods)


@pytest.mark.parametrize(("router", "path", "names"), _FILTERS)
def test_repeated_query_limits_preserve_defaults(router, path, names):
    route = _route(router, path, "GET")
    spec = get_openapi(title="Test", version="1", routes=[route])
    params = spec["paths"][path]["get"]["parameters"]
    fields = [p for p in route.dependant.query_params if p.name in names]
    defaults, errors = request_params_to_args(fields, QueryParams())
    assert not errors
    for name in names:
        nullable = name not in {"fields", "attr"}
        assert defaults[name] == (None if nullable else [])
        schema = next(p["schema"] for p in params if p["in"] == "query" and p["name"] == name)
        variants = schema.get("anyOf", [schema])
        assert any(s["type"] == "null" for s in variants) == nullable
        array = next(s for s in variants if s["type"] == "array")
        assert array["maxItems"] == 500
        if name == "card_id":
            assert array["items"]["maxLength"] == 45

    values = [(name, "x") for name in names] * 500
    parsed, errors = request_params_to_args(fields, QueryParams(values))
    assert not errors
    assert parsed == {name: ["x"] * 500 for name in names}
    _, errors = request_params_to_args(fields, QueryParams(values + [(n, "x") for n in names]))
    assert {e["loc"] for e in errors if e["type"] == "too_long"} == {("query", n) for n in names}


async def test_tag_assignment_uses_the_bulk_operation_limit():
    route = _route(tags.router, _TAGS, "POST")
    spec = get_openapi(title="Test", version="1", routes=[route])
    body = spec["paths"][_TAGS]["post"]["requestBody"]
    assert body["required"]
    schema = body["content"]["application/json"]["schema"]
    assert schema["maxItems"] == MAX_TAGS_PER_OPERATION == 200
    assert schema["items"]["maxLength"] == 45
    fields = route.dependant.body_params
    tag = str(uuid4())
    for batch in ([], [tag] * 200):
        parsed, errors = await request_body_to_args(fields, batch, embed_body_fields=False)
        assert not errors
        assert parsed == {"tag_ids": batch}
    _, errors = await request_body_to_args(fields, [tag] * 201, embed_body_fields=False)
    assert errors[0]["type"] == "too_long"


async def test_access_checks_for_repeated_filters_and_tags(monkeypatch):
    api = FastAPI()
    api.include_router(risks.router)
    api.include_router(tags.router)
    api.dependency_overrides[get_db] = lambda: object()
    tag_url = _TAGS.format(card_id=uuid4())
    tag = str(uuid4())
    denied = AsyncMock(side_effect=HTTPException(403))
    monkeypatch.setattr(risks.PermissionService, "require_permission", denied)
    monkeypatch.setattr(tags, "_require_can_tag_card", denied)
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        assert (await client.get("/risks", params={"status": ["open"] * 501})).status_code == 401
        assert (await client.post(tag_url, json=[tag] * 201)).status_code == 401
        api.dependency_overrides[get_current_user] = lambda: object()
        assert (await client.get("/risks", params={"status": ["open"] * 500})).status_code == 403
        assert (await client.post(tag_url, json=[tag] * 200)).status_code == 403
