"""Upgrade a populated workspace without rewriting its role customizations."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import delete, select

from app.models.stakeholder import Stakeholder
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.services.seed import seed_metamodel
from tests.conftest import create_card, create_card_type, create_stakeholder_role_def, create_user
from tests.services.test_seed import REQUIRED_ROLE_PAIRS


async def test_upgrade_exact_required_pairs_preserves_assignments_and_custom_roles(db):
    from app.core.permissions import OBSERVER_CARD_PERMISSIONS, TECH_APP_OWNER_CARD_PERMISSIONS

    path = (
        Path(__file__).resolve().parents[2] / "alembic/versions/206_required_stakeholder_roles.py"
    )
    assert path.exists(), "Required-role upgrade migration is missing"
    spec = importlib.util.spec_from_file_location("required_roles_206", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    assert migration.revision == "206"
    assert migration.down_revision == "205"
    await seed_metamodel(db)
    await create_card_type(db, key="CustomType", built_in=False)
    custom = await create_stakeholder_role_def(db, card_type_key="CustomType")
    owner = await db.scalar(
        select(StakeholderRoleDefinition).where(
            StakeholderRoleDefinition.card_type_key == "Application",
            StakeholderRoleDefinition.key == "responsible",
        )
    )
    owner.label = "Our accountable owner"
    owner.permissions = {"card.view": True, "card.edit": False}
    owner.is_archived = True
    card = await create_card(db)
    user = await create_user(db)
    assignment = Stakeholder(card_id=card.id, user_id=user.id, role="responsible")
    db.add(assignment)
    await db.flush()
    owner_id, custom_id, assignment_id = owner.id, custom.id, assignment.id
    await db.execute(
        delete(StakeholderRoleDefinition).where(
            StakeholderRoleDefinition.key.in_(
                ["businessSponsor", "technicalComponentOwner", "processDesign"]
            )
        )
    )
    connection = await db.connection()

    def upgrade(sync_connection):
        operations = Operations(MigrationContext.configure(sync_connection))
        operations.drop_column("stakeholder_role_definitions", "is_required")
        original = migration.op
        migration.op = operations
        try:
            migration.upgrade()
        finally:
            migration.op = original

    await connection.run_sync(upgrade)
    db.expire_all()
    roles = (await db.scalars(select(StakeholderRoleDefinition))).all()
    new_pairs = {
        ("Initiative", "businessSponsor"),
        ("ITComponent", "technicalComponentOwner"),
        ("BusinessProcess", "processDesign"),
    }
    assert {(r.card_type_key, r.key) for r in roles if r.is_required} == (
        REQUIRED_ROLE_PAIRS - new_pairs
    )
    assert not ({(r.card_type_key, r.key) for r in roles} & new_pairs)
    by_id = {r.id: r for r in roles}
    assert by_id[owner_id].label == "Our accountable owner"
    assert by_id[owner_id].permissions == {"card.view": True, "card.edit": False}
    assert by_id[owner_id].is_archived is True
    assert by_id[custom_id].is_required is False
    assignments = (await db.scalars(select(Stakeholder))).all()
    assert [(s.id, s.role) for s in assignments] == [(assignment_id, "responsible")]

    await seed_metamodel(db)
    roles = (await db.scalars(select(StakeholderRoleDefinition))).all()
    assert {(r.card_type_key, r.key) for r in roles if r.is_required} == REQUIRED_ROLE_PAIRS
    by_pair = {(r.card_type_key, r.key): r for r in roles}
    assert by_pair[("Initiative", "businessSponsor")].permissions == {
        **OBSERVER_CARD_PERMISSIONS,
        "card.view_costs": True,
    }
    for type_key, key, allowed in (
        ("Application", "technicalApplicationOwner", True),
        ("ITComponent", "technicalComponentOwner", True),
        ("BusinessProcess", "processDesign", False),
    ):
        assert by_pair[type_key, key].permissions == {
            **TECH_APP_OWNER_CARD_PERMISSIONS,
            "card.approval_status": allowed,
        }

    def downgrade_upgrade(sync_connection):
        original = migration.op
        migration.op = Operations(MigrationContext.configure(sync_connection))
        try:
            migration.downgrade()
            migration.upgrade()
        finally:
            migration.op = original

    await connection.run_sync(downgrade_upgrade)
    db.expire_all()
    roles = (await db.scalars(select(StakeholderRoleDefinition))).all()
    assert {(r.card_type_key, r.key) for r in roles if r.is_required} == REQUIRED_ROLE_PAIRS
