"""Admin review and activation contracts for Organization visibility cones."""

from uuid import UUID

from pydantic import BaseModel, StrictBool


class OrganizationConeSettingsUpdate(BaseModel):
    enabled: StrictBool
    reviewed: StrictBool | None = None


class OrganizationConeSettingsResponse(BaseModel):
    enabled: bool


class OrganizationConeRootResponse(BaseModel):
    id: UUID
    name: str


class OrganizationConeReviewResponse(OrganizationConeSettingsResponse):
    roots: list[OrganizationConeRootResponse]
    total: int
