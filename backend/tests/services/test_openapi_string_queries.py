"""Offline checks for bounded string filters and the existing extension asset guards."""

from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.dependencies.utils import request_params_to_args
from fastapi.openapi.utils import get_openapi
from httpx import ASGITransport, AsyncClient
from starlette.datastructures import QueryParams

from app.api.deps import get_current_user
from app.api.v1 import (
    adr,
    audit_log,
    automations,
    bpm_reports,
    calculations,
    capability_catalogue,
    cards,
    dashboards,
    diagrams,
    extensions,
    favorites,
    metamodel,
    migration,
    mutation_batches,
    ppm_reports,
    process_catalogue,
    relations,
    reports,
    resources,
    risk_mitigation_tasks,
    risks,
    servicenow,
    stakeholders,
    surveys,
    todos,
    turbolens,
    value_stream_catalogue,
    web_portals,
)
from app.database import get_db

_CASES = (
    (
        audit_log.router,
        "/admin/audit-log",
        {
            "category": 16,
            "action": 100,
            "outcome": 16,
            "actor_email": 500,
            "q": 500,
            "ip": 64,
            "since": 64,
            "until": 64,
        },
    ),
    (
        audit_log.router,
        "/admin/audit-log/export",
        {
            "category": 16,
            "action": 100,
            "outcome": 16,
            "actor_email": 500,
            "q": 500,
            "ip": 64,
            "since": 64,
            "until": 64,
        },
    ),
    (
        adr.router,
        "/adr",
        {
            "status": 50,
            "search": 500,
            "card_type": 100,
            "date_from": 64,
            "date_to": 64,
            "modified_from": 64,
            "modified_to": 64,
            "signed_from": 64,
            "signed_to": 64,
            "decided_from": 64,
            "decided_to": 64,
            "standing": 8192,
            "outcome": 8192,
        },
    ),
    (adr.router, "/adr/by-card/{card_id}", {"standing": 8192, "outcome": 8192}),
    (automations.router, "/automations/vocabulary", {"type": 100}),
    (calculations.router, "/calculations", {"type_key": 100}),
    (capability_catalogue.router, "/capability-catalogue", {"locale": 64}),
    (
        cards.router,
        "/cards",
        {"type": 8192, "status": 8192, "approval_status": 8192, "sort_by": 64, "sort_dir": 64},
    ),
    (cards.router, "/cards/export/csv", {"type": 100}),
    (cards.router, "/cards/export/json", {"types": 8192}),
    (turbolens.compliance_router, "/compliance/compliance", {"regulation": 32, "status": 24}),
    (dashboards.router, "/dashboards/leaderboard", {"card_types": 100, "roles": 50}),
    (
        diagrams.router,
        "/diagrams",
        {"search": 500, "viewpoint_key": 64, "sort_by": 64, "sort_dir": 64},
    ),
    (favorites.router, "/favorites", {"type": 100}),
    (metamodel.router, "/metamodel/relation-types", {"type_key": 100}),
    (metamodel.router, "/metamodel/resource-types", {"kind": 20}),
    (metamodel.router, "/metamodel/types/{key}/hierarchy-label-usage", {"label_key": 100}),
    (metamodel.router, "/metamodel/types/{key}/section-usage", {"field_keys": 8192}),
    (migration.router, "/migration", {"source_type": 20}),
    (migration.router, "/migration/{migration_id}/preview", {"entity_kind": 30, "action": 20}),
    (
        mutation_batches.router,
        "/mutation-batches",
        {"tool_name": 100, "origin": 20, "since": 64, "until": 64},
    ),
    (process_catalogue.router, "/process-catalogue", {"locale": 64}),
    (relations.router, "/relations", {"card_type": 100, "types": 8192}),
    (reports.router, "/reports/app-portfolio", {"type": 100}),
    (bpm_reports.router, "/reports/bpm/capability-heatmap", {"metric": 64}),
    (reports.router, "/reports/cost", {"type": 100}),
    (reports.router, "/reports/cost-sankey", {"type": 8192}),
    (reports.router, "/reports/cost-scope", {"type": 8192}),
    (reports.router, "/reports/cost-treemap", {"type": 8192}),
    (reports.router, "/reports/data-quality/cards", {"type": 100}),
    (reports.router, "/reports/dependencies", {"type": 100}),
    (reports.router, "/reports/landscape", {"type": 100, "group_by": 100}),
    (reports.router, "/reports/licensing", {"card_types": 8192, "metric": 64, "license_type": 129}),
    (reports.router, "/reports/matrix", {"row_type": 100, "col_type": 100, "relation_types": 8192}),
    (reports.router, "/reports/portfolio", {"type": 100}),
    (ppm_reports.router, "/reports/ppm/gantt", {"group_by": 108}),
    (reports.router, "/reports/roadmap", {"type": 100}),
    (
        resources.router,
        "/resources",
        {
            "kind": 20,
            "card_type": 100,
            "category": 50,
            "mime_type": 200,
            "since": 64,
            "until": 64,
            "sort_by": 64,
        },
    ),
    (
        resources.router,
        "/resources/stats",
        {"kind": 20, "card_type": 100, "category": 50, "mime_type": 200, "since": 64, "until": 64},
    ),
    (
        risks.router,
        "/risks",
        {
            "status": 24,
            "category": 32,
            "level": 16,
            "card_type": 100,
            "source_type": 32,
            "search": 500,
            "sort_by": 64,
            "sort_dir": 64,
        },
    ),
    (
        risks.router,
        "/risks/metrics",
        {
            "status": 24,
            "category": 32,
            "level": 16,
            "card_type": 100,
            "source_type": 32,
            "search": 500,
        },
    ),
    (
        risk_mitigation_tasks.risks_router,
        "/risks/mitigation-tasks/export",
        {
            "status": 24,
            "category": 32,
            "level": 16,
            "card_type": 100,
            "source_type": 32,
            "search": 500,
        },
    ),
    (servicenow.router, "/servicenow/sync/runs/{run_id}/staged", {"action": 20, "status": 20}),
    (stakeholders.router, "/stakeholder-roles", {"type_key": 100}),
    (surveys.router, "/surveys", {"status": 20}),
    (surveys.router, "/surveys/{survey_id}/responses", {"status": 20}),
    (todos.router, "/todos", {"status": 20}),
    (turbolens.router, "/turbolens/architect/capabilities", {"search": 500}),
    (turbolens.router, "/turbolens/architect/objectives", {"search": 500}),
    (value_stream_catalogue.router, "/value-stream-catalogue", {"locale": 64}),
    (web_portals.router, "/web-portals/filter-options", {"type": 100}),
)


@pytest.mark.parametrize(("router", "path", "limits"), _CASES)
def test_string_query_bounds(router, path, limits):
    route = next(r for r in router.routes if r.path == path and "GET" in r.methods)
    spec = get_openapi(title="Test", version="1", routes=[route])
    params = spec["paths"][path]["get"]["parameters"]
    for name, limit in limits.items():
        field = next(f for f in route.dependant.query_params if f.alias == name)
        param = next(p for p in params if p["in"] == "query" and p["name"] == name)
        schema = param["schema"]
        value = schema.get("anyOf", [schema])[0]
        item = value.get("items", value)
        assert item["maxLength"] == limit, name

        defaults, errors = request_params_to_args([field], QueryParams())
        if param["required"]:
            assert errors[0]["type"] == "missing"
        else:
            assert not errors
            assert defaults == {field.name: schema.get("default")}

        if item.get("format") in ("date", "date-time"):
            # Midnight is valid for both input types. Only vary the fractional precision.
            raw = "2026-01-01T00:00:00." + "0" * (limit - 21) + "Z"
            oversized = raw[:-1] + "0Z"
        else:
            raw = "x" * limit
            oversized = raw + "x"
        first = [(name, "ok")] if "items" in value else []
        parsed, errors = request_params_to_args([field], QueryParams([*first, (name, raw)]))
        assert not errors, name
        if first:
            assert parsed[field.name] == ["ok", raw]
        _, errors = request_params_to_args([field], QueryParams([*first, (name, oversized)]))
        assert len(errors) == 1, name
        assert errors[0]["loc"][:2] == ("query", name)


async def test_resource_sort_keeps_auth_and_permission_checks(monkeypatch):
    api = FastAPI()
    api.include_router(resources.router)
    api.dependency_overrides[get_db] = lambda: object()
    denied = AsyncMock(side_effect=HTTPException(403))
    monkeypatch.setattr(resources.PermissionService, "require_permission", denied)
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        assert (await client.get("/resources", params={"sort_by": "x" * 65})).status_code == 401
        api.dependency_overrides[get_current_user] = lambda: object()
        assert (await client.get("/resources", params={"sort_by": "x" * 64})).status_code == 403
        assert (await client.get("/resources", params={"sort_by": "x" * 65})).status_code == 422
    denied.assert_awaited_once()


async def test_asset_path_bounds_keep_existing_404(monkeypatch):
    api = FastAPI()
    api.include_router(extensions.assets_router)
    lookup = Mock(return_value=None)
    monkeypatch.setattr(extensions.extension_registry, "get", lookup)
    path = "/ext-assets/{key}/{version}/{asset_path}"
    params = api.openapi()["paths"][path]["get"]["parameters"]
    for name in ("key", "version"):
        param = next(p for p in params if p["name"] == name)
        assert param["schema"]["maxLength"] == 64
    key, version = "k" * 64, "1" * 64
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        for k, v in ((key, version), (key + "k", version), (key, version + "1")):
            assert (await client.get(f"/ext-assets/{k}/{v}/logo.svg")).status_code == 404
    lookup.assert_called_once_with(key)
