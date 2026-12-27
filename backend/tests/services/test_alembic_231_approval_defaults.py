"""One-time normalization of historical seed templates without replacing local choices."""

import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import select

from app.models.role import Role
from app.models.stakeholder import Stakeholder
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.services.seed import seed_metamodel
from tests.conftest import create_card, create_user
from tests.services.legacy_approval_permissions import APP_PERMISSIONS_230


async def seed_historical_defaults(db):
    await seed_metamodel(db)
    for role in await db.scalars(select(Role).where(Role.key.in_(APP_PERMISSIONS_230))):
        role.permissions = dict(APP_PERMISSIONS_230[role.key])
    await db.flush()


async def upgrade(db):
    path = Path(__file__).parents[2] / "alembic/versions/231_approval_defaults.py"
    assert path.is_file()
    spec = importlib.util.spec_from_file_location("defaults_231", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (module.down_revision, module.revision) == ("230", "231")

    def run(conn):
        module.op = Operations(MigrationContext.configure(conn))
        module.upgrade()

    await (await db.connection()).run_sync(run)
    db.expire_all()


async def test_upgrade_scoped_grants_only_once(db):
    await seed_historical_defaults(db)
    roles = {r.key: r for r in await db.scalars(select(Role))}
    definitions = {r.key: r for r in await db.scalars(select(StakeholderRoleDefinition))}
    for key in ("member", "bpm_admin"):
        roles[key].permissions = {**roles[key].permissions, "inventory.approval_status": True}
    for key in ("technicalComponentOwner", "technicalApplicationOwner", "processOwner"):
        row = definitions[key]
        row.permissions = {**row.permissions, "card.approval_status": key == "processOwner"}
    tech = definitions["technicalComponentOwner"]
    tech.is_required = False
    viewer = roles["viewer"]
    viewer.is_system = False
    user = await create_user(db, role="viewer")
    card = await create_card(db, card_type="ITComponent")
    assignment = Stakeholder(user_id=user.id, card_id=card.id, role=tech.key)
    db.add(assignment)
    await db.flush()
    tech_id, viewer_id, assignment_id = tech.id, viewer.id, assignment.id
    await upgrade(db)
    assert (await db.get(Role, viewer_id)).is_system
    for role in await db.scalars(select(Role).where(Role.key.in_(["member", "bpm_admin"]))):
        assert role.permissions["inventory.approval_status"] is False
    tech = await db.get(StakeholderRoleDefinition, tech_id)
    assert tech.permissions["card.approval_status"] is True and not tech.is_required
    assert (await db.get(Stakeholder, assignment_id)).role == "technicalComponentOwner"
    definitions = {r.key: r for r in await db.scalars(select(StakeholderRoleDefinition))}
    assert definitions["technicalApplicationOwner"].permissions["card.approval_status"] is True
    assert definitions["processOwner"].permissions["card.approval_status"] is False
    assert definitions["processOwner"].permissions["card.bpm_approve"] is True
    assert definitions["processDesign"].permissions["card.approval_status"] is False
    tech.permissions = {**tech.permissions, "card.approval_status": False}
    await db.flush()
    await upgrade(db)
    await seed_metamodel(db)
    assert (await db.get(StakeholderRoleDefinition, tech_id)).permissions[
        "card.approval_status"
    ] is False


@pytest.mark.parametrize(
    ("automations", "factory"),
    [
        pytest.param({}, True, id="pre-automations"),
        pytest.param(
            {
                "automations.view": False,
                "automations.manage": False,
                "automations.grant_roles": False,
            },
            True,
            id="automations-226",
        ),
        pytest.param({"automations.view": False}, False, id="partial"),
        pytest.param(
            {
                "automations.view": False,
                "automations.manage": False,
                "automations.grant_roles": True,
            },
            False,
            id="custom-grant",
        ),
    ],
)
async def test_only_exact_factory_roles_lose_global_approval(db, automations, factory):
    await seed_historical_defaults(db)
    originals = {}
    for role in await db.scalars(select(Role).where(Role.key.in_(["member", "bpm_admin"]))):
        template = {k: v for k, v in role.permissions.items() if not k.startswith("automations.")}
        role.permissions = {**template, **automations, "inventory.approval_status": True}
        originals[role.id] = dict(role.permissions)
    assert len(originals) == 2
    await db.flush()
    await upgrade(db)
    for role_id, permissions in originals.items():
        assert (await db.get(Role, role_id)).permissions == {
            **permissions,
            "inventory.approval_status": not factory,
        }


async def test_local_approvals_archived_viewer_and_deliberate_default_survive(db, caplog):
    await seed_historical_defaults(db)
    roles = {r.key: r for r in await db.scalars(select(Role))}
    roles["viewer"].is_archived = True
    roles["viewer"].is_system = False
    roles["viewer"].is_default = False
    roles["member"].is_default = True
    roles["member"].permissions = {"inventory.approval_status": True, "boRelationship.view": False}
    roles["bpm_admin"].permissions = {"inventory.quality_seal": True, "custom": True}
    tech = await db.scalar(
        select(StakeholderRoleDefinition).filter_by(key="technicalApplicationOwner")
    )
    tech.permissions = {"card.approval_status": False}
    await db.flush()
    await upgrade(db)
    roles = {r.key: r for r in await db.scalars(select(Role))}
    assert roles["viewer"].is_system and roles["viewer"].is_archived
    assert not roles["viewer"].is_default and roles["member"].is_default
    assert roles["member"].permissions == {
        "inventory.approval_status": True,
        "boRelationship.view": False,
    }
    assert roles["bpm_admin"].permissions == {"inventory.quality_seal": True, "custom": True}
    assert (
        await db.scalar(
            select(StakeholderRoleDefinition).filter_by(key="technicalApplicationOwner")
        )
    ).permissions == {"card.approval_status": False}
    assert "member" in caplog.text and "bpm_admin" in caplog.text


async def test_normalizes_historical_grants_and_keeps_nonfactory_member_default(db, caplog):
    await seed_historical_defaults(db)
    roles = {r.key: r for r in await db.scalars(select(Role))}
    roles["viewer"].is_default = False
    member = roles["member"]
    member.is_default = True
    member.label = "Chosen"
    old = {**member.permissions, "inventory.quality_seal": True}
    del old["inventory.approval_status"]
    member.permissions = old
    await db.flush()
    await upgrade(db)
    roles = {r.key: r for r in await db.scalars(select(Role))}
    assert roles["member"].is_default and not roles["viewer"].is_default
    assert roles["member"].permissions["inventory.approval_status"] is False
    assert "inventory.quality_seal" not in roles["member"].permissions
    assert "member" in caplog.text


@pytest.mark.parametrize(
    "permissions", [{"*": True}, {"*": "yes"}, ["inventory.view"], None, {"admin.users": "false"}]
)
async def test_factory_member_does_not_promote_unsafe_viewer(db, caplog, permissions):
    await seed_historical_defaults(db)
    roles = {r.key: r for r in await db.scalars(select(Role))}
    member, viewer = roles["member"], roles["viewer"]
    viewer.is_default = False
    viewer.permissions = permissions
    member.is_default = True
    member.permissions = {**member.permissions, "inventory.approval_status": True}
    member.updated_at = member.created_at
    await db.flush()
    member_id, viewer_id = member.id, viewer.id
    await upgrade(db)
    assert not (await db.get(Role, member_id)).is_default
    viewer = await db.get(Role, viewer_id)
    assert not viewer.is_default
    assert viewer.permissions == permissions
    assert "administrator" in caplog.text.lower()
