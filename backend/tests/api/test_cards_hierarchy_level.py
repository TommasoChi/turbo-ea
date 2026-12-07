"""Integration tests for the built-in hierarchyLevel attribute (#810 / #812).

Covers: create-time sync for a non-BusinessCapability hierarchical type,
descendant re-leveling + calculation re-run on re-parent, non-hierarchical
types never receiving the attribute, and BusinessCapability keeping both
capabilityLevel and the new raw hierarchyLevel.
"""

from __future__ import annotations

import pytest

from app.core.permissions import MEMBER_PERMISSIONS, VIEWER_PERMISSIONS
from app.models.calculation import Calculation
from tests.conftest import auth_headers, create_card_type, create_role, create_user


@pytest.fixture
async def hier_env(db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(db, key="member", label="Member", permissions=MEMBER_PERMISSIONS)
    await create_role(db, key="viewer", label="Viewer", permissions=VIEWER_PERMISSIONS)
    await create_card_type(
        db,
        key="Organization",
        label="Organization",
        has_hierarchy=True,
        fields_schema=[
            {
                "section": "General",
                "fields": [
                    {
                        "key": "hierarchyLevel",
                        "label": "Hierarchy Level",
                        "type": "number",
                        "readonly": True,
                        "weight": 0,
                    },
                    {"key": "depthScore", "label": "Depth Score", "type": "number", "weight": 0},
                ],
            }
        ],
    )
    await create_card_type(db, key="Provider", label="Provider", has_hierarchy=False)
    admin = await create_user(db, email="admin@test.com", role="admin")
    return {"admin": admin}


class TestHierarchyLevelSync:
    async def test_create_sets_level_by_depth(self, client, db, hier_env):
        admin = hier_env["admin"]

        async def make(name, parent_id=None):
            r = await client.post(
                "/api/v1/cards",
                json={"type": "Organization", "name": name, "parent_id": parent_id},
                headers=auth_headers(admin),
            )
            assert r.status_code == 201, r.text
            return r.json()

        root = await make("Root")
        child = await make("Child", root["id"])
        grandchild = await make("GC", child["id"])

        assert root["attributes"]["hierarchyLevel"] == 1
        assert child["attributes"]["hierarchyLevel"] == 2
        assert grandchild["attributes"]["hierarchyLevel"] == 3

    async def test_non_hierarchical_type_never_gets_attribute(self, client, db, hier_env):
        admin = hier_env["admin"]
        r = await client.post(
            "/api/v1/cards",
            json={"type": "Provider", "name": "Acme"},
            headers=auth_headers(admin),
        )
        assert r.status_code == 201, r.text
        assert "hierarchyLevel" not in (r.json().get("attributes") or {})

    async def test_reparent_updates_descendants_and_reruns_calc(self, client, db, hier_env):
        admin = hier_env["admin"]

        # A calculation that mirrors the live hierarchy_level into depthScore.
        db.add(
            Calculation(
                name="depth",
                target_type_key="Organization",
                target_field_key="depthScore",
                formula="hierarchy_level",
                is_active=True,
                execution_order=0,
            )
        )
        await db.flush()

        async def make(name, parent_id=None):
            r = await client.post(
                "/api/v1/cards",
                json={"type": "Organization", "name": name, "parent_id": parent_id},
                headers=auth_headers(admin),
            )
            assert r.status_code == 201, r.text
            return r.json()

        root = await make("Root")
        mid = await make("Mid", root["id"])
        leaf = await make("Leaf", mid["id"])

        # leaf starts at level 3, depthScore 3
        assert leaf["attributes"]["hierarchyLevel"] == 3
        assert leaf["attributes"]["depthScore"] == 3

        # Re-parent Mid up to be a root → Mid becomes L1, Leaf becomes L2.
        r = await client.patch(
            f"/api/v1/cards/{mid['id']}",
            json={"parent_id": None},
            headers=auth_headers(admin),
        )
        assert r.status_code == 200, r.text

        leaf_after = (
            await client.get(f"/api/v1/cards/{leaf['id']}", headers=auth_headers(admin))
        ).json()
        assert leaf_after["attributes"]["hierarchyLevel"] == 2
        # The calc re-ran on the descendant during the cascade.
        assert leaf_after["attributes"]["depthScore"] == 2


class TestBusinessCapabilityBothLevels:
    async def test_bizcap_gets_both_level_fields(self, client, db, hier_env):
        admin = hier_env["admin"]
        # Minimal BusinessCapability type with both level fields present.
        await create_card_type(
            db,
            key="BusinessCapability",
            label="Business Capability",
            has_hierarchy=True,
            fields_schema=[
                {
                    "section": "Capability Information",
                    "fields": [
                        {
                            "key": "capabilityLevel",
                            "label": "Capability Level",
                            "type": "single_select",
                            "readonly": True,
                            "weight": 0,
                            "options": [
                                {"key": k, "label": k}
                                for k in ["Macro", "L1", "L2", "L3", "L4", "L5"]
                            ],
                        },
                        {
                            "key": "hierarchyLevel",
                            "label": "Hierarchy Level",
                            "type": "number",
                            "readonly": True,
                            "weight": 0,
                        },
                    ],
                }
            ],
        )

        async def make(name, parent_id=None, attributes=None):
            r = await client.post(
                "/api/v1/cards",
                json={
                    "type": "BusinessCapability",
                    "name": name,
                    "parent_id": parent_id,
                    "attributes": attributes or {},
                },
                headers=auth_headers(admin),
            )
            assert r.status_code == 201, r.text
            return r.json()

        # A macro root, pinned via its attribute.
        macro = await make("Macro Cap", attributes={"capabilityLevel": "Macro"})
        child = await make("Child Cap", macro["id"])

        # Macro keeps capabilityLevel=Macro but gets a raw hierarchyLevel of 1.
        assert macro["attributes"]["capabilityLevel"] == "Macro"
        assert macro["attributes"]["hierarchyLevel"] == 1
        # Macro's child resolves to L1 (macro occupies position 0) with raw level 2.
        assert child["attributes"]["capabilityLevel"] == "L1"
        assert child["attributes"]["hierarchyLevel"] == 2


class TestReparentAsksBeforeCalculating:
    @pytest.fixture
    async def tree(self, db, hier_env):
        from app.services import card_write_service as svc
        from tests.conftest import create_card, create_relation_type

        await create_relation_type(
            db, key="org_to_org", source_type_key="Organization", target_type_key="Organization"
        )
        root = await create_card(db, card_type="Organization", name="Root")
        mid = await create_card(
            db,
            card_type="Organization",
            name="Mid",
            parent_id=root.id,
            attributes={"hierarchyLevel": 2},
        )
        leaf = await create_card(
            db,
            card_type="Organization",
            name="Leaf",
            parent_id=mid.id,
            attributes={"hierarchyLevel": 3},
        )
        calls: list = []
        return {"root": root, "mid": mid, "leaf": leaf, "calls": calls, "svc": svc}

    @staticmethod
    def _spy(monkeypatch, tree):
        real = tree["svc"].run_calculations_for_card

        async def spy(db, card, **kwargs):
            tree["calls"].append(card.id)
            return await real(db, card, **kwargs)

        monkeypatch.setattr(tree["svc"], "run_calculations_for_card", spy)

    @staticmethod
    def _calc(formula):
        return Calculation(
            name="c",
            target_type_key="Organization",
            target_field_key="depthScore",
            formula=formula,
            is_active=True,
            execution_order=0,
        )

    @pytest.mark.parametrize(
        ("formula", "runs"),
        [
            ("hierarchy_level", True),
            ("children_count", True),
            ("data.depthScore", True),
            ("relation_count.org_to_org", False),
        ],
    )
    async def test_a_parent_change_asks_by_kind_of_change(
        self, db, hier_env, tree, monkeypatch, formula, runs
    ):
        from app.services.card_write_service import WriteActor

        db.add(self._calc(formula))
        await db.flush()
        self._spy(monkeypatch, tree)
        await tree["svc"].update_card(
            db,
            WriteActor.from_user(hier_env["admin"]),
            tree["mid"],
            {"parent_id": None},
        )
        assert (tree["mid"].id in tree["calls"]) is runs

    @pytest.mark.parametrize(
        ("formula", "runs"),
        [("parent.name", True), ("relation_count.org_to_org", False)],
    )
    async def test_a_moved_descendant_asks_with_a_level_move(
        self, db, hier_env, tree, monkeypatch, formula, runs
    ):
        from app.services.card_write_service import WriteActor

        db.add(self._calc(formula))
        await db.flush()
        self._spy(monkeypatch, tree)
        await tree["svc"].update_card(
            db,
            WriteActor.from_user(hier_env["admin"]),
            tree["mid"],
            {"parent_id": None},
        )
        assert tree["leaf"].attributes["hierarchyLevel"] == 2
        assert (tree["leaf"].id in tree["calls"]) is runs
