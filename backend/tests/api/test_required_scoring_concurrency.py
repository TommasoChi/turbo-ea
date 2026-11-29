"""Restores and Cards-only imports serialize with committed metamodel edits."""

import asyncio
import uuid

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.v1 import cards, stakeholder_roles
from app.models.audit_log import AuditLogEntry
from app.models.card import Card
from app.models.card_type import CardType
from app.models.event import Event
from app.models.mutation_batch import MutationBatch
from app.models.role import Role
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.models.user import User
from app.schemas.card import CardBulkRestoreRequest, CardRestoreRequest
from app.schemas.stakeholder_role import StakeholderRoleUpdate
from app.services.data_quality import calc_data_quality
from app.services.workspace_io import schema
from app.services.workspace_io.applier import apply_selected
from app.services.workspace_io.bundle import WorkspaceBundle
from tests.conftest import (
    create_card,
    create_card_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)


@pytest.fixture
async def activation_env(test_engine, operation):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    suffix = uuid.uuid4().hex[:10]
    type_keys = {"primary": "RestorePrimary" + suffix, "passenger": "RestorePassenger" + suffix}
    async with sessions() as setup:
        created_admin = await setup.scalar(select(Role.id).where(Role.key == "admin")) is None
        if created_admin:
            await create_role(setup)
        actor = await create_user(setup, role="admin")
        actor_id = actor.id
        card_ids = {}
        for name, key in type_keys.items():
            await create_card_type(
                setup,
                key=key,
                fields_schema=[{"section": "Details", "fields": [{"key": "a", "weight": 4}]}],
                section_config={
                    "__dataQuality": {
                        "description": 0,
                        "lifecycle": 0,
                        "relations": 0,
                        "tags": 0,
                        "stakeholders": 1,
                    }
                },
            )
            await create_stakeholder_role_def(setup, card_type_key=key, counts_for_quality=False)
            if operation != "cards_import":
                card = await create_card(
                    setup,
                    card_type=key,
                    name=name,
                    status="ARCHIVED",
                    attributes={"a": "filled"},
                    data_quality=100.0,
                )
                card_ids[name] = card.id
        await setup.commit()

    try:
        yield sessions, actor_id, type_keys, card_ids
    finally:
        async with sessions() as cleanup:
            await cleanup.execute(delete(Event).where(Event.user_id == actor_id))
            await cleanup.execute(
                delete(AuditLogEntry).where(AuditLogEntry.actor_user_id == actor_id)
            )
            await cleanup.execute(
                delete(MutationBatch).where(MutationBatch.actor_user_id == actor_id)
            )
            await cleanup.execute(delete(Card).where(Card.type.in_(type_keys.values())))
            await cleanup.execute(delete(User).where(User.id == actor_id))
            await cleanup.execute(
                delete(StakeholderRoleDefinition).where(
                    StakeholderRoleDefinition.card_type_key.in_(type_keys.values())
                )
            )
            await cleanup.execute(delete(CardType).where(CardType.key.in_(type_keys.values())))
            if created_admin:
                await cleanup.execute(delete(Role).where(Role.key == "admin"))
            await cleanup.commit()


async def activate_cards(db, actor, operation, type_keys, card_ids):
    if operation == "single_restore":
        return await cards.restore_card(
            str(card_ids["primary"]),
            CardRestoreRequest(also_restore_card_ids=[str(card_ids["passenger"])]),
            db=db,
            user=actor,
        )
    elif operation == "bulk_restore":
        return await cards.bulk_restore_cards(
            CardBulkRestoreRequest(card_ids=[str(card_ids["primary"]), str(card_ids["passenger"])]),
            db=db,
            user=actor,
        )
    else:
        incoming = WorkspaceBundle(
            manifest={},
            sheets={
                schema.SHEET_CARDS: [
                    {
                        "type": type_keys["primary"],
                        "name": "Imported during role edit",
                        "attributes": {"a": "filled"},
                        "status": "ACTIVE",
                    }
                ]
            },
        )
        return await apply_selected(db, incoming, actor, sheets={schema.SHEET_CARDS}, dry_run=False)


@pytest.mark.parametrize(
    ("operation", "edited_card"),
    [
        ("single_restore", "primary"),
        ("single_restore", "passenger"),
        ("bulk_restore", "primary"),
        ("bulk_restore", "passenger"),
        ("cards_import", "primary"),
    ],
)
async def test_required_role_edit_serializes_with_card_activation(
    activation_env, monkeypatch, operation, edited_card
):
    sessions, actor_id, type_keys, card_ids = activation_env
    edited, release_edit = asyncio.Event(), asyncio.Event()
    real_rescore = stakeholder_roles.rescore_card_type

    async def rescore_then_pause(db, type_key):
        result = await real_rescore(db, type_key)
        if db is editing:
            # The role edit and ACTIVE-card snapshot are still uncommitted.
            edited.set()
            await release_edit.wait()
        return result

    monkeypatch.setattr(stakeholder_roles, "rescore_card_type", rescore_then_pause)
    async with sessions() as editing, sessions() as writing, sessions() as observer:
        editor = await editing.get(User, actor_id)
        writer = await writing.get(User, actor_id)
        editor_pid = await editing.scalar(select(func.pg_backend_pid()))
        writer_pid = await writing.scalar(select(func.pg_backend_pid()))
        edit_task = asyncio.create_task(
            stakeholder_roles.update_stakeholder_role(
                type_keys[edited_card],
                "responsible",
                StakeholderRoleUpdate(is_required=True),
                db=editing,
                user=editor,
            )
        )
        write_task = None
        try:
            await asyncio.wait_for(edited.wait(), timeout=10)
            write_task = asyncio.create_task(
                activate_cards(writing, writer, operation, type_keys, card_ids)
            )

            async def wait_for_write_outcome():
                while not write_task.done():
                    blockers = await observer.scalar(select(func.pg_blocking_pids(writer_pid)))
                    if editor_pid in blockers:
                        return True
                    await asyncio.sleep(0.01)
                return False

            blocked = await asyncio.wait_for(wait_for_write_outcome(), timeout=10)
            release_edit.set()
            edited_role, written = await asyncio.wait_for(
                asyncio.gather(edit_task, write_task), timeout=10
            )
            assert edited_role["is_required"] is True
            if operation == "cards_import":
                assert written.total_failed == 0
                assert (
                    next(s for s in written.sections if s.sheet == schema.SHEET_CARDS).created == 1
                )
        finally:
            release_edit.set()
            tasks = [edit_task] + ([write_task] if write_task is not None else [])
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async with sessions() as reader:
        active_cards = list(
            await reader.scalars(select(Card).where(Card.type.in_(type_keys.values())))
        )
        assert len(active_cards) == (1 if operation == "cards_import" else 2)
        for card in active_cards:
            expected = 80.0 if card.type == type_keys[edited_card] else 100.0
            assert card.status == "ACTIVE"
            assert await calc_data_quality(reader, card) == expected
            assert card.data_quality == expected
    assert blocked, "Card activation did not wait for the scoring-configuration transaction"
