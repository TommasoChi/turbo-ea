from __future__ import annotations

from datetime import datetime

import pytest

from app.services.automations import cron


def at(s: str) -> datetime:
    return datetime.fromisoformat(s)


def test_matches_basic_and_steps():
    assert cron.matches("0 3 * * *", at("2026-09-05T03:00"))
    assert not cron.matches("0 3 * * *", at("2026-09-05T03:01"))
    assert cron.matches("*/15 * * * *", at("2026-09-05T10:45"))
    assert not cron.matches("*/15 * * * *", at("2026-09-05T10:50"))
    assert cron.matches("30 6 * * 1", at("2026-09-07T06:30"))  # a Monday
    assert not cron.matches("30 6 * * 1", at("2026-09-08T06:30"))
    assert cron.matches("0 0 1 jan *", at("2027-01-01T00:00"))
    assert cron.matches("0 9 * * mon-fri", at("2026-09-04T09:00"))
    assert not cron.matches("0 9 * * mon-fri", at("2026-09-05T09:00"))


def test_dom_dow_or_rule_and_sunday_seven():
    # Both restricted → either matches (vixie).
    assert cron.matches("0 0 15 * 1", at("2026-09-15T00:00"))  # the 15th, a Tuesday
    assert cron.matches("0 0 15 * 1", at("2026-09-14T00:00"))  # a Monday, the 14th
    assert not cron.matches("0 0 15 * 1", at("2026-09-16T00:00"))
    assert cron.matches("0 0 * * 7", at("2026-09-06T00:00"))  # Sunday as 7


def test_validate():
    assert cron.validate("0 3 * * *") is None
    assert cron.validate("0 3 * *") is not None
    assert cron.validate("60 3 * * *") is not None
    assert cron.validate("a b c d e") is not None
    assert cron.validate("*/0 * * * *") is not None


@pytest.mark.parametrize(
    "expr",
    ["*/² * * * *", "² * * * *", "0 ٣ * * *", "*/٣ * * * *"],
    ids=["superscript_step", "superscript_value", "arabic_value", "arabic_step"],
)
def test_validate_refuses_non_ascii_digits(expr):
    assert cron.validate(expr) is not None


@pytest.mark.parametrize(
    ("expr", "problem"),
    [
        ("² * * * *", "non-ASCII cron field '²'"),
        ("*/x * * * *", "invalid step in '*/x'"),
    ],
    ids=["non_ascii", "step_not_a_number"],
)
def test_validate_says_what_is_wrong(expr, problem):
    assert cron.validate(expr) == problem
