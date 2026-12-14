"""Committed account/session revocation wins over in-flight native operations."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.requests import Request

from app.api.deps import get_current_user
from app.api.v1 import diagrams
from app.core.security import create_access_token
from app.models.archimate_viewpoint import ArchimateViewpoint
from app.models.base import Base
from app.models.diagram import Diagram
from app.models.mcp_session import McpSession
from app.models.user import User
from app.schemas.diagrams import DiagramUpdate
from app.services.archimate import filtered_view
from tests.api.test_diagrams_archimate_kind import AM
from tests.conftest import create_role, create_user


@pytest.mark.parametrize("operation", ["create", "update"])
async def test_native_dry_run_returns_xml_card_references(committed_native, operation):
    from tests.api.test_diagrams_archimate_kind import linked_xml
    from tests.conftest import create_card, create_card_type

    env = committed_native
    async with env["sessions"]() as setup:
        await create_card_type(setup)
        card = await create_card(setup)
        card_id = card.id
        await setup.commit()
    data = AM | {"xml": linked_xml(card_id)}
    async with env["sessions"]() as db:
        user = await get_current_user(env["request"], db)
        if operation == "create":
            body = diagrams.DiagramCreate(
                name="Dry run", kind="archimate", viewpoint_key="native", data=data, dry_run=True
            )
            result = await diagrams.create_diagram(
                request=env["request"], body=body, db=db, user=user
            )
        else:
            result = await diagrams.update_diagram(
                request=env["request"],
                diagram_id=str(env["diagram_id"]),
                body=DiagramUpdate(data=data, dry_run=True),
                db=db,
                user=user,
            )
        assert result["card_refs"] == result["card_ids"] == [str(card_id)]
        assert result["dry_run"] is True
        await db.rollback()
    async with env["sessions"]() as verify:
        assert (await verify.get(Diagram, env["diagram_id"])).data == AM
        assert await verify.scalar(select(Diagram.id).where(Diagram.name == "Dry run")) is None


@pytest.fixture
async def committed_native(test_engine):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with sessions() as db:
        await create_role(db, key="admin", permissions={"*": True})
        await create_role(db, key="revoked", permissions={})
        actor = await create_user(db, role="admin")
        other = await create_user(db, role="admin")
        diagram = Diagram(name="original", kind="archimate", archimate_version="3.2", data=AM)
        db.add(ArchimateViewpoint(key="native", name="Native", layer="business"))
        connection = McpSession(
            user_id=actor.id,
            client_name="test",
            scope="read write",
            idle_expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        db.add_all([diagram, connection])
        await db.commit()
        token = create_access_token(actor.id, role="admin", mcp_session_id=connection.id)
        request = Request(
            {
                "type": "http",
                "method": "POST",
                "path": "/native",
                "headers": [(b"authorization", f"Bearer {token}".encode())],
            }
        )
        env = dict(
            sessions=sessions,
            actor_id=actor.id,
            other_id=other.id,
            diagram_id=diagram.id,
            connection_id=connection.id,
            request=request,
        )
    try:
        yield env
    finally:
        async with sessions() as db:
            for model_table in reversed(Base.metadata.sorted_tables):
                await db.execute(delete(model_table))
            await db.commit()


@pytest.mark.parametrize("operation", ["detail", "list", "create", "update", "delete"])
@pytest.mark.parametrize("revocation", ["role", "inactive", "mcp", "identity"])
async def test_native_operation_reauthenticates_after_parse(
    committed_native, monkeypatch, operation, revocation
):
    env = committed_native
    module = filtered_view if operation in {"detail", "list"} else diagrams
    original = module.run_in_threadpool
    changed = False

    async def parsed_then_revoke(function, *args, **kwargs):
        nonlocal changed
        result = await original(function, *args, **kwargs)
        if not changed:
            changed = True
            async with env["sessions"]() as writer:
                actor = await writer.get(User, env["actor_id"])
                if revocation == "role":
                    actor.role = "revoked"
                elif revocation == "inactive":
                    actor.is_active = False
                elif revocation == "mcp":
                    connection = await writer.get(McpSession, env["connection_id"])
                    connection.revoked_at = datetime.now(UTC)
                else:
                    token = create_access_token(env["other_id"], role="admin")
                    env["request"].scope["headers"] = [
                        (b"authorization", f"Bearer {token}".encode())
                    ]
                    env["request"].__dict__.pop("_headers", None)
                await writer.commit()
        return result

    monkeypatch.setattr(module, "run_in_threadpool", parsed_then_revoke)
    async with env["sessions"]() as db:
        user = await get_current_user(env["request"], db)
        common = dict(db=db, user=user, request=env["request"])
        with pytest.raises(HTTPException) as exc:
            if operation == "detail":
                await diagrams.get_diagram(diagram_id=str(env["diagram_id"]), **common)
            elif operation == "list":
                await diagrams.list_diagrams(kind="archimate", **common)
            elif operation == "create":
                await diagrams.create_diagram(
                    body=diagrams.DiagramCreate(
                        name="unauthorized", kind="archimate", data=AM, viewpoint_key="native"
                    ),
                    **common,
                )
            elif operation == "update":
                await diagrams.update_diagram(
                    diagram_id=str(env["diagram_id"]),
                    body=DiagramUpdate(name="unauthorized"),
                    **common,
                )
            else:
                await diagrams.delete_diagram(diagram_id=str(env["diagram_id"]), **common)
        assert changed, "The request must reach XML preparation before authority is revoked"
        assert exc.value.status_code == (403 if revocation == "role" else 401)
        await db.rollback()
    async with env["sessions"]() as verify:
        assert (await verify.get(Diagram, env["diagram_id"])).name == "original"
        assert await verify.scalar(select(Diagram.id).where(Diagram.name == "unauthorized")) is None


@pytest.mark.parametrize("when", ["before_read", "after_parse"])
async def test_mixed_gallery_rechecks_committed_grant_revocation_with_a_warm_reader_cache(
    committed_native, monkeypatch, when
):
    from app.models.role import Role
    from app.services.permission_service import PermissionService

    env = committed_native
    reader_cache = {}
    monkeypatch.setattr(PermissionService, "_role_cache", reader_cache)
    async with env["sessions"]() as setup:
        await create_role(
            setup,
            key="gallery",
            permissions={"diagrams.view": True, "archimatediagrams.business.view": True},
        )
        actor = await setup.get(User, env["actor_id"])
        actor.role = "gallery"
        native = await setup.get(Diagram, env["diagram_id"])
        if when == "before_read":
            native.kind = "drawio"
            native.archimate_version = None
        setup.add(Diagram(name="DrawIO sibling", kind="drawio", data={"xml": "<mxfile/>"}))
        await setup.commit()

    async def revoke():
        with monkeypatch.context() as writer_cache:
            writer_cache.setattr(PermissionService, "_role_cache", {})
            async with env["sessions"]() as writer:
                actor = await writer.get(User, env["actor_id"])
                assert actor.role == "gallery"
                role = await writer.scalar(select(Role).where(Role.key == "gallery"))
                role.permissions = role.permissions | {"diagrams.view": False}
                await writer.commit()
        assert reader_cache["gallery"][0]["permissions"]["diagrams.view"] is True

    original = filtered_view.run_in_threadpool
    parsed = False

    async def parsed_then_revoke(function, *args, **kwargs):
        nonlocal parsed
        result = await original(function, *args, **kwargs)
        parsed = True
        await revoke()
        return result

    async with env["sessions"]() as db:
        user = await get_current_user(env["request"], db)
        assert await PermissionService.has_app_permission(db, user, "diagrams.view")
        if when == "before_read":
            await revoke()
        else:
            kinds = set(await db.scalars(select(Diagram.kind)))
            assert kinds == {"archimate", "drawio"}
            monkeypatch.setattr(filtered_view, "run_in_threadpool", parsed_then_revoke)
        with pytest.raises(HTTPException) as exc:
            await diagrams.list_diagrams(request=env["request"], db=db, user=user, kind="all")
        assert exc.value.status_code == 403
        assert parsed == (when == "after_parse")
        await db.rollback()


@pytest.mark.parametrize("operation", ["update", "delete", "groups"])
async def test_native_write_reauthenticates_after_real_lock_wait(
    committed_native, monkeypatch, operation
):
    env = committed_native
    started = asyncio.Future()
    original = diagrams.acquire_diagram_lock

    async def observed_lock(db, identifier):
        if not started.done():
            started.set_result(await db.scalar(select(func.pg_backend_pid())))
        return await original(db, identifier)

    monkeypatch.setattr(diagrams, "acquire_diagram_lock", observed_lock)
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
            actor = await holder.get(User, env["actor_id"])
            actor.is_active = False
            await holder.flush()
            user = await get_current_user(env["request"], contender)
            common = dict(
                request=env["request"], diagram_id=str(env["diagram_id"]), db=contender, user=user
            )
            if operation == "update":
                pending = diagrams.update_diagram(body=DiagramUpdate(name="unauthorized"), **common)
            elif operation == "groups":
                pending = diagrams.set_diagram_groups(
                    body=diagrams.DiagramGroupsUpdate(group_ids=[]), **common
                )
            else:
                pending = diagrams.delete_diagram(**common)
            task = asyncio.create_task(pending)
            pid = await asyncio.wait_for(started, timeout=10)

            async def waiting():
                while not await observer.scalar(
                    select(func.cardinality(func.pg_blocking_pids(pid)))
                ):
                    if task.done():
                        await task
                        pytest.fail("Native write completed before the existing lock was released")
                    await asyncio.sleep(0)

            await asyncio.wait_for(waiting(), timeout=10)
            await holder.commit()
            with pytest.raises(HTTPException) as exc:
                await asyncio.wait_for(task, timeout=10)
            assert exc.value.status_code == 401
            await contender.rollback()
        async with env["sessions"]() as verify:
            assert (await verify.get(Diagram, env["diagram_id"])).name == "original"
    finally:
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize("restricted", ["generic_manager", "filtered_manager"])
async def test_native_group_assignment_preserves_memberships_when_denied(db, client, restricted):
    from app.models.diagram_group import DiagramGroup, diagram_group_members
    from tests.api.test_diagrams_archimate_kind import linked_xml
    from tests.conftest import auth_headers, create_card, create_card_type

    await create_role(
        db,
        key="manager",
        permissions={
            "diagrams.manage": True,
            **(
                {"archimatediagrams.business.manage": True}
                if restricted == "filtered_manager"
                else {}
            ),
        },
    )
    actor = await create_user(db, role="manager")
    await create_card_type(
        db, key="Private", role_permissions={"manager": {"inventory.view": False}}
    )
    card = await create_card(db, card_type="Private")
    row = Diagram(
        name="Protected",
        kind="archimate",
        archimate_version="3.2",
        data=AM | {"xml": linked_xml(card.id)},
    )
    group = DiagramGroup(name="Original")
    db.add_all([row, group])
    await db.flush()
    await db.execute(diagram_group_members.insert().values(diagram_id=row.id, group_id=group.id))
    response = await client.put(
        f"/api/v1/diagrams/{row.id}/groups", headers=auth_headers(actor), json={"group_ids": []}
    )
    assert response.status_code == (403 if restricted == "generic_manager" else 404)
    assert list(
        await db.scalars(
            select(diagram_group_members.c.group_id).where(
                diagram_group_members.c.diagram_id == row.id
            )
        )
    ) == [group.id]


@pytest.mark.parametrize("revocation", ["role", "inactive", "mcp"])
async def test_sync_preview_reauthenticates_after_committed_revocation(
    committed_native, monkeypatch, revocation
):
    from app.api.v1 import archimate
    from app.models.app_settings import AppSettings
    from app.schemas.archimate_sync import ArchimateSyncPreviewRequest
    from app.services.archimate.sync_preview import read_sync_document

    env = committed_native
    async with env["sessions"]() as setup:
        setup.add(AppSettings(id="default", general_settings={"archimateEnabled": True}))
        await setup.commit()
    original = archimate.run_in_threadpool

    async def parsed_then_revoke(function, *args, **kwargs):
        result = await original(function, *args, **kwargs)
        async with env["sessions"]() as writer:
            actor = await writer.get(User, env["actor_id"])
            if revocation == "role":
                actor.role = "revoked"
            elif revocation == "inactive":
                actor.is_active = False
            else:
                connection = await writer.get(McpSession, env["connection_id"])
                connection.revoked_at = datetime.now(UTC)
            await writer.commit()
        return result

    monkeypatch.setattr(archimate, "run_in_threadpool", parsed_then_revoke)
    async with env["sessions"]() as db:
        user = await get_current_user(env["request"], db)
        document = await read_sync_document(db, user, env["diagram_id"])
        body = ArchimateSyncPreviewRequest(
            expected_digest=document.digest, snapshot_xml=document.xml, choices=[]
        )
        with pytest.raises(HTTPException) as exc:
            await archimate.preview_archimate_diagram_sync(
                diagram_id=env["diagram_id"], body=body, request=env["request"], db=db, user=user
            )
        assert exc.value.status_code == (403 if revocation == "role" else 401)
