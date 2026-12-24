"""``validate_role_order``: a stakeholder-role reorder lists every role once (#1439)."""

from __future__ import annotations

import pytest

from app.services.stakeholder_service import validate_role_order

CURRENT = ["responsible", "observer", "steward"]
TWICE = "The order lists a stakeholder role more than once"
INCOMPLETE = "The order must list every stakeholder role of the type once"


def test_a_permutation_comes_back_in_the_requested_order():
    assert validate_role_order(CURRENT, ["steward", "responsible", "observer"]) == [
        "steward",
        "responsible",
        "observer",
    ]
    assert validate_role_order(CURRENT, list(CURRENT)) == CURRENT
    assert validate_role_order([], []) == []


@pytest.mark.parametrize(
    "requested, message",
    [
        (["responsible", "observer", "steward", "observer"], TWICE),
        (["responsible", "observer"], INCOMPLETE),
        (["responsible", "observer", "steward", "ghost"], INCOMPLETE),
        (["responsible", "observer", "ghost"], INCOMPLETE),
    ],
)
def test_a_dropped_doubled_or_unknown_key_is_refused(requested, message):
    with pytest.raises(ValueError) as refused:
        validate_role_order(CURRENT, requested)
    assert str(refused.value) == message
