"""Verify the documented alternatives against the dependencies of every API operation."""

from fastapi import routing

from app.api.deps import get_current_user, get_optional_user
from app.api.v1 import diagrams, events, mcp_sessions, web_portals
from app.core.ops_auth import verify_ops_request
from app.main import app


def _calls(dependant):
    yield dependant.call
    for child in dependant.dependencies:
        yield from _calls(child)


def test_openapi_security_schemes():
    schema = app.openapi()
    assert not schema.get("security")
    schemes = schema["components"]["securitySchemes"]
    assert schemes["BearerAuth"]["scheme"] == "bearer"
    assert schemes["SessionCookie"]["in"] == "cookie"
    assert schemes["SessionCookie"]["name"] == "access_token"
    assert schemes["PublishedSession"]["name"] == "portal_access"
    assert schemes["McpService"]["name"] == mcp_sessions.SERVICE_HEADER
    assert "StreamToken" not in schemes
    stream = schema["paths"]["/api/v1/events/stream"]["get"]
    assert all(p["name"] != "token" for p in stream["parameters"])
    assert "token" in stream["responses"]["400"]["description"]

    for name in ("Signature", "Timestamp", "Nonce"):
        scheme = schemes[f"Ops{name}"]
        assert (scheme["in"], scheme["name"]) == ("header", f"X-Ops-{name}")


def _assert_credentials(route, options):
    calls = set(_calls(route.dependant))
    if route.endpoint is mcp_sessions.create_mcp_session:
        assert options == [
            {"BearerAuth": [], "McpService": []},
            {"SessionCookie": [], "McpService": []},
        ]
    elif route.endpoint is mcp_sessions.refresh_mcp_session:
        assert options == [{"McpService": []}]
    elif route.endpoint is events.event_stream:
        assert options == [{"BearerAuth": []}, {"SessionCookie": []}]
    elif verify_ops_request in calls:
        assert options == [{"OpsSignature": [], "OpsNonce": [], "OpsTimestamp": []}]
    elif {diagrams.require_public_diagram, web_portals.require_portal_access} & calls:
        assert options == [{"PublishedSession": []}, {}]
    elif get_optional_user in calls:
        assert options == [{"BearerAuth": []}, {"SessionCookie": []}, {}]
    elif get_current_user in calls:
        assert options == [{"BearerAuth": []}, {"SessionCookie": []}]
    else:
        assert not options


def test_openapi_security_matches_route_dependencies():
    schema = app.openapi()
    checked = set()
    for route in getattr(routing, "iter_route_contexts", iter)(app.routes):
        if not isinstance(getattr(route, "original_route", route), routing.APIRoute):
            continue
        if not route.include_in_schema:
            continue
        for method in route.methods:
            operation = schema["paths"][route.path_format][method.lower()]
            _assert_credentials(route, operation.get("security", []))
            checked.add(operation["operationId"])

    assert checked == {
        op["operationId"]
        for item in schema["paths"].values()
        for op in item.values()
        if isinstance(op, dict) and "operationId" in op
    }
