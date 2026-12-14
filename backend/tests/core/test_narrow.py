"""``not_none`` narrows an optional value and refuses ``None`` only."""

from __future__ import annotations

import pytest

from app.core.narrow import not_none


@pytest.mark.parametrize("value", [0, "", [], False, object()])
def test_returns_the_value_unchanged(value):
    assert not_none(value) is value


def test_none_raises():
    with pytest.raises(RuntimeError, match=r"^expected a value, got None$"):
        not_none(None)
