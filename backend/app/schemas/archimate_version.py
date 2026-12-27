"""Capture language input without revealing version errors before authorization."""

from typing import Annotated, Literal, Self

from fastapi import HTTPException, Query, Request
from pydantic import (
    BaseModel,
    ModelWrapValidatorHandler,
    PrivateAttr,
    WithJsonSchema,
    model_validator,
)

# Document only the supported profile. Keep parsing as str so authorization
# still runs before require_version distinguishes invalid and unavailable.
ProfileVersion = Annotated[str, WithJsonSchema({"type": "string", "enum": ["3.2"]})]


def require_version(value: object, *, supplied: bool) -> Literal["3.2"]:
    if not supplied:
        return "3.2"
    if not isinstance(value, str) or value not in ("3.2", "4.0"):
        raise HTTPException(422, "archimate_version_invalid")
    if value == "4.0":
        raise HTTPException(422, "archimate_version_unavailable")
    return "3.2"


def collect_version_query(
    request: Request,
    archimate_version: ProfileVersion | None = Query(
        None,
        description="ArchiMate language profile. Omission uses 3.2; 4.0 is unavailable. "
        "Supply one string query value only. Body carriers are invalid on catalogue routes.",
    ),
) -> tuple[str, ...]:
    return tuple(request.query_params.getlist("archimate_version"))


def resolve_version_query(values: tuple[str, ...], *, misplaced: bool) -> Literal["3.2"]:
    if misplaced or len(values) > 1:
        raise HTTPException(422, "archimate_version_invalid")
    return require_version(values[0] if values else None, supplied=bool(values))


class VersionInput(BaseModel):
    _version_value: object = PrivateAttr(default=None)
    _version_supplied: bool = PrivateAttr(default=False)

    @model_validator(mode="wrap")
    @classmethod
    def capture_version(cls, value: object, handler: ModelWrapValidatorHandler[Self]) -> Self:
        supplied = isinstance(value, dict) and "archimate_version" in value
        raw = value.get("archimate_version") if isinstance(value, dict) else None
        sanitized = dict(value) if isinstance(value, dict) else value
        if isinstance(sanitized, dict):
            sanitized.pop("archimate_version", None)
        model = handler(sanitized)
        model._version_value = raw
        model._version_supplied = supplied
        if isinstance(raw, str) and "archimate_version" in cls.model_fields:
            object.__setattr__(model, "archimate_version", raw)
        return model

    def require_profile(
        self, *, misplaced: bool = False, immutable: bool = False
    ) -> Literal["3.2"]:
        if immutable and self._version_supplied:
            raise HTTPException(422, "archimate_version_immutable")
        if misplaced:
            raise HTTPException(422, "archimate_version_invalid")
        return require_version(self._version_value, supplied=self._version_supplied)


VERSION_ERROR_RESPONSE: dict = {
    "description": "After authorization and resource visibility checks: "
    "archimate_version_invalid for duplicate, misplaced, conflicting or malformed input; "
    "archimate_version_unavailable for correctly placed 4.0. "
    "Existing validation errors retain their response shape.",
    "content": {
        "application/json": {
            "schema": {
                "type": "object",
                "required": ["detail"],
                "properties": {
                    "detail": {
                        "oneOf": [
                            {"type": "string"},
                            {"type": "array", "items": {"type": "object"}},
                            {"type": "object"},
                        ]
                    }
                },
            },
            "examples": {
                code: {"value": {"detail": code}}
                for code in (
                    "archimate_version_invalid",
                    "archimate_version_unavailable",
                )
            },
        }
    },
}

NATIVE_DIAGRAM_RESPONSE: dict = {
    "description": "Preserves the existing diagram or dry-run response fields. "
    "Native ArchiMate results include top-level archimate_version (3.2); "
    "other kinds omit it. Full native details include native_access=full, "
    "native_can_write and content_digest. Filtered native details include "
    "native_access=filtered and filtered_view and omit XML, hidden cards and write fields.",
    "content": {
        "application/json": {
            "schema": {
                "type": "object",
                "additionalProperties": True,
                "properties": {"archimate_version": {"type": "string", "enum": ["3.2"]}},
            }
        }
    },
}


IMMUTABLE_VERSION_ERROR_RESPONSE: dict = {
    **VERSION_ERROR_RESPONSE,
    "description": "A top-level archimate_version on native diagram PATCH returns "
    "archimate_version_immutable before other version errors. "
    + VERSION_ERROR_RESPONSE["description"],
    "content": {
        "application/json": {
            **VERSION_ERROR_RESPONSE["content"]["application/json"],
            "examples": {
                **VERSION_ERROR_RESPONSE["content"]["application/json"]["examples"],
                "archimate_version_immutable": {"value": {"detail": "archimate_version_immutable"}},
            },
        }
    },
}

NATIVE_DIAGRAM_LIST_RESPONSE: dict = {
    **NATIVE_DIAGRAM_RESPONSE,
    "description": "Diagram list. Native rows include archimate_version (3.2) and "
    "native_access (full or filtered). Filtered rows retain their restricted summary. "
    "Other kinds omit native fields.",
    "content": {
        "application/json": {
            "schema": {
                "type": "array",
                "items": NATIVE_DIAGRAM_RESPONSE["content"]["application/json"]["schema"],
            }
        }
    },
}

NATIVE_DIAGRAM_DETAIL_RESPONSE: dict = {
    **NATIVE_DIAGRAM_RESPONSE,
    "description": "Diagram detail. Native results include archimate_version (3.2). "
    "Full native details include native_access=full, native_can_write and content_digest. "
    "Filtered native details include native_access=filtered and filtered_view and omit XML, "
    "hidden cards and write fields. Other kinds omit native fields.",
}
