"""Build cost report: pure helpers (no I/O, no clock read) and the loader."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.card_type import CardType
from app.models.ppm_cost_line import PpmBudgetLine, PpmCostLine
from app.models.ppm_invoice import PpmInvoice
from app.models.relation_type import RelationType
from app.models.user import User
from app.schemas.ppm import (
    BuildCostKind,
    PpmBuildCostInitiative,
    PpmBuildCostOut,
    PpmBuildCostRow,
    PpmRadarCatalogue,
)
from app.schemas.ppm_fields import PmlSectionConfig
from app.services import portal_card_filters as pcf
from app.services.calculation_ppm import root_wbs_completion_map
from app.services.card_read_scope import CardReadScope
from app.services.fiscal_year import fiscal_year_for, fiscal_year_window_for
from app.services.permission_service import PermissionService
from app.services.ppm_build_cost_radar import (
    build_catalogue,
    initiative_fields,
    project_line_fields,
)
from app.services.ppm_portfolio_service import (
    INITIATIVE_TYPE,
    PortfolioScope,
    build_group_map,
    build_group_options,
    load_initiatives,
)
from app.services.ppm_providers import project_providers

PROVIDER_TYPE = "Provider"
ORGANIZATION_TYPE = "Organization"


def _is_facet(spec: Any) -> bool:
    """Mirror of `isFacetField` (frontend/src/lib/fieldFacets.ts); a malformed entry is no facet."""
    if not isinstance(spec, dict) or not isinstance(spec.get("key"), str):
        return False
    kind = spec.get("type")
    return kind == "boolean" or (
        kind in ("single_select", "multiple_select") and bool(spec.get("options"))
    )


def _facet_keys(type_schema: CardType | None) -> set[str]:
    keys: set[str] = set()
    for section in (type_schema.fields_schema if type_schema else None) or []:
        keys |= {f["key"] for f in section.get("fields", []) if _is_facet(f)}
    return keys


def _facet_keys_of(attributes_schema: Any) -> set[str]:
    if not isinstance(attributes_schema, list):
        return set()
    return {f["key"] for f in attributes_schema if _is_facet(f)}


def offered_attribute_filters(
    filters: dict[str, dict],
    type_schema: CardType | None,
    relation_schemas: dict[str, list[dict]] | None = None,
) -> dict[str, dict]:
    """Drop the attribute filters the Initiative or its relations no longer offer, silently.

    A relation attribute is honoured only when it is a facet field of its relation type: a cost
    field would otherwise answer an exact-value probe the caller's cost access does not cover.
    """
    entry = filters.get(INITIATIVE_TYPE)
    if entry is None:
        return filters
    facets = _facet_keys(type_schema)
    kept = {k: v for k, v in (entry.get("attrFilters") or {}).items() if k in facets}
    rel_facets = {
        rel_key: _facet_keys_of(schema) for rel_key, schema in (relation_schemas or {}).items()
    }
    kept_rel = {}
    for composite, values in (entry.get("relSubtypeFilters") or {}).items():
        rel_key, _, field_key = composite.partition("::")
        if field_key in rel_facets.get(rel_key, ()):
            kept_rel[composite] = values
    pruned = {**entry, "attrFilters": kept, "relSubtypeFilters": kept_rel}
    rest = {k: v for k, v in filters.items() if k != INITIATIVE_TYPE}
    return {**rest, INITIATIVE_TYPE: pruned} if pcf.has_active_card_filters(pruned) else rest


def row_fiscal_year(
    kind: BuildCostKind, *, fiscal_year: int | None, when: date | None, start_month: int
) -> int | None:
    """A budget row carries its year; a dated cost or invoice row follows the start month."""
    if kind == "budget":
        return fiscal_year
    return fiscal_year_for(when, start_month)


def offered_years(line_years: Iterable[int], current: int) -> list[int]:
    low, high = fiscal_year_window_for(current)
    return sorted({current, high} | {y for y in line_years if low <= y <= high})


def resolve_fiscal_year(requested: int | None, current: int) -> int:
    if requested is None:
        return current
    low, high = fiscal_year_window_for(current)
    if not low <= requested <= high:
        raise ValueError(f"fiscal_year {requested} is outside the offered window")
    return requested


def line_kept(
    kind: BuildCostKind,
    parent_provider: str | None,
    effective_provider: str | None,
    picks: set[str],
) -> bool:
    """Provider narrowing on visible provider ids; an invoice is judged as its cost line."""
    if not picks:
        return True
    if kind == "budget":
        return parent_provider in picks
    return parent_provider in picks or effective_provider in picks


def _visible(display: dict[str, Any] | None) -> tuple[str | None, str | None]:
    """``(id, name)`` of a projected Provider; None for none, deleted or unreadable."""
    if display and "id" in display:
        return display["id"], display["name"]
    return None, None


async def relation_attribute_schemas(db: AsyncSession) -> dict[str, list[dict]]:
    rows = await db.execute(select(RelationType.key, RelationType.attributes_schema))
    return {key: schema or [] for key, schema in rows.all()}


async def _picked_providers(
    db: AsyncSession, read_scope: CardReadScope, filters: dict[str, dict]
) -> set[str]:
    """The readable Providers an Initiative relation filter names."""
    relation_filters = (filters.get(INITIATIVE_TYPE) or {}).get("relationFilters") or {}
    # A NUL byte cannot reach the driver, and such a key names no relation type anyway.
    bases = {key: pcf.parse_side_key(key)[0] for key in relation_filters if "\x00" not in key}
    joining: set[str] = set()
    if bases:
        rows = await db.execute(
            select(
                RelationType.key, RelationType.source_type_key, RelationType.target_type_key
            ).where(RelationType.key.in_(set(bases.values())))
        )
        joining = {
            key for key, src, tgt in rows.all() if {src, tgt} == {INITIATIVE_TYPE, PROVIDER_TYPE}
        }
    named = {
        u
        for key, values in relation_filters.items()
        if key == PROVIDER_TYPE or bases.get(key) in joining
        for u in pcf.uuids(values)
    }
    if not named:
        return set()
    readable = await db.scalars(
        select(Card.id).where(
            Card.id.in_(named),
            Card.type == PROVIDER_TYPE,
            *read_scope.where(Card, mode="module"),
        )
    )
    return {str(card_id) for card_id in readable}


def _money(value: float | Decimal) -> Decimal:
    """Float and Numeric columns alike, summed without binary rounding drift."""
    return Decimal(str(value))


def _decimals() -> defaultdict[uuid.UUID, Decimal]:
    return defaultdict(Decimal)


@dataclass
class Aggregate:
    rows: list[PpmBuildCostRow] = field(default_factory=list)
    lifetime_budget: defaultdict[uuid.UUID, Decimal] = field(default_factory=_decimals)
    lifetime_cost: defaultdict[uuid.UUID, Decimal] = field(default_factory=_decimals)
    undated: defaultdict[uuid.UUID, Decimal] = field(default_factory=_decimals)
    with_lines: set[uuid.UUID] = field(default_factory=set)
    line_years: set[int] = field(default_factory=set)


def aggregate(
    budgets: list[PpmBudgetLine],
    costs: list[PpmCostLine],
    invoices: list[PpmInvoice],
    *,
    budget_view: dict[uuid.UUID, dict[str, Any]],
    cost_view: dict[uuid.UUID, dict[str, Any]],
    picks: set[str],
    fiscal_year: int,
    current: int,
    start_month: int,
    line_fields: dict[uuid.UUID, dict[str, str | None]] | None = None,
) -> Aggregate:
    """Rows of ``fiscal_year`` and the lifetime totals; no I/O, no clock read.

    An initiative with any line stays listed even when the Provider narrowing drops all of them.
    """
    out = Aggregate()
    line_fields = line_fields or {}

    def add(
        kind: BuildCostKind,
        line: PpmBudgetLine | PpmCostLine | PpmInvoice,
        category: str,
        amount: float,
        when: date | None,
        year: int | None,
        parent: dict[str, Any] | None,
        effective: dict[str, Any] | None,
        fields: dict[str, str | None],
    ) -> None:
        if year is not None:
            out.line_years.add(year)
        if year != fiscal_year or (kind != "budget" and fiscal_year == current + 1):
            return
        parent_id, parent_name = _visible(parent)
        provider_id, provider_name = _visible(effective)
        out.rows.append(
            PpmBuildCostRow(
                id=str(line.id),
                kind=kind,
                initiative_id=str(line.initiative_id),
                category=category,
                amount=amount,
                fiscal_year=year,
                date=when,
                parent_provider_id=parent_id,
                parent_provider_name=parent_name,
                provider_id=provider_id,
                provider_name=provider_name,
                fields=fields,
            )
        )

    for budget in budgets:
        out.with_lines.add(budget.initiative_id)
        shown = budget_view[budget.id]["provider"]
        visible_id = _visible(shown)[0]
        if not line_kept("budget", visible_id, visible_id, picks):
            continue
        out.lifetime_budget[budget.initiative_id] += _money(budget.amount)
        year = row_fiscal_year(
            "budget", fiscal_year=budget.fiscal_year, when=None, start_month=start_month
        )
        add(
            "budget",
            budget,
            budget.category,
            float(budget.amount),
            None,
            year,
            shown,
            shown,
            line_fields.get(budget.id, {}),
        )

    kept_costs: dict[uuid.UUID, tuple[PpmCostLine, dict[str, Any] | None]] = {}
    for cost in costs:
        out.with_lines.add(cost.initiative_id)
        budget_shown = budget_view.get(cost.budget_line_id) if cost.budget_line_id else None
        parent = budget_shown["provider"] if budget_shown else None
        effective = cost_view[cost.id]["provider"]
        if not line_kept("cost", _visible(parent)[0], _visible(effective)[0], picks):
            continue
        kept_costs[cost.id] = (cost, parent)
        out.lifetime_cost[cost.initiative_id] += _money(cost.actual)
        if cost.date is None:
            out.undated[cost.initiative_id] += _money(cost.actual)
        year = row_fiscal_year("cost", fiscal_year=None, when=cost.date, start_month=start_month)
        add(
            "cost",
            cost,
            cost.category,
            float(cost.actual),
            cost.date,
            year,
            parent,
            effective,
            line_fields.get(cost.id, {}),
        )

    for invoice in invoices:
        found = kept_costs.get(invoice.cost_item_id)
        if found is None:
            continue
        cost, parent = found
        year = row_fiscal_year(
            "invoice", fiscal_year=None, when=invoice.invoice_date, start_month=start_month
        )
        add(
            "invoice",
            invoice,
            cost.category,
            float(invoice.amount),
            invoice.invoice_date,
            year,
            parent,
            cost_view[cost.id]["provider"],
            line_fields.get(cost.id, {}),
        )
    return out


def radar_lines(
    budgets: list[PpmBudgetLine],
    costs: list[PpmCostLine],
    invoices: list[PpmInvoice],
    *,
    fiscal_year: int,
    current: int,
    start_month: int,
) -> tuple[list[PpmBudgetLine], list[PpmCostLine]]:
    """The lines whose radar values can reach a row of ``fiscal_year``.

    An invoice row reads its cost line's values whatever year that line is in, and a cost line
    reads its budget line's. The Provider narrowing is ignored: a superset only costs a little.
    """

    def year_of(when: date | None) -> int | None:
        return row_fiscal_year("cost", fiscal_year=None, when=when, start_month=start_month)

    invoiced = {i.cost_item_id for i in invoices if year_of(i.invoice_date) == fiscal_year}
    forecast = fiscal_year == current + 1
    kept_costs = (
        [] if forecast else [c for c in costs if year_of(c.date) == fiscal_year or c.id in invoiced]
    )
    parents = {c.budget_line_id for c in kept_costs if c.budget_line_id}
    kept_budgets = [b for b in budgets if b.fiscal_year == fiscal_year or b.id in parents]
    return kept_budgets, kept_costs


async def build_cost_report(
    db: AsyncSession,
    user: User,
    read_scope: CardReadScope,
    *,
    config: PmlSectionConfig,
    budget_config: PmlSectionConfig,
    initiative_type: CardType | None,
    start_month: int,
    current: int,
    fiscal_year: int,
    group_by: str | None,
    filters: dict[str, dict],
    conditions: list[ColumnElement[bool]],
    page: int,
    page_size: int,
) -> PpmBuildCostOut:
    cards = await load_initiatives(db, PortfolioScope(), read_scope=read_scope, extra=conditions)
    access = await PermissionService.card_ids_with_cost_access(db, user, [c.id for c in cards])
    by_id = {c.id: c for c in cards if c.id in access}
    ids = list(by_id)
    budgets: list[PpmBudgetLine] = []
    costs: list[PpmCostLine] = []
    invoices: list[PpmInvoice] = []
    if ids:
        budgets = list(
            await db.scalars(select(PpmBudgetLine).where(PpmBudgetLine.initiative_id.in_(ids)))
        )
        costs = list(
            await db.scalars(select(PpmCostLine).where(PpmCostLine.initiative_id.in_(ids)))
        )
        invoices = list(
            await db.scalars(select(PpmInvoice).where(PpmInvoice.initiative_id.in_(ids)))
        )
    budget_view: dict[uuid.UUID, dict[str, Any]] = {}
    cost_view = await project_providers(
        db, user, config, budgets, costs, budget_projection=budget_view
    )
    radar_budgets, radar_costs = radar_lines(
        budgets,
        costs,
        invoices,
        fiscal_year=fiscal_year,
        current=current,
        start_month=start_month,
    )
    line_fields = await project_line_fields(
        db,
        user,
        budget_config=budget_config,
        cost_config=config,
        budgets=radar_budgets,
        costs=radar_costs,
        cost_view=cost_view,
        initiatives=by_id,
    )
    picks = await _picked_providers(db, read_scope, filters)
    budget_providers = {_visible(v["provider"])[0] for v in budget_view.values()}
    narrowed = bool(picks - budget_providers)

    agg = aggregate(
        budgets,
        costs,
        invoices,
        budget_view=budget_view,
        cost_view=cost_view,
        picks=picks,
        fiscal_year=fiscal_year,
        current=current,
        start_month=start_month,
        line_fields=line_fields,
    )
    rows = sorted(agg.rows, key=lambda r: (r.kind, by_id[uuid.UUID(r.initiative_id)].name, r.id))
    offset = (page - 1) * page_size
    initiatives = None
    radar = None
    if page == 1 and not cards:
        initiatives = []
    elif page == 1:
        organization = any(
            o.type_key == ORGANIZATION_TYPE
            for o in await build_group_options(db, read_scope=read_scope)
        )
        radar = build_catalogue(
            initiative_type,
            budget_config,
            config,
            organization=organization,
            provider=read_scope.type_readable("Provider", mode="module"),
        )
        initiatives = await _initiative_list(
            db, read_scope, by_id, agg, group_by, radar, initiative_type
        )
    return PpmBuildCostOut(
        fiscal_year=fiscal_year,
        current_fiscal_year=current,
        fiscal_year_start=start_month,
        years=offered_years(agg.line_years | {fiscal_year}, current),
        narrowed_by_child_provider=narrowed,
        initiatives=initiatives,
        radar=radar,
        rows=rows[offset : offset + page_size],
        total=len(rows),
        page=page,
        page_size=page_size,
    )


async def _initiative_list(
    db: AsyncSession,
    read_scope: CardReadScope,
    cards: dict[uuid.UUID, Card],
    agg: Aggregate,
    group_by: str | None,
    radar: PpmRadarCatalogue,
    initiative_type: CardType | None,
) -> list[PpmBuildCostInitiative]:
    ids = sorted(agg.with_lines, key=lambda i: (cards[i].name, i))
    groups = await build_group_map(db, ids, group_by, read_scope=read_scope) if group_by else {}
    if not any(f.key == "organization" for f in radar.spoke_fields):
        organizations = {}
    elif group_by == ORGANIZATION_TYPE:
        organizations = groups
    else:
        organizations = await build_group_map(db, ids, ORGANIZATION_TYPE, read_scope=read_scope)
    completion = await root_wbs_completion_map(db, ids)
    return [
        PpmBuildCostInitiative(
            id=str(i),
            name=cards[i].name,
            group_id=str(groups[i][0]) if i in groups else None,
            group_name=groups[i][1] if i in groups else None,
            lifetime_budget=float(agg.lifetime_budget.get(i, 0)),
            lifetime_cost=float(agg.lifetime_cost.get(i, 0)),
            undated_cost=float(agg.undated.get(i, 0)),
            completion=completion.get(str(i)),
            fields=initiative_fields(cards[i], initiative_type, radar) if initiative_type else {},
            organization_id=str(organizations[i][0]) if i in organizations else None,
            organization_name=organizations[i][1] if i in organizations else None,
        )
        for i in ids
    ]
