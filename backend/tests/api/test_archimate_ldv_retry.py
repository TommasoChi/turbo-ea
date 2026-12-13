"""Verify LDV receipts across independent PostgreSQL transactions."""

import asyncio

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, event, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.app_settings import AppSettings
from app.models.archimate_ldv_submission import ArchimateLdvSubmission
from app.models.archimate_viewpoint import ArchimateViewpoint, ArchimateViewpointObject
from app.models.card import Card
from app.models.card_type import CardType
from app.models.diagram import Diagram
from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
from app.models.event import Event
from app.models.mutation_batch import MutationBatch
from app.models.role import Role
from app.models.user import User
from app.schemas.archimate_ldv import LdvDiagramCreate
from app.services.archimate import ldv_creation
from tests.archimate_ldv_support import setup_ldv_snapshot
from tests.conftest import auth_headers, create_role, create_user


async def test_two_transactions_share_one_snapshot_and_deleted_result_stays_deleted(test_engine):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with sessions() as setup:
        actor, card, data = await setup_ldv_snapshot(setup)
        body = LdvDiagramCreate.model_validate(data)
        await setup.commit()
    document = ldv_creation.prepare_ldv_document(body)

    try:
        async with sessions() as first, sessions() as second:
            original = await ldv_creation.create_ldv_diagram(first, actor, body, document)
            inserting = asyncio.Event()
            connection = await second.connection()

            @event.listens_for(connection.sync_connection, "before_cursor_execute")
            def observe_retry(_conn, _cursor, statement, _params, _context, _many):
                if statement.lower().startswith("insert into archimate_ldv_submissions"):
                    inserting.set()

            async with asyncio.TaskGroup() as tasks:
                retry = tasks.create_task(
                    ldv_creation.create_ldv_diagram(second, actor, body, document)
                )
                await asyncio.wait_for(inserting.wait(), timeout=10)
                await first.commit()
            assert retry.result().id == original.id
            await second.commit()

        async with sessions.begin() as verify:
            rows = await verify.scalars(select(Diagram.id).where(Diagram.created_by == actor.id))
            assert rows.all() == [original.id]
            receipts = await verify.scalars(
                select(ArchimateLdvSubmission.diagram_id).where(
                    ArchimateLdvSubmission.actor_id == actor.id
                )
            )
            assert receipts.all() == [original.id]
            await verify.execute(delete(Diagram).where(Diagram.id == original.id))
        async with sessions() as replay:
            with pytest.raises(HTTPException) as unavailable:
                await ldv_creation.create_ldv_diagram(replay, actor, body, document)
            assert unavailable.value.status_code == 404
            assert (
                await replay.scalar(select(Diagram.id).where(Diagram.created_by == actor.id))
                is None
            )
    finally:
        async with sessions.begin() as cleanup:
            for model, predicate in [
                (Event, Event.user_id == actor.id),
                (MutationBatch, MutationBatch.actor_user_id == actor.id),
                (Diagram, Diagram.created_by == actor.id),
                (User, User.id == actor.id),
                (Card, Card.id == card.id),
                (
                    EnterpriseObjectCardMapping,
                    EnterpriseObjectCardMapping.card_type_key == card.type,
                ),
                (
                    ArchimateViewpointObject,
                    ArchimateViewpointObject.viewpoint_key == body.viewpoint_key,
                ),
                (ArchimateViewpoint, ArchimateViewpoint.key == body.viewpoint_key),
                (EnterpriseObject, EnterpriseObject.key == "ApplicationComponent"),
                (CardType, CardType.key == card.type),
                (Role, Role.key == actor.role),
                (AppSettings, AppSettings.id == "default"),
            ]:
                await cleanup.execute(delete(model).where(predicate))


async def test_failed_write_rolls_back_diagram_links_and_receipt(db, monkeypatch):
    actor, _, data = await setup_ldv_snapshot(db)
    body = LdvDiagramCreate.model_validate(data)
    document = ldv_creation.prepare_ldv_document(body)

    async def fail_event(*_args):
        raise RuntimeError("event persistence failed")

    with monkeypatch.context() as patch:
        patch.setattr(ldv_creation, "publish_diagram_created", fail_event)
        with pytest.raises(RuntimeError, match="event persistence failed"):
            await ldv_creation.create_ldv_diagram(db, actor, body, document)

    assert await db.scalar(select(ArchimateLdvSubmission.id)) is None
    assert await db.scalar(select(Diagram.id)) is None
    result = await ldv_creation.create_ldv_diagram(db, actor, body, document)
    assert await db.scalar(select(ArchimateLdvSubmission.diagram_id)) == result.id


async def test_replay_preserves_model_after_mapping_change_and_scopes_reader_links(client, db):
    actor, card, data = await setup_ldv_snapshot(db)
    path = "/api/v1/archimate/dependency-view/diagrams"
    created = await client.post(path, headers=auth_headers(actor), json=data)
    assert created.status_code == 201
    diagram_path = f"/api/v1/diagrams/{created.json()['id']}"
    original = await client.get(diagram_path, headers=auth_headers(actor))
    assert original.status_code == 200
    assert original.json()["card_ids"] == [str(card.id)]

    await db.execute(delete(EnterpriseObjectCardMapping))
    await create_role(
        db, key="archimate_reader", permissions={"archimatediagrams.application.view": True}
    )
    reader = await create_user(db, role="archimate_reader")
    card_type = await db.scalar(select(CardType).where(CardType.key == card.type))
    card_type.role_permissions = {"archimate_reader": {"inventory.view": False}}
    await db.flush()
    from app.services.permission_service import PermissionService

    PermissionService.invalidate_type_permission_cache()
    retry = await client.post(path, headers=auth_headers(actor), json=data)
    assert retry.status_code == 201
    assert retry.json() == created.json()
    authorized_diagram = await client.get(diagram_path, headers=auth_headers(actor))
    assert authorized_diagram.status_code == 200
    assert authorized_diagram.json()["native_access"] == "full"
    assert authorized_diagram.json()["data"]["xml"] == original.json()["data"]["xml"]
    assert authorized_diagram.json()["card_ids"] == [str(card.id)]
    visible_diagram = await client.get(diagram_path, headers=auth_headers(reader))
    assert visible_diagram.status_code == 200
    assert visible_diagram.json() == {
        "id": created.json()["id"],
        "kind": "archimate",
        "viewpoint_key": data["viewpoint_key"],
        "name": "Restricted diagram",
        "native_access": "filtered",
        "filtered_view": {"nodes": [], "connections": []},
    }
    assert card.name not in visible_diagram.text
    assert str(card.id) not in visible_diagram.text
    assert data["name"] not in visible_diagram.text
    assert "xml" not in visible_diagram.text
