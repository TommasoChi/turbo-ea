"""Publish shared JSON error bodies without overriding endpoint-specific contracts."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class AuthenticationError(BaseModel):
    detail: str


class RateLimitError(BaseModel):
    error: str = Field(pattern=r"^Rate limit exceeded: ")


class InternalServerError(BaseModel, extra="forbid"):
    detail: Literal["Internal Server Error"]


class NoImpersonationError(BaseModel, extra="forbid"):
    detail: Literal["No active impersonation session"]


class BillingPortalConfigError(BaseModel, extra="forbid"):
    detail: Literal["No extension store is configured"]


class EmailTestConfigError(BaseModel, extra="forbid"):
    detail: Literal[
        "Email is not configured for the selected sending method. "
        "Complete the required fields under Admin → Settings → Email before testing."
    ]


class AIConnectionConfigError(BaseModel, extra="forbid"):
    detail: Literal[
        "AWS region is required for Amazon Bedrock.",
        "AI provider URL is not configured.",
        "Provider URL is required for Azure Hosted OpenAI.",
        "API key is required for commercial LLM providers.",
    ]


class FinancialFieldReferenceError(BaseModel, extra="forbid"):
    detail: dict[str, Literal["Invalid card reference"]] = Field(
        json_schema_extra={"minProperties": 1, "maxProperties": 1}
    )


# These operations reject the current session or stored configuration, not a request body.
_OPERATION_ERRORS: dict[tuple[str, str], tuple[str, str, type[BaseModel]]] = {
    ("/api/v1/auth/stop-impersonating", "post"): (
        "400",
        "No active impersonation session",
        NoImpersonationError,
    ),
    ("/api/v1/admin/extensions/store/billing-portal", "post"): (
        "400",
        "No extension store is configured",
        BillingPortalConfigError,
    ),
    ("/api/v1/settings/email/test", "post"): (
        "400",
        "Incomplete email configuration",
        EmailTestConfigError,
    ),
    ("/api/v1/settings/ai/test", "post"): (
        "400",
        "Incomplete AI provider configuration",
        AIConnectionConfigError,
    ),
    ("/api/v1/settings/pml/financial-fields", "get"): (
        "422",
        "A stored financial field contains an invalid card reference",
        FinancialFieldReferenceError,
    ),
}
_HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
_SIGN_IN_PATHS = {
    "/api/v1/auth/login",
    "/api/v1/auth/proxy/session",
    "/api/v1/auth/sso/callback",
    "/api/v1/diagrams/public/{slug}/sso/callback",
    "/api/v1/web-portals/public/{slug}/sso/callback",
}
_MODELS: dict[str, type[BaseModel]] = {
    "401": AuthenticationError,
    "429": RateLimitError,
    "500": InternalServerError,
}


def _unauthorized_description(
    path: str, method: str, security: list[dict[str, list[str]]] | None
) -> str | None:
    # Sign-in can reject credentials without requiring a session up front.
    if method == "post" and path in _SIGN_IN_PATHS:
        return "Authentication failed"
    if security and all(security):
        return "Authentication required"
    # Anonymous access depends on the publication's current access mode.
    if method == "get" and any("PublishedSession" in option for option in security or []):
        return "This publication requires a valid SSO session (portal_locked)"
    return None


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


def _document_operation_error(
    schema: dict[str, Any], path: str, method: str, responses: dict[str, Any]
) -> None:
    error = _OPERATION_ERRORS.get((path, method))
    if error is None:
        return
    status, description, model = error
    if status not in responses:
        ref = _register(schema, model)
        responses[status] = {
            "description": description,
            "content": {"application/json": {"schema": {"$ref": ref}}},
        }


def document_http_responses(schema: dict[str, Any], rate_limited: set[tuple[str, str]]) -> None:
    refs: dict[str, str] = {}
    for path, item in schema["paths"].items():
        for method, operation in item.items():
            if method not in _HTTP_METHODS:
                continue
            responses = operation["responses"]
            _document_operation_error(schema, path, method, responses)
            security = operation.get("security", schema.get("security"))
            descriptions = {"500": "Internal Server Error"}
            unauthorized = _unauthorized_description(path, method, security)
            if unauthorized:
                descriptions["401"] = unauthorized
            if (path, method) in rate_limited:
                descriptions["429"] = "Too many requests"
            for status, description in descriptions.items():
                response = responses.setdefault(status, {"description": description})
                if "$ref" in response or "content" in response:
                    continue
                if status not in refs:
                    refs[status] = _register(schema, _MODELS[status])
                response["content"] = {"application/json": {"schema": {"$ref": refs[status]}}}
