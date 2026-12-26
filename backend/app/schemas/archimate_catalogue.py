"""Commands for the existing 3.2 catalogue, with deferred carrier validation."""

from typing import Annotated, Self

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from pydantic import ModelWrapValidatorHandler, PrivateAttr, ValidationError, model_validator

from app.schemas.archimate_version import VersionInput
from app.schemas.integer_limits import SortOrder
from app.schemas.string_limits import documented_length


async def has_body_version(request: Request) -> bool:
    """Inspect optional JSON without requiring a body on reads or deletes."""
    try:
        body = await request.json()
    except (ValueError, RecursionError):
        return False
    return isinstance(body, dict) and "archimate_version" in body


class CatalogueCommand(VersionInput):
    _command_error: ValidationError | None = PrivateAttr(default=None)

    @model_validator(mode="wrap")
    @classmethod
    def defer_command_errors(cls, value: object, handler: ModelWrapValidatorHandler[Self]) -> Self:
        try:
            return handler(value)
        except ValidationError as error:
            # The controller must authorize and find its target before disclosing body errors.
            command = cls.model_construct()
            command._command_error = error
            command._version_supplied = isinstance(value, dict) and "archimate_version" in value
            return command

    def validated_body(self) -> dict:
        if self._command_error is not None:
            raise RequestValidationError(
                [
                    {**error, "loc": ("body", *error["loc"])}
                    for error in self._command_error.errors()
                ]
            )
        return self.model_dump(exclude_unset=True)


class EnterpriseObjectPatch(CatalogueCommand):
    name: Annotated[str, documented_length(200)] | None = None
    description: str | None = None
    icon: Annotated[str, documented_length(100)] | None = None
    color: Annotated[str, documented_length(20)] | None = None
    layer: Annotated[str, documented_length(32)] | None = None
    aspect: object = None
    is_hidden: bool | None = None
    sort_order: SortOrder | None = None


class EnterpriseObjectCreate(EnterpriseObjectPatch):
    key: Annotated[str, documented_length(64)]
    name: Annotated[str, documented_length(200)]


class CardMappingCreate(CatalogueCommand):
    card_type_key: Annotated[str, documented_length(100)] | None = None
    card_subtype_key: object = None


class ViewpointPatch(CatalogueCommand):
    name: Annotated[str, documented_length(200)] | None = None
    icon: Annotated[str, documented_length(100)] | None = None
    description: str | None = None
    layer: Annotated[str, documented_length(32)] | None = None
    is_hidden: bool | None = None
    sort_order: SortOrder | None = None
    domains: object = None


class ViewpointCreate(ViewpointPatch):
    key: Annotated[str, documented_length(64)]
    name: Annotated[str, documented_length(200)]
    layer: Annotated[str, documented_length(32)]


class ViewpointObjectCreate(CatalogueCommand):
    enterprise_object_key: Annotated[str, documented_length(64)] | None = None


class ViewpointExampleCreate(CatalogueCommand):
    name: Annotated[str, documented_length(200)] | None = None
    xml: object = None
