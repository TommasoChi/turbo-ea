"""Native extension gateways revalidate committed authority after slow work."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.base import Base
from app.models.diagram import Diagram
from app.models.diagram_group import DiagramGroup
from app.models.role import Role
from app.models.user import User
from app.services.event_bus import request_impersonation
from app.services.extensions import bridges
from app.services.extensions.bridges import build_request_context
from tests.api.test_diagrams_archimate_kind import AM
from tests.conftest import create_role, create_user


@pytest.fixture
async def native_gateway(test_engine):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with sessions() as db:
        await create_role(
            db,
            key="native_actor",
            permissions={
                "diagrams.manage": True,
                "archimatediagrams.business.view": True,
                "archimatediagrams.business.manage": True,
            },
        )
        await create_role(db, key="revoked", permissions={})
        await create_role(db, key="admin", permissions={"*": True})
        actor = await create_user(db, role="native_actor")
        diagram = Diagram(name="Original", kind="archimate", archimate_version="3.2", data=AM)
        db.add(diagram)
        await db.commit()
        env = dict(sessions=sessions, actor_id=actor.id, diagram_id=diagram.id)
    try:
        yield env
    finally:
        async with sessions() as db:
            for model_table in reversed(Base.metadata.sorted_tables):
                await db.execute(delete(model_table))
            await db.commit()


async def revoke_native_actor(db, actor_id, revocation):
    actor = await db.get(User, actor_id)
    if revocation == "role":
        actor.role = "revoked"
    elif revocation == "inactive":
        actor.is_active = False
    elif revocation == "expired":
        actor.access_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    else:
        role = await db.scalar(select(Role).where(Role.key == "native_actor"))
        role.permissions = (
            {"archimatediagrams.business.manage": True, "archimatediagrams.business.view": True}
            if revocation.endswith("generic")
            else {"diagrams.manage": True}
        )
    await db.commit()


@pytest.mark.parametrize("operation", ["rename", "delete"])
@pytest.mark.parametrize(
    "revocation",
    [
        "role",
        "inactive",
        "expired",
        "generic",
        "native",
        "impersonated_generic",
        "impersonated_native",
    ],
)
async def test_native_gateway_rechecks_committed_authority_after_lock_wait(
    native_gateway, monkeypatch, operation, revocation
):
    env = native_gateway
    if revocation.startswith("impersonated"):
        async with env["sessions"]() as setup:
            (await setup.get(User, env["actor_id"])).role = "admin"
            await setup.commit()
    started = asyncio.Future()
    original = bridges.acquire_diagram_lock

    async def observed_lock(db, identifier):
        if not started.done():
            started.set_result(await db.scalar(select(func.pg_backend_pid())))
        return await original(db, identifier)

    monkeypatch.setattr(bridges, "acquire_diagram_lock", observed_lock)
    token = request_impersonation.set(
        (str(env["actor_id"]), "native_actor") if revocation.startswith("impersonated") else None
    )
    task = None
    try:
        async with (
            env["sessions"]() as holder,
            env["sessions"]() as contender,
            env["sessions"]() as observer,
        ):
            await holder.scalar(
                select(Diagram).where(Diagram.id == env["diagram_id"]).with_for_update()
            )
            actor = await contender.get(User, env["actor_id"])
            gateway = build_request_context("technology-what-if", contender, actor).diagrams
            pending_group = DiagramGroup(name="Caller pending work")
            contender.add(pending_group)
            await contender.flush()
            pending = (
                gateway.rename_diagram(env["diagram_id"], "Unauthorized")
                if operation == "rename"
                else gateway.delete_diagram(env["diagram_id"])
            )
            task = asyncio.create_task(pending)
            pid = await asyncio.wait_for(started, timeout=10)

            async def waiting():
                while not await observer.scalar(
                    select(func.cardinality(func.pg_blocking_pids(pid)))
                ):
                    if task.done():
                        await task
                        pytest.fail("Native gateway completed before the row lock was released")
                    await asyncio.sleep(0)

            await asyncio.wait_for(waiting(), timeout=10)
            await revoke_native_actor(holder, env["actor_id"], revocation)
            with pytest.raises(HTTPException) as exc:
                await asyncio.wait_for(task, timeout=10)
            assert exc.value.status_code == (401 if revocation in {"inactive", "expired"} else 403)
            assert contender.in_transaction()
            assert (
                await contender.get(DiagramGroup, pending_group.id)
            ).name == "Caller pending work"
            assert await observer.get(DiagramGroup, pending_group.id) is None
            await contender.rollback()
        async with env["sessions"]() as verify:
            assert (await verify.get(Diagram, env["diagram_id"])).name == "Original"
    finally:
        request_impersonation.reset(token)
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize("revocation", ["role", "inactive", "expired", "generic", "native"])
async def test_native_gateway_read_rechecks_committed_authority_after_parse(
    native_gateway, monkeypatch, revocation
):
    env = native_gateway
    original = bridges.run_in_threadpool

    async def parsed_then_revoke(function, *args, **kwargs):
        result = await original(function, *args, **kwargs)
        async with env["sessions"]() as writer:
            await revoke_native_actor(writer, env["actor_id"], revocation)
        return result

    monkeypatch.setattr(bridges, "run_in_threadpool", parsed_then_revoke)
    async with env["sessions"]() as db:
        actor = await db.get(User, env["actor_id"])
        gateway = build_request_context("technology-what-if", db, actor).diagrams
        with pytest.raises(HTTPException) as exc:
            await gateway.get_diagram(env["diagram_id"])
        assert exc.value.status_code == (401 if revocation in {"inactive", "expired"} else 403)
