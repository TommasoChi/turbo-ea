"""A result is stored only if it is plain JSON data; and int growth is bounded before computing."""

from __future__ import annotations

from decimal import Decimal

import pytest
from simpleeval import InvalidExpression, NumberTooHigh

from app.services.calculation_engine import (
    _bounded_lshift,
    _bounded_mult,
    _evaluate_formula,
    _unstorable,
)

CANNOT = "Result cannot be stored"


class TestAllowlist:
    @pytest.mark.parametrize(
        "formula",
        [
            "len",
            r'"a\x00b"',
            r'"\ud800"',
            '"a" * 50001',
            "{(1, 2): 1}",
            '{"k": len}',
            "[len]",
        ],
    )
    def test_a_formula_result_that_is_not_plain_data_is_refused(self, formula):
        with pytest.raises(InvalidExpression, match=CANNOT):
            _evaluate_formula(formula, {})

    @pytest.mark.parametrize(
        "value",
        [
            b"x",
            1j,
            ...,
            object(),
            len,
            {"a": 1}.keys(),
            {"a": 1}.values(),
            {1, 2},
            frozenset({1}),
            range(3),
            {(1, 2): 1},
            {Decimal("1"): 1},
            "a\x00",
            "\ud800",
            pytest.param("a" * 50_001, id="string-too-long"),
            float("nan"),
            float("inf"),
            Decimal("NaN"),
            Decimal("-Infinity"),
        ],
    )
    def test_unstorable_values(self, value):
        err = _unstorable(value)
        assert err is not None
        assert str(err) == CANNOT

    @pytest.mark.parametrize(
        "value",
        [
            None,
            True,
            0,
            -(2**1023),
            2**1024 - 1,
            1.5,
            Decimal("1.50"),
            "",
            "plain text with ünïcode and \n newline",
            pytest.param("a" * 50_000, id="string-at-the-cap"),
            ["a", "b"],
            (1, 2.5, None),
            {"a": [1, {"b": None}], 1: "x", 2.5: True, None: 0},
            [0] * 9_999,
            [[0] * 99] * 99,
        ],
    )
    def test_storable_values(self, value):
        assert _unstorable(value) is None

    def test_the_node_budget_is_checked_while_walking(self):
        assert _unstorable([0] * 9_999) is None
        assert str(_unstorable([0] * 10_000)) == CANNOT
        assert str(_unstorable({i: i for i in range(5_000)})) == CANNOT
        assert _unstorable({i: i for i in range(4_999)}) is None

    def test_a_repeated_list_bomb_is_refused_before_it_is_built(self):
        with pytest.raises(NumberTooHigh, match="Result is too large to store"):
            _evaluate_formula("[[0] * 99999] * 99999", {})

    def test_a_huge_int_keeps_its_own_message(self):
        assert isinstance(_unstorable([2**1024]), NumberTooHigh)

    @pytest.mark.parametrize(
        "formula", ["1", "1.5", '"abc"', "[1, 2]", '{"a": 1}', "None", "1 == 1", '"a" * 50000']
    )
    def test_ordinary_formula_results_pass(self, formula):
        _evaluate_formula(formula, {})


class TestBoundedMultAndShift:
    @staticmethod
    def _spy():
        calls = []

        def op(a, b):
            calls.append((a, b))
            return "computed"

        return op, calls

    @pytest.mark.parametrize(
        ("a", "b"),
        [(2**512, 2**512), (2**1000, 2**1000), (-(2**512), 2**512), (2**1023, 2)]
        + [([0], 10_000), (10_000, [0]), ((0, 1), 5_000), (3334, [0, 1, 2])],
    )
    def test_a_product_that_cannot_fit_is_not_computed(self, a, b):
        spy, calls = self._spy()
        with pytest.raises(NumberTooHigh, match="Result is too large to store"):
            _bounded_mult(spy)(a, b)
        assert calls == []

    @pytest.mark.parametrize(
        ("a", "b"),
        [
            (2**511, 2**512),
            (3, 4),
            (True, 5),
            (0, 2**2000),
            (2**2000, 0),
            ("ab", 3),
            ([1], 3),
            ([0], 9_999),
            (9_999, [0]),
            ([0], -5),
            ([0, 1], 4_999),
            (2.5, 2**1500),
            (None, 2),
        ],
    )
    def test_anything_else_is_delegated_by_mult(self, a, b):
        spy, calls = self._spy()
        assert _bounded_mult(spy)(a, b) == "computed"
        assert calls == [(a, b)]

    @pytest.mark.parametrize(("a", "b"), [(1, 1024), (2**1023, 2), (3, 1024), (-1, 1024)])
    def test_a_shift_that_cannot_fit_is_not_computed(self, a, b):
        spy, calls = self._spy()
        with pytest.raises(NumberTooHigh, match="Result is too large to store"):
            _bounded_lshift(spy)(a, b)
        assert calls == []

    @pytest.mark.parametrize(
        ("a", "b"), [(1, 1023), (0, 10**6), (True, 3), (1, -5), (2.5, 10), ("x", 2), (3, 1023 - 1)]
    )
    def test_anything_else_is_delegated_by_shift(self, a, b):
        spy, calls = self._spy()
        assert _bounded_lshift(spy)(a, b) == "computed"
        assert calls == [(a, b)]

    def test_the_evaluator_bounds_multiplication_and_shifts(self):
        with pytest.raises(NumberTooHigh):
            _evaluate_formula("2 ** 1000 * 2 ** 1000", {})
        with pytest.raises(NumberTooHigh):
            _evaluate_formula("1 << 1024", {})
        assert _evaluate_formula("3 * 4", {}) == 12
        assert _evaluate_formula("True * 5", {}) == 5
        assert _evaluate_formula('"ab" * 3', {}) == "ababab"
        assert _evaluate_formula("[1] * 3", {}) == [1, 1, 1]
        assert _evaluate_formula("1 << 10", {}) == 1024

    @pytest.mark.parametrize("kwargs", [{"blanks_as_zero": True}, {"decimal_numbers": True}])
    def test_every_operator_variant_is_bounded(self, kwargs):
        with pytest.raises(NumberTooHigh):
            _evaluate_formula("2 ** 600 * 2 ** 600", {}, **kwargs)
        with pytest.raises(NumberTooHigh):
            _evaluate_formula("1 << 1024", {}, **kwargs)


class TestUnstorableWalk:
    def test_a_blank_before_a_bad_value_does_not_end_the_walk(self):
        # The walk pops from the end, so None is visited before the huge int.
        err = _unstorable([2**1024, None])
        assert isinstance(err, NumberTooHigh)
        assert str(err) == "Result is too large to store"
        assert isinstance(_unstorable(["a\x00", True]), InvalidExpression)

    def test_a_signalling_decimal_nan_is_refused_not_raised(self):
        # float() of an sNaN raises, so the Decimal branch must ask the Decimal itself.
        assert str(_unstorable(Decimal("sNaN"))) == CANNOT
