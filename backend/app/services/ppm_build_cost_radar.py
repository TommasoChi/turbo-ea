"""Build cost report, Radar view: the selectable fields and the per-line / per-initiative values."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.card_type import CardType
from app.models.ppm_cost_line import PpmBudgetLine, PpmCostLine
from app.models.user import User
from app.schemas.ppm import PpmRadarCatalogue, PpmRadarField, PpmRadarOption
from app.schemas.ppm_fields import PmlFieldDefinition, PmlSectionConfig
from app.services import ppm_field_values
from app.services.ppm_fields import UNAVAILABLE
from app.services.ppm_financial_context import budget_standard, financial_standard
from app.services.ppm_timeline import visible_field_values, visible_fields

LineFields = dict[str, str | None]

_CATEGORY = PpmRadarField(
    key="category",
    label="Category",
    source="category",
    kind="select",
    options=[PpmRadarOption(id="capex", label="Capex"), PpmRadarOption(id="opex", label="Opex")],
)


def _series_definitions(config: PmlSectionConfig) -> list[PmlFieldDefinition]:
    """Select fields and text calculations: the only ones a radar can group lines by."""
    return [
        f
        for f in config.fields
        if f.active
        and (
            f.kind == "select"
            or (f.kind == "calculated" and f.calculation and f.calculation.result_type == "text")
        )
    ]


def _series_field(source: str, field: PmlFieldDefinition) -> PpmRadarField:
    select = field.kind == "select"
    return PpmRadarField(
        key=f"{source}:{field.key}",
        label=field.label,
        source=source,  # type: ignore[arg-type]
        kind="select" if select else "text",
        options=(
            [PpmRadarOption(id=o.id, label=o.label, active=o.active) for o in field.options]
            if select
            else []
        ),
    )


def _initiative_field(spec: dict[str, Any]) -> PpmRadarField:
    return PpmRadarField(
        key=f"initiative:{spec['key']}",
        label=spec.get("label") or spec["key"],
        source="initiative",
        kind="select",
        options=[
            PpmRadarOption(
                id=o["key"], label=o.get("label") or o["key"], active=not o.get("hidden")
            )
            for o in spec.get("options") or []
            if isinstance(o, dict) and isinstance(o.get("key"), str)
        ],
    )


def build_catalogue(
    initiative_type: CardType | None,
    budget_config: PmlSectionConfig,
    cost_config: PmlSectionConfig,
    *,
    organization: bool,
) -> PpmRadarCatalogue:
    spokes = [
        _initiative_field(spec)
        for spec in (
            visible_fields(initiative_type, None, "single_select") if initiative_type else []
        )
    ]
    if cost_config.provider_source:
        spokes.append(
            PpmRadarField(key="provider", label="Provider", source="provider", kind="select")
        )
    if organization:
        spokes.append(
            PpmRadarField(
                key="organization", label="Organization", source="organization", kind="select"
            )
        )
    series = [
        _CATEGORY,
        *(_series_field("budget", f) for f in _series_definitions(budget_config)),
        *(_series_field("cost_item", f) for f in _series_definitions(cost_config)),
    ]
    return PpmRadarCatalogue(spoke_fields=spokes, series_fields=series)


def initiative_fields(
    card: Card, initiative_type: CardType, catalogue: PpmRadarCatalogue
) -> LineFields:
    """Option key per ``initiative:<key>``; None when empty, hidden here or no longer an option."""
    options = {
        f.key.removeprefix("initiative:"): {o.id for o in f.options}
        for f in catalogue.spoke_fields
        if f.source == "initiative"
    }
    raw = visible_field_values(card, initiative_type, list(options), "single_select")
    return {
        f"initiative:{key}": raw[key] if isinstance(raw.get(key), str) and raw[key] in ids else None
        for key, ids in options.items()
    }


def _text(value: Any) -> str | None:
    return None if value is None or value is UNAVAILABLE else str(value)


async def _own_values(
    db: AsyncSession,
    user: User,
    config: PmlSectionConfig,
    source: str,
    rows: list[tuple[uuid.UUID, dict[str, Any], dict[str, Any]]],
) -> dict[uuid.UUID, LineFields]:
    keys = [f.key for f in _series_definitions(config)]
    if not keys or not rows:
        return {}
    projected = await ppm_field_values.project_many(
        db, user, config, [(stored, standard) for _id, stored, standard in rows]
    )
    return {
        row_id: {f"{source}:{k}": _text({**visible, **calculated}.get(k)) for k in keys}
        for (row_id, _stored, _standard), (visible, calculated, _refs) in zip(
            rows, projected, strict=True
        )
    }


async def project_line_fields(
    db: AsyncSession,
    user: User,
    *,
    budget_config: PmlSectionConfig,
    cost_config: PmlSectionConfig,
    budgets: list[PpmBudgetLine],
    costs: list[PpmCostLine],
    cost_view: dict[uuid.UUID, dict[str, Any]],
    initiatives: dict[uuid.UUID, Card],
) -> dict[uuid.UUID, LineFields]:
    """Radar values per budget line and cost line; a cost line carries its budget line's too.

    A protected calculation reads None. Invoices are read off their cost line by the caller.
    """
    own_budget = await _own_values(
        db,
        user,
        budget_config,
        "budget",
        [(b.id, b.field_values or {}, financial_standard(b)) for b in budgets],
    )
    budget_map = {b.id: b for b in budgets}
    cost_rows = []
    for cost in costs:
        view = cost_view[cost.id]
        standard = {
            **financial_standard(cost),
            **budget_standard(
                budget_map.get(cost.budget_line_id) if cost.budget_line_id else None,
                initiatives.get(cost.initiative_id),
                view["budget_provider_context"],
            ),
            "provider.effective": view["effective_provider_context"],
            "provider.budget": view["budget_provider_context"],
        }
        cost_rows.append((cost.id, cost.field_values or {}, standard))
    own_cost = await _own_values(db, user, cost_config, "cost_item", cost_rows)
    no_budget = {f"budget:{f.key}": None for f in _series_definitions(budget_config)}
    return {
        **own_budget,
        **{
            cost.id: {
                **((cost.budget_line_id and own_budget.get(cost.budget_line_id)) or no_budget),
                **own_cost.get(cost.id, {}),
            }
            for cost in costs
        },
    }
