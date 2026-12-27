"""Path limits describe exact database lookups without changing 404 handling."""

import pytest
from fastapi.dependencies.utils import request_params_to_args

from app.api.v1 import automations, bpm, calculations
from app.main import app
from app.services.automations import templates


@pytest.mark.parametrize(
    ("path", "name", "limit"),
    (
        ("/web-portals/public/{slug}", "slug", 200),
        ("/diagrams/public/{slug}", "slug", 64),
        ("/custom-locales/{code}", "code", 10),
        ("/custom-locales/catalogue/{code}/install", "code", 10),
        ("/roles/{key}", "key", 50),
        ("/metamodel/categories/{key}", "key", 100),
        ("/metamodel/types/{key}", "key", 100),
        ("/metamodel/types/{type_key}/stakeholder-roles", "type_key", 100),
        ("/metamodel/types/{type_key}/stakeholder-roles/{role_key}", "role_key", 50),
        ("/metamodel/enterprise-objects/{key}", "key", 64),
        ("/metamodel/viewpoints/{key}", "key", 64),
        (
            "/metamodel/viewpoints/{key}/objects/{enterprise_object_key}",
            "enterprise_object_key",
            64,
        ),
        ("/diagrams/viewpoints-for-tab/{viewpoint_key}", "viewpoint_key", 64),
        ("/metamodel/cost-item-types/{key}", "key", 64),
        ("/metamodel/license-metrics/{key}", "key", 64),
        ("/metamodel/license-metrics/{metric_key}/types", "metric_key", 64),
        ("/metamodel/license-metrics/{metric_key}/types/{key}", "key", 64),
        ("/eol/custom-products/{key}", "key", 100),
    ),
)
def test_exact_lookup_path_lengths(path, name, limit):
    checked = []
    for route, operations in app.openapi()["paths"].items():
        if not route.startswith("/api/v1" + path):
            continue
        for method, operation in operations.items():
            for param in operation.get("parameters", []):
                if param["in"] == "path" and param["name"] == name:
                    assert param["schema"]["maxLength"] == limit, (route, method, name)
                    checked.append((route, method))
    assert checked


@pytest.mark.parametrize(
    ("method", "route", "ids"),
    (
        ("get", "/cards/{card_id}", {"card_id"}),
        ("get", "/cards/{card_id}/documents", {"card_id"}),
        ("get", "/users/{user_id}", {"user_id"}),
        ("get", "/ppm/initiatives/{initiative_id}/reports", {"initiative_id"}),
        ("get", "/ppm/initiatives/{initiative_id}/tasks", {"initiative_id"}),
        ("get", "/ppm/tasks/{task_id}/comments", {"task_id"}),
        ("patch", "/ppm/budgets/{budget_id}", {"budget_id"}),
        ("delete", "/adr/{adr_id}/files/{attachment_id}", {"adr_id", "attachment_id"}),
        ("get", "/document-images/{kind}/{image_id}", {"image_id"}),
        ("get", "/reports/value-chain/{category_id}", {"category_id"}),
        ("delete", "/eol/custom-products/{key}/cycles/{cycle_id}", {"cycle_id"}),
        ("post", "/tag-groups/{group_id}/tags", {"group_id"}),
        (
            "post",
            "/surveys/{survey_id}/respond/{card_id}/costs/preview",
            {"survey_id", "card_id"},
        ),
        (
            "post",
            "/mitigation-tasks/{task_id}/occurrences/{occurrence_id}/complete",
            {"task_id", "occurrence_id"},
        ),
        ("patch", "/tag-groups/{group_id}/tags/{tag_id}", {"group_id", "tag_id"}),
        (
            "put",
            "/bpm/processes/{process_id}/flow/versions/{version_id}"
            "/draft-elements/{bpmn_element_id}",
            {"process_id", "version_id"},
        ),
    ),
)
def test_manually_parsed_uuid_paths_allow_the_urn_length(method, route, ids):
    params = app.openapi()["paths"]["/api/v1" + route][method]["parameters"]
    paths = {p["name"]: p["schema"] for p in params if p["in"] == "path"}
    for name in ids:
        assert paths[name]["type"] == "string"
        assert paths[name]["maxLength"] == 45
        assert paths[name]["format"] == "uuid"
    if "bpmn_element_id" in paths:
        # A BPMN element name shares this route with two UUIDs.
        assert paths["bpmn_element_id"]["type"] == "string"
        assert paths["bpmn_element_id"]["maxLength"] == 200
        assert paths["bpmn_element_id"].get("format") != "uuid"


def test_watch_stream_id_is_an_opaque_token():
    route = "/api/v1/events/stream/{stream_id}/watch"
    params = app.openapi()["paths"][route]["put"]["parameters"]
    schema = next(p["schema"] for p in params if p["in"] == "path" and p["name"] == "stream_id")
    assert schema["type"] == "string"
    assert schema["maxLength"] == 43
    assert schema.get("format") != "uuid"


@pytest.mark.parametrize(
    ("router", "method", "path", "name", "constraint", "value"),
    (
        (
            calculations.router,
            "post",
            "/calculations/recalculate/{type_key}",
            "type_key",
            {"maxLength": 100},
            "x" * 101,
        ),
        (
            bpm.router,
            "get",
            "/bpm/templates/{template_key}",
            "template_key",
            {"enum": sorted(t["key"] for t in bpm.TEMPLATES)},
            "unknown-template",
        ),
        (
            automations.router,
            "post",
            "/automations/templates/{template_key}/use",
            "template_key",
            {"enum": sorted(templates.BY_KEY)},
            "unknown-template",
        ),
    ),
    ids=("calculation-type", "bpm-template", "automation-template"),
)
def test_lookup_keys_are_documented_without_early_rejection(
    router, method, path, name, constraint, value
):
    params = app.openapi()["paths"]["/api/v1" + path][method]["parameters"]
    schema = next(p["schema"] for p in params if p["in"] == "path" and p["name"] == name)
    assert schema["type"] == "string"
    assert schema.get("format") != "uuid"
    assert constraint.items() <= schema.items()

    route = next(r for r in router.routes if r.path == path and method.upper() in r.methods)
    values, errors = request_params_to_args(route.dependant.path_params, {name: value})
    assert not errors
    assert values[name] == value


def test_stricter_settings_and_manual_parsing_are_preserved() -> None:
    from app.schemas.request_limits import document_request_limits

    param = {"in": "path", "name": "slug", "schema": {"type": "string", "maxLength": 12}}
    route = "/api/v1/web-portals/public/{slug}"
    document_request_limits({"paths": {route: {"get": {"parameters": [param]}}}})
    assert param["schema"]["maxLength"] == 12
    route += "/cards/{card_id}/logo"
    path = app.openapi()["paths"][route]["get"]["parameters"]
    value = next(p["schema"] for p in path if p["name"] == "card_id")
    assert value["format"] == "uuid"
    assert value["maxLength"] == 45


def test_unbounded_relation_key_and_composite_brand_slug():
    paths = app.openapi()["paths"]
    params = paths["/api/v1/metamodel/relation-types/{key}"]["get"]["parameters"]
    assert "maxLength" not in next(p["schema"] for p in params if p["in"] == "path")
    params = paths["/api/v1/card-logos/brand-icons/{slug}.png"]["get"]["parameters"]
    assert next(p["schema"] for p in params if p["in"] == "path")["maxLength"] == 76


@pytest.mark.parametrize(
    ("route", "name", "limit"),
    (
        ("cards", "search", 200),
        ("cards", "subtype", 100),
        ("cards", "tag_ids", 8192),
        ("cards", "related_type", 100),
        ("cards", "related_id", 45),
        ("bpm/processes/{process_id}/flow", "process_id", 45),
        ("ppm/portfolio", "group_by", 108),
        ("relation-options", "type_key", 100),
    ),
)
def test_public_portal_input_limits(route, name, limit):
    path = "/api/v1/web-portals/public/{slug}/" + route
    params = app.openapi()["paths"][path]["get"]["parameters"]
    schema = next(p["schema"] for p in params if p["name"] == name)
    value = next(s for s in schema.get("anyOf", [schema]) if s.get("type") == "string")
    assert value["maxLength"] == limit
    if name == "tag_ids":
        assert value["x-maxItems"] == 200


def test_public_portal_sort_choices():
    path = "/api/v1/web-portals/public/{slug}/cards"
    params = {p["name"]: p["schema"] for p in app.openapi()["paths"][path]["get"]["parameters"]}
    assert params["sort_by"]["default"] == "name"
    assert params["sort_dir"]["default"] == "asc"
    assert set(params["sort_dir"]["enum"]) == {"asc", "desc"}
    assert set(params["sort_by"]["enum"]) == {
        "name",
        "type",
        "status",
        "approval_status",
        "data_quality",
        "created_at",
        "updated_at",
        "subtype",
    }
