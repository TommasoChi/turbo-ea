"""Bounds describe existing Pydantic contracts without changing request validation."""

from datetime import UTC, date, datetime, timedelta, timezone
from uuid import UUID

from pydantic import TypeAdapter
from pydantic.networks import MAX_EMAIL_LENGTH

from app.main import app


def test_bounded_string_patterns_and_email() -> None:
    models = app.openapi()["components"]["schemas"]
    assert models["CostSetOp"]["properties"]["key"]["maxLength"] == 64
    assert models["LoginRequest"]["properties"]["email"]["maxLength"] == MAX_EMAIL_LENGTH


def test_uuid_formats_and_temporal_inputs() -> None:
    uuid = UUID(int=1)
    assert TypeAdapter(UUID).validate_python(uuid.urn) == uuid
    assert len(uuid.urn) == 45
    # Timestamps and fractional seconds accepted on input need not have the
    # same length as the canonical ISO representation produced on output.
    assert TypeAdapter(date).validate_python("0" * 100) == date(1970, 1, 1)
    assert TypeAdapter(datetime).validate_python("0" * 100) == datetime(1970, 1, 1, tzinfo=UTC)
    value = datetime.max.replace(tzinfo=timezone(timedelta(hours=2)))
    assert len(TypeAdapter(datetime).dump_python(value, mode="json")) == 32


def test_version_documented_without_preempting_authorization() -> None:
    from fastapi import Request

    from app.schemas.archimate_version import collect_version_query

    params = [
        param
        for path in app.openapi()["paths"].values()
        for op in path.values()
        for param in op.get("parameters", [])
        if param["name"] == "archimate_version"
    ]
    assert params
    for param in params:
        assert param["schema"]["anyOf"][0]["enum"] == ["3.2"]
    for model in ("ArchimateShapeChoice", "LdvDiagramCreate", "DiagramCreate"):
        field = app.openapi()["components"]["schemas"][model]["properties"]["archimate_version"]
        assert field["enum"] == ["3.2"]
    request = Request({"type": "http", "query_string": b"archimate_version=4.0"})
    assert collect_version_query(request, "4.0") == ("4.0",)


def test_input_and_serialized_temporal_fields_have_distinct_bounds() -> None:
    models = app.openapi()["components"]["schemas"]
    props = models["DiagramVersionSummary"]["properties"]
    assert props["id"]["maxLength"] == 36
    assert props["created_at"]["maxLength"] == 32
    assert models["RescueAccessRequest"]["properties"]["expires_at"]["maxLength"] == 64
    assert models["ArchimateSyncApplyRequest"]["properties"]["submission_uuid"]["maxLength"] == 45


def test_shared_models_and_unbounded_patterns() -> None:
    from app.schemas.openapi_strings import document_string_formats

    props: dict[str, dict[str, str | int]] = {
        "uuid": {"type": "string", "format": "uuid"},
        "timestamp": {"type": "string", "format": "date-time"},
        "value": {"type": "string", "pattern": "^(a|b+)$"},
        "fixed": {"type": "string", "pattern": "^(x|xyz)$"},
        "short": {"type": "string", "pattern": "^(x|xyz)$", "maxLength": 1},
    }
    message = {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/A"}}}}
    models = {
        "A": {"properties": {"children": {"items": {"$ref": "#/components/schemas/B"}}}},
        "B": {"properties": {**props, "parent": {"$ref": "#/components/schemas/A"}}},
    }
    paths = {
        "/read": {"get": {"operationId": "read", "responses": {"200": message}}},
        "/save": {"post": {"operationId": "save", "requestBody": message}},
    }
    document_string_formats({"components": {"schemas": models}, "paths": paths})
    assert props["uuid"]["maxLength"] == 45
    assert "maxLength" not in props["timestamp"]
    assert "maxLength" not in props["value"]
    assert props["fixed"]["maxLength"] == 3
    assert props["short"]["maxLength"] == 1
