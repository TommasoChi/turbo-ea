"""Operations of a survey proposal on a card's cost items or licenses.

The limits are the ones of ``CostItemWrite`` / ``LicenseCellWrite``, read from those models so
the survey cannot accept what the card routes refuse. No operation carries the value it replaces
(the server reads it) or a provider (a survey response never stores one); pydantic ignores an
``old`` a client sends.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas.cost_items import KEY_PATTERN, CostItemWrite
from app.schemas.licenses import LicenseCellWrite
from app.services.fiscal_year import MAX_FISCAL_YEAR, MIN_FISCAL_YEAR

MAX_OPS = 200

FiscalYear = Annotated[int, Field(ge=MIN_FISCAL_YEAR, le=MAX_FISCAL_YEAR)]
ItemKey = Annotated[str, Field(pattern=KEY_PATTERN)]

_amount = CostItemWrite.model_fields["amount"]
_renewal = CostItemWrite.model_fields["renewal_date"]
_licensed = LicenseCellWrite.model_fields["licensed"]
_actual = LicenseCellWrite.model_fields["actual"]

CostAmount = Annotated[_amount.annotation, *_amount.metadata]  # type: ignore[name-defined]
RenewalDate = Annotated[_renewal.annotation, *_renewal.metadata]  # type: ignore[name-defined]
LicensedCount = Annotated[_licensed.annotation, *_licensed.metadata]  # type: ignore[name-defined]
ActualCount = Annotated[_actual.annotation, *_actual.metadata]  # type: ignore[name-defined]


class CostSetOp(BaseModel):
    op: Literal["set"]
    year: FiscalYear
    key: ItemKey
    amount: CostAmount
    renewal_date: RenewalDate = None


class CostRemoveOp(BaseModel):
    op: Literal["remove"]
    year: FiscalYear
    key: ItemKey


class CostConfirmOp(BaseModel):
    op: Literal["confirm"]
    year: FiscalYear


class CostCopyOp(BaseModel):
    op: Literal["copy_to_forecast"]
    year: FiscalYear
    key: ItemKey


CostOp = Annotated[CostSetOp | CostRemoveOp | CostConfirmOp | CostCopyOp, Field(discriminator="op")]


class CostOpsBody(BaseModel):
    ops: list[CostOp] = Field(default_factory=list, max_length=MAX_OPS)


class LicenseSetOp(BaseModel):
    op: Literal["set"]
    year: FiscalYear
    metric: ItemKey
    key: ItemKey
    licensed: LicensedCount
    actual: ActualCount = None


class LicenseRemoveOp(BaseModel):
    op: Literal["remove"]
    year: FiscalYear
    metric: ItemKey
    key: ItemKey


class LicenseConfirmOp(BaseModel):
    op: Literal["confirm"]
    year: FiscalYear


class LicenseCopyOp(BaseModel):
    op: Literal["copy_to_forecast"]
    year: FiscalYear
    metric: ItemKey
    key: ItemKey


LicenseOp = Annotated[
    LicenseSetOp | LicenseRemoveOp | LicenseConfirmOp | LicenseCopyOp, Field(discriminator="op")
]


class LicenseOpsBody(BaseModel):
    ops: list[LicenseOp] = Field(default_factory=list, max_length=MAX_OPS)
