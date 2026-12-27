"""Additive commands for legacy metamodel type writers."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StrictBool,
    ValidationError,
    field_validator,
    model_validator,
)

from app.schemas.archimate_catalogue import CatalogueCommand
from app.schemas.archimate_ldv import LdvScope
from app.schemas.archimate_version import ProfileVersion, VersionInput
from app.schemas.string_limits import documented_length
from app.services.approval_gate import ApprovalPolicyError, validate_policy

ScopeKey = Annotated[str, Field(strict=True, min_length=1, max_length=100)]
HexColor = Annotated[str, Field(strict=True, pattern=r"^#[0-9A-Fa-f]{6}$")]


def _omit_default(schema: dict) -> None:
    schema.pop("default", None)


class ArchimateShapeChoice(VersionInput):
    model_config = ConfigDict(extra="forbid")

    archimate_version: ProfileVersion = Field(default="3.2", json_schema_extra=_omit_default)

    subtype_key: ScopeKey | None
    element_key: ScopeKey | None
    expected_default_mapping_id: UUID | None


class _Original(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NativePreference(_Original):
    default_mapping_id: UUID | None


class DrawioElement(_Original):
    archimate_element: Annotated[str, documented_length(64)] | None


class NativeRelation(_Original):
    archimate_type: str | None = Field(max_length=64)
    archimate_access: str | None = Field(max_length=16)
    archimate_reversed: StrictBool


class DrawioRelation(_Original):
    archimate_relationship: Annotated[str, documented_length(64)] | None
    archimate_access_mode: Annotated[str, documented_length(16)] | None
    archimate_inverse: StrictBool


class _MappingFields(BaseModel, extra="allow"):
    @model_validator(mode="before")
    @classmethod
    def reject_misplaced_mapping(cls, data):
        if isinstance(data, dict):
            for key in data:
                if key in {"expected_mappings", "expected_fields"} or key.startswith("archimate_"):
                    if key not in cls.model_fields and not (
                        key == "archimate_type" and "archimate_element" in cls.model_fields
                    ):
                        raise ValueError(f"{key} does not apply to this resource")
        return data


class SubtypeEdit(_MappingFields):
    archimate_element: Annotated[str, documented_length(64)] | None = None


class _MetamodelTypeRequest(VersionInput, _MappingFields):
    section_config: dict[str, JsonValue] = Field(default_factory=dict)
    approval_requires_fields: StrictBool = False
    approval_min_data_quality: Annotated[int, Field(strict=True, ge=1, le=100)] | None = None

    @model_validator(mode="before")
    @classmethod
    def validate_approval_policy(cls, data):
        # Keep the upstream 400 detail for malformed policy values.
        if isinstance(data, dict):
            try:
                validate_policy(data)
            except ApprovalPolicyError as exc:
                raise HTTPException(400, str(exc)) from exc
        return data

    archimate_element: Annotated[str, documented_length(64)] | None = None
    subtypes: list[SubtypeEdit] | None = Field(default=None, max_length=500)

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

    expected_fields: dict[str, JsonValue] | None = None
    expected_mappings: (
        dict[Literal["3.2", "4.0"], dict[str, NativePreference | DrawioElement]] | None
    ) = None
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


class MetamodelRelationCreateRequest(CatalogueCommand, _MappingFields):
    archimate_type: Annotated[str, documented_length(64)] | None = None
    archimate_access: Annotated[str, documented_length(16)] | None = None
    archimate_reversed: StrictBool = False
    archimate_relationship: Annotated[str, documented_length(64)] | None = None
    archimate_inverse: StrictBool = False
    archimate_access_mode: Literal["Access", "Read", "Write", "ReadWrite", "crud"] | None = None

    def validated_body(self) -> dict:
        # Keep the native client's string errors after the authorization check.
        if self._command_error:
            error = self._command_error.errors()[0]
            value = error["input"]
            if error["loc"] == ("archimate_type",):
                raise HTTPException(422, f"Unknown ArchiMate relationship type: {value!r}")
            if error["loc"] == ("archimate_access",):
                raise HTTPException(422, f"Unknown ArchiMate access type: {value!r}")
            if error["loc"] == ("archimate_reversed",):
                raise HTTPException(422, f"archimate_reversed must be a boolean, got {value!r}")
        return super().validated_body()


class MetamodelRelationPatchRequest(MetamodelRelationCreateRequest):
    expected_fields: dict[str, JsonValue] | None = None
    expected_mappings: (
        dict[Literal["3.2", "4.0"], dict[Literal["relation"], NativeRelation | DrawioRelation]]
        | None
    ) = None


class MetamodelWriteError(BaseModel):
    detail: str


class MetamodelTypeConflict(BaseModel):
    detail: LdvScope | str


class MetamodelDefaultConflict(BaseModel):
    detail: LdvScope


class MetamodelValidationError(BaseModel):
    detail: str | list[dict]
