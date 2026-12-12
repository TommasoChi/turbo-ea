"""PPM custom fields share the evaluator and keep the forms a calculation refuses."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.services.calculation_engine import _evaluate_formula, base_context_roots
from app.services.ppm_fields import _expression_value, _validate_expression


def test_a_method_call_still_evaluates_for_a_ppm_field():
    result = _evaluate_formula('"abc".upper()', base_context_roots(), decimal_numbers=True)
    assert result == "ABC"


def test_a_comprehension_still_evaluates_for_a_ppm_field():
    assert _evaluate_formula("[x * 2 for x in [1, 2]]", base_context_roots()) == [2, 4]


@pytest.mark.parametrize(
    ("literal", "expected"),
    [("1_000.5", Decimal("1000.5")), ("1_0e1_0", Decimal("1.0E+11"))],
)
def test_underscore_decimal_literal_keeps_its_source_digits(literal, expected):
    tree = _validate_expression(literal, set())
    value = _expression_value(tree, {})
    assert isinstance(value, Decimal)
    assert value == expected
