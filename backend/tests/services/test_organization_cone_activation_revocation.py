"""Committed activation changes reach a warm, independent reader immediately."""

from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.app_settings import AppSettings
from app.models.audit_log import AuditLogEntry
from app.models.card import Card
from app.models.card_type import CardType
from app.models.event import Event
from app.models.mutation_batch import MutationBatch
from app.models.role import Role
from app.models.stakeholder import Stakeholder
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.models.user import User
from app.schemas.organization_cone_settings import OrganizationConeSettingsUpdate
from app.services.card_read_scope import CardReadScope, require_card_readable
from app.services.card_write_service import WriteActor, update_card
from app.services.event_bus import request_batch_id
from app.services.organization_cone_settings import set_enabled
from app.services.permission_service import PermissionService
from tests.conftest import (
    create_card,
    create_card_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)


async def test_committed_switch_revokes_all_inherited_paths_without_clearing_reader_caches(
    test_engine, monkeypatch
):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    suffix = uuid4().hex[:10]
    role_key = "cone_switch_" + suffix
    app_type = "ConeSwitch" + suffix
    async with sessions() as setup:
        await create_role(setup, key=role_key, permissions={"inventory.view": True})
        admin = await create_user(setup, email=f"switch-admin-{suffix}@example.com")
        manager = await create_user(
            setup, email=f"switch-manager-{suffix}@example.com", role=role_key
        )
        report = await create_user(
            setup, email=f"switch-report-{suffix}@example.com", role=role_key
        )
        await create_card_type(setup, key="Organization", has_hierarchy=True)
        await create_card_type(
            setup, key=app_type, role_permissions={role_key: {"inventory.view": False}}
        )
        position = await create_stakeholder_role_def(
            setup, card_type_key="Organization", key="position", permissions={}
        )
        position.is_position_role = True
        await create_stakeholder_role_def(
            setup,
            card_type_key=app_type,
            key="editor",
            permissions={"card.view": True, "card.edit": True},
        )
        root = await create_card(setup, card_type="Organization", name="Manager position")
        child = await create_card(
            setup, card_type="Organization", name="Report position", parent_id=root.id
        )
        root.organization_cone_state = child.organization_cone_state = "connected"
        inherited = await create_card(setup, card_type=app_type, name="Inherited target")
        direct = await create_card(setup, card_type=app_type, name="Direct control")
        setup.add_all(
            [
                Stakeholder(card_id=root.id, user_id=manager.id, role="position"),
                Stakeholder(card_id=child.id, user_id=report.id, role="position"),
                Stakeholder(card_id=inherited.id, user_id=report.id, role="editor"),
                Stakeholder(card_id=direct.id, user_id=manager.id, role="editor"),
            ]
        )
        settings = AppSettings(
            id="default",
            general_settings={
                "organizationVisibilityCones": False,
                "ext.example.control": "preserved",
            },
        )
        setup.add(settings)
        probes = [
            Event(
                event_type="test.reference",
                user_id=admin.id,
                data={"peer_type": app_type, "peer_id": str(card.id)},
            )
            for card in (inherited, direct)
        ]
        setup.add_all(probes)
        await setup.commit()
        card_ids = [root.id, child.id, inherited.id, direct.id]
        user_ids = [admin.id, manager.id, report.id]
        probe_ids = [event.id for event in probes]

    batch_token = request_batch_id.set(None)
    async with sessions() as writer, sessions() as reader:
        try:
            actor = await reader.get(User, manager.id)
            writer_admin = await writer.get(User, admin.id)
            stale_settings = await reader.get(AppSettings, "default")
            assert await PermissionService.stakeholder_role_permissions(
                reader, app_type, "editor"
            ) == {"card.view": True, "card.edit": True}

            async def assert_paths(enabled):
                scope = await CardReadScope.load(reader, actor)
                expected = {direct.id, inherited.id} if enabled else {direct.id}
                visible = set(
                    (
                        await reader.scalars(
                            select(Card.id).where(
                                Card.id.in_([inherited.id, direct.id]),
                                *scope.where(Card, mode="module"),
                            )
                        )
                    ).all()
                )
                assert visible == expected
                ref_predicate = scope.ref_clause(
                    Event.data["peer_type"].astext, Event.data["peer_id"].astext, mode="module"
                )
                assert ref_predicate is not None
                refs = set(
                    (
                        await reader.scalars(
                            select(Event.id).where(Event.id.in_(probe_ids), ref_predicate)
                        )
                    ).all()
                )
                assert refs == ({*probe_ids} if enabled else {probe_ids[1]})
                python_scope = await scope.with_candidate_grants(
                    reader, (inherited.id, direct.id), mode="module"
                )
                for card, allowed in ((inherited, enabled), (direct, True)):
                    if allowed:
                        assert (
                            await require_card_readable(reader, actor, card.id, mode="module")
                            == app_type
                        )
                    else:
                        with pytest.raises(HTTPException) as exc:
                            await require_card_readable(reader, actor, card.id, mode="module")
                        assert exc.value.status_code == 404
                    assert (
                        python_scope.readable(card.id, app_type, subtype=None, mode="module")
                        is allowed
                    )
                    assert (
                        await PermissionService.check_permission(
                            reader, actor, "inventory.edit", card.id, "card.edit"
                        )
                        is allowed
                    )
                    effective = await PermissionService.get_effective_card_permissions(
                        reader, actor, card.id
                    )
                    assert effective["effective"]["can_view"] is allowed
                    assert effective["effective"]["can_edit"] is allowed

            await assert_paths(False)

            async def commit_switch(enabled):
                # Approval checks can refresh the reader's type overrides between switches.
                reader_caches = {
                    key: getattr(PermissionService, key)
                    for key in (
                        "_role_cache",
                        "_srd_cache",
                        "_type_perm_cache",
                        "_all_type_perm_cache",
                    )
                }
                assert role_key in reader_caches["_role_cache"]
                assert (app_type, "editor") in reader_caches["_srd_cache"]
                assert app_type in reader_caches["_type_perm_cache"]
                assert reader_caches["_all_type_perm_cache"] is not None
                with monkeypatch.context() as isolated_worker:
                    for key in reader_caches:
                        isolated_worker.setattr(
                            PermissionService, key, None if key == "_all_type_perm_cache" else {}
                        )
                    previous = await set_enabled(
                        writer,
                        writer_admin,
                        OrganizationConeSettingsUpdate(enabled=enabled, reviewed=True),
                    )
                    assert previous is (not enabled)
                    await writer.commit()
                assert all(
                    getattr(PermissionService, key) is cached
                    for key, cached in reader_caches.items()
                )

            await commit_switch(True)
            assert stale_settings.general_settings["organizationVisibilityCones"] is False
            await assert_paths(True)
            await PermissionService.require_permission(
                reader, actor, "inventory.edit", inherited.id, "card.edit"
            )
            target = await reader.get(Card, inherited.id)
            assert await update_card(
                reader,
                WriteActor.from_user(actor),
                target,
                {"description": "Written through the cone"},
                deferred_notifications=[],
            )
            await reader.commit()
            async with sessions() as verifier:
                event = (
                    await verifier.scalars(
                        select(Event).where(
                            Event.card_id == inherited.id, Event.event_type == "card.updated"
                        )
                    )
                ).one()
                assert event.user_id == manager.id
                assert event.data["changes"]["description"] == {
                    "old": None,
                    "new": "Written through the cone",
                }
                assert set(event.data) == {"id", "changes"}
                stored_target = await verifier.get(Card, inherited.id)
                assert stored_target.updated_by == manager.id
                assert stored_target.description == "Written through the cone"
            await commit_switch(False)
            await assert_paths(False)
            with pytest.raises(HTTPException) as exc:
                await PermissionService.require_permission(
                    reader, actor, "inventory.edit", inherited.id, "card.edit"
                )
            assert exc.value.status_code == 403
            async with sessions() as stale_writer:
                await stale_writer.execute(
                    update(AppSettings)
                    .where(AppSettings.id == "default")
                    .values(
                        general_settings={
                            "organizationVisibilityCones": True,
                            "ext.example.control": "preserved",
                        }
                    )
                )
                await stale_writer.commit()
            await assert_paths(False)
            async with sessions() as verifier:
                stored = await verifier.get(AppSettings, "default")
                assert stored.general_settings == {
                    "organizationVisibilityCones": True,
                    "ext.example.control": "preserved",
                }
        finally:
            request_batch_id.reset(batch_token)
            await reader.rollback()
            await writer.rollback()
            async with sessions() as cleanup:
                await cleanup.execute(delete(Event).where(Event.user_id.in_(user_ids)))
                await cleanup.execute(
                    delete(AuditLogEntry).where(AuditLogEntry.actor_user_id.in_(user_ids))
                )
                await cleanup.execute(
                    delete(MutationBatch).where(MutationBatch.actor_user_id.in_(user_ids))
                )
                await cleanup.execute(delete(Stakeholder).where(Stakeholder.card_id.in_(card_ids)))
                await cleanup.execute(delete(Card).where(Card.id == child.id))
                await cleanup.execute(
                    delete(Card).where(Card.id.in_([root.id, inherited.id, direct.id]))
                )
                await cleanup.execute(
                    delete(StakeholderRoleDefinition).where(
                        StakeholderRoleDefinition.card_type_key.in_(["Organization", app_type])
                    )
                )
                await cleanup.execute(
                    delete(CardType).where(CardType.key.in_(["Organization", app_type]))
                )
                await cleanup.execute(delete(User).where(User.id.in_(user_ids)))
                await cleanup.execute(delete(Role).where(Role.key == role_key))
                await cleanup.execute(delete(AppSettings).where(AppSettings.id == "default"))
                await cleanup.commit()
