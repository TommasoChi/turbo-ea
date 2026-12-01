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
    "erp",
    "date",
    "invoice_date",
    "invoice_id",
)


def financial_standard(row: Any) -> dict[str, Any]:
    result = {}
    for key in _FINANCIAL_KEYS:
        value = getattr(row, key, None)
        if isinstance(value, date):
            value = value.isoformat()
        result[key] = value
    return result


def _budget_standard(budget: Any, initiative: Any, provider: Any) -> dict[str, Any]:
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


def cost_standard(cost: Any, budget: Any, initiative: Any, view: dict[str, Any]) -> dict[str, Any]:
    """What a cost line's calculations read; ``view`` is its ``project_providers`` entry."""
    return {
        **financial_standard(cost),
        **_budget_standard(budget, initiative, view["budget_provider_context"]),
        "provider.effective": view["effective_provider_context"],
        "provider.budget": view["budget_provider_context"],
    }
