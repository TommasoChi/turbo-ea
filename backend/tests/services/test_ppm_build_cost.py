import uuid
from datetime import date

import pytest

from app.models.card_type import CardType
from app.models.ppm_cost_line import PpmBudgetLine, PpmCostLine
from app.services.fiscal_year import fiscal_year_window_for
from app.services.ppm_build_cost import (
    aggregate,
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


def test_budget_line_ignores_the_effective_provider():
    assert not line_kept("budget", Y, X, {X})
    assert line_kept("cost", Y, X, {X})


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
    assert row_fiscal_year("erp", fiscal_year=None, when=date(2025, 10, 1), start_month=10) == (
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
        with pytest.raises(ValueError, match=f"fiscal_year {bad} is outside the offered window"):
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
                    "tags": ["t"],
                },
                "includeSubCards": True,
            },
            "Other": {"attrFilters": {"zzz": ["1"]}},
        },
        ct,
    )
    assert out["Initiative"]["attrFilters"] == {"tier": ["a"], "tags": ["t"]}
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


async def test_offered_attribute_filters_prunes_attr_conditions(db):
    ct = await create_card_type(
        db,
        key="Initiative",
        fields_schema=[
            {
                "section": "S",
                "fields": [
                    {"key": "due", "type": "date"},
                    {"key": "score", "type": "number"},
                    {"key": "spend", "type": "cost"},
                ],
            }
        ],
    )
    entry = {
        "attrConditions": {
            "due": {"from": "2026-01-01"},
            "score": {"min": 1},
            "spend": {"min": 5},
            "ghost": {"min": 5},
            "due_wrong_shape": {"contains": "x"},
        }
    }
    out = offered_attribute_filters({"Initiative": entry}, ct)
    assert out["Initiative"]["attrConditions"] == {
        "due": {"from": "2026-01-01"},
        "score": {"min": 1},
    }
    mismatch = {"attrConditions": {"due": {"contains": "x"}}}
    assert offered_attribute_filters({"Initiative": mismatch}, ct) == {}
    costly = {"attrConditions": {"spend": {"min": 5}, "ghost": {"min": 1}}}
    assert offered_attribute_filters({"Initiative": costly}, ct) == {}


async def test_offered_attribute_filters_ignores_fields_the_caller_cannot_see(db):
    ct = await create_card_type(
        db,
        key="Initiative",
        fields_schema=[
            {
                "section": "Open",
                "fields": [
                    {"key": "tier", "type": "single_select", "options": [{"key": "a"}]},
                    {"key": "due", "type": "date"},
                ],
            },
            {
                "section": "Secret",
                "fields": [
                    {"key": "risk", "type": "single_select", "options": [{"key": "a"}]},
                    {"key": "review", "type": "date"},
                ],
            },
            {
                "section": "Partly",
                "fields": [
                    {"key": "flag", "type": "boolean"},
                    {"key": "shown", "type": "boolean"},
                    {"key": "sub_hidden", "type": "single_select", "options": [{"key": "a"}]},
                    {"key": "sub_when", "type": "date"},
                ],
            },
        ],
        section_config={
            "custom:1": {"hidden": True},
            "custom:2": {"hidden_fields": ["flag"]},
        },
        subtypes=[{"key": "internal", "hidden_fields": ["sub_hidden", "sub_when"]}],
    )
    entry = {
        "attrFilters": {
            "tier": ["a"],
            "risk": ["a"],
            "flag": ["true"],
            "shown": ["true"],
            "sub_hidden": ["a"],
        },
        "attrConditions": {
            "due": {"from": "2026-01-01"},
            "review": {"from": "2026-01-01"},
            "sub_when": {"from": "2026-01-01"},
        },
    }

    out = offered_attribute_filters({"Initiative": entry}, ct)

    assert out["Initiative"]["attrFilters"] == {"tier": ["a"], "shown": ["true"]}
    assert out["Initiative"]["attrConditions"] == {"due": {"from": "2026-01-01"}}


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


CUR = 2026
INIT = uuid.uuid4()


def _shown(provider_id):
    return {"provider": {"id": provider_id, "name": provider_id.upper()}}


def _budget(provider_id=X, *, year=CUR, amount=100):
    return PpmBudgetLine(
        id=uuid.uuid4(),
        initiative_id=INIT,
        fiscal_year=year,
        category="capex",
        amount=amount,
        field_values={},
    ), _shown(provider_id)


def _cost(*, actual=10, erp=0, when=date(CUR, 3, 1), budget=None, provider_id=X):
    return PpmCostLine(
        id=uuid.uuid4(),
        initiative_id=INIT,
        budget_line_id=budget.id if budget else None,
        category="opex",
        actual=actual,
        erp=erp,
        date=when,
    ), _shown(provider_id)


def _run(budgets=(), costs=(), *, picks=frozenset(), fiscal_year=CUR):
    return aggregate(
        [b for b, _ in budgets],
        [c for c, _ in costs],
        budget_view={b.id: v for b, v in budgets},
        cost_view={c.id: v for c, v in costs},
        picks=set(picks),
        fiscal_year=fiscal_year,
        current=CUR,
        start_month=1,
    )


def test_aggregate_sums_lifetime_in_decimal():
    costs = [_cost(actual=0.1) for _ in range(3)]
    result = _run(costs=costs)
    assert float(result.lifetime_cost[INIT]) == 0.3
    assert result.undated == {}


def test_aggregate_year_gate_keeps_the_year_but_remembers_the_others():
    old = _cost(when=date(CUR - 2, 5, 1))
    result = _run(costs=[old, _cost()])
    assert [r.kind for r in result.rows] == ["cost"]
    assert result.line_years == {CUR - 2, CUR}
    assert result.lifetime_cost[INIT] == 20


def test_aggregate_forecast_year_keeps_only_budgets():
    cost = _cost(erp=6, when=date(CUR + 1, 5, 1))
    result = _run(
        budgets=[_budget(year=CUR + 1)],
        costs=[cost],
        fiscal_year=CUR + 1,
    )
    assert [r.kind for r in result.rows] == ["budget"]
    assert result.line_years == {CUR + 1}


def test_aggregate_undated_cost_is_a_total_not_a_row():
    result = _run(costs=[_cost(actual=7, when=None)])
    assert result.rows == []
    assert result.undated[INIT] == 7
    assert result.lifetime_cost[INIT] == 7
    assert result.with_lines == {INIT}


def test_aggregate_narrows_to_the_picked_provider_but_keeps_the_initiative():
    result = _run(budgets=[_budget(Y, amount=50)], costs=[_cost(provider_id=Y)], picks={X})
    assert result.rows == []
    assert INIT not in result.lifetime_budget
    assert INIT not in result.lifetime_cost
    assert result.with_lines == {INIT}


def test_aggregate_narrowing_counts_only_the_picked_provider_lines():
    kept = _budget(X, amount=100)
    result = _run(budgets=[kept, _budget(Y, amount=50)], picks={X})
    assert [r.id for r in result.rows] == [str(kept[0].id)]
    assert result.lifetime_budget[INIT] == 100


def test_aggregate_erp_row_follows_its_kept_cost_line():
    kept = _cost(provider_id=X, erp=4)
    dropped = _cost(provider_id=Y, erp=9)
    result = _run(costs=[kept, dropped], picks={X})
    assert sorted(r.kind for r in result.rows) == ["cost", "erp"]
    erp_row = next(r for r in result.rows if r.kind == "erp")
    assert (erp_row.id, erp_row.category, erp_row.amount) == (f"erp-{kept[0].id}", "opex", 4)


def test_aggregate_a_cost_line_without_erp_has_no_erp_row():
    assert [r.kind for r in _run(costs=[_cost(erp=0)]).rows] == ["cost"]


def test_aggregate_erp_of_an_undated_cost_line_is_no_row():
    assert _run(costs=[_cost(erp=3, when=None)]).rows == []


def test_aggregate_passes_negative_amounts_through():
    result = _run(costs=[_cost(actual=-12.5, erp=-3.25)])
    assert {r.kind: r.amount for r in result.rows} == {"cost": -12.5, "erp": -3.25}
    assert result.lifetime_cost[INIT] == -12.5


def test_fiscal_year_window_for_is_the_pure_core():
    assert fiscal_year_window_for(2026) == (2021, 2027)


def test_malformed_relation_schema_offers_no_facet():
    schema = [
        {"type": "single_select", "options": [{"key": "a"}]},
        "oops",
        None,
        {"key": 5, "type": "boolean"},
        {"key": "ok", "type": "boolean"},
    ]
    entry = {"relSubtypeFilters": {"rel::ok": ["true"], "rel::bad": ["a"]}}
    out = offered_attribute_filters({"Initiative": entry}, None, {"rel": schema})
    assert out["Initiative"]["relSubtypeFilters"] == {"rel::ok": ["true"]}
    assert offered_attribute_filters({"Initiative": entry}, None, {"rel": "nope"}) == {}


def test_facets_of_every_section_count_and_a_section_without_fields_is_skipped():
    schema = CardType(
        key="Initiative",
        fields_schema=[
            {"section": "Empty"},
            {"section": "A", "fields": [{"key": "one", "type": "boolean"}]},
            {"section": "B", "fields": [{"key": "two", "type": "boolean"}]},
        ],
    )
    entry = {"attrFilters": {"one": ["true"], "two": ["true"]}}
    out = offered_attribute_filters({"Initiative": entry}, schema)
    assert out["Initiative"]["attrFilters"] == {"one": ["true"], "two": ["true"]}


def test_a_relation_facet_key_may_contain_the_separator():
    schema = [{"key": "a::b", "type": "boolean"}]
    entry = {"relSubtypeFilters": {"rel::a::b": ["true"]}}
    out = offered_attribute_filters({"Initiative": entry}, None, {"rel": schema})
    assert out["Initiative"]["relSubtypeFilters"] == {"rel::a::b": ["true"]}


def test_aggregate_rows_carry_date_and_providers():
    budget = _budget(X)
    cost = _cost(budget=budget[0], provider_id=C, erp=4)
    result = _run(budgets=[budget], costs=[cost])
    rows = {r.kind: r for r in result.rows}
    assert rows["budget"].date is None
    assert (rows["budget"].provider_id, rows["budget"].parent_provider_id) == (X, X)
    assert rows["cost"].date == date(CUR, 3, 1)
    assert (rows["cost"].provider_id, rows["cost"].parent_provider_id) == (C, X)
    assert rows["cost"].parent_provider_name == X.upper()
    assert rows["erp"].date == date(CUR, 3, 1)
    assert (rows["erp"].provider_id, rows["erp"].parent_provider_id) == (C, X)


def test_aggregate_a_dropped_line_does_not_stop_the_ones_after_it():
    dropped_budget, kept_budget = _budget(Y, amount=1), _budget(X, amount=2)
    dropped_cost, kept_cost = _cost(provider_id=Y), _cost(provider_id=X)
    result = _run(
        budgets=[dropped_budget, kept_budget],
        costs=[dropped_cost, kept_cost],
        picks={X},
    )
    assert sorted(r.kind for r in result.rows) == ["budget", "cost"]
    assert result.lifetime_budget[INIT] == 2


def test_aggregate_undated_cost_lines_add_up():
    result = _run(costs=[_cost(actual=7, when=None), _cost(actual=5, when=None)])
    assert result.undated[INIT] == 12
