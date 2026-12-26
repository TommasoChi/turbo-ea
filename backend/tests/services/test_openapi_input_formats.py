"""Only declare an integer width when the input bounds prove it."""

from typing import Any

from app.main import app
from app.schemas.openapi_strings import document_field_formats


def test_generated_input_integer_formats() -> None:
    schema = app.openapi()
    params = schema["paths"]["/api/v1/admin/audit-log"]["get"]["parameters"]
    page = next(p["schema"] for p in params if p["name"] == "page")
    assert page["format"] == "int32"
    models = schema["components"]["schemas"]
    automation = models["ProcessAssessmentUpdate"]["properties"]["automation"]
    integer = next(member for member in automation["anyOf"] if member["type"] == "integer")
    assert integer["format"] == "int32"
    total = models["PortfolioInsightsRequest"]["properties"]["total_apps"]
    assert total["format"] == "int64"
    assert total["maximum"] == 2**53 - 1


def test_nested_input_widths_preserve_formats_and_ignore_output_only_fields() -> None:
    bounded = {"type": "integer", "minimum": 0, "maximum": 10}
    fields: dict[str, Any] = {
        "nested": {"items": {"anyOf": [dict(bounded), {"type": "null"}]}},
        "explicit": {**bounded, "format": "int64"},
        "lower": {"type": "integer", "minimum": 0},
        "upper": {"type": "integer", "maximum": 20},
        "wide": {**bounded, "minimum": -(2**31) - 1},
        "too_big": {**bounded, "maximum": 2**63},
        "too_small": {**bounded, "minimum": -(2**63) - 1},
        "decimal": {**bounded, "type": "number"},
    }
    output = dict(bounded)
    models = {"Request": {"properties": fields}, "Result": {"properties": {"count": output}}}
    request = {"schema": {"$ref": "#/components/schemas/Request"}}
    response = {"schema": {"$ref": "#/components/schemas/Result"}}
    op = {
        "operationId": "save",
        "requestBody": {"content": {"application/json": request}},
        "responses": {"200": {"content": {"application/json": response}}},
    }
    document_field_formats({"components": {"schemas": models}, "paths": {"/": {"post": op}}})
    assert fields["nested"]["items"]["anyOf"][0] == {**bounded, "format": "int32"}
    assert fields["explicit"]["format"] == "int64"
    assert fields["wide"]["format"] == "int64"
    for key in ("lower", "upper", "too_big", "too_small", "decimal"):
        assert "format" not in fields[key]
    assert output == bounded
