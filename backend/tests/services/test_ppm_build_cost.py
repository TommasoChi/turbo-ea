import uuid
from datetime import date

import pytest

from app.services.ppm_build_cost import (
    line_kept,
    offered_attribute_filters,
    offered_years,
    resolve_fiscal_year,
    row_fiscal_year,
)
from tests.conftest import (
    create_budget_line,
    create_card,
    create_card_type,
    create_cost_line,
    create_invoice,
)

X, Y, C = "x", "y", "c"


def test_line_kept_without_picks_keeps_everything():
    assert line_kept("budget", None, None, set())
    assert line_kept("cost", X, C, set())


def test_budget_line_kept_iff_its_provider_is_picked():
    assert line_kept("budget", X, X, {X})
    assert not line_kept("budget", Y, Y, {X})


def test_cost_line_kept_by_its_budget_provider_or_its_own():
    assert line_kept("cost", X, C, {X})
    assert not line_kept("cost", Y, Y, {X})
    assert line_kept("cost", X, C, {C})
    assert not line_kept("cost", X, X, {C})
    assert not line_kept("budget", X, X, {C})


def test_unavailable_provider_never_matches():
    assert not line_kept("cost", None, None, {X})
    assert not line_kept("budget", None, None, {X})


def test_row_fiscal_year_follows_the_start_month():
    assert row_fiscal_year("cost", fiscal_year=None, when=date(2025, 10, 1), start_month=10) == 2026
    assert row_fiscal_year("cost", fiscal_year=None, when=date(2025, 9, 30), start_month=10) == 2025
    assert row_fiscal_year("cost", fiscal_year=None, when=None, start_month=10) is None
    assert row_fiscal_year("budget", fiscal_year=2024, when=None, start_month=10) == 2024
    assert row_fiscal_year("budget", fiscal_year=2024, when=date(2030, 1, 1), start_month=1) == 2024
    assert row_fiscal_year("cost", fiscal_year=1999, when=date(2025, 3, 1), start_month=1) == 2025
    assert row_fiscal_year("invoice", fiscal_year=None, when=date(2025, 10, 1), start_month=10) == (
        2026
    )


def test_offered_years_adds_current_and_forecast_and_clips_to_window():
    assert offered_years([2019, 2024, 2030], 2026) == [2024, 2026, 2027]
    assert offered_years([], 2026) == [2026, 2027]
    assert offered_years([2020, 2021, 2027, 2028], 2026) == [2021, 2026, 2027]


def test_resolve_fiscal_year():
    assert resolve_fiscal_year(None, 2026) == 2026
    assert resolve_fiscal_year(2021, 2026) == 2021
    assert resolve_fiscal_year(2027, 2026) == 2027
    for bad in (2020, 2028):
        with pytest.raises(ValueError):
            resolve_fiscal_year(bad, 2026)


async def test_offered_attribute_filters_drops_non_facet_keys(db):
    ct = await create_card_type(
        db,
        key="Initiative",
        fields_schema=[
            {
                "section": "S",
                "fields": [
                    {"key": "due", "type": "date"},
                    {"key": "note", "type": "text"},
                    {"key": "flag", "type": "boolean"},
                    {"key": "tier", "type": "single_select", "options": [{"key": "a"}]},
                    {"key": "bare", "type": "single_select", "options": []},
                    {"key": "noopt", "type": "multiple_select", "options": []},
                    {"key": "tags", "type": "multiple_select", "options": [{"key": "t"}]},
                ],
            }
        ],
    )
    out = offered_attribute_filters(
        {
            "Initiative": {
                "attrFilters": {
                    "due": ["x"],
                    "note": ["y"],
                    "tier": ["a"],
                    "bare": ["a"],
                    "noopt": ["a"],
                },
                "includeSubCards": True,
            },
            "Other": {"attrFilters": {"zzz": ["1"]}},
        },
        ct,
    )
    assert out["Initiative"]["attrFilters"] == {"tier": ["a"]}
    assert out["Initiative"]["includeSubCards"] is True
    assert out["Other"] == {"attrFilters": {"zzz": ["1"]}}

    emptied = offered_attribute_filters({"Initiative": {"attrFilters": {"due": ["x"]}}}, ct)
    assert "Initiative" not in emptied
    flag = offered_attribute_filters({"Initiative": {"attrFilters": {"flag": ["true"]}}}, ct)
    assert flag["Initiative"]["attrFilters"] == {"flag": ["true"]}
    assert offered_attribute_filters({"Initiative": {"attrFilters": {"tier": ["a"]}}}, None) == {}
    other = {"Other": {"attrFilters": {"zzz": ["1"]}}}
    assert offered_attribute_filters(other, ct) == other
    assert offered_attribute_filters({}, ct) == {}
    assert offered_attribute_filters({"Initiative": {}}, ct) == {}


async def test_conftest_helpers_store_what_they_are_given(db):
    await create_card_type(db, key="Initiative")
    initiative = await create_card(db, card_type="Initiative", name="I")
    budget = await create_budget_line(db, initiative_id=initiative.id, field_values={"po": "1"})
    provider = uuid.uuid4()
    cost = await create_cost_line(
        db, initiative_id=initiative.id, budget_line_id=budget.id, provider_child_id=provider
    )
    invoice = await create_invoice(
        db,
        initiative_id=initiative.id,
        cost_item_id=cost.id,
        invoice_date=date(2025, 1, 2),
        amount=5,
        invoice_id="INV-9",
    )
    await db.refresh(budget)
    await db.refresh(cost)
    await db.refresh(invoice)
    assert budget.field_values == {"po": "1"}
    assert (cost.budget_line_id, cost.provider_child_id) == (budget.id, provider)
    assert (invoice.cost_item_id, invoice.invoice_id, invoice.invoice_date) == (
        cost.id,
        "INV-9",
        date(2025, 1, 2),
    )
