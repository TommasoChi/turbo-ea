"""Inherited authorization observes activation in the same statement as its grants."""

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.app_settings import AppSettings
from app.models.card import Card
from app.models.card_type import CardType
from app.models.role import Role
from app.models.stakeholder import Stakeholder
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.models.user import User
from app.services.permission_service import PermissionService
from tests.conftest import (
    create_card,
    create_card_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)


async def test_disable_committed_before_inherited_statement_denies_grant(test_engine, monkeypatch):
    sessions = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    async with sessions() as writer, sessions() as reader:
        settings = AppSettings(
            id="default",
            general_settings={"organizationVisibilityCones": True},
            organization_visibility_cones=True,
        )
        writer.add(settings)
        await create_role(writer, key="snapshot_reader", permissions={})
        await create_card_type(writer, key="Organization")
        await create_card_type(writer, key="SnapshotTarget")
        manager = await create_user(writer, role="snapshot_reader")
        report = await create_user(writer, role="snapshot_reader")
        root = await create_card(writer, card_type="Organization", name="Root")
        child = await create_card(writer, card_type="Organization", name="Child", parent_id=root.id)
        target = await create_card(writer, card_type="SnapshotTarget")
        root.organization_cone_state = child.organization_cone_state = "connected"
        position = await create_stakeholder_role_def(
            writer, card_type_key="Organization", key="snapshot_position", permissions={}
        )
        position.is_position_role = True
        grant = await create_stakeholder_role_def(
            writer,
            card_type_key="SnapshotTarget",
            key="snapshot_viewer",
            permissions={"card.view": True},
        )
        writer.add_all(
            [
                Stakeholder(card_id=root.id, user_id=manager.id, role=position.key),
                Stakeholder(card_id=child.id, user_id=report.id, role=position.key),
                Stakeholder(card_id=target.id, user_id=report.id, role=grant.key),
            ]
        )
        await writer.commit()
        switched = False
        execute = reader.execute

        async def disable_before_grants(statement, *args, **kwargs):
            nonlocal switched
            if {"permissions", "holder_id", "path"} <= set(statement.selected_columns.keys()):
                settings.general_settings = {"organizationVisibilityCones": False}
                settings.organization_visibility_cones = False
                await writer.commit()
                switched = True
            return await execute(statement, *args, **kwargs)

        try:
            assert await PermissionService.has_card_permission(
                reader, manager, target.id, "card.view"
            )
            monkeypatch.setattr(reader, "execute", disable_before_grants)
            assert not await PermissionService.has_card_permission(
                reader, manager, target.id, "card.view"
            )
            assert switched
        finally:
            await reader.rollback()
            await writer.execute(
                delete(Stakeholder).where(Stakeholder.card_id.in_([root.id, child.id, target.id]))
            )
            await writer.execute(delete(Card).where(Card.id == child.id))
            await writer.execute(delete(Card).where(Card.id.in_([root.id, target.id])))
            await writer.execute(
                delete(StakeholderRoleDefinition).where(
                    StakeholderRoleDefinition.id.in_([position.id, grant.id])
                )
            )
            await writer.execute(
                delete(CardType).where(CardType.key.in_(["Organization", "SnapshotTarget"]))
            )
            await writer.execute(delete(User).where(User.id.in_([manager.id, report.id])))
            await writer.execute(delete(Role).where(Role.key == "snapshot_reader"))
            await writer.execute(delete(AppSettings).where(AppSettings.id == "default"))
            await writer.commit()
            PermissionService.invalidate_srd_cache()
