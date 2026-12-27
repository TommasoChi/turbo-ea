"""Check the common error contracts against the application's actual routes."""

from copy import deepcopy
from functools import partial
from inspect import getclosurevars, isfunction
from typing import Any, cast

import pytest
from fastapi import Depends, Request, routing
from httpx import ASGITransport, AsyncClient
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.api.deps import get_current_user, get_optional_user
from app.database import get_db
from app.main import app
from app.openapi import TurboEA, _is_rate_limited
from app.schemas.openapi_responses import document_http_responses

_SIGN_INS = {
    ("/api/v1/auth/login", "post"),
    ("/api/v1/auth/proxy/session", "post"),
    ("/api/v1/auth/sso/callback", "post"),
    ("/api/v1/diagrams/public/{slug}/sso/callback", "post"),
    ("/api/v1/web-portals/public/{slug}/sso/callback", "post"),
}
_PUBLISHED = {
    ("/api/v1/diagrams/public/{slug}", "get"),
    ("/api/v1/web-portals/public/{slug}", "get"),
    ("/api/v1/web-portals/public/{slug}/bpm/process-map", "get"),
    ("/api/v1/web-portals/public/{slug}/bpm/processes/{process_id}/flow", "get"),
    ("/api/v1/web-portals/public/{slug}/cards", "get"),
    ("/api/v1/web-portals/public/{slug}/ppm/portfolio", "get"),
    ("/api/v1/web-portals/public/{slug}/relation-options", "get"),
}


def test_sign_in_and_publication_errors_allow_anonymous_requests():
    paths = app.openapi()["paths"]
    for path, method in _SIGN_INS:
        operation = paths[path][method]
        assert not operation.get("security")
        assert operation["responses"]["401"]["description"] == "Authentication failed"
    for path, method in _PUBLISHED:
        operation = paths[path][method]
        assert operation["security"] == [{"PublishedSession": []}, {}]
        assert "SSO session" in operation["responses"]["401"]["description"]


def _body(spec, response):
    assert response["description"]
    assert set(response["content"]) == {"application/json"}
    ref = response["content"]["application/json"]["schema"]["$ref"]
    assert ref.startswith("#/components/schemas/")
    return spec["components"]["schemas"][ref.split("/")[-1]]


@pytest.mark.parametrize(
    ("path", "message"),
    [
        ("/api/v1/auth/stop-impersonating", "No active impersonation session"),
        ("/api/v1/admin/extensions/store/billing-portal", "No extension store is configured"),
        (
            "/api/v1/settings/email/test",
            "Email is not configured for the selected sending method. "
            "Complete the required fields under Admin → Settings → Email before testing.",
        ),
    ],
)
def test_action_state_errors_have_a_single_message(path, message):
    spec = app.openapi()
    response = spec["paths"][path]["post"]["responses"]["400"]
    model = _body(spec, response)
    assert model["required"] == ["detail"]
    assert model["properties"]["detail"]["const"] == message


def test_ai_test_reports_only_provider_configuration_errors_as_bad_requests():
    spec = app.openapi()
    response = spec["paths"]["/api/v1/settings/ai/test"]["post"]["responses"]["400"]
    model = _body(spec, response)
    assert model["required"] == ["detail"]
    assert set(model["properties"]["detail"]["enum"]) == {
        "AWS region is required for Amazon Bedrock.",
        "AI provider URL is not configured.",
        "Provider URL is required for Azure Hosted OpenAI.",
        "API key is required for commercial LLM providers.",
    }


def test_financial_settings_report_an_invalid_reference_by_field_key():
    spec = app.openapi()
    response = spec["paths"]["/api/v1/settings/pml/financial-fields"]["get"]["responses"]["422"]
    model = _body(spec, response)
    assert model["required"] == ["detail"]
    detail = model["properties"]["detail"]
    assert detail["type"] == "object"
    assert detail["additionalProperties"]["const"] == "Invalid card reference"


def test_action_errors_preserve_explicit_responses_and_match_the_exact_operation():
    explicit = {"description": "Specific error"}
    operations: dict[str, Any] = {
        "post": {"responses": {"400": explicit.copy()}},
        "get": {"responses": {}},
    }
    spec: dict[str, Any] = {
        "paths": {
            "/api/v1/settings/email/test": operations,
            "/api/v1/settings/pml/financial-fields": {"post": {"responses": {}}},
            "/api/v1/settings/other/test": {"post": {"responses": {}}},
        },
    }
    document_http_responses(spec, set())
    assert operations["post"]["responses"]["400"] == explicit
    assert "400" not in operations["get"]["responses"]
    assert "422" not in spec["paths"]["/api/v1/settings/pml/financial-fields"]["post"]["responses"]
    assert "400" not in spec["paths"]["/api/v1/settings/other/test"]["post"]["responses"]


def test_all_error_responses_match_security_and_decorated_endpoints():
    spec = app.openapi()
    operations = {
        (path, method): op
        for path, methods in spec["paths"].items()
        for method, op in methods.items()
        if isinstance(op, dict) and "operationId" in op
    }
    # Check the wrappers actually mounted on the app, independently of SlowAPI's registries.
    limited: set[tuple[str, str]] = set()
    for context in getattr(routing, "iter_route_contexts", iter)(app.routes):
        if not isinstance(getattr(context, "original_route", context), routing.APIRoute):
            continue
        route = cast(routing.APIRoute, context)
        endpoint = route.endpoint
        if route.include_in_schema and isfunction(endpoint):
            if getclosurevars(endpoint).nonlocals.get("self") is app.state.limiter:
                assert route.methods
                limited.update((route.path_format, method.lower()) for method in route.methods)

    secured = {k for k, op in operations.items() if op.get("security") and {} not in op["security"]}
    # This optional SSO endpoint already documents its own conditional 401.
    logo = ("/api/v1/web-portals/public/{slug}/cards/{card_id}/logo", "get")
    assert logo not in secured
    assert operations[logo]["responses"]["401"] == {
        "description": "This portal requires a valid SSO session",
        "content": {"application/json": {"example": {"detail": "portal_locked"}}},
    }
    assert limited and secured
    for status, expected in (
        ("401", secured | _SIGN_INS | _PUBLISHED),
        ("429", limited),
        ("500", set(operations)),
    ):
        explicit = {logo} if status == "401" else set()
        assert {
            k for k, op in operations.items() if status in op["responses"]
        } == expected | explicit
        for key in expected:
            response = operations[key]["responses"][status]
            assert "headers" not in response
            model = _body(spec, response)
            field = "error" if status == "429" else "detail"
            assert model["type"] == "object"
            assert model["required"] == [field]
            assert set(model["properties"]) == {field}
            prop = model["properties"][field]
            assert prop["type"] == "string"
            if status == "500":
                assert prop["const"] == "Internal Server Error"
            elif status == "429":
                assert prop["pattern"] == "^Rate limit exceeded: "
            else:
                assert "enum" not in prop and "maxLength" not in prop
    for action in ("apply", "preview"):
        path = "/api/v1/archimate/diagrams/{diagram_id}/sync/" + action
        assert (
            operations[path, "post"]["responses"]["401"]["description"] == "Authentication required"
        )


async def test_real_auth_and_slowapi_errors_and_cached_schema():
    api = TurboEA()
    api.dependency_overrides[get_db] = lambda: object()
    limiter = Limiter(key_func=get_remote_address)
    api.state.limiter = limiter
    api.add_exception_handler(RateLimitExceeded, app.exception_handlers[RateLimitExceeded])

    @api.get("/private", dependencies=[Depends(get_current_user)])
    async def private():
        pytest.fail("The unauthenticated request should not enter the handler")

    @api.get("/public")
    @limiter.limit("1/minute")
    async def public(request: Request):
        return {"ok": True}

    @api.get("/optional", dependencies=[Depends(get_optional_user)])
    async def optional():
        return {}

    spec = api.openapi()
    assert spec is api.openapi()
    assert "401" in spec["paths"]["/private"]["get"]["responses"]
    for path in ("/public", "/optional"):
        assert "401" not in spec["paths"][path]["get"]["responses"]
    assert "429" in spec["paths"]["/public"]["get"]["responses"]
    api.openapi_schema = None
    assert api.openapi() == spec
    async with AsyncClient(transport=ASGITransport(app=api), base_url="http://test") as client:
        denied = await client.get("/private")
        assert denied.status_code == 401
        assert denied.json() == {"detail": "Not authenticated"}
        assert (await client.get("/public")).status_code == 200
        limited = await client.get("/public")
        assert limited.status_code == 429
        assert set(limited.json()) == {"error"}
        assert limited.json()["error"].startswith("Rate limit exceeded: ")


def test_missing_limiter_or_endpoint_cannot_apply_a_limit():
    limiter = Limiter(key_func=get_remote_address)
    assert not _is_rate_limited(None, get_current_user, "get")
    assert not _is_rate_limited(limiter, None, "get")
    assert not _is_rate_limited(limiter, partial(get_current_user), "get")


def test_limiter_discovery_handles_methods_exemptions_and_dynamic_limits():
    api = TurboEA()
    limiter = Limiter(key_func=get_remote_address)
    api.state.limiter = limiter

    def dynamic_limit() -> str:
        pytest.fail("Schema generation must not execute a dynamic provider")

    @api.get("/dynamic")
    @api.post("/dynamic")
    @limiter.limit(dynamic_limit, methods=["POST"])
    async def dynamic(request: Request):
        return {}

    @api.get("/exempt")
    @limiter.exempt
    @limiter.limit("1/minute")
    async def exempt(request: Request):
        return {}

    @api.get("/hidden", include_in_schema=False)
    @limiter.limit("1/minute")
    async def hidden(request: Request):
        return {}

    paths = api.openapi()["paths"]
    assert "/hidden" not in paths
    assert "429" not in paths["/exempt"]["get"]["responses"]
    assert "429" not in paths["/dynamic"]["get"]["responses"]
    assert "429" in paths["/dynamic"]["post"]["responses"]


def test_explicit_responses_and_conflicting_models_are_preserved():
    custom: dict[str, dict[str, Any]] = {
        "401": {"$ref": "#/components/responses/Unauthorized"},
        "429": {"description": "Wait", "content": {"text/plain": {"schema": {"type": "string"}}}},
        "500": {"description": "Failed", "headers": {"X-Error": {"schema": {"type": "string"}}}},
        "503": {"description": "Offline"},
    }
    original = deepcopy(custom)
    models = {"InternalServerError": {"type": "number"}}
    spec = {
        "components": {"schemas": models},
        "paths": {"/example": {"get": {"security": [{"Key": []}], "responses": custom}}},
    }
    document_http_responses(spec, {("/example", "get")})
    first = deepcopy(spec)
    document_http_responses(spec, {("/example", "get")})
    assert spec == first
    assert models["InternalServerError"] == {"type": "number"}
    assert _body(spec, custom["500"])["properties"]["detail"]["const"] == "Internal Server Error"
    custom["500"].pop("content")
    assert custom == original


def test_only_http_operations_receive_error_models():
    spec = {
        "paths": {"/example": {"summary": "Hi", "parameters": [], "x-custom": {"responses": {}}}}
    }
    original = deepcopy(spec)
    document_http_responses(spec, set())
    assert spec == original
