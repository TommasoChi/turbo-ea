"""Inherited grants expire at the authorization statement, even in an open transaction."""

from sqlalchemy import delete, func, select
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


async def test_expired_position_stops_granting_inside_an_open_reader_transaction(test_engine):
    sessions = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    async with sessions() as writer, sessions() as reader:
        writer.add(AppSettings(id="default", organization_visibility_cones=True))
        await create_role(writer, key="expiry_reader", permissions={})
        await create_card_type(writer, key="Organization")
        await create_card_type(writer, key="ExpiryTarget")
        manager = await create_user(writer, role="expiry_reader")
        report = await create_user(writer, role="expiry_reader")
        root = await create_card(writer, card_type="Organization", name="Root")
        child = await create_card(writer, card_type="Organization", name="Child", parent_id=root.id)
        root.organization_cone_state = child.organization_cone_state = "connected"
        target = await create_card(writer, card_type="ExpiryTarget", name="Inherited")
        direct = await create_card(writer, card_type="ExpiryTarget", name="Direct control")
        position = await create_stakeholder_role_def(
            writer, card_type_key="Organization", key="expiry_position", permissions={}
        )
        position.is_position_role = True
        editor = await create_stakeholder_role_def(
            writer,
            card_type_key="ExpiryTarget",
            key="expiry_editor",
            permissions={"card.view": True, "card.edit": True},
        )
        writer.add_all(
            [
                Stakeholder(card_id=root.id, user_id=manager.id, role=position.key),
                Stakeholder(card_id=child.id, user_id=report.id, role=position.key),
                Stakeholder(card_id=target.id, user_id=report.id, role=editor.key),
                Stakeholder(card_id=direct.id, user_id=manager.id, role=editor.key),
            ]
        )
        await writer.commit()
        card_ids = [root.id, child.id, target.id, direct.id]
        try:
            transaction_start = await reader.scalar(select(func.now()))
            for permission in ("card.view", "card.edit"):
                assert await PermissionService.has_card_permission(
                    reader, manager, target.id, permission
                )
                assert await PermissionService.has_card_permission(
                    reader, manager, direct.id, permission
                )

            # Use the database clock so the expiry falls strictly inside this reader transaction.
            report.access_expires_at = await writer.scalar(select(func.statement_timestamp()))
            await writer.commit()
            assert transaction_start < report.access_expires_at
            assert (
                await reader.scalar(select(func.statement_timestamp())) > report.access_expires_at
            )
            assert await reader.scalar(select(func.now())) == transaction_start

            for permission in ("card.view", "card.edit"):
                assert not await PermissionService.has_card_permission(
                    reader, manager, target.id, permission
                )
                assert await PermissionService.has_card_permission(
                    reader, manager, direct.id, permission
                )
        finally:
            await reader.rollback()
            await writer.execute(delete(Stakeholder).where(Stakeholder.card_id.in_(card_ids)))
            await writer.execute(delete(Card).where(Card.id == child.id))
            await writer.execute(delete(Card).where(Card.id.in_([root.id, target.id, direct.id])))
            await writer.execute(
                delete(StakeholderRoleDefinition).where(
                    StakeholderRoleDefinition.id.in_([position.id, editor.id])
                )
            )
            await writer.execute(
                delete(CardType).where(CardType.key.in_(["Organization", "ExpiryTarget"]))
            )
            await writer.execute(delete(User).where(User.id.in_([manager.id, report.id])))
            await writer.execute(delete(Role).where(Role.key == "expiry_reader"))
            await writer.execute(delete(AppSettings).where(AppSettings.id == "default"))
            await writer.commit()
            PermissionService.invalidate_srd_cache()
