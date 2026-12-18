"""Per-card-type approval requirements (discussion #1494).

Two rules per card type, both off by default: every visible required field
filled (``approval_requires_fields``), and a minimum data-quality score as
displayed (``approval_min_data_quality``). They gate the approve action and
the readiness read, alongside the mandatory relations / tag groups that have
always gated it.
"""

from __future__ import annotations

import pytest

from app.core.permissions import MEMBER_PERMISSIONS
from app.models.stakeholder import Stakeholder
from app.models.tag import Tag, TagGroup
from app.services import approval_gate
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_relation_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)

# Four slots of weight 1: owner (required), cost, description, lifecycle.
SCHEMA = [
    {
        "section": "Ownership",
        "fields": [
            {"key": "owner", "label": "Owner", "type": "text", "required": True},
            {"key": "cost", "label": "Cost", "type": "number"},
        ],
    }
]
DQ = {
    "__dataQuality": {
        "description": 1,
        "lifecycle": 1,
        "relations": 0,
        "tags": 0,
        "stakeholders": 0,
    }
}
EMPTY_BLOCKERS = {
    "missing_relations": [],
    "missing_tag_groups": [],
    "missing_required_fields": [],
    "data_quality": None,
}
OWNER_MISSING = [{"key": "owner", "label": "Owner", "section": "Ownership"}]


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(db, key="member", label="Member", permissions=MEMBER_PERMISSIONS)
    ct = await create_card_type(
        db, key="Application", label="Application", fields_schema=SCHEMA, section_config=DQ
    )
    await create_card_type(db, key="Organization", label="Organization")
    admin = await create_user(db, email="admin@test.com", role="admin")
    member = await create_user(db, email="member@test.com", role="member")
    return {
        "type": ct,
        "admin": admin,
        "member": member,
    }


async def _card(db, env, *, attributes=None, description=None, lifecycle=None, **kw):
    return await create_card(
        db,
        card_type="Application",
        name=kw.pop("name", "Billing"),
        user_id=env["admin"].id,
        attributes=attributes or {},
        description=description,
        lifecycle=lifecycle or {},
        **kw,
    )


async def _policy(db, env, *, requires_fields=False, minimum=None):
    env["type"].approval_requires_fields = requires_fields
    env["type"].approval_min_data_quality = minimum
    await db.flush()


class TestScoreFromLoadedFacts:
    """The live score reads what the card holds beyond its own row: here a
    stakeholder in a counting role, the fifth slot. The card reaches the
    minimum only through that slot, so the gate must load the card's facts
    and score with them."""

    @pytest.fixture
    async def scored_with_stakeholders(self, db, env):
        env["type"].section_config = {"__dataQuality": {**DQ["__dataQuality"], "stakeholders": 1}}
        await create_stakeholder_role_def(db, card_type_key="Application", key="responsible")
        await _policy(db, env, minimum=80)
        # owner + cost + description = 3 of 5 slots = 60%; a stakeholder makes 80%.
        return await _card(db, env, attributes={"owner": "Ops", "cost": 5}, description="d")

    async def test_a_counting_stakeholder_lifts_the_card_over_the_minimum(
        self, db, env, scored_with_stakeholders
    ):
        card = scored_with_stakeholders
        db.add(Stakeholder(card_id=card.id, user_id=env["member"].id, role="responsible"))
        await db.flush()
        blockers = await approval_gate.approval_blockers(db, card)
        assert blockers.blocked is False
        assert blockers.as_dict() == EMPTY_BLOCKERS

    async def test_without_the_stakeholder_the_same_card_falls_short(
        self, db, env, scored_with_stakeholders
    ):
        blockers = await approval_gate.approval_blockers(db, scored_with_stakeholders)
        assert blockers.code == "approval_blocked_policy"
        assert blockers.as_dict() == {
            **EMPTY_BLOCKERS,
            "data_quality": {"score": 60, "minimum": 80},
        }


@pytest.mark.parametrize("switch,minimum", [(True, None), (False, 70), (True, 70)])
async def test_zero_weight_skips_only_the_threshold(client, db, env, switch, minimum):
    ct = env["type"]
    ct.section_config = {"__dataQuality": {k: 0 for k in DQ["__dataQuality"]}}
    ct.fields_schema = [
        {
            "section": "Ownership",
            "fields": [
                {"key": "owner", "label": "Owner", "required": True, "weight": 0},
                {"key": "computed", "readonly": True, "required": True, "weight": 0},
                {"key": "yesNo", "type": "boolean", "required": True, "weight": 0},
                {"key": "hidden", "required": True, "weight": 0},
            ],
        }
    ]
    ct.subtypes = [{"key": "saas", "label": "SaaS", "hidden_fields": ["hidden"]}]
    card = await _card(db, env, subtype="saas", data_quality=100)
    assert not (await approval_gate.approval_blockers(db, card)).blocked
    patch = await client.patch(
        "/api/v1/metamodel/types/Application",
        headers=auth_headers(env["admin"]),
        json={"approval_requires_fields": switch, "approval_min_data_quality": minimum},
    )
    assert patch.status_code == 200, patch.text
    blockers = await approval_gate.approval_blockers(db, card)
    assert blockers.as_dict() == {**EMPTY_BLOCKERS, "missing_required_fields": OWNER_MISSING}
    card.attributes = {"owner": "Ops"}
    await db.flush()
    assert not (await approval_gate.approval_blockers(db, card)).blocked

    group = TagGroup(name="Criticality", mandatory=True, restrict_to_types=["Application"])
    db.add(group)
    await db.flush()
    db.add(Tag(tag_group_id=group.id, name="High"))
    rt = await create_relation_type(db, key="uses", target_type_key="Organization")
    rt.source_mandatory = True
    await db.flush()
    blockers = await approval_gate.approval_blockers(db, card)
    assert blockers.code == "approval_blocked_mandatory_missing"
    assert blockers.missing_tag_groups == [{"id": str(group.id), "name": "Criticality"}]
    assert [side["key"] for side in blockers.missing_relations] == ["uses"]
    assert blockers.data_quality is None


@pytest.mark.parametrize("filled,expected", [(695, True), (694, False)])
async def test_threshold_uses_the_live_area_score(db, env, filled, expected):
    ct = env["type"]
    ct.section_config = {"__dataQuality": {k: 0 for k in DQ["__dataQuality"]}}
    ct.fields_schema = [
        {
            "section": "Info",
            "fields": [
                {"key": "filled", "weight": filled},
                {"key": "empty", "weight": 1000 - filled},
            ],
        }
    ]
    await _policy(db, env, minimum=70)
    card = await _card(db, env, attributes={"filled": "yes"}, data_quality=0 if expected else 100)
    verdict = await approval_gate.approval_blockers(db, card)
    assert (not verdict.blocked) is expected
    assert verdict.data_quality == (None if expected else {"score": 69, "minimum": 70})
    assert card.data_quality == (0 if expected else 100)
