from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field

from app.schemas.date_input import MAX_DATE_CHARS, check_date_length
from app.schemas.integer_limits import OutputInt32, output_range
from app.schemas.string_limits import SerializedUUID, documented_length

KEY_PATTERN = r"^[A-Za-z][A-Za-z0-9_]{0,63}$"
INT32_MAX = 2147483647  # a ``sort_order`` column's max; ``max + 1`` must not overflow it


class CostItemTypeCreate(BaseModel):
    key: str = Field(..., pattern=KEY_PATTERN)
    label: str = Field(..., min_length=1, max_length=100)
    translations: dict[str, str] | None = None


class CostItemTypeUpdate(BaseModel):
    label: str | None = Field(None, min_length=1, max_length=100)
    translations: dict[str, str] | None = None
    archived: bool | None = None
    sort_order: int | None = Field(None, ge=0, le=INT32_MAX)


class CostItemTypeOut(BaseModel):
    id: SerializedUUID
    key: Annotated[str, documented_length(64)]
    label: Annotated[str, documented_length(100)]
    sort_order: OutputInt32
    archived: bool
    translations: dict[str, str] = {}


class CostLineOut(BaseModel):
    key: str
    amount: float
    renewal_date: date | None = None
    archived: bool = False
    provider_id: str | None = None
    provider_name: Annotated[str, documented_length(500)] | None = None


class ProviderCandidateOut(BaseModel):
    id: SerializedUUID
    name: Annotated[str, documented_length(500)]


class YearCostsOut(BaseModel):
    fiscal_year: OutputInt32
    is_current: bool
    is_forecast: bool
    confirmed: bool
    fallback_from: OutputInt32 | None = None
    items: list[CostLineOut]
    tco: float


class YearCostsDetailOut(YearCostsOut):
    can_edit: bool


class CardCostsOut(BaseModel):
    can_edit: bool
    years: list[YearCostsOut]
    catalogue: list[CostItemTypeOut]


CostRenewalDateInput = Annotated[
    date,
    Field(ge=date(1900, 1, 1), le=date(2200, 12, 31)),
    BeforeValidator(check_date_length),
    Field(json_schema_extra={"maxLength": MAX_DATE_CHARS}),
]


class CostItemWrite(BaseModel):
    # le: a finite 1e308 on two cards sums to inf and breaks every cost report.
    amount: float = Field(..., ge=0, le=1e15, allow_inf_nan=False)
    renewal_date: CostRenewalDateInput | None = None
    # Absent keeps the stored provider; an explicit null clears it.
    provider_id: uuid.UUID | None = None


class CostImportIssueOut(BaseModel):
    row: Annotated[int, output_range(2, 10_001)]
    reason: str


class CostImportResultOut(BaseModel):
    matched: Annotated[int, output_range(0, 10_000)]
    applied: Annotated[int, output_range(0, 10_000)]
    clears_renewal_count: Annotated[int, output_range(0, 10_000)]
    skipped: list[CostImportIssueOut]
