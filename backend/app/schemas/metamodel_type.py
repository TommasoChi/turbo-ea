"""Additive commands for legacy metamodel type writers."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from app.schemas.archimate_ldv import LdvScope
from app.schemas.archimate_version import VersionInput

ScopeKey = Annotated[str, Field(strict=True, min_length=1, max_length=100)]
HexColor = Annotated[str, Field(strict=True, pattern=r"^#[0-9A-Fa-f]{6}$")]


def _omit_default(schema: dict) -> None:
    schema.pop("default", None)


class ArchimateShapeChoice(VersionInput):
    model_config = ConfigDict(extra="forbid")

    archimate_version: str = Field(default="3.2", json_schema_extra=_omit_default)

    subtype_key: ScopeKey | None
    element_key: ScopeKey | None
    expected_default_mapping_id: UUID | None


class _MetamodelTypeRequest(VersionInput):
    model_config = ConfigDict(extra="allow")

    archimate_shape_choice: ArchimateShapeChoice | None = Field(
        default=None, json_schema_extra=_omit_default
    )

    def require_shape_profile(self, *, misplaced_query: bool) -> None:
        self.require_profile(misplaced=self._version_supplied or misplaced_query)
        if self.archimate_shape_choice is not None:
            self.archimate_shape_choice.require_profile()

    @field_validator(
        "archimate_shape_choice", mode="before", json_schema_input_type=ArchimateShapeChoice
    )
    @classmethod
    def reject_null_choice(cls, value):
        if value is None:
            raise ValueError("archimate_shape_choice cannot be null")
        return value


class MetamodelTypeCreateRequest(_MetamodelTypeRequest):
    model_config = ConfigDict(json_schema_extra={"not": {"required": ["expected_color"]}})

    @model_validator(mode="before")
    @classmethod
    def reject_create_guard(cls, data):
        if isinstance(data, dict) and "expected_color" in data:
            raise ValidationError.from_exception_data(
                cls.__name__,
                [
                    {
                        "type": "value_error",
                        "loc": ("expected_color",),
                        "input": data["expected_color"],
                        "ctx": {"error": ValueError("expected_color is only accepted on PATCH")},
                    }
                ],
            )
        return data


class MetamodelTypePatchRequest(_MetamodelTypeRequest):
    model_config = ConfigDict(
        json_schema_extra={"dependentRequired": {"expected_color": ["color"]}}
    )

    expected_color: HexColor | None = Field(default=None, json_schema_extra=_omit_default)

    @field_validator("expected_color", mode="before", json_schema_input_type=HexColor)
    @classmethod
    def reject_null_guard(cls, value):
        if value is None:
            raise ValueError("expected_color cannot be null")
        return value

    @model_validator(mode="before")
    @classmethod
    def require_color_with_guard(cls, data):
        if isinstance(data, dict) and "expected_color" in data and "color" not in data:
            raise ValidationError.from_exception_data(
                cls.__name__,
                [
                    {
                        "type": "value_error",
                        "loc": ("expected_color",),
                        "input": data["expected_color"],
                        "ctx": {"error": ValueError("expected_color requires color")},
                    }
                ],
            )
        return data


class MetamodelWriteError(BaseModel):
    detail: str


class MetamodelTypeConflict(BaseModel):
    detail: LdvScope | str


class MetamodelDefaultConflict(BaseModel):
    detail: LdvScope


class MetamodelValidationError(BaseModel):
    detail: str | list[dict]
