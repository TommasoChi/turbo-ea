"""Native DELETE waits for the same real row lock used by Sync."""

import asyncio

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.requests import Request

from app.api.deps import get_current_user
from app.api.v1 import diagrams as controller
from app.models.card import Card
from app.models.card_type import CardType
from app.models.diagram import Diagram
from app.models.event import Event
from app.models.mutation_batch import MutationBatch
from app.models.role import Role
from app.models.user import User
from tests.api.test_diagrams_archimate_kind import AM, linked_xml
from tests.conftest import auth_headers, create_card, create_card_type, create_role, create_user


async def _verify_delete_result(sessions, diagram_id, restricted_after_wait):
    async with sessions() as verify:
        persisted = await verify.get(Diagram, diagram_id)
        events = list(
            await verify.scalars(select(Event).where(Event.event_type == "diagram.deleted"))
        )
        if restricted_after_wait:
            assert persisted is not None and persisted.name == "after lock holder"
            assert events == []
        else:
            assert persisted is None
            assert len(events) == 1 and events[0].data["name"] == "after lock holder"


@pytest.mark.parametrize("restricted_after_wait", [False, True])
async def test_native_delete_rechecks_after_real_diagram_lock_wait(
    test_engine, monkeypatch, restricted_after_wait
):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    role_key = "native_delete_lock_test"
    async with sessions() as setup:
        await create_role(
            setup, key=role_key, permissions={"archimatediagrams.business.manage": True}
        )
        actor = await create_user(setup, role=role_key)
        await create_card_type(
            setup,
            key="Private",
            role_permissions={role_key: {"inventory.view": False, "inventory.edit": False}},
        )
        hidden = await create_card(setup, card_type="Private")
        diagram = Diagram(name="before", kind="archimate", archimate_version="3.2", data=AM)
        setup.add(diagram)
        await setup.commit()
        diagram_id, actor_id, hidden_id = diagram.id, actor.id, hidden.id

    started = asyncio.Future()
    authorized = asyncio.Event()
    original_lock = controller.acquire_diagram_lock
    original_authorize = controller.authorize_snapshot

    async def observed_lock(session, identifier):
        if not started.done():
            started.set_result(await session.scalar(select(func.pg_backend_pid())))
        return await original_lock(session, identifier)

    async def observed_authorize(*args, **kwargs):
        authorized.set()
        return await original_authorize(*args, **kwargs)

    monkeypatch.setattr(controller, "acquire_diagram_lock", observed_lock)
    monkeypatch.setattr(controller, "authorize_snapshot", observed_authorize)
    task = None
    try:
        async with sessions() as holder, sessions() as contender, sessions() as observer:
            held = await holder.scalar(
                select(Diagram).where(Diagram.id == diagram_id).with_for_update()
            )
            held.name = "after lock holder"
            if restricted_after_wait:
                held.data = AM | {"xml": linked_xml(hidden_id)}
            await holder.flush()
            request = Request(
                {
                    "type": "http",
                    "method": "DELETE",
                    "path": "/native",
                    "headers": [
                        (key.lower().encode(), value.encode())
                        for key, value in auth_headers(actor).items()
                    ],
                }
            )
            current = await get_current_user(request, contender)
            task = asyncio.create_task(
                controller.delete_diagram(
                    request=request, diagram_id=str(diagram_id), db=contender, user=current
                )
            )
            pid = await asyncio.wait_for(started, timeout=10)

            async def waiting_on_postgres_lock():
                while not await observer.scalar(
                    select(func.cardinality(func.pg_blocking_pids(pid)))
                ):
                    if task.done():
                        await task
                        pytest.fail(
                            "DELETE completed before the existing diagram lock was released"
                        )
                    await asyncio.sleep(0)

            await asyncio.wait_for(waiting_on_postgres_lock(), timeout=10)
            assert not authorized.is_set(), "Native authorization must use the locked current row"
            assert not task.done()
            await holder.commit()
            if restricted_after_wait:
                with pytest.raises(HTTPException) as exc:
                    await asyncio.wait_for(task, timeout=10)
                assert exc.value.status_code == 404
                await contender.rollback()
            else:
                assert await asyncio.wait_for(task, timeout=10) is None

        await _verify_delete_result(sessions, diagram_id, restricted_after_wait)
    finally:
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        async with sessions() as cleanup:
            await cleanup.execute(delete(Event).where(Event.user_id == actor_id))
            await cleanup.execute(
                delete(MutationBatch).where(MutationBatch.actor_user_id == actor_id)
            )
            await cleanup.execute(delete(Diagram).where(Diagram.id == diagram_id))
            await cleanup.execute(delete(Card).where(Card.id == hidden_id))
            await cleanup.execute(delete(CardType).where(CardType.key == "Private"))
            await cleanup.execute(delete(User).where(User.id == actor_id))
            await cleanup.execute(delete(Role).where(Role.key == role_key))
            await cleanup.commit()
