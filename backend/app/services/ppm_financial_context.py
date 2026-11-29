"""Standard values a PML row exposes to its calculated fields."""

from __future__ import annotations

from datetime import date
from typing import Any

_FINANCIAL_KEYS = (
    "fiscal_year",
    "category",
    "description",
    "amount",
    "planned",
    "actual",
    "date",
    "invoice_date",
    "invoice_id",
)


def financial_standard(row: Any) -> dict:
    result = {}
    for key in _FINANCIAL_KEYS:
        value = getattr(row, key, None)
        if isinstance(value, date):
            value = value.isoformat()
        result[key] = value
    return result


def budget_standard(budget: Any, initiative: Any, provider: Any) -> dict:
    visible_initiative = (
        initiative if budget and initiative and budget.initiative_id == initiative.id else None
    )
    return {
        "budget.amount": budget.amount if budget else None,
        "budget.fiscal_year": budget.fiscal_year if budget else None,
        "budget.category": budget.category if budget else None,
        "budget.description": budget.description if budget else None,
        "budget.provider": provider if budget else None,
        "budget.initiative.id": str(visible_initiative.id) if visible_initiative else None,
        "budget.initiative.name": visible_initiative.name if visible_initiative else None,
        "budget.initiative.type": visible_initiative.type if visible_initiative else None,
    }
