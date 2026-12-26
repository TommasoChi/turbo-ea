"""Describe request credentials, limits and shared errors not inferred by FastAPI."""

from collections.abc import Callable, Iterator
from typing import Any, Protocol, TypeGuard

from fastapi import FastAPI, routing
from fastapi.dependencies.models import Dependant
from slowapi import Limiter

from app.api.deps import get_current_user, get_optional_user
from app.api.v1 import diagrams, events, mcp_sessions, web_portals
from app.core import ops_auth
from app.schemas.openapi_responses import document_http_responses
from app.schemas.openapi_strings import document_string_formats
from app.schemas.request_limits import document_request_limits
from app.services.public_access import PUBLIC_ACCESS_COOKIE


def _key(location: str, name: str, description: str) -> dict[str, str]:
    return {"type": "apiKey", "in": location, "name": name, "description": description}


def _schemes() -> dict[str, dict[str, str]]:
    return {
        "BearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "Send a Bearer JWT. See RFC8725 for JWT best practices.",
        },
        "SessionCookie": _key("cookie", "access_token", "HTTP-only sign-in cookie."),
        "PublishedSession": _key(
            "cookie",
            PUBLIC_ACCESS_COOKIE,
            "Required for SSO-protected publications only. Bound to one portal or diagram.",
        ),
        "McpService": _key("header", mcp_sessions.SERVICE_HEADER, "MCP server service token."),
        "OpsSignature": _key(
            "header", ops_auth.SIGNATURE_HEADER, "Base64 Ed25519 request signature."
        ),
        "OpsTimestamp": _key("header", ops_auth.TIMESTAMP_HEADER, "Signed Unix time in seconds."),
        "OpsNonce": _key("header", ops_auth.NONCE_HEADER, "Single-use signed request nonce."),
    }


def _dependencies(node: Dependant) -> Iterator[Callable[..., Any]]:
    for child in node.dependencies:
        if child.call is not None:
            yield child.call
        yield from _dependencies(child)


def _requirements(node: Dependant) -> list[dict[str, list[str]]]:
    # Separate objects mean OR. Credentials inside the same object are all required.
    calls = set(_dependencies(node))
    if get_current_user in calls or node.call is events.event_stream:
        service: dict[str, list[str]] = (
            {"McpService": []} if node.call is mcp_sessions.create_mcp_session else {}
        )
        return [{"BearerAuth": [], **service}, {"SessionCookie": [], **service}]
    if get_optional_user in calls:
        return [{"BearerAuth": []}, {"SessionCookie": []}, {}]
    if node.call is mcp_sessions.refresh_mcp_session:
        return [{"McpService": []}]
    if ops_auth.verify_ops_request in calls:
        return [{"OpsSignature": [], "OpsNonce": [], "OpsTimestamp": []}]
    if diagrams.require_public_diagram in calls or web_portals.require_portal_access in calls:
        return [{"PublishedSession": []}, {}]
    return []


class _SchemaRoute(Protocol):
    include_in_schema: bool
    dependant: Dependant
    methods: set[str]
    path_format: str


def _is_api_route(route: object) -> TypeGuard[_SchemaRoute]:
    # An included route context delegates these attributes to its effective APIRoute.
    return isinstance(getattr(route, "original_route", route), routing.APIRoute)


def _is_rate_limited(
    limiter: Limiter | None, endpoint: Callable[..., Any] | None, method: str
) -> bool:
    # SlowAPI indexes both kinds of decorator by module and function name.
    # Inspect the registrations without evaluating request-dependent providers.
    if limiter is None or endpoint is None or not hasattr(endpoint, "__name__"):
        return False
    key = f"{endpoint.__module__}.{endpoint.__name__}"
    return key not in limiter._exempt_routes and any(
        rule.methods is None or method in rule.methods
        for registry in (limiter._route_limits, limiter._dynamic_route_limits)
        for rule in registry.get(key, ())
    )


class TurboEA(FastAPI):
    def openapi(self) -> dict[str, Any]:
        previous = self.openapi_schema
        schema = super().openapi()
        if schema is previous:
            return schema

        document_string_formats(schema)
        document_request_limits(schema)
        schema.setdefault("components", {}).setdefault("securitySchemes", {}).update(_schemes())
        limiter = getattr(self.state, "limiter", None)
        rate_limited: set[tuple[str, str]] = set()
        # New FastAPI versions defer router inclusion. Older ones expose flat APIRoutes.
        for route in getattr(routing, "iter_route_contexts", iter)(self.routes):
            if not _is_api_route(route):
                continue
            if not route.include_in_schema:
                continue
            requirements = _requirements(route.dependant)
            for verb in route.methods:
                method = verb.lower()
                if requirements:
                    schema["paths"][route.path_format][method]["security"] = requirements
                if _is_rate_limited(limiter, route.dependant.call, method):
                    rate_limited.add((route.path_format, method))
        document_http_responses(schema, rate_limited)
        return schema
