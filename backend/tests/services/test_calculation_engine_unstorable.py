"""Results that cannot be stored or serialised are refused by the evaluator, not by the database."""

from __future__ import annotations

from decimal import Decimal

import pytest
from simpleeval import InvalidExpression, NumberTooHigh

from app.services.calculation_engine import _bounded_pow, _evaluate_formula, _unstorable


class TestUnstorableResult:
    """Nested keys, sets and non-finite numbers cannot be stored or serialised either."""

    @pytest.mark.parametrize(
        "formula", ["{10 ** 5000: 1}", "[{10 ** 5000: 1}]", "{1: [10 ** 5000]}"]
    )
    def test_a_huge_int_as_a_key_or_deep_value_is_refused_as_too_large(self, formula):
        with pytest.raises(NumberTooHigh, match="Result is too large to store"):
            _evaluate_formula(formula, {})

    @pytest.mark.parametrize(
        "formula",
        [
            "{1, 2}",
            "[{1, 2}]",
            '{"a": {1}}',
            "1e308 * 10",
            "-1e308 * 10",
            "[1e308 * 10]",
            "1e308 * 10 - 1e308 * 10",
            "{1e308 * 10: 1}",
        ],
    )
    def test_a_set_or_non_finite_float_is_refused(self, formula):
        with pytest.raises(InvalidExpression, match="Result cannot be stored"):
            _evaluate_formula(formula, {})

    @pytest.mark.parametrize("value", [Decimal("Infinity"), Decimal("-Infinity"), Decimal("NaN")])
    def test_a_non_finite_decimal_is_unstorable(self, value):
        assert _unstorable([value]) is not None

    @pytest.mark.parametrize(
        "formula", ["1e308", "[1.5, 2]", '{"a": [1, "x", None]}', "1 / 3", "10 ** 300"]
    )
    def test_ordinary_results_are_accepted(self, formula):
        assert _evaluate_formula(formula, {}) is not None

    def test_a_finite_decimal_is_storable(self):
        assert _unstorable(Decimal("1.5")) is None
        assert _unstorable({"a": [Decimal("0")]}) is None


class TestBoundedPow:
    """A power that cannot fit is refused before it is computed."""

    @staticmethod
    def _spy():
        calls = []

        def pow_op(base, exponent):
            calls.append((base, exponent))
            return "computed"

        return pow_op, calls

    @pytest.mark.parametrize(
        ("base", "exponent"), [(2, 1025), (-2, 1025), (2026, 999999), (3, 1025)]
    )
    def test_a_power_that_cannot_fit_is_not_computed(self, base, exponent):
        spy, calls = self._spy()
        with pytest.raises(NumberTooHigh, match="Result is too large to store"):
            _bounded_pow(spy)(base, exponent)
        assert calls == []

    @pytest.mark.parametrize(
        ("base", "exponent"),
        [
            (2, 1024),
            (2, 10),
            (1, 999999),
            (0, 999999),
            (-1, 999999),
            (2, 0),
            (2, -5),
            (0, -2000),
            (2.5, 999),
            (True, 999999),
            (None, 5),
            (2, 1.5),
        ],
    )
    def test_anything_else_is_delegated(self, base, exponent):
        spy, calls = self._spy()
        assert _bounded_pow(spy)(base, exponent) == "computed"
        assert calls == [(base, exponent)]

    def test_the_evaluator_refuses_a_huge_power_and_keeps_small_ones(self):
        with pytest.raises(NumberTooHigh):
            _evaluate_formula("YEAR(TODAY()) ** 999999", {})
        with pytest.raises(NumberTooHigh):
            _evaluate_formula("2 ** 1025", {})
        assert _evaluate_formula("1 ** 999999", {}) == 1
        assert _evaluate_formula("2 ** 10", {}) == 1024
        assert _evaluate_formula("2 ** -2", {}) == 0.25
        assert _evaluate_formula("2.5 ** 3", {}) == 15.625

    @pytest.mark.parametrize("kwargs", [{"blanks_as_zero": True}, {"decimal_numbers": True}])
    def test_every_operator_variant_is_bounded(self, kwargs):
        with pytest.raises(NumberTooHigh):
            _evaluate_formula("2 ** 1025", {}, **kwargs)
