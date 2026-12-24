"""TODAY()/YEAR() and the only-fill-when-empty semantics of the calculation engine."""

from __future__ import annotations

from datetime import date

import pytest

from app.models.calculation import Calculation
from app.schemas.calculation import FillOutcome
from app.services import calculation_engine
from app.services.calculation_engine import (
    _TODAY,
    _YEAR,
    apply_calculation,
    base_context_roots,
    card_data,
    fill_value_allowed,
    filled_fields,
    is_empty_value,
    preview_fill,
    run_calculations_for_card,
)
from tests.conftest import create_budget_line, create_card, create_card_type

FY_OPTIONS = [{"key": f"fy{y}", "label": f"FY{y}"} for y in (24, 25, 26, 27)]
FIELDS_SCHEMA = [
    {
        "section": "Main",
        "fields": [
            {"key": "Priority", "type": "text"},
            {"key": "fy", "type": "single_select", "options": FY_OPTIONS},
            {"key": "years", "type": "multiple_select", "options": FY_OPTIONS},
        ],
    }
]
FY_DEF = {"key": "fy", "type": "single_select", "options": FY_OPTIONS}
YEARS_DEF = {"key": "years", "type": "multiple_select", "options": FY_OPTIONS}


def make_calc(formula, target="Priority", *, fill=True, type_key="Application"):
    return Calculation(
        name="c",
        formula=formula,
        target_type_key=type_key,
        target_field_key=target,
        is_active=True,
        execution_order=0,
        only_when_empty=fill,
    )


def ctx_for(card):
    return base_context_roots(data=card_data(card))


class TestTodayAndYear:
    def test_today_is_utc_iso_date(self, monkeypatch):
        monkeypatch.setattr(calculation_engine, "_utc_today", lambda: date(2026, 11, 29))
        assert _TODAY() == "2026-11-29"
        assert calculation_engine.SAFE_FUNCTIONS["TODAY"] is _TODAY

    def test_year_parses_iso_string_date_and_datetime(self):
        assert _YEAR("2026-03-04") == 2026
        assert _YEAR("2025-12-31T10:00:00Z") == 2025
        assert _YEAR("2025-12-31T10:00:00") == 2025
        assert calculation_engine.SAFE_FUNCTIONS["YEAR"] is _YEAR

    @pytest.mark.parametrize("bad", [None, "", "abc", 5])
    def test_year_bad_input_is_none(self, bad):
        assert _YEAR(bad) is None


class TestIsEmptyValue:
    @pytest.mark.parametrize("value", [None, "", []])
    def test_empty(self, value):
        assert is_empty_value(value) is True

    @pytest.mark.parametrize("value", [0, False, "x", ["a"]])
    def test_not_empty(self, value):
        assert is_empty_value(value) is False


class TestFillValueAllowed:
    def test_empty_values_never_allowed(self):
        assert fill_value_allowed(None, "") is False
        assert fill_value_allowed(None, []) is False
        assert fill_value_allowed(None, None) is False

    def test_non_select_and_missing_def_allow_anything_non_empty(self):
        assert fill_value_allowed(None, "x") is True
        assert fill_value_allowed({"type": "number"}, 0) is True

    def test_single_select_checks_the_key(self):
        assert fill_value_allowed(FY_DEF, "fy25") is True
        assert fill_value_allowed(FY_DEF, "fy31") is False
        assert fill_value_allowed(FY_DEF, ["fy24"]) is False
        assert fill_value_allowed({"type": "single_select"}, "x") is False

    def test_multiple_select_needs_a_list_of_keys(self):
        assert fill_value_allowed(YEARS_DEF, ["fy24", "fy25"]) is True
        assert fill_value_allowed(YEARS_DEF, ["fy24", "fy31"]) is False
        assert fill_value_allowed(YEARS_DEF, "fy24") is False
        assert fill_value_allowed(YEARS_DEF, [{"a": 1}]) is False
        assert fill_value_allowed(YEARS_DEF, [["fy24"]]) is False


class TestApplyFill:
    async def test_fill_skips_non_empty_target(self, db):
        card = await create_card(db, attributes={"Priority": "high"})
        ok, err = apply_calculation(make_calc('"low"'), card, ctx_for(card))
        assert (ok, err) == (True, None)
        assert card.attributes["Priority"] == "high"

    @pytest.mark.parametrize("attrs", [{}, {"Priority": None}, {"Priority": ""}, {"Priority": []}])
    async def test_fill_writes_into_absent_none_blank_and_empty_list(self, db, attrs):
        card = await create_card(db, attributes=dict(attrs))
        ok, _ = apply_calculation(make_calc('"low"'), card, ctx_for(card))
        assert ok is True
        assert card.attributes["Priority"] == "low"

    async def test_fill_none_result_writes_nothing(self, db):
        card = await create_card(db, attributes={})
        ok, _ = apply_calculation(make_calc("None"), card, ctx_for(card))
        assert ok is True
        assert "Priority" not in card.attributes

    async def test_ordinary_none_result_still_removes(self, db):
        card = await create_card(db, attributes={"Priority": "high"})
        apply_calculation(make_calc("None", fill=False), card, ctx_for(card))
        assert "Priority" not in card.attributes

    async def test_fill_invalid_single_select_option_writes_nothing(self, db):
        card = await create_card(db, attributes={})
        calc = make_calc('"fy31"', "fy")
        ok, err = apply_calculation(calc, card, ctx_for(card), field_def=FY_DEF)
        assert (ok, err) == (True, None)
        assert "fy" not in card.attributes
        assert calc.last_error is None

    async def test_fill_multiple_select_requires_every_key(self, db):
        card = await create_card(db, attributes={})
        for formula in ('["fy24", "fy31"]', '"fy24"'):
            apply_calculation(make_calc(formula, "years"), card, ctx_for(card), field_def=YEARS_DEF)
            assert "years" not in card.attributes
        apply_calculation(
            make_calc('["fy24", "fy25"]', "years"), card, ctx_for(card), field_def=YEARS_DEF
        )
        assert card.attributes["years"] == ["fy24", "fy25"]

    @pytest.mark.parametrize("formula", ['""', "[]"])
    async def test_fill_blank_string_and_empty_list_results_write_nothing(self, db, formula):
        card = await create_card(db, attributes={})
        apply_calculation(make_calc(formula), card, ctx_for(card))
        assert "Priority" not in card.attributes

    async def test_fill_error_reports_failure(self, db):
        card = await create_card(db, attributes={})
        ok, err = apply_calculation(make_calc("1 / 0"), card, ctx_for(card))
        assert ok is False
        assert err


class TestRunWithFillRules:
    async def _setup(self, db):
        await create_card_type(db, key="Application", fields_schema=FIELDS_SCHEMA)
        calc = make_calc('"low"')
        db.add(calc)
        await db.flush()
        card = await create_card(db, attributes={})
        return calc, card

    async def test_run_calculations_skips_fill_rules_by_default(self, db):
        _, card = await self._setup(db)
        assert await run_calculations_for_card(db, card) == []
        assert "Priority" not in card.attributes

    async def test_run_calculations_applies_fill_rules_when_asked(self, db):
        calc, card = await self._setup(db)
        results = await run_calculations_for_card(db, card, apply_fill_rules=True)
        assert results == [
            {
                "calculation_id": str(calc.id),
                "name": "c",
                "target_field": "Priority",
                "success": True,
                "error": None,
                "only_when_empty": True,
                "wrote": True,
            }
        ]
        assert filled_fields(results) == {"Priority"}
        assert card.attributes["Priority"] == "low"

    async def test_fill_rule_whose_target_is_set_did_not_run_and_keeps_its_last_error(self, db):
        calc, card = await self._setup(db)
        calc.last_error = "Divided by zero"
        card.attributes = {"Priority": "set"}
        await db.flush()
        assert await run_calculations_for_card(db, card, apply_fill_rules=True) == []
        assert calc.last_error == "Divided by zero"
        assert calc.last_run_at is None

    async def test_fill_rule_that_ran_settles_its_last_error(self, db):
        calc, card = await self._setup(db)
        calc.last_error = "old"
        await db.flush()
        await run_calculations_for_card(db, card, apply_fill_rules=True)
        assert calc.last_error is None
        assert calc.last_run_at is not None

    async def test_ordinary_result_reports_flags(self, db):
        await create_card_type(db, key="Application", fields_schema=FIELDS_SCHEMA)
        db.add(make_calc('"low"', fill=False))
        await db.flush()
        card = await create_card(db, attributes={})
        [res] = await run_calculations_for_card(db, card)
        assert res["only_when_empty"] is False
        assert res["wrote"] is True
        assert filled_fields([res]) == set()

    async def test_unhashable_result_does_not_stop_later_calculations(self, db):
        await create_card_type(db, key="Application", fields_schema=FIELDS_SCHEMA)
        bad = make_calc('["fy24"]', "fy")
        later = make_calc('"low"')
        later.execution_order = 1
        db.add_all([bad, later])
        await db.flush()
        card = await create_card(db, attributes={})
        results = await run_calculations_for_card(db, card, apply_fill_rules=True)
        assert [r["wrote"] for r in results] == [False, True]
        assert card.attributes == {"Priority": "low"}

    async def test_ordinary_only_run_does_not_load_the_card_type(self, db):
        await create_card_type(db, key="Application", fields_schema=FIELDS_SCHEMA)
        db.add(make_calc('"low"', fill=False))
        await db.flush()
        card = await create_card(db, attributes={})
        seen = []
        real = db.execute

        async def spy(stmt, *a, **k):
            seen.append(str(stmt))
            return await real(stmt, *a, **k)

        db.execute = spy
        try:
            await run_calculations_for_card(db, card)
        finally:
            del db.execute
        assert not any("FROM card_types" in q for q in seen)

    async def test_fill_rule_honours_select_options(self, db):
        await create_card_type(db, key="Application", fields_schema=FIELDS_SCHEMA)
        db.add(make_calc('"fy31"', "fy"))
        await db.flush()
        card = await create_card(db, attributes={})
        [res] = await run_calculations_for_card(db, card, apply_fill_rules=True)
        assert res["wrote"] is False
        assert "fy" not in card.attributes


class TestPreviewFill:
    async def test_preview_fill_reports_field_set_invalid_option_empty_result_error_and_value(
        self, db
    ):
        card = await create_card(db, attributes={"Priority": "high"})

        out = preview_fill(make_calc('"low"'), card, ctx_for(card), None)
        assert out == FillOutcome(would_write=False, reason="field_set", value="low")

        card.attributes = {}
        out = preview_fill(make_calc('"low"'), card, ctx_for(card), None)
        assert out == FillOutcome(would_write=True, value="low")

        out = preview_fill(make_calc('"fy31"', "fy"), card, ctx_for(card), FY_DEF)
        assert out.would_write is False
        assert out.reason == "invalid_option"
        assert out.value == "fy31"

        out = preview_fill(make_calc('""'), card, ctx_for(card), None)
        assert out.reason == "empty_result"
        assert out.would_write is False

        out = preview_fill(make_calc("1 / 0"), card, ctx_for(card), None)
        assert out.would_write is False
        assert out.reason == "error"
        assert out.error

    async def test_preview_list_result_on_single_select_is_invalid_option(self, db):
        card = await create_card(db, attributes={})
        out = preview_fill(make_calc('["fy24"]', "fy"), card, ctx_for(card), FY_DEF)
        assert out.reason == "invalid_option"
        assert out.would_write is False

    async def test_failing_preview_logs_no_run_warning(self, db, caplog):
        card = await create_card(db, attributes={})
        with caplog.at_level("WARNING"):
            out = preview_fill(make_calc("1 / 0"), card, ctx_for(card), None)
        assert out.reason == "error"
        assert caplog.records == []

    async def test_precedence_empty_result_beats_field_set(self, db):
        card = await create_card(db, attributes={"Priority": "high"})
        out = preview_fill(make_calc('""'), card, ctx_for(card), None)
        assert out.reason == "empty_result"

    async def test_precedence_invalid_option_beats_field_set(self, db):
        card = await create_card(db, attributes={"fy": "fy24"})
        out = preview_fill(make_calc('"fy31"', "fy"), card, ctx_for(card), FY_DEF)
        assert out.reason == "invalid_option"

    async def test_preview_writes_nothing(self, db):
        card = await create_card(db, attributes={})
        preview_fill(make_calc('"low"'), card, ctx_for(card), None)
        assert card.attributes == {}


class TestFillOutcomeSchema:
    def test_reason_is_restricted_to_the_documented_values(self):
        from pydantic import ValidationError

        for reason in ("field_set", "invalid_option", "empty_result", "error", None):
            assert FillOutcome(would_write=False, reason=reason).reason == reason
        with pytest.raises(ValidationError):
            FillOutcome(would_write=False, reason="whatever")

    async def test_preview_for_card_returns_the_model(self, db):
        from app.services.calculation_engine import preview_fill_for_card

        await create_card_type(db, key="Application", fields_schema=FIELDS_SCHEMA)
        card = await create_card(db, attributes={})
        out = await preview_fill_for_card(db, make_calc('"low"'), card)
        assert out == FillOutcome(would_write=True, value="low")


class TestPreviewFillInputs:
    async def test_blanks_as_zero_reaches_the_evaluator(self, db):
        card = await create_card(db, attributes={})
        calc = make_calc("data.x + 1")
        calc.blanks_as_zero = True
        out = preview_fill(calc, card, ctx_for(card), None)
        assert out == FillOutcome(would_write=True, value=1)

    async def test_the_error_names_the_blank_field(self, db):
        card = await create_card(db, attributes={"x": None, "y": 1})
        out = preview_fill(make_calc("data.y + data.x"), card, ctx_for(card), None)
        assert out.error.startswith("Field(s) 'x' are empty on this card")

    async def test_preview_for_card_loads_the_ppm_figures(self, db):
        await create_card_type(db, key="Initiative")
        card = await create_card(db, card_type="Initiative", attributes={})
        await create_budget_line(db, initiative_id=card.id, fiscal_year=2025, amount=7)
        calc = make_calc("ppm.totalBudget", type_key="Initiative")
        out = await calculation_engine.preview_fill_for_card(db, calc, card)
        assert out == FillOutcome(would_write=True, value=7)

    async def test_a_context_failure_still_names_the_fields_the_formula_reads(
        self, db, monkeypatch
    ):
        async def broken(*a, **kw):
            raise TypeError("unsupported operand type(s): 'NoneType' and 'int'")

        monkeypatch.setattr(calculation_engine, "_build_context", broken)
        card = await create_card(db, attributes={})
        out = await calculation_engine.preview_fill_for_card(db, make_calc("data.x + 1"), card)
        assert out.error.startswith("Field(s) 'x' are empty on this card")

    async def test_a_type_that_does_not_exist_has_no_field_definitions(self, db):
        assert await calculation_engine._field_defs(db, "Ghost") == {}
