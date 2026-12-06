"""PPM custom fields share the evaluator and keep the forms a calculation refuses."""

from __future__ import annotations

from app.services.calculation_engine import _evaluate_formula, base_context_roots


def test_a_method_call_still_evaluates_for_a_ppm_field():
    result = _evaluate_formula('"abc".upper()', base_context_roots(), decimal_numbers=True)
    assert result == "ABC"


def test_a_comprehension_still_evaluates_for_a_ppm_field():
    assert _evaluate_formula("[x * 2 for x in [1, 2]]", base_context_roots()) == [2, 4]
