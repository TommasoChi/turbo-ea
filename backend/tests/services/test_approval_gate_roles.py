"""Live eligibility and translated approval reasons for required roles."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.models.stakeholder import Stakeholder
from app.services import approval_gate
from app.services.approval_gate import ApprovalPolicy
from tests.conftest import create_card, create_card_type, create_stakeholder_role_def, create_user

OWNER_TRANSLATIONS = {"label": {"de": "Geschäftsverantwortlicher"}}


@pytest.fixture
async def roles(db):
    await create_card_type(
        db,
        key="Application",
        section_config={
            "__dataQuality": {
                "description": 0,
                "lifecycle": 0,
                "relations": 0,
                "tags": 0,
                "stakeholders": 0,
            }
        },
    )
    await create_card_type(db, key="ITComponent", label="IT Component")
    await create_stakeholder_role_def(
        db,
        card_type_key="Application",
        key="owner",
        label="Business Owner",
        is_required=True,
        translations=OWNER_TRANSLATIONS,
    )
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="sponsor", label="Sponsor"
    )
    # The same key on another type, labelled differently, and a key only
    # that other type defines.
    await create_stakeholder_role_def(
        db,
        card_type_key="ITComponent",
        key="owner",
        label="Technical Owner",
        translations={"label": {"de": "Technischer Verantwortlicher"}},
    )
    await create_stakeholder_role_def(
        db, card_type_key="ITComponent", key="techLead", label="Tech Lead"
    )


async def test_a_required_role_nobody_holds_is_listed_with_its_label(db, roles):
    card = await create_card(db, card_type="Application", name="Unowned")
    blockers = await approval_gate.approval_blockers(
        db, card, policy=ApprovalPolicy(requires_fields=True)
    )
    assert blockers.blocked is True
    assert blockers.missing_required_fields == [
        {
            "key": "owner",
            "label": "Business Owner",
            "section": None,
            "kind": "stakeholder_role",
            "translations": OWNER_TRANSLATIONS,
        }
    ]


async def test_an_active_policy_on_a_card_whose_type_is_gone_reads_no_role(db, roles):
    """No type row, so no score: nothing to label, and nothing blocks but the
    mandatory items (none here)."""
    card = await create_card(db, card_type="Retired", name="Orphan")
    blockers = await approval_gate.approval_blockers(
        db, card, policy=ApprovalPolicy(requires_fields=True)
    )
    assert blockers.blocked is False
    assert blockers.missing_required_fields == []


async def test_expiry_after_readiness_blocks_even_with_perfect_stored_score(db, roles):
    card = await create_card(db, card_type="Application", name="Live", data_quality=100)
    owner = await create_user(db, email="owner@test.com")
    owner.access_expires_at = datetime.now(UTC) + timedelta(days=1)
    db.add(Stakeholder(card_id=card.id, user_id=owner.id, role="owner"))
    await db.flush()
    assert not (await approval_gate.approval_blockers(db, card)).blocked

    owner.access_expires_at = datetime.now(UTC)
    await db.flush()
    assert card.data_quality == 100
    refused = await approval_gate.approval_blockers(db, card)
    assert refused.code == "approval_blocked_policy"
    assert refused.missing_required_fields == [
        {
            "key": "owner",
            "kind": "stakeholder_role",
            "section": None,
            "label": "Business Owner",
            "translations": OWNER_TRANSLATIONS,
        }
    ]
    second = await create_user(db, email="second@test.com")
    db.add(Stakeholder(card_id=card.id, user_id=second.id, role="owner"))
    await db.flush()
    assert not (await approval_gate.approval_blockers(db, card)).blocked
