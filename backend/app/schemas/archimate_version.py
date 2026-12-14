"""Capture language input without revealing version errors before authorization."""

from typing import Literal, Self

from fastapi import HTTPException, Request
from pydantic import BaseModel, ModelWrapValidatorHandler, PrivateAttr, model_validator


def require_version(value: object, *, supplied: bool) -> Literal["3.2"]:
    if not supplied:
        return "3.2"
    if not isinstance(value, str) or value not in ("3.2", "4.0"):
        raise HTTPException(422, "archimate_version_invalid")
    if value == "4.0":
        raise HTTPException(422, "archimate_version_unavailable")
    return "3.2"


def collect_version_query(
    request: Request, archimate_version: str | None = None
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
