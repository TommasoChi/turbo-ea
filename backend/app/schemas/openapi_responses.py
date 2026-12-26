"""Publish shared JSON error bodies without overriding endpoint-specific contracts."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class AuthenticationError(BaseModel):
    detail: str


class RateLimitError(BaseModel):
    error: str = Field(pattern=r"^Rate limit exceeded: ")


class InternalServerError(BaseModel, extra="forbid"):
    detail: Literal["Internal Server Error"]


_HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
_ERRORS: dict[str, tuple[str, type[BaseModel]]] = {
    "401": ("Authentication required", AuthenticationError),
    "429": ("Too many requests", RateLimitError),
    "500": ("Internal Server Error", InternalServerError),
}


def _register(schema: dict[str, Any], model: type[BaseModel]) -> str:
    models = schema.setdefault("components", {}).setdefault("schemas", {})
    body = model.model_json_schema(mode="serialization")
    name = model.__name__
    suffix = 1
    while name in models and models[name] != body:
        suffix += 1
        name = f"{model.__name__}{suffix}"
    models.setdefault(name, body)
    return f"#/components/schemas/{name}"


def document_http_responses(schema: dict[str, Any], rate_limited: set[tuple[str, str]]) -> None:
    refs: dict[str, str] = {}
    for path, item in schema["paths"].items():
        for method, operation in item.items():
            if method not in _HTTP_METHODS:
                continue
            responses = operation["responses"]
            security = operation.get("security", schema.get("security"))
            statuses = ["500"]
            # Each option is an alternative, including the anonymous option {}.
            if security and all(security):
                statuses.append("401")
            if (path, method) in rate_limited:
                statuses.append("429")
            for status in statuses:
                description, model = _ERRORS[status]
                response = responses.setdefault(status, {"description": description})
                if "$ref" in response or "content" in response:
                    continue
                if status not in refs:
                    refs[status] = _register(schema, model)
                response["content"] = {"application/json": {"schema": {"$ref": refs[status]}}}
