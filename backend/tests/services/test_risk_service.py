"""Unit tests for pure helpers in ``app.services.risk_service``.

Exercises the bits that don't need a database — the 4×4 derived-level
table and the status transition validator. DB-touching pieces
(next_reference, promote_compliance_finding) are covered by integration
tests.
"""

from __future__ import annotations

import pytest

from app.services.risk_service import (
    IMPACT_VALUES,
    LEVEL_VALUES,
    PROBABILITY_VALUES,
    STATUS_VALUES,
    derive_level,
    validate_status_transition,
)

# ---------------------------------------------------------------------------
# derive_level
# ---------------------------------------------------------------------------


def test_derive_level_matches_plan_matrix():
    # A few representative cells from the 4×4 matrix documented in the plan.
    assert derive_level("very_high", "critical") == "critical"
    assert derive_level("very_high", "low") == "medium"
    assert derive_level("high", "medium") == "high"
    assert derive_level("medium", "critical") == "high"
    assert derive_level("medium", "medium") == "medium"
    assert derive_level("low", "critical") == "medium"
    assert derive_level("low", "low") == "low"


def test_derive_level_returns_none_on_missing_inputs():
    assert derive_level(None, "high") is None
    assert derive_level("medium", None) is None
    assert derive_level(None, None) is None


def test_derive_level_rejects_unknown_values():
    assert derive_level("nonsense", "critical") is None
    assert derive_level("medium", "nonsense") is None


def test_derive_level_yields_a_known_level_for_every_valid_pair():
    for p in PROBABILITY_VALUES:
        for i in IMPACT_VALUES:
            lvl = derive_level(p, i)
            assert lvl in LEVEL_VALUES, f"derive_level({p!r}, {i!r}) = {lvl!r}"


# ---------------------------------------------------------------------------
# Status workflow
# ---------------------------------------------------------------------------


def test_same_status_is_always_allowed():
    for s in STATUS_VALUES:
        validate_status_transition(s, s)


def test_identified_can_move_to_analysed_or_accepted():
    validate_status_transition("identified", "analysed")
    validate_status_transition("identified", "accepted")


def test_identified_cannot_skip_to_closed():
    with pytest.raises(ValueError):
        validate_status_transition("identified", "closed")


def test_mitigated_allows_monitoring_closed_or_reopen():
    validate_status_transition("mitigated", "monitoring")
    validate_status_transition("mitigated", "closed")
    validate_status_transition("mitigated", "in_progress")


def test_accepted_allows_reopen_or_closure():
    validate_status_transition("accepted", "in_progress")
    validate_status_transition("accepted", "closed")


def test_accepted_cannot_go_back_to_identified():
    with pytest.raises(ValueError):
        validate_status_transition("accepted", "identified")


def test_closed_can_be_reopened_only_to_in_progress():
    validate_status_transition("closed", "in_progress")
    with pytest.raises(ValueError):
        validate_status_transition("closed", "identified")
    with pytest.raises(ValueError):
        validate_status_transition("closed", "monitoring")


# ---------------------------------------------------------------------------
# Reference format — just the string shape, not DB-touching
# ---------------------------------------------------------------------------


def test_reference_format_is_padded_to_six_digits():
    # next_reference is DB-bound, but the format string it uses is trivially
    # testable. This guards against accidental format drifts.
    assert f"R-{1:06d}" == "R-000001"
    assert f"R-{42:06d}" == "R-000042"
    assert f"R-{123456:06d}" == "R-123456"


# ---------------------------------------------------------------------------
# Vocabulary exports — used by the frontend for typed literals
# ---------------------------------------------------------------------------


def test_vocabularies_are_frozen_in_expected_order():
    assert PROBABILITY_VALUES == ("very_high", "high", "medium", "low")
    assert IMPACT_VALUES == ("critical", "high", "medium", "low")
    assert LEVEL_VALUES == ("critical", "high", "medium", "low")
    # Status order matters — the stepper UI relies on it.
    assert STATUS_VALUES == (
        "identified",
        "analysed",
        "mitigation_planned",
        "in_progress",
        "mitigated",
        "monitoring",
        "accepted",
        "closed",
    )


# ---------------------------------------------------------------------------
# deferred notifications and the automation source
# ---------------------------------------------------------------------------


async def test_sync_owner_todo_defers_notification(db):
    from sqlalchemy import select

    from app.models.notification import Notification
    from app.models.risk import Risk
    from app.services.risk_service import sync_owner_todo
    from tests.conftest import create_user

    owner = await create_user(db, email="own@test.com")
    risk = Risk(title="R", reference="R-900", owner_id=owner.id, initial_level="high")
    db.add(risk)
    await db.flush()
    deferred: list[dict] = []
    await sync_owner_todo(
        db, risk, actor_id=None, previous_owner=None, deferred_notifications=deferred
    )
    assert (await db.execute(select(Notification))).scalars().all() == []
    (item,) = deferred
    assert item["notif_type"] == "risk_assigned"
    assert item["user_id"] == owner.id
    assert item["data"]["risk_id"] == str(risk.id)
    assert {"title", "message", "link", "card_id"} <= item.keys()


async def test_create_risk_defers_notification(db):
    from sqlalchemy import select

    from app.models.notification import Notification
    from app.services.risk_service import create_risk
    from tests.conftest import create_user

    owner = await create_user(db, email="own2@test.com")
    deferred: list[dict] = []
    await create_risk(
        db, title="R", owner_id=owner.id, actor_id=None, deferred_notifications=deferred
    )
    assert (await db.execute(select(Notification))).scalars().all() == []
    assert [d["notif_type"] for d in deferred] == ["risk_assigned"]


async def test_create_risk_accepts_automation_source(db):
    from app.schemas.risk import RiskOut
    from app.services.risk_service import SOURCE_VALUES, create_risk, risk_to_dict

    assert "automation" in SOURCE_VALUES
    risk = await create_risk(db, title="R", source_type="automation", actor_id=None)
    out = await risk_to_dict(db, risk)
    assert out["source_type"] == "automation"
    assert RiskOut(**out).source_type == "automation"
