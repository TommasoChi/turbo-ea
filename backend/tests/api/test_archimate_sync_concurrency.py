"""Real READ COMMITTED connections exercise waits, rollback and lost responses."""

import asyncio
from contextlib import asynccontextmanager
from copy import deepcopy
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import column, delete, func, select, table
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.requests import Request

from app.models.app_settings import AppSettings
from app.models.archimate_sync_submission import ArchimateSyncSubmission
from app.models.base import Base
from app.models.card import Card
from app.models.card_type import CardType
from app.models.diagram import Diagram
from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
from app.models.event import Event
from app.models.relation import Relation
from app.models.role import Role
from app.models.user import User
from app.schemas.archimate_sync import ArchimateSyncApplyRequest, ArchimateSyncPreviewRequest
from app.services.archimate import sync_apply
from app.services.archimate.sync_preview import (
    parse_review_document,
    prepare_sync_review,
    read_sync_document,
)
from app.services.card_write_service import lock_relation_endpoints
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_relation,
    create_relation_type,
    create_role,
    create_user,
)
from tests.services.test_archimate_sync_preview import CARD, relation_env


@pytest.fixture
async def concurrent_env(test_engine):
    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with factory() as db:
        db.add(AppSettings(id="default", general_settings={"archimateEnabled": True}))
        await create_role(db, key="admin", permissions={"*": True})
        await create_card_type(db, key="ITComponent")
        user = await create_user(db, role="admin")
        source = await create_card(db, card_type="ITComponent", name="Current")
        target = await create_card(db, card_type="ITComponent", name="Target")
        rt = await create_relation_type(
            db, key="uses", source_type_key="ITComponent", target_type_key="ITComponent"
        )
        rt.archimate_type = "Serving"
        snapshot, _ = relation_env()
        diagram = Diagram(
            name="Concurrent",
            kind="archimate",
            archimate_version="3.2",
            data={
                "format": "archimate-exchange-3.1",
                "xml": snapshot.to_xml()
                .replace(str(CARD), str(source.id))
                .replace(str(UUID(int=22)), str(target.id)),
            },
        )
        db.add(diagram)
        await db.commit()
        headers = [
            (key.lower().encode(), value.encode()) for key, value in auth_headers(user).items()
        ]
        request = Request({"type": "http", "method": "POST", "path": "/sync", "headers": headers})
        env = dict(
            factory=factory,
            request=request,
            diagram_id=diagram.id,
            user_id=user.id,
            source_id=source.id,
            target_id=target.id,
        )
    try:
        yield env
    finally:
        # This is the runner-owned disposable database, never an application stack.
        async with factory() as db:
            for model_table in reversed(Base.metadata.sorted_tables):
                await db.execute(delete(model_table))
            await db.commit()


async def reviewed(env, *, rename=False, choices=None):
    async with env["factory"]() as db:
        user = await sync_apply.get_current_user(env["request"], db)
        document = await read_sync_document(db, user, env["diagram_id"])
    preview = ArchimateSyncPreviewRequest(
        expected_digest=document.digest,
        snapshot_xml=document.xml,
        choices=choices
        or [
            {
                "subject_id": "n" if rename else "r",
                "action": "refresh_name" if rename else "create_relation",
                **({} if rename else {"relation_type_key": "uses"}),
            }
        ],
    )
    prepared = parse_review_document(document, preview)
    async with env["factory"]() as db:
        user = await sync_apply.get_current_user(env["request"], db)
        _, _, _, plan = await prepare_sync_review(db, user, env["diagram_id"], preview, prepared)
    return ArchimateSyncApplyRequest(
        **preview.model_dump(),
        review_fingerprint=plan.review_fingerprint,
        selected_operation_ids=[op.operation_id for op in plan.operations if op.selected],
        submission_uuid=uuid4(),
    )


async def apply(env, body):
    return await sync_apply.apply_sync(env["factory"], env["request"], env["diagram_id"], body)


async def wait_for_lock(factory, pid):
    activity = table("pg_stat_activity", column("pid"), column("wait_event_type"))
    async with asyncio.timeout(10):
        while True:
            async with factory() as db:
                if (
                    await db.scalar(select(activity.c.wait_event_type).where(activity.c.pid == pid))
                    == "Lock"
                ):
                    return
            await asyncio.sleep(0)


@pytest.mark.parametrize("competition", ["tuple", "last_slot"])
async def test_waiting_sync_sees_ordinary_writer(concurrent_env, monkeypatch, competition):
    env = concurrent_env
    if competition == "last_slot":
        async with env["factory"]() as db:
            rt = await db.scalar(
                select(sync_apply.RelationType).where(sync_apply.RelationType.key == "uses")
            )
            rt.cardinality = "1:n"
            await db.commit()
    body = await reviewed(env)
    attempted = asyncio.Future()
    original = sync_apply.writer.lock_relation_endpoints

    async def lock(db, ids):
        if ids and not attempted.done():
            attempted.set_result(await db.scalar(select(func.pg_backend_pid())))
        return await original(db, ids)

    async with env["factory"]() as ordinary:
        await lock_relation_endpoints(ordinary, [env["source_id"], env["target_id"]])
        monkeypatch.setattr(sync_apply.writer, "lock_relation_endpoints", lock)
        task = asyncio.create_task(apply(env, body))
        pid = await asyncio.wait_for(attempted, 10)
        await wait_for_lock(env["factory"], pid)
        target_id = env["target_id"]
        if competition == "last_slot":
            target_id = (await create_card(ordinary, card_type="ITComponent")).id
        await create_relation(
            ordinary, type_key="uses", source_id=env["source_id"], target_id=target_id
        )
        await ordinary.commit()
        with pytest.raises(HTTPException) as exc:
            await asyncio.wait_for(task, 10)
        assert exc.value.status_code == 409
    async with env["factory"]() as db:
        assert len(list(await db.scalars(select(Relation)))) == 1
        assert list(await db.scalars(select(ArchimateSyncSubmission))) == []
        assert list(await db.scalars(select(Event))) == []


async def test_double_submission_has_one_result(concurrent_env, monkeypatch):
    env = concurrent_env
    body = await reviewed(env)
    ready = asyncio.Barrier(2)
    original = sync_apply._read

    async def read(*args):
        value = await original(*args)
        if value.plan is not None:
            await ready.wait()
        return value

    monkeypatch.setattr(sync_apply, "_read", read)
    first, second = await asyncio.wait_for(asyncio.gather(apply(env, body), apply(env, body)), 15)
    assert first.model_dump(exclude={"replayed"}) == second.model_dump(exclude={"replayed"})
    assert {first.replayed, second.replayed} == {True, False}
    async with env["factory"]() as db:
        assert len(list(await db.scalars(select(Relation)))) == 1
        assert len(list(await db.scalars(select(ArchimateSyncSubmission)))) == 1
        assert (
            len(
                list(
                    await db.scalars(
                        select(Event).where(
                            Event.event_type == "relation.created",
                            Event.card_id == env["source_id"],
                        )
                    )
                )
            )
            == 1
        )


@pytest.mark.parametrize(
    "change,status",
    [
        ("scope", 404),
        ("role", 403),
        ("module", 403),
        ("inactive", 401),
        ("expiry", 401),
        ("archived", 409),
    ],
)
@pytest.mark.parametrize("replay", [False, True])
async def test_revocation_while_waiting(concurrent_env, monkeypatch, change, status, replay):
    env = concurrent_env
    body = await reviewed(env)
    if replay:
        await apply(env, body)
    # Actor-row lock comes before endpoint locks, on both fresh apply and replay.
    attempted = asyncio.Future()
    original = sync_apply._actor_lock

    async def actor(db, request, prepared):
        if not attempted.done():
            attempted.set_result(await db.scalar(select(func.pg_backend_pid())))
        return await original(db, request, prepared)

    async with env["factory"]() as owner:
        user = await owner.scalar(select(User).where(User.id == env["user_id"]).with_for_update())
        monkeypatch.setattr(sync_apply, "_actor_lock", actor)
        task = asyncio.create_task(apply(env, body))
        pid = await asyncio.wait_for(attempted, 10)
        await wait_for_lock(env["factory"], pid)
        if change == "scope":
            user.role = "restricted"
            await create_role(
                owner,
                key="restricted",
                permissions={
                    "*": False,
                    "archimatediagrams.business.view": True,
                    "archimatediagrams.business.manage": True,
                    "relations.manage": True,
                },
            )
            ct = await owner.scalar(select(CardType))
            ct.role_permissions = {"restricted": {"inventory.view": False}}
        elif change == "role":
            role = await owner.scalar(select(Role).where(Role.key == "admin"))
            role.permissions = {}
        elif change == "module":
            settings = await owner.get(AppSettings, "default")
            settings.general_settings = {"archimateEnabled": False}
        elif change == "inactive":
            user.is_active = False
        elif change == "expiry":
            from datetime import UTC, datetime, timedelta

            user.access_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        else:
            card = await owner.get(Card, env["source_id"])
            card.status = "ARCHIVED"
        await owner.commit()
        if replay and change == "archived":
            assert (await asyncio.wait_for(task, 10)).replayed
        else:
            with pytest.raises(HTTPException) as exc:
                await asyncio.wait_for(task, 10)
            assert exc.value.status_code == status
    async with env["factory"]() as db:
        assert len(list(await db.scalars(select(ArchimateSyncSubmission)))) == int(replay)


async def test_no_connections_during_xml_work(concurrent_env, monkeypatch):
    env = concurrent_env
    body = await reviewed(env)
    held = 0
    factory = env["factory"]

    @asynccontextmanager
    async def counted():
        nonlocal held
        async with factory() as db:
            held += 1
            try:
                yield db
            finally:
                held -= 1

    parse = sync_apply.parse_review_document
    output = sync_apply.prepare_output
    calls = []

    def checked(fn):
        def run(*args):
            assert held == 0
            calls.append(fn.__name__)
            return fn(*args)

        return run

    monkeypatch.setattr(sync_apply, "parse_review_document", checked(parse))
    monkeypatch.setattr(sync_apply, "prepare_output", checked(output))
    env["factory"] = counted
    await apply(env, body)
    await apply(env, body)
    assert calls == ["parse_review_document", "prepare_output", "parse_review_document"]


@pytest.mark.parametrize("change", ["subtype_scope", "preferred_shape", "viewpoint_candidate"])
@pytest.mark.parametrize("replay", [False, True])
async def test_mapping_change_while_waiting(concurrent_env, monkeypatch, change, replay):
    from app.models.archimate_viewpoint import ArchimateViewpoint, ArchimateViewpointObject

    env = concurrent_env
    async with env["factory"]() as db:
        source = await db.get(Card, env["source_id"])
        source.subtype = "Hardware"
        for key in ("Device", "Node"):
            db.add(EnterpriseObject(key=key, name=key, layer="technology"))
        await db.flush()
        db.add(
            EnterpriseObjectCardMapping(
                enterprise_object_key="Device",
                card_type_key="ITComponent",
                card_subtype_key=None,
                is_ldv_default=True,
            )
        )
        if change == "viewpoint_candidate":
            db.add(ArchimateViewpoint(key="sync_view", name="Sync", layer="technology"))
            await db.flush()
            for key in ("Device", "Node"):
                db.add(
                    ArchimateViewpointObject(viewpoint_key="sync_view", enterprise_object_key=key)
                )
            diagram = await db.get(Diagram, env["diagram_id"])
            diagram.viewpoint_key = "sync_view"
        await db.commit()
    body = await reviewed(env, choices=[{"subject_id": "e", "action": "remap_element"}])
    if replay:
        await apply(env, body)
    attempted = asyncio.Future()
    original = sync_apply._actor_lock

    async def lock(db, request, prepared):
        if not attempted.done():
            attempted.set_result(await db.scalar(select(func.pg_backend_pid())))
        return await original(db, request, prepared)

    async with env["factory"]() as owner:
        await owner.scalar(select(User).where(User.id == env["user_id"]).with_for_update())
        monkeypatch.setattr(sync_apply, "_actor_lock", lock)
        task = asyncio.create_task(apply(env, body))
        await wait_for_lock(env["factory"], await asyncio.wait_for(attempted, 10))
        if change == "subtype_scope":
            owner.add(
                EnterpriseObjectCardMapping(
                    enterprise_object_key="Node",
                    card_type_key="ITComponent",
                    card_subtype_key="Hardware",
                    is_ldv_default=True,
                )
            )
        elif change == "preferred_shape":
            mapping = await owner.scalar(select(EnterpriseObjectCardMapping))
            mapping.enterprise_object_key = "Node"
        else:
            await owner.execute(
                delete(ArchimateViewpointObject).where(
                    ArchimateViewpointObject.enterprise_object_key == "Device"
                )
            )
        await owner.commit()
        if replay:
            assert (await asyncio.wait_for(task, 10)).replayed
        else:
            with pytest.raises(HTTPException) as exc:
                await asyncio.wait_for(task, 10)
            assert exc.value.status_code == 409


async def test_unrelated_change_does_not_invalidate_decision(concurrent_env, monkeypatch):
    env = concurrent_env
    async with env["factory"]() as db:
        unrelated = await create_card(db, card_type="ITComponent", name="Unrelated")
        unrelated_id = unrelated.id
        await db.commit()
    body = await reviewed(env)
    original = sync_apply._dependency_vector
    hashes = []

    async def vector(*args):
        value = await original(*args)
        hashes.append(value)
        if len(hashes) == 1:
            async with env["factory"]() as db:
                card = await db.get(Card, unrelated_id)
                card.name = "Independent change"
                card.status = "ARCHIVED"
                await create_user(db, role="admin")
                settings = await db.get(AppSettings, "default")
                settings.general_settings = settings.general_settings | {"unrelatedSetting": True}
                await db.commit()
        return value

    monkeypatch.setattr(sync_apply, "_dependency_vector", vector)
    assert not (await apply(env, body)).replayed
    assert hashes[0] == hashes[1]
    assert all(value is None or isinstance(value, str) and len(value) == 32 for value in hashes[0])


@pytest.mark.parametrize("with_preflight", [False, True])
async def test_commit_between_lookup_and_digest(concurrent_env, monkeypatch, with_preflight):
    env = concurrent_env
    body = await reviewed(env)
    lookup = sync_apply.receipt_for
    misses = 0
    winner = None
    preflight = None
    if with_preflight:
        async with env["factory"]() as db:
            user = await sync_apply.get_current_user(env["request"], db)
            preflight = await sync_apply.read_apply_preflight(db, user, env["diagram_id"], body)

    async def receipt(*args):
        nonlocal misses, winner
        value = await lookup(*args)
        if value is None:
            misses += 1
            if misses == (1 if with_preflight else 2):
                winner = await apply(env, body)
        return value

    monkeypatch.setattr(sync_apply, "receipt_for", receipt)
    replay = await sync_apply.apply_sync(
        env["factory"], env["request"], env["diagram_id"], body, preflight=preflight
    )
    assert replay.replayed
    assert winner is not None
    assert replay.model_dump(exclude={"replayed"}) == winner.model_dump(exclude={"replayed"})


async def test_no_new_lock_keys_after_diagram_lock(concurrent_env, monkeypatch):
    env = concurrent_env
    body = await reviewed(env)
    acquired = False
    keys = []
    diagram_lock = sync_apply.acquire_diagram_lock
    bo = sync_apply.writer.lock_bo_relation_writes
    endpoints = sync_apply.writer.lock_relation_endpoints

    async def native(*args):
        nonlocal acquired
        value = await diagram_lock(*args)
        acquired = True
        return value

    async def bo_lock(db, tuples):
        assert not acquired
        keys.append(("bo", tuple(tuples)))
        return await bo(db, tuples)

    async def card_lock(db, ids):
        assert not acquired
        keys.append(("card", frozenset(ids)))
        return await endpoints(db, ids)

    monkeypatch.setattr(sync_apply, "acquire_diagram_lock", native)
    monkeypatch.setattr(sync_apply.writer, "lock_bo_relation_writes", bo_lock)
    monkeypatch.setattr(sync_apply.writer, "lock_relation_endpoints", card_lock)
    result = await apply(env, body)
    assert result.summary.creations == 1
    assert [kind for kind, _ in keys] == ["bo", "card"]


async def test_two_diagrams_compete_for_one_tuple(concurrent_env, monkeypatch):
    env = concurrent_env
    body = await reviewed(env)
    async with env["factory"]() as db:
        original = await db.get(Diagram, env["diagram_id"])
        other = Diagram(
            name="Other", kind="archimate", archimate_version="3.2", data=deepcopy(original.data)
        )
        db.add(other)
        await db.commit()
        other_env = env | {"diagram_id": other.id}
    other_body = await reviewed(other_env)
    ready = asyncio.Barrier(2)
    read = sync_apply._read

    async def prepared(*args):
        value = await read(*args)
        await ready.wait()
        return value

    monkeypatch.setattr(sync_apply, "_read", prepared)
    values = await asyncio.wait_for(
        asyncio.gather(apply(env, body), apply(other_env, other_body), return_exceptions=True), 15
    )
    assert (
        sum(isinstance(value, HTTPException) and value.status_code == 409 for value in values) == 1
    )
    assert sum(isinstance(value, sync_apply.ArchimateSyncApplyResponse) for value in values) == 1
    async with env["factory"]() as db:
        assert len(list(await db.scalars(select(Relation)))) == 1
        assert len(list(await db.scalars(select(ArchimateSyncSubmission)))) == 1


async def access_remap_env(env):
    from app.services.archimate.sync_exchange import SyncLink, parse_sync_snapshot, with_sync_link

    async with env["factory"]() as db:
        rt = await db.scalar(
            select(sync_apply.RelationType).where(sync_apply.RelationType.key == "uses")
        )
        rt.archimate_type, rt.archimate_access = "Access", "crud"
        rt.attributes_schema = [
            {"key": key, "label": key, "type": "boolean"} for key in ("crudRead", "crudUpdate")
        ]
        row = await create_relation(
            db,
            type_key="uses",
            source_id=env["source_id"],
            target_id=env["target_id"],
            attributes={"crudRead": True, "crudUpdate": True},
        )
        diagram = await db.get(Diagram, env["diagram_id"])
        snapshot, _ = relation_env(kind="Access", access="Read")
        xml = (
            snapshot.to_xml()
            .replace(str(CARD), str(env["source_id"]))
            .replace(str(UUID(int=22)), str(env["target_id"]))
        )
        diagram.data = diagram.data | {
            "xml": with_sync_link(
                parse_sync_snapshot(xml), "r", SyncLink("inventory", row.id, "uses")
            )
        }
        await db.commit()
        return row.id


async def test_reference_vector_tracks_crud_semantics(concurrent_env):
    from app.services.archimate.sync_exchange import parse_sync_snapshot

    env = concurrent_env
    relation_id = await access_remap_env(env)
    async with env["factory"]() as db:
        diagram = await db.get(Diagram, env["diagram_id"])
        user = await db.get(User, env["user_id"])
        snapshot = parse_sync_snapshot(diagram.data["xml"])
        before = await sync_apply._dependency_vector(db, user, snapshot, diagram)
    async with env["factory"]() as db:
        from app.services.archimate.sync_access import load_snapshot_references

        references = await load_snapshot_references(db, [], extra_relation_ids=[relation_id])
        references.relations[relation_id].attributes = {"crudRead": True, "crudUpdate": False}
        await db.commit()
    async with env["factory"]() as db:
        diagram = await db.get(Diagram, env["diagram_id"])
        user = await db.get(User, env["user_id"])
        after = await sync_apply._dependency_vector(db, user, snapshot, diagram)
    assert before != after


@pytest.mark.parametrize(
    "lifecycle,changed",
    [
        ({"active": "2030-01-02"}, True),
        ({"active": "2029-01-01", "endOfLife": "2030-01-02"}, True),
        ({"active": "2029-01-01", "endOfLife": "2031-01-01"}, False),
        ({}, False),
        ({"active": "2031-01-01"}, False),
        ({"endOfLife": "2029-01-01"}, False),
    ],
)
async def test_reference_vector_detects_only_effective_state_changes_at_utc_midnight(
    concurrent_env, monkeypatch, lifecycle, changed
):
    from datetime import UTC, datetime

    from sqlalchemy import event

    from app.services import lifecycle as lifecycle_service
    from app.services.archimate.sync_exchange import parse_sync_snapshot

    env = concurrent_env
    relation_id = await access_remap_env(env)
    async with env["factory"]() as db:
        relation = await db.get(Relation, relation_id)
        relation.lifecycle = lifecycle
        await db.commit()
    clock = [datetime(2030, 1, 1, 23, 59, 59, tzinfo=UTC)]

    class UtcClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock[0].astimezone(tz) if tz else clock[0].replace(tzinfo=None)

    monkeypatch.setattr(lifecycle_service, "datetime", UtcClock)
    async with env["factory"]() as db:
        diagram = await db.get(Diagram, env["diagram_id"])
        user = await db.get(User, env["user_id"])
        snapshot = parse_sync_snapshot(diagram.data["xml"])
        queries = []

        def record(conn, cursor, statement, parameters, context, executemany):
            queries.append(statement)

        engine = db.sync_session.get_bind()
        event.listen(engine, "before_cursor_execute", record)
        try:
            before = await sync_apply._dependency_vector(db, user, snapshot, diagram)
            assert len(queries) == 1
            clock[0] = datetime(2030, 1, 2, 0, 0, 1, tzinfo=UTC)
            after = await sync_apply._dependency_vector(db, user, snapshot, diagram)
            assert len(queries) == 2
        finally:
            event.remove(engine, "before_cursor_execute", record)
        assert all(query.startswith(("SELECT", "WITH RECURSIVE")) for query in queries)
        assert (before != after) is changed
        assert before[1:] == after[1:]
        persisted = await db.get(Relation, relation_id)
        assert persisted.lifecycle == lifecycle


@pytest.mark.parametrize("writer_path", ["shared", "row_update"])
async def test_access_remap_locks_existing_semantics(concurrent_env, monkeypatch, writer_path):
    from app.services.archimate.sync_access import load_snapshot_references
    from app.services.archimate.sync_exchange import parse_sync_snapshot
    from app.services.card_write_service import lock_relation_for_write

    env = concurrent_env
    relation_id = await access_remap_env(env)
    body = await reviewed(env, choices=[{"subject_id": "r", "action": "remap_relationship"}])
    prepared = asyncio.Event()
    resume = asyncio.Event()
    planning = sync_apply._prepare_apply_review
    calls = 0

    async def pause(*args):
        nonlocal calls
        value = await planning(*args)
        calls += 1
        if calls == 2:
            prepared.set()
            await resume.wait()
        return value

    monkeypatch.setattr(sync_apply, "_prepare_apply_review", pause)
    sync_task = asyncio.create_task(apply(env, body))
    await asyncio.wait_for(prepared.wait(), 10)
    pid = asyncio.Future()

    async def ordinary_write():
        async with env["factory"]() as db:
            pid.set_result(await db.scalar(select(func.pg_backend_pid())))
            references = await load_snapshot_references(db, [], extra_relation_ids=[relation_id])
            row = references.relations[relation_id]
            if writer_path == "shared":
                row = await lock_relation_for_write(db, row)
            row.attributes = {"crudRead": True, "crudUpdate": False}
            await db.commit()

    ordinary = asyncio.create_task(ordinary_write())
    watcher = asyncio.create_task(wait_for_lock(env["factory"], await asyncio.wait_for(pid, 10)))
    try:
        completed, _ = await asyncio.wait(
            [ordinary, watcher], timeout=10, return_when=asyncio.FIRST_COMPLETED
        )
        if watcher in completed:
            watcher.result()
        was_blocked = watcher in completed
    finally:
        resume.set()
        if not watcher.done():
            watcher.cancel()
        await asyncio.gather(watcher, return_exceptions=True)
        await asyncio.wait_for(asyncio.gather(sync_task, ordinary, return_exceptions=True), 10)
    result = await asyncio.wait_for(sync_task, 10)
    await asyncio.wait_for(ordinary, 10)
    assert was_blocked, "Existing Access semantics were not locked during final planning"
    assert parse_sync_snapshot(result.data["xml"]).relationships["r"].access_type == "ReadWrite"


@pytest.mark.parametrize("version", ["3.2", "4.0"])
async def test_native_reference_vector_and_apply_isolate_profiles(concurrent_env, version):
    from app.models.archimate_relation_mapping import ArchimateRelationMapping
    from app.services.archimate.sync_exchange import parse_sync_snapshot

    env = concurrent_env
    body = await reviewed(env)
    async with env["factory"]() as db:
        diagram = await db.get(Diagram, env["diagram_id"])
        user = await db.get(User, env["user_id"])
        snapshot = parse_sync_snapshot(diagram.data["xml"])
        before = await sync_apply._dependency_vector(db, user, snapshot, diagram)
        native = await db.scalar(
            select(ArchimateRelationMapping).filter_by(archimate_version="3.2")
        )
        if version == "4.0":
            db.add(
                ArchimateRelationMapping(
                    relation_type_id=native.relation_type_id,
                    archimate_version=version,
                    relationship="flow",
                    inverse=True,
                )
            )
            db.add(EnterpriseObject(key="Device", name="Foreign", archimate_version=version))
            await db.flush()
            db.add(
                EnterpriseObjectCardMapping(
                    archimate_version=version,
                    enterprise_object_key="Device",
                    card_type_key="ITComponent",
                    is_ldv_default=True,
                )
            )
        else:
            native.relationship = "Flow"
        await db.commit()
        after = await sync_apply._dependency_vector(db, user, snapshot, diagram)
    if version == "4.0":
        assert after == before
        assert not (await apply(env, body)).replayed
    else:
        assert after != before
        with pytest.raises(HTTPException) as exc:
            await apply(env, body)
        assert exc.value.status_code == 409


@pytest.mark.parametrize("version", ["3.2", "4.0"])
@pytest.mark.parametrize("parallel", [False, True])
async def test_reviewed_link_follows_only_native_inversion(concurrent_env, version, parallel):
    from app.models.archimate_relation_mapping import ArchimateRelationMapping

    env = concurrent_env
    async with env["factory"]() as db:
        row = await create_relation(
            db, type_key="uses", source_id=env["source_id"], target_id=env["target_id"]
        )
        if parallel:
            # A different type can still offer link_existing for the original axis.
            other = await create_relation_type(
                db, key="alsoUses", source_type_key="ITComponent", target_type_key="ITComponent"
            )
            other.archimate_type = "Serving"
            await create_relation(
                db, type_key=other.key, source_id=env["source_id"], target_id=env["target_id"]
            )
        rt = await db.scalar(select(sync_apply.RelationType).filter_by(key="uses"))
        db.add(
            ArchimateRelationMapping(
                archimate_version="4.0",
                relation_type_id=rt.id,
                relationship="serving",
                inverse=False,
            )
        )
        await db.commit()
    body = await reviewed(
        env, choices=[{"subject_id": "r", "action": "link_existing", "relation_type_key": "uses"}]
    )
    async with env["factory"]() as db:
        mapping = await db.scalar(
            select(ArchimateRelationMapping).filter_by(
                archimate_version=version, relation_type_id=rt.id
            )
        )
        mapping.inverse = True
        await db.commit()
    if version == "4.0":
        result = await apply(env, body)
        assert result.summary.links == 1 and result.operations[0].relation_id == row.id
    else:
        with pytest.raises(HTTPException) as exc:
            await apply(env, body)
        assert (exc.value.status_code, exc.value.detail) == (409, "sync_review_stale")
        # A forged operation does not carry the identifier of the original selection.
        forged = body.model_copy(update={"selected_operation_ids": ["0" * 64]})
        with pytest.raises(HTTPException) as invalid:
            await apply(env, forged)
        assert (invalid.value.status_code, invalid.value.detail) == (422, "sync_invalid_operation")
