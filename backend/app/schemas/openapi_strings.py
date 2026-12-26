"""Document string bounds and integer formats without adding validators."""

import re
from collections.abc import Iterator
from typing import Any

from pydantic.networks import MAX_EMAIL_LENGTH

from app.schemas.integer_limits import INT32_MAX, INT32_MIN

Schema = dict[str, Any]

# Only anchored patterns with known finite bounds. Do not infer a maximum
# from arbitrary regular expressions, especially unbounded quantifiers.
_PATTERN_LIMITS = {
    "^[A-Za-z][A-Za-z0-9_]{0,63}$": 64,
    "^#[0-9a-fA-F]{6}$": 7,
    "^#[0-9A-Fa-f]{6}$": 7,
    "^[0-9a-f]{64}$": 64,
    "^Initiative$": 10,
}
_CHOICES = re.compile(r"\^\(([a-zA-Z0-9_]+(?:\|[a-zA-Z0-9_]+)*)\)\$")
# Pydantic also accepts URN UUIDs (urn:uuid: plus the 36-character form).
# Date/time inputs accept timestamps and fractional precision beyond that
# emitted by the serializer. The ISO bounds apply only to responses.
_INPUT = {"uuid": 45, "email": MAX_EMAIL_LENGTH}
_OUTPUT = {"uuid": 36, "date": 10, "date-time": 32}


def _bound(field: Schema, formats: dict[str, int]) -> None:
    if field.get("type") != "string" or {"maxLength", "const", "enum"}.intersection(field):
        return
    pattern = field.get("pattern", "")
    if choices := _CHOICES.fullmatch(pattern):
        field["maxLength"] = max(map(len, choices[1].split("|")))
    elif limit := _PATTERN_LIMITS.get(pattern) or formats.get(field.get("format", "")):
        field["maxLength"] = limit


def _bound_input(field: Schema) -> None:
    if field.get("type") != "integer":
        _bound(field, _INPUT)
        return
    low, high = field.get("minimum"), field.get("maximum")
    if "format" in field or low is None or high is None:
        return
    if INT32_MIN <= low <= high <= INT32_MAX:
        field["format"] = "int32"
    elif -(2**63) <= low <= high < 2**63:
        field["format"] = "int64"


def _bound_output(field: Schema) -> None:
    # FastAPI converted the numeric keywords to floats. Restore the exact int64 bounds.
    if bounds := field.pop("x-output-bounds", None):
        field["minimum"], field["maximum"] = bounds
    _bound(field, _OUTPUT)


def _fields(node: Schema, models: dict[str, Schema], seen: set[str]) -> Iterator[Schema]:
    """Visit schema keywords only, never examples or defaults. Follow shared models once."""
    ref = node.get("$ref", "")
    if ref.startswith("#/components/schemas/") and ref not in seen:
        seen.add(ref)
        yield from _fields(models[ref.rsplit("/", 1)[-1]], models, seen)
    yield node
    for prop in node.get("properties", {}).values():
        yield from _fields(prop, models, seen)
    for key in ("anyOf", "allOf", "oneOf"):
        for member in node.get(key, []):
            yield from _fields(member, models, seen)
    for key in ("items", "additionalProperties"):
        child = node.get(key)
        if isinstance(child, dict):
            yield from _fields(child, models, seen)


def _content(message: Schema) -> Iterator[Schema]:
    for media in message.get("content", {}).values():
        if "schema" in media:
            yield media["schema"]


def document_field_formats(schema: Schema) -> None:
    """Process request models first so shared models keep the wider input contract."""
    models = schema.get("components", {}).get("schemas", {})
    seen: set[str] = set()
    responses = []
    for methods in schema["paths"].values():
        for op in methods.values():
            if not isinstance(op, dict) or "operationId" not in op:
                continue
            inputs = [param.get("schema", {}) for param in op.get("parameters", [])]
            inputs.extend(_content(op.get("requestBody", {})))
            for node in inputs:
                for field in _fields(node, models, seen):
                    _bound_input(field)
            responses.extend(op.get("responses", {}).values())
    for response in responses:
        for body in _content(response):
            for field in _fields(body, models, seen):
                _bound_output(field)
