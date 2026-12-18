"""Tests for the RBAC permission service.

These are integration tests — they require a PostgreSQL test database.
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.services.permission_service import PermissionService
from tests.conftest import create_role, create_user

# ---------------------------------------------------------------------------
# has_app_permission
# ---------------------------------------------------------------------------


class TestHasAppPermission:
    async def test_admin_wildcard_grants_any_permission(self, db):
        await create_role(db, key="admin", permissions={"*": True})
        user = await create_user(db, role="admin")

        assert await PermissionService.has_app_permission(db, user, "inventory.view") is True
        assert await PermissionService.has_app_permission(db, user, "admin.settings") is True
        assert await PermissionService.has_app_permission(db, user, "anything.at.all") is True

    async def test_member_has_inventory_view(self, db):
        from app.core.permissions import MEMBER_PERMISSIONS

        await create_role(db, key="member", permissions=MEMBER_PERMISSIONS)
        user = await create_user(db, role="member")

        assert await PermissionService.has_app_permission(db, user, "inventory.view") is True

    async def test_member_denied_admin_settings(self, db):
        from app.core.permissions import MEMBER_PERMISSIONS

        await create_role(db, key="member", permissions=MEMBER_PERMISSIONS)
        user = await create_user(db, role="member")

        assert await PermissionService.has_app_permission(db, user, "admin.settings") is False

    async def test_viewer_denied_inventory_create(self, db):
        from app.core.permissions import VIEWER_PERMISSIONS

        await create_role(db, key="viewer", permissions=VIEWER_PERMISSIONS)
        user = await create_user(db, role="viewer")

        assert await PermissionService.has_app_permission(db, user, "inventory.create") is False

    async def test_viewer_has_inventory_view(self, db):
        from app.core.permissions import VIEWER_PERMISSIONS

        await create_role(db, key="viewer", permissions=VIEWER_PERMISSIONS)
        user = await create_user(db, role="viewer")

        assert await PermissionService.has_app_permission(db, user, "inventory.view") is True

    async def test_nonexistent_role_returns_false(self, db):
        user = await create_user(db, role="nonexistent")

        assert await PermissionService.has_app_permission(db, user, "inventory.view") is False


# ---------------------------------------------------------------------------
# require_permission
# ---------------------------------------------------------------------------


class TestRequirePermission:
    async def test_passes_for_admin(self, db):
        await create_role(db, key="admin", permissions={"*": True})
        user = await create_user(db, role="admin")

        # Should NOT raise
        await PermissionService.require_permission(db, user, "admin.settings")

    async def test_raises_403_for_viewer_on_create(self, db):
        from app.core.permissions import VIEWER_PERMISSIONS

        await create_role(db, key="viewer", permissions=VIEWER_PERMISSIONS)
        user = await create_user(db, role="viewer")

        with pytest.raises(HTTPException) as exc_info:
            await PermissionService.require_permission(db, user, "inventory.create")
        assert exc_info.value.status_code == 403


# ---------------------------------------------------------------------------
# check_permission (app-level only, no card)
# ---------------------------------------------------------------------------


class TestCheckPermission:
    async def test_app_level_grants_access(self, db):
        from app.core.permissions import MEMBER_PERMISSIONS

        await create_role(db, key="member", permissions=MEMBER_PERMISSIONS)
        user = await create_user(db, role="member")

        assert await PermissionService.check_permission(db, user, "inventory.edit") is True

    async def test_app_level_denies_access(self, db):
        from app.core.permissions import VIEWER_PERMISSIONS

        await create_role(db, key="viewer", permissions=VIEWER_PERMISSIONS)
        user = await create_user(db, role="viewer")

        assert await PermissionService.check_permission(db, user, "inventory.edit") is False


# ---------------------------------------------------------------------------
# Cache invalidation
# ---------------------------------------------------------------------------


class TestCacheInvalidation:
    async def test_invalidate_specific_role(self, db):
        await create_role(db, key="admin", permissions={"*": True})
        await create_user(db, role="admin")

        # Load into cache
        await PermissionService.load_role(db, "admin")
        assert "admin" in PermissionService._role_cache

        PermissionService.invalidate_role_cache("admin")
        assert "admin" not in PermissionService._role_cache

    async def test_invalidate_all_roles(self, db):
        from app.core.permissions import MEMBER_PERMISSIONS

        await create_role(db, key="admin", permissions={"*": True})
        await create_role(db, key="member", permissions=MEMBER_PERMISSIONS)

        await PermissionService.load_role(db, "admin")
        await PermissionService.load_role(db, "member")

        PermissionService.invalidate_role_cache()
        assert len(PermissionService._role_cache) == 0

    def test_invalidate_srd_specific(self):
        PermissionService._srd_cache[("Application", "responsible")] = (
            {"card.view": True},
            0,
        )
        PermissionService._srd_cache[("Application", "observer")] = (
            {"card.view": True},
            0,
        )

        PermissionService.invalidate_srd_cache("Application", "responsible")
        assert ("Application", "responsible") not in PermissionService._srd_cache
        assert ("Application", "observer") in PermissionService._srd_cache

    def test_invalidate_srd_by_type(self):
        PermissionService._srd_cache[("Application", "responsible")] = (
            {"card.view": True},
            0,
        )
        PermissionService._srd_cache[("DataObject", "responsible")] = (
            {"card.view": True},
            0,
        )

        PermissionService.invalidate_srd_cache("Application")
        assert ("Application", "responsible") not in PermissionService._srd_cache
        assert ("DataObject", "responsible") in PermissionService._srd_cache

    def test_invalidate_srd_all(self):
        PermissionService._srd_cache[("A", "x")] = ({"card.view": True}, 0)
        PermissionService._srd_cache[("B", "y")] = ({"card.view": True}, 0)

        PermissionService.invalidate_srd_cache()
        assert len(PermissionService._srd_cache) == 0


@pytest.fixture
async def approval_env(db):
    from app.services.seed import seed_metamodel

    await seed_metamodel(db)
    return await create_user(db, role="viewer")


async def test_process_designer_only(db, approval_env):
    from app.models.stakeholder import Stakeholder
    from app.services import permission_service as policy
    from tests.conftest import create_card

    viewer = approval_env
    process = await create_card(db, card_type="BusinessProcess", data_quality=100)
    org = await create_card(db, card_type="Organization")
    db.add(Stakeholder(card_id=process.id, user_id=viewer.id, role="processDesign"))
    await db.flush()
    designer_actions = await policy.approval_actions(db, viewer, process)
    for card in (process, org):
        db.add(Stakeholder(card_id=card.id, user_id=viewer.id, role="responsible"))
    await db.flush()
    responsible_actions = await policy.approval_actions(db, viewer, process)
    organization_actions = await policy.approval_actions(db, viewer, org)
    assert (
        designer_actions == set()
        and responsible_actions == {"approve", "reject", "reset"}
        and organization_actions == {"approve"}
    )
    viewer.role = "admin"
    assert await policy.approval_actions(db, viewer, org) == {"approve", "reject", "reset"}


@pytest.mark.parametrize(
    ("card_type", "subtype", "role", "expected"),
    [
        ("Application", None, "technicalApplicationOwner", True),
        ("Application", None, "businessApplicationOwner", False),
        ("BusinessProcess", None, "processOwner", False),
        ("ITComponent", "service", "technicalComponentOwner", True),
        ("ITComponent", "service", "businessOwner", False),
        ("BusinessContext", "customerJourney", "businessOwner", True),
        ("BusinessContext", "businessProduct", "businessOwner", True),
        ("BusinessContext", "local", "businessOwner", False),
        ("BusinessContext", None, "businessOwner", False),
        ("BusinessContext", "process", "businessOwner", False),
        ("Initiative", None, "itProjectManager", True),
    ],
)
async def test_approval_follows_only_effective_assignments(
    db, approval_env, card_type, subtype, role, expected
):
    from sqlalchemy import select

    from app.models.card_type import CardType
    from app.models.stakeholder import Stakeholder
    from app.services.permission_service import approval_actions
    from tests.conftest import create_card

    viewer = approval_env
    a, b = [await create_card(db, card_type=card_type, subtype=subtype) for _ in range(2)]
    assignment = Stakeholder(card_id=a.id, user_id=viewer.id, role=role)
    db.add(assignment)
    await db.flush()
    actions = {"approve", "reject", "reset"} if expected else set()
    assert await approval_actions(db, viewer, a) == actions
    if card_type == "BusinessContext":
        kind = await db.scalar(select(CardType).filter_by(key=card_type))
        kind.subtypes = [{"key": subtype, "label": "Service"}]
        await db.flush()
        assert await approval_actions(db, viewer, a) == actions
    if card_type == "Initiative":
        viewer.role = "ppm_manager"
        assert await approval_actions(db, viewer, a) == actions
    assert not await approval_actions(db, viewer, b)
    assignment.card_id = b.id
    await db.flush()
    assert not await approval_actions(db, viewer, a)
    assert await approval_actions(db, viewer, b) == actions


async def test_approval_role_and_subtype_scope(db, approval_env):
    from app.services.permission_service import approval_actions
    from tests.conftest import create_card

    user = approval_env
    for role, allowed in (("member", set()), ("bpm_admin", {"process", "valueStream"})):
        user.role = role
        for subtype in ("process", "valueStream", "customerJourney", "businessProduct", None):
            card = await create_card(db, card_type="BusinessContext", subtype=subtype)
            assert bool(await approval_actions(db, user, card)) == (subtype in allowed)
        process = await create_card(db, card_type="BusinessProcess")
        assert bool(await approval_actions(db, user, process)) == (role == "bpm_admin")
        assert not await approval_actions(db, user, await create_card(db))


async def test_custom_approval_grants_are_subject_to_read_scope_and_organization(db, approval_env):
    from sqlalchemy import select

    from app.models.card_type import CardType
    from app.services.permission_service import approval_actions
    from tests.conftest import create_card

    await create_role(
        db, key="local", permissions={"inventory.view": True, "inventory.approval_status": True}
    )
    user = approval_env
    user.role = "local"
    kind = await db.scalar(select(CardType).filter_by(key="Application"))
    kind.role_permissions = {"local": {"inventory.view": {"value": False, "subtypes": ["hidden"]}}}
    await db.flush()
    hidden = await create_card(db, subtype="hidden")
    visible = await create_card(db)
    assert not await approval_actions(db, user, hidden)
    assert await approval_actions(db, user, visible) == {"approve", "reject", "reset"}
    assert not await approval_actions(db, user, await create_card(db, card_type="Organization"))


async def test_inheritance_includes_responsible_but_never_initiative_pm(db, approval_env):
    from app.models.app_settings import AppSettings
    from app.models.stakeholder import Stakeholder
    from app.services.permission_service import approval_actions
    from tests.conftest import create_card

    manager = approval_env
    report = await create_user(db, email="report@example.com", role="viewer")
    root = await create_card(db, card_type="Organization")
    child = await create_card(db, card_type="Organization", parent_id=root.id)
    root.organization_cone_state = child.organization_cone_state = "connected"
    initiative = await create_card(db, card_type="Initiative")
    app = await create_card(db)
    db.add_all(
        [
            Stakeholder(user_id=manager.id, card_id=root.id, role="responsible"),
            Stakeholder(user_id=report.id, card_id=child.id, role="responsible"),
            Stakeholder(user_id=report.id, card_id=initiative.id, role="itProjectManager"),
            Stakeholder(user_id=report.id, card_id=app.id, role="responsible"),
        ]
    )
    settings = await db.get(AppSettings, "default") or AppSettings(id="default")
    db.add(settings)
    settings.organization_visibility_cones = True
    await db.flush()
    assert await approval_actions(db, manager, app) == {"approve", "reject", "reset"}
    assert not await approval_actions(db, manager, initiative)
    settings.organization_visibility_cones = False
    await db.flush()
    assert not await approval_actions(db, manager, app)


async def test_batch_approval_rechecks_assignments_and_explicit_subtype_denials(db, approval_env):
    from sqlalchemy import select

    from app.models.card_type import CardType
    from app.models.role import Role
    from app.models.stakeholder import Stakeholder
    from app.models.stakeholder_role_definition import StakeholderRoleDefinition
    from app.services.permission_service import approval_actions_for_cards
    from tests.conftest import create_card

    viewer = approval_env
    a = await create_card(db, card_type="BusinessContext", subtype="customerJourney")
    b = await create_card(db, card_type="BusinessContext", subtype="process")
    for card in (a, b):
        db.add(Stakeholder(card_id=card.id, user_id=viewer.id, role="businessOwner"))
    await db.flush()
    expected = {a.id: {"approve", "reject", "reset"}, b.id: set()}
    assert await approval_actions_for_cards(db, viewer, [a, b]) == expected
    assert await approval_actions_for_cards(db, viewer, [b, a]) == expected
    owner = await db.scalar(
        select(StakeholderRoleDefinition).filter_by(
            card_type_key="BusinessContext", key="businessOwner"
        )
    )
    owner.permissions = {"card.view": True}
    await db.flush()
    assert await approval_actions_for_cards(db, viewer, [a, b]) == {a.id: set(), b.id: set()}
    viewer_role = await db.scalar(select(Role).filter_by(key="viewer"))
    viewer_role.permissions = {"inventory.view": True, "inventory.approval_status": True}
    kind = await db.scalar(select(CardType).filter_by(key="BusinessContext"))
    kind.role_permissions = {
        "viewer": {"inventory.view": {"value": False, "subtypes": ["process"]}}
    }
    await db.flush()
    assert await approval_actions_for_cards(db, viewer, [a, b]) == expected


async def test_role_can_approve_requires_inventory_read_scope(db):
    from app.services.permission_service import role_can_approve

    await create_role(db, key="hidden", permissions={"inventory.approval_status": True})
    user = await create_user(db, role="hidden")
    assert not await role_can_approve(db, user, "Application", None)


async def test_assignment_losing_only_view_revokes_approval(db, approval_env):
    from app.models.stakeholder import Stakeholder
    from app.services.permission_service import approval_actions
    from tests.conftest import create_card, create_stakeholder_role_def

    await create_role(db, key="hidden", permissions={})
    approval_env.role = "hidden"
    approver = await create_stakeholder_role_def(
        db,
        card_type_key="Application",
        key="reviewer",
        permissions={"card.view": True, "card.approval_status": True},
    )
    card = await create_card(db)
    db.add(Stakeholder(card_id=card.id, user_id=approval_env.id, role="reviewer"))
    await db.flush()
    assert await approval_actions(db, approval_env, card) == {"approve", "reject", "reset"}
    approver.permissions = {"card.approval_status": True}
    await db.flush()
    assert not await approval_actions(db, approval_env, card)


async def test_custom_approval_grant_on_a_card_readable_only_as_stakeholder(db, approval_env):
    from app.models.stakeholder import Stakeholder
    from app.services.permission_service import approval_actions
    from tests.conftest import create_card

    await create_role(db, key="reviewer", permissions={"inventory.approval_status": True})
    approval_env.role = "reviewer"
    card = await create_card(db)
    db.add(Stakeholder(card_id=card.id, user_id=approval_env.id, role="observer"))
    await db.flush()
    assert await approval_actions(db, approval_env, card) == {"approve", "reject", "reset"}


async def test_ppm_approval_scope(db):
    from app.services.permission_service import approval_actions_for_cards, role_can_approve
    from tests.conftest import create_card, create_card_type

    grants = {"ppm.view": True, "inventory.approval_status": True}
    role = await create_role(db, key="portfolio_reviewer", permissions=grants)
    user = await create_user(db, role=role.key)
    kind = await create_card_type(
        db,
        key="Initiative",
        role_permissions={role.key: {"inventory.view": {"value": False, "subtypes": ["hidden"]}}},
    )
    await create_card_type(db, key="Application")
    visible = await create_card(db, card_type="Initiative", name="A")
    hidden = await create_card(db, card_type="Initiative", name="B", subtype="hidden")
    other = await create_card(db, card_type="Application", name="C")
    batch = [visible, hidden, other]
    expected = {visible.id: {"approve", "reject", "reset"}, hidden.id: set(), other.id: set()}
    assert await approval_actions_for_cards(db, user, batch) == expected
    assert await approval_actions_for_cards(db, user, reversed(batch)) == expected
    assert await role_can_approve(db, user, "Initiative", None)
    assert not await role_can_approve(db, user, "Initiative", "hidden")
    assert not await role_can_approve(db, user, "Application", None)
    kind.role_permissions = {role.key: {"inventory.view": False}}
    await db.flush()
    assert not any((await approval_actions_for_cards(db, user, batch)).values())
    assert not await role_can_approve(db, user, "Initiative", None)
    kind.role_permissions = {}
    role.permissions = {"ppm.view": True}
    await db.flush()
    assert not any((await approval_actions_for_cards(db, user, batch)).values())
    assert not await role_can_approve(db, user, "Initiative", None)
