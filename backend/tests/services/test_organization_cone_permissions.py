"""Per-card inherited authorization stays gated and respects target visibility."""

import sys

import pytest

from app.models.app_settings import AppSettings
from app.models.stakeholder import Stakeholder
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.services import card_read_scope, organization_cones
from app.services.card_read_scope import CardReadScope
from app.services.permission_service import PermissionService
from tests.conftest import create_card, create_card_type, create_role, create_user


@pytest.mark.parametrize(
    "stored_flag, legacy_settings",
    [
        (None, None),
        (False, {}),
        (False, {"organizationVisibilityCones": True}),
        (True, {"organizationVisibilityCones": False}),
    ],
)
async def test_organization_switch_uses_only_the_dedicated_flag(db, stored_flag, legacy_settings):
    if stored_flag is not None:
        db.add(
            AppSettings(
                id="default",
                general_settings=legacy_settings,
                organization_visibility_cones=stored_flag,
            )
        )
        await db.flush()
    assert await organization_cones.organization_cones_enabled(db) is (stored_flag is True)


@pytest.fixture
async def permission_chart(db):
    from types import SimpleNamespace

    await create_role(db, key="chart_member", permissions={"inventory.view": True})
    await create_card_type(
        db,
        key="Organization",
        role_permissions={
            "chart_member": {"inventory.view": {"value": False, "subtypes": ["hidden"]}}
        },
    )
    await create_card_type(
        db,
        key="Application",
        role_permissions={
            "chart_member": {"inventory.view": {"value": False, "subtypes": ["hidden"]}}
        },
    )
    db.add(
        StakeholderRoleDefinition(
            card_type_key="Organization",
            key="position",
            label="Position",
            permissions={},
            is_position_role=True,
        )
    )
    manager = await create_user(db, role="chart_member", display_name="Manager")
    report = await create_user(db, role="chart_member", display_name="Report")
    root = await create_card(db, card_type="Organization", name="Root")
    child = await create_card(db, card_type="Organization", name="Report", parent_id=root.id)
    root.organization_cone_state = child.organization_cone_state = "connected"
    db.add_all(
        [
            Stakeholder(card_id=root.id, user_id=manager.id, role="position"),
            Stakeholder(card_id=child.id, user_id=report.id, role="position"),
        ]
    )
    await db.flush()

    db.add(AppSettings(id="default", organization_visibility_cones=True))
    await db.flush()
    return SimpleNamespace(manager=manager, report=report, root=root, child=child)


@pytest.mark.parametrize("domain", ["costs", "licenses"])
async def test_inherited_domain_candidates_need_both_grant_and_readability(
    db, permission_chart, domain
):
    from tests.conftest import create_stakeholder_role_def

    chart = permission_chart
    permission = "card.view_costs" if domain == "costs" else "card.view_licenses"
    for key, permissions in (
        ("domain", {permission: True}),
        ("reader", {"card.view": True}),
        ("both", {"card.view": True, permission: True}),
    ):
        await create_stakeholder_role_def(
            db, card_type_key="Application", key=key, permissions=permissions
        )
    hidden = await create_card(db, name="Hidden cost-only", subtype="hidden")
    visible = await create_card(db, name="Visible cost-only")
    reader = await create_card(db, name="Read only")
    both = await create_card(db, name="Hidden with read and domain grant", subtype="hidden")
    for card, role in ((hidden, "domain"), (visible, "domain"), (reader, "reader"), (both, "both")):
        db.add(Stakeholder(card_id=card.id, user_id=chart.report.id, role=role))
    await db.flush()
    candidates = [hidden.id, visible.id, reader.id, both.id]
    access = (
        PermissionService.card_ids_with_cost_access
        if domain == "costs"
        else PermissionService.card_ids_with_license_access
    )
    assert await access(db, chart.manager, candidates) == {visible.id, both.id}


async def test_hidden_position_subtype_does_not_disclose_the_source(db, permission_chart):
    from tests.conftest import create_stakeholder_role_def

    chart = permission_chart
    chart.child.subtype = "hidden"
    await create_stakeholder_role_def(
        db,
        card_type_key="Application",
        key="reviewer",
        permissions={"card.view": True, "card.edit": False},
    )
    target = await create_card(db, name="Target")
    db.add(Stakeholder(card_id=target.id, user_id=chart.report.id, role="reviewer"))
    await db.flush()
    result = await PermissionService.get_effective_card_permissions(db, chart.manager, target.id)
    assert result["inherited_stakeholder_roles"] == [
        {"role_key": "reviewer", "source_kind": "generic"}
    ]
    assert result["effective"]["can_view"] is True
    assert result["effective"]["can_edit"] is False
    assert result["card_level"] == {"card.view": True}


async def test_off_gate_omits_inherited_roles_in_the_permission_contract(db):
    await create_role(db, key="reader", permissions={"inventory.view": True})
    await create_card_type(db, key="Application")
    user = await create_user(db, role="reader")
    card = await create_card(db)

    result = await PermissionService.get_effective_card_permissions(db, user, card.id)
    assert "inherited_stakeholder_roles" not in result
    assert result["card_level"] == {}
    assert result["stakeholder_roles"] == []


async def test_multiple_visible_sources_choose_one_stable_holder_and_path(db, permission_chart):
    from uuid import UUID

    from tests.conftest import create_stakeholder_role_def

    chart = permission_chart
    other = await create_user(db, role="chart_member", display_name="Other holder")
    chosen = await create_user(db, role="chart_member", display_name="Chosen holder")
    other.id = UUID(int=2)
    chosen.id = UUID(int=1)
    await db.flush()
    positions = []
    for name, position_id, holder in (
        ("Other position", 100, other),
        ("Later chosen position", 200, chosen),
        ("First chosen position", 150, chosen),
    ):
        position = await create_card(
            db, card_type="Organization", name=name, parent_id=chart.root.id
        )
        position.id = UUID(int=position_id)
        position.organization_cone_state = "connected"
        await db.flush()
        positions.append(position)
        db.add(Stakeholder(card_id=position.id, user_id=holder.id, role="position"))
    target = await create_card(db, name="Shared target")
    for role in ("z_editor", "a_reader"):
        await create_stakeholder_role_def(
            db,
            card_type_key="Application",
            key=role,
            permissions={"card.view": True, "card.edit": role == "z_editor"},
        )
        for holder in (other, chosen):
            db.add(Stakeholder(card_id=target.id, user_id=holder.id, role=role))
    await db.flush()

    result = await PermissionService.get_effective_card_permissions(db, chart.manager, target.id)
    expected_path = [
        {"id": chart.root.id, "name": "Root"},
        {"id": positions[2].id, "name": "First chosen position"},
    ]
    assert result["inherited_stakeholder_roles"] == [
        {
            "role_key": role,
            "source_kind": "visible",
            "holder": {"id": chosen.id, "display_name": "Chosen holder"},
            "path": expected_path,
        }
        for role in ("a_reader", "z_editor")
    ]
    assert result["effective"]["can_view"] is True
    assert result["effective"]["can_edit"] is True


async def test_inherited_write_needs_a_read_grant_and_off_gate_blocks_inheritance(db):
    await create_role(db, key="cone_member", label="Member", permissions={})
    await create_card_type(db, key="Organization")
    await create_card_type(db, key="Application")
    db.add_all(
        [
            StakeholderRoleDefinition(
                card_type_key="Organization",
                key="position",
                label="Position",
                permissions={},
                is_position_role=True,
            ),
            StakeholderRoleDefinition(
                card_type_key="Application",
                key="editor",
                label="Editor",
                permissions={"card.edit": True},
            ),
            StakeholderRoleDefinition(
                card_type_key="Application",
                key="reader",
                label="Reader",
                permissions={"card.view": True},
            ),
        ]
    )
    manager = await create_user(db, email="cone-manager@example.com", role="cone_member")
    report = await create_user(db, email="cone-report@example.com", role="cone_member")
    root = await create_card(db, card_type="Organization", name="Manager")
    child = await create_card(db, card_type="Organization", name="Report", parent_id=root.id)
    root.organization_cone_state = child.organization_cone_state = "connected"
    target = await create_card(db, card_type="Application", name="Target")
    db.add_all(
        [
            Stakeholder(card_id=root.id, user_id=manager.id, role="position"),
            Stakeholder(card_id=child.id, user_id=report.id, role="position"),
            Stakeholder(card_id=target.id, user_id=report.id, role="editor"),
        ]
    )
    await db.flush()
    assert not await PermissionService.has_card_permission(db, manager, target.id, "card.edit")

    db.add(AppSettings(id="default", organization_visibility_cones=True))
    await db.flush()
    assert not await PermissionService.has_card_permission(db, manager, target.id, "card.edit")
    db.add(Stakeholder(card_id=target.id, user_id=report.id, role="reader"))
    await db.flush()
    assert await PermissionService.has_card_permission(db, manager, target.id, "card.view")
    assert await PermissionService.has_card_permission(db, manager, target.id, "card.edit")


async def test_organization_effective_flags_follow_effective_admin(db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(
        db,
        key="member",
        label="Member",
        permissions={
            "inventory.view": True,
            "inventory.edit": True,
            "inventory.archive": True,
            "inventory.delete": True,
        },
    )
    await create_card_type(db, key="Organization")
    db.add(
        StakeholderRoleDefinition(
            card_type_key="Organization",
            key="responsible",
            label="Responsible",
            permissions={
                "card.view": True,
                "card.edit": True,
                "card.archive": True,
                "card.delete": True,
                "card.manage_stakeholders": True,
            },
        )
    )
    member = await create_user(db, email="flags-member@example.com", role="member")
    admin = await create_user(db, email="flags-admin@example.com", role="admin")
    target = await create_card(db, card_type="Organization", name="Position")
    db.add(Stakeholder(card_id=target.id, user_id=member.id, role="responsible"))
    await db.flush()
    member_flags = (await PermissionService.get_effective_card_permissions(db, member, target.id))[
        "effective"
    ]
    assert member_flags["can_view"] is True
    assert member_flags["can_edit"] is False
    assert member_flags["can_archive"] is False
    assert member_flags["can_delete"] is False
    assert member_flags["can_manage_stakeholders"] is False
    assert member_flags["can_self_observe"] is False
    admin_flags = (await PermissionService.get_effective_card_permissions(db, admin, target.id))[
        "effective"
    ]
    assert admin_flags["can_edit"] is True
    assert admin_flags["can_archive"] is True
    assert admin_flags["can_delete"] is True
    assert admin_flags["can_manage_stakeholders"] is True
    assert admin_flags["can_self_observe"] is True


async def test_inherited_cost_controller_applies_to_bulk_candidates(db):
    await create_role(db, key="cost_cone_member", label="Member", permissions={})
    await create_card_type(db, key="Organization")
    await create_card_type(db, key="Application")
    db.add_all(
        [
            StakeholderRoleDefinition(
                card_type_key="Organization",
                key="position",
                label="Position",
                permissions={},
                is_position_role=True,
            ),
            StakeholderRoleDefinition(
                card_type_key="Application",
                key="costController",
                label="Cost Controller",
                permissions={"card.view": True, "card.view_costs": True, "card.edit_costs": True},
            ),
        ]
    )
    manager = await create_user(db, email="cost-cone-manager@example.com", role="cost_cone_member")
    report = await create_user(db, email="cost-cone-report@example.com", role="cost_cone_member")
    root = await create_card(db, card_type="Organization", name="Manager")
    child = await create_card(db, card_type="Organization", name="Report", parent_id=root.id)
    root.organization_cone_state = child.organization_cone_state = "connected"
    target = await create_card(db, card_type="Application", name="Target")
    unrelated = await create_card(db, card_type="Application", name="Unrelated")
    db.add_all(
        [
            Stakeholder(card_id=root.id, user_id=manager.id, role="position"),
            Stakeholder(card_id=child.id, user_id=report.id, role="position"),
            Stakeholder(card_id=target.id, user_id=report.id, role="costController"),
        ]
    )
    await db.flush()

    db.add(AppSettings(id="default", organization_visibility_cones=True))
    await db.flush()
    assert await PermissionService.can_edit_costs(db, manager, target.id)
    assert not await PermissionService.has_card_permission(db, manager, target.id, "card.edit")
    assert await PermissionService.card_ids_with_cost_access(
        db, manager, [target.id, unrelated.id]
    ) == {target.id}
    assert await PermissionService.card_ids_with_cost_edit_access(
        db, manager, [target.id, unrelated.id]
    ) == {target.id}

    db.add(
        StakeholderRoleDefinition(
            card_type_key="Application",
            key="licenseEditor",
            label="License editor",
            permissions={"card.view_licenses": True, "card.edit": True},
        )
    )
    db.add(Stakeholder(card_id=target.id, user_id=report.id, role="licenseEditor"))
    await db.flush()
    assert await PermissionService.can_view_licenses(db, manager, target.id)
    assert await PermissionService.can_edit_licenses(db, manager, target.id)
    assert await PermissionService.card_ids_with_license_access(
        db, manager, [target.id, unrelated.id]
    ) == {target.id}


async def test_inherited_effective_flags_and_provenance_respect_source_visibility(db):
    from sqlalchemy import select

    from app.models.role import Role

    await create_role(db, key="provenance_member", label="Member", permissions={})
    await create_card_type(db, key="Organization")
    await create_card_type(db, key="Application")
    db.add_all(
        [
            StakeholderRoleDefinition(
                card_type_key="Organization",
                key="position",
                label="Position",
                permissions={},
                is_position_role=True,
            ),
            StakeholderRoleDefinition(
                card_type_key="Application",
                key="editor",
                label="Editor",
                permissions={"card.view": True, "card.edit": True},
            ),
        ]
    )
    manager = await create_user(
        db, email="provenance-manager@example.com", role="provenance_member"
    )
    report = await create_user(
        db, email="provenance-report@example.com", role="provenance_member", display_name="Report"
    )
    root = await create_card(db, card_type="Organization", name="Manager")
    child = await create_card(
        db, card_type="Organization", name="Report position", parent_id=root.id
    )
    root.organization_cone_state = child.organization_cone_state = "connected"
    target = await create_card(db, card_type="Application", name="Target")
    db.add_all(
        [
            Stakeholder(card_id=root.id, user_id=manager.id, role="position"),
            Stakeholder(card_id=child.id, user_id=report.id, role="position"),
            Stakeholder(card_id=target.id, user_id=report.id, role="editor"),
        ]
    )
    await db.flush()

    db.add(AppSettings(id="default", organization_visibility_cones=True))
    await db.flush()
    result = await PermissionService.get_effective_card_permissions(db, manager, target.id)
    assert result["effective"]["can_view"] is True
    assert result["effective"]["can_edit"] is True
    assert result["stakeholder_roles"] == []
    assert result["inherited_stakeholder_roles"] == [
        {"role_key": "editor", "source_kind": "generic"}
    ]

    role = await db.scalar(select(Role).where(Role.key == "provenance_member"))
    role.permissions = {"inventory.view": True}
    await db.flush()
    PermissionService.invalidate_role_cache("provenance_member")
    result = await PermissionService.get_effective_card_permissions(db, manager, target.id)
    assert result["inherited_stakeholder_roles"] == [
        {
            "role_key": "editor",
            "source_kind": "visible",
            "holder": {"id": report.id, "display_name": "Report"},
            "path": [
                {"id": root.id, "name": "Manager"},
                {"id": child.id, "name": "Report position"},
            ],
        }
    ]


async def _inherit(db, chart, key, permissions, name="Target"):
    """Give the report a role on a new card, which the manager then inherits."""
    from tests.conftest import create_stakeholder_role_def

    await create_stakeholder_role_def(
        db, card_type_key="Application", key=key, permissions=permissions
    )
    card = await create_card(db, name=name)
    db.add(Stakeholder(card_id=card.id, user_id=chart.report.id, role=key))
    await db.flush()
    return card


def _spy(monkeypatch, owner, name, calls, wrap=lambda f: f):
    """Record the calls ``get_effective_card_permissions`` itself makes to ``owner.name``."""
    real = getattr(owner, name)

    def spy(*args, **kwargs):
        if "get_effective_card_permissions" in sys._getframe(1).f_code.co_name:
            calls.append((name, args, kwargs))
        return real(*args, **kwargs)

    monkeypatch.setattr(owner, name, wrap(spy))


async def test_inherited_grants_come_from_the_requested_card_only(db, permission_chart):
    chart = permission_chart
    target = await _inherit(db, chart, "reader", {"card.view": True})
    await _inherit(db, chart, "editor", {"card.view": True, "card.edit": True}, name="Elsewhere")

    result = await PermissionService.get_effective_card_permissions(db, chart.manager, target.id)

    assert result["card_level"] == {"card.view": True}
    assert [role["role_key"] for role in result["inherited_stakeholder_roles"]] == ["reader"]


async def test_cones_on_with_nothing_inherited_lists_no_roles_and_does_no_lookup(
    db, permission_chart, monkeypatch
):
    chart = permission_chart
    target = await create_card(db, name="Target")
    calls: list = []
    _spy(monkeypatch, card_read_scope, "is_card_readable", calls)

    result = await PermissionService.get_effective_card_permissions(db, chart.manager, target.id)

    assert result["inherited_stakeholder_roles"] == []
    assert result["card_level"] == {}
    assert calls == []


async def test_inherited_view_grant_does_not_wait_for_the_readability_answer(
    db, permission_chart, monkeypatch
):
    chart = permission_chart
    target = await _inherit(
        db, chart, "editor", {"card.view": True, "card.edit": True, "card.delete": False}
    )

    async def unreadable(*_args, **_kwargs):
        return False

    monkeypatch.setattr(card_read_scope, "is_card_readable", unreadable)
    result = await PermissionService.get_effective_card_permissions(db, chart.manager, target.id)

    assert result["card_level"] == {"card.view": True}


async def test_inherited_grants_are_resolved_in_inventory_scope(db, permission_chart, monkeypatch):
    chart = permission_chart
    target = await _inherit(db, chart, "editor", {"card.view": True, "card.edit": True})
    calls: list = []
    _spy(monkeypatch, card_read_scope, "is_card_readable", calls)
    _spy(monkeypatch, CardReadScope, "load", calls, wrap=staticmethod)
    _spy(monkeypatch, CardReadScope, "readable_card_ids", calls)

    result = await PermissionService.get_effective_card_permissions(db, chart.manager, target.id)

    assert result["card_level"] == {"card.view": True, "card.edit": True}
    assert [(name, kwargs) for name, _, kwargs in calls] == [
        ("is_card_readable", {"mode": "inventory", "type_key": "Application"}),
        ("load", {"include_subtype_denials": True}),
        ("readable_card_ids", {"mode": "inventory"}),
    ]
    readable, load, path = (args for _, args, _ in calls)
    assert readable == (db, chart.manager, target.id)
    assert load == (db, chart.manager)
    assert path[1:] == (db, {chart.root.id, chart.child.id})
