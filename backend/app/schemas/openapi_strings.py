"""Expose bounds implicit in validated Pydantic types, without adding validators."""

import re
from collections.abc import Iterator
from typing import Any

from pydantic.networks import MAX_EMAIL_LENGTH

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


def document_string_formats(schema: Schema) -> None:
    """Process request models first so shared models keep the wider input contract."""
    models = schema.get("components", {}).get("schemas", {})
    seen: set[str] = set()
    responses = []
    for methods in schema["paths"].values():
        for op in methods.values():
            if not isinstance(op, dict) or "operationId" not in op:
                continue
            for param in op.get("parameters", []):
                for field in _fields(param.get("schema", {}), models, seen):
                    _bound(field, _INPUT)
            for body in _content(op.get("requestBody", {})):
                for field in _fields(body, models, seen):
                    _bound(field, _INPUT)
            responses.extend(op.get("responses", {}).values())
    for response in responses:
        for body in _content(response):
            for field in _fields(body, models, seen):
                _bound(field, _OUTPUT)
