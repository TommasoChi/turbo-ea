"""Admin review and activation contracts for Organization visibility cones."""

from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StrictBool, model_validator

from app.schemas.integer_limits import OutputCount
from app.schemas.string_limits import documented_length


class OrganizationConeSettingsUpdate(BaseModel):
    enabled: StrictBool
    reviewed: StrictBool | None = None


class OrganizationConeSettingsResponse(BaseModel):
    enabled: bool


class OrganizationConeRootResponse(BaseModel):
    id: UUID
    name: Annotated[str, documented_length(500)]
    confirmed: bool


class OrganizationConeRootUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmed: StrictBool
    replacement_root_id: UUID | None = None

    @model_validator(mode="after")
    def replacement_requires_revocation(self) -> Self:
        if self.confirmed and self.replacement_root_id is not None:
            raise ValueError("A replacement requires revoking the current root")
        return self


class OrganizationConeReviewResponse(OrganizationConeSettingsResponse):
    roots: list[OrganizationConeRootResponse]
    total: OutputCount
