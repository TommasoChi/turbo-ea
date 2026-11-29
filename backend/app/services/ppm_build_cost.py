"""Build cost report: pure helpers (no I/O, no clock read)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from app.models.card_type import CardType
from app.services.fiscal_year import FISCAL_YEAR_LOOKAHEAD, FISCAL_YEAR_LOOKBACK, fiscal_year_for
from app.services.portal_card_filters import has_active_card_filters

INITIATIVE_TYPE = "Initiative"


def _facet_keys(type_schema: CardType | None) -> set[str]:
    """Mirror of `isFacetField` (frontend/src/lib/fieldFacets.ts)."""
    keys: set[str] = set()
    for section in (type_schema.fields_schema if type_schema else None) or []:
        for field in section.get("fields", []):
            kind = field.get("type")
            if kind == "boolean" or (
                kind in ("single_select", "multiple_select") and field.get("options")
            ):
                keys.add(field["key"])
    return keys


def offered_attribute_filters(
    filters: dict[str, dict], type_schema: CardType | None
) -> dict[str, dict]:
    """Drop the Initiative attribute filters the type no longer offers, silently."""
    entry = filters.get(INITIATIVE_TYPE)
    if not entry:
        return filters
    facets = _facet_keys(type_schema)
    kept = {k: v for k, v in (entry.get("attrFilters") or {}).items() if k in facets}
    pruned = {**entry, "attrFilters": kept}
    rest = {k: v for k, v in filters.items() if k != INITIATIVE_TYPE}
    return {**rest, INITIATIVE_TYPE: pruned} if has_active_card_filters(pruned) else rest


def row_fiscal_year(
    kind: str, *, fiscal_year: int | None, when: date | None, start_month: int
) -> int | None:
    """A budget row carries its year; a dated cost or invoice row follows the start month."""
    if kind == "budget":
        return fiscal_year
    return fiscal_year_for(when, start_month)


def offered_years(line_years: Iterable[int], current: int) -> list[int]:
    low, high = current - FISCAL_YEAR_LOOKBACK, current + FISCAL_YEAR_LOOKAHEAD
    return sorted({current, high} | {y for y in line_years if low <= y <= high})


def resolve_fiscal_year(requested: int | None, current: int) -> int:
    if requested is None:
        return current
    if not current - FISCAL_YEAR_LOOKBACK <= requested <= current + FISCAL_YEAR_LOOKAHEAD:
        raise ValueError(f"fiscal_year {requested} is outside the offered window")
    return requested


def line_kept(
    kind: str, parent_provider: str | None, effective_provider: str | None, picks: set[str]
) -> bool:
    """Provider narrowing on visible provider ids; an invoice is judged as its cost line."""
    if not picks:
        return True
    if kind == "budget":
        return parent_provider in picks
    return parent_provider in picks or effective_provider in picks
