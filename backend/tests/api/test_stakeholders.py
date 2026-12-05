"""Integration tests for the /stakeholder-roles, /cards/{id}/stakeholders,
and /stakeholders/{id} endpoints.

These tests require a PostgreSQL test database and an HTTP test client.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.permissions import MEMBER_PERMISSIONS, VIEWER_PERMISSIONS
from app.models.stakeholder import Stakeholder
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)

# ---------------------------------------------------------------------------
# Shared fixture
# ---------------------------------------------------------------------------


@pytest.fixture
async def stakeholders_env(db):
    """Prerequisite data for stakeholder tests."""
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(
        db,
        key="member",
        label="Member",
        permissions=MEMBER_PERMISSIONS,
    )
    await create_role(
        db,
        key="viewer",
        label="Viewer",
        permissions=VIEWER_PERMISSIONS,
    )
    await create_card_type(db, key="Application", label="Application")
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="responsible", label="Responsible"
    )
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="observer", label="Observer"
    )
    admin = await create_user(db, email="admin@test.com", role="admin")
    member = await create_user(db, email="member@test.com", role="member")
    viewer = await create_user(db, email="viewer@test.com", role="viewer")
    card = await create_card(
        db,
        card_type="Application",
        name="Stakeholder Test App",
        user_id=admin.id,
    )
    return {
        "admin": admin,
        "member": member,
        "viewer": viewer,
        "card": card,
    }


# ---------------------------------------------------------------------------
# GET /stakeholder-roles  (list roles)
# ---------------------------------------------------------------------------


async def _viewer_headers(db) -> dict[str, str]:
    """Headers for a fresh viewer, for tests that run without ``stakeholders_env``."""
    await create_role(db, key="viewer", label="Viewer", permissions=VIEWER_PERMISSIONS)
    viewer = await create_user(db, email="roles-viewer@test.com", role="viewer")
    return auth_headers(viewer)


@pytest.fixture
async def required_assignment_env(db, stakeholders_env):
    env = stakeholders_env
    definition = await db.scalar(
        select(StakeholderRoleDefinition).where(
            StakeholderRoleDefinition.card_type_key == "Application",
            StakeholderRoleDefinition.key == "responsible",
        )
    )
    definition.is_required = True
    assignment = Stakeholder(card_id=env["card"].id, user_id=env["member"].id, role="responsible")
    db.add(assignment)
    await db.flush()
    return {**env, "assignment": assignment, "definition": definition}


class TestRequiredStakeholderAssignments:
    @pytest.mark.parametrize(
        "operation", ["create", "delete", "role", "replace", "bulk", "observe", "unobserve"]
    )
    async def test_hidden_card_writes_never_take_card_locks(
        self, client, db, required_assignment_env, operation
    ):
        from sqlalchemy import event

        from app.models.card_type import CardType

        env = required_assignment_env
        card_type = await db.scalar(select(CardType).where(CardType.key == "Application"))
        card_type.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        lock_sql = []

        def observe(connection, cursor, statement, parameters, context, executemany):
            if "cards" in statement and "FOR " in statement and "UPDATE" in statement:
                lock_sql.append(statement)

        bind = db.get_bind()
        event.listen(bind, "before_cursor_execute", observe)
        headers = auth_headers(env["viewer"])
        path = f"/api/v1/stakeholders/{env['assignment'].id}"
        try:
            if operation == "create":
                response = await client.post(
                    f"/api/v1/cards/{env['card'].id}/stakeholders",
                    json={"user_id": str(env["viewer"].id), "role": "observer"},
                    headers=headers,
                )
            elif operation == "delete":
                response = await client.delete(path, headers=headers)
            elif operation == "role":
                response = await client.patch(
                    path,
                    json={"user_id": str(env["member"].id), "role": "observer"},
                    headers=headers,
                )
            elif operation == "replace":
                response = await client.post(
                    path + "/replace", json={"user_id": str(env["viewer"].id)}, headers=headers
                )
            elif operation == "bulk":
                response = await client.post(
                    "/api/v1/stakeholders/bulk",
                    json={
                        "operations": [
                            {
                                "action": "remove",
                                "stakeholder_id": str(env["assignment"].id),
                            }
                        ]
                    },
                    headers=headers,
                )
            else:
                path = f"/api/v1/cards/{env['card'].id}/me/observe"
                response = await (
                    client.post(path, headers=headers)
                    if operation == "observe"
                    else client.delete(path, headers=headers)
                )
        finally:
            event.remove(bind, "before_cursor_execute", observe)
        assert response.status_code == (200 if operation == "bulk" else 404), response.text
        assert lock_sql == []

    async def test_replace_missing_and_hidden_are_indistinguishable(
        self, client, db, required_assignment_env
    ):
        from app.models.card_type import CardType

        env = required_assignment_env
        card_type = await db.scalar(select(CardType).where(CardType.key == "Application"))
        card_type.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        bodies = []
        for assignment_id in (env["assignment"].id, uuid.uuid4()):
            response = await client.post(
                f"/api/v1/stakeholders/{assignment_id}/replace",
                json={"user_id": str(env["viewer"].id)},
                headers=auth_headers(env["viewer"]),
            )
            assert response.status_code == 404, response.text
            bodies.append(response.json())
        assert bodies[0] == bodies[1]

    @pytest.mark.parametrize("card_type", ["Application", "Organization"])
    async def test_bulk_id_missing_and_hidden_are_indistinguishable(
        self, client, db, required_assignment_env, card_type
    ):
        from app.models.card_type import CardType

        env = required_assignment_env
        if card_type == "Organization":
            await create_card_type(db, key=card_type)
            env["card"].type = card_type
        definition = await db.scalar(select(CardType).where(CardType.key == card_type))
        definition.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        responses = []
        for row_id in (env["assignment"].id, uuid.uuid4()):
            response = await client.post(
                "/api/v1/stakeholders/bulk",
                json={"operations": [{"action": "remove", "stakeholder_id": str(row_id)}]},
                headers=auth_headers(env["viewer"]),
            )
            assert response.status_code == 200, response.text
            responses.append(response.json())
        assert responses[0] == responses[1]
        assert responses[0]["results"][0]["http_status"] == 404

    async def test_stale_bulk_id_cannot_remove_recreated_tuple(
        self, client, db, required_assignment_env
    ):
        env = required_assignment_env
        env["definition"].is_required = False
        await db.flush()
        response = await client.post(
            "/api/v1/stakeholders/bulk",
            json={
                "operations": [
                    {"action": "remove", "stakeholder_id": str(env["assignment"].id)},
                    {
                        "action": "add",
                        "card_id": str(env["card"].id),
                        "role": "responsible",
                        "user_id": str(env["member"].id),
                    },
                    {"action": "remove", "stakeholder_id": str(env["assignment"].id)},
                ]
            },
            headers=auth_headers(env["admin"]),
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["removed"] == 1
        assert body["added"] == 1
        remaining = list(
            await db.scalars(
                select(Stakeholder).where(
                    Stakeholder.card_id == env["card"].id, Stakeholder.role == "responsible"
                )
            )
        )
        assert len(remaining) == 1 and str(remaining[0].id) == body["results"][1]["stakeholder_id"]

    @pytest.mark.parametrize("role_state", ["archived", "undefined"])
    async def test_bulk_id_can_remove_retired_role_assignment(
        self, client, db, required_assignment_env, role_state
    ):
        env = required_assignment_env
        if role_state == "archived":
            env["definition"].is_archived = True
        else:
            await db.delete(env["definition"])
        await db.flush()
        response = await client.post(
            "/api/v1/stakeholders/bulk",
            json={
                "operations": [{"action": "remove", "stakeholder_id": str(env["assignment"].id)}]
            },
            headers=auth_headers(env["admin"]),
        )
        assert response.status_code == 200, response.text
        assert response.json()["removed"] == 1

    @pytest.mark.parametrize("operation", ["delete", "change_role"])
    async def test_last_eligible_holder_cannot_be_removed(
        self, client, db, required_assignment_env, operation
    ):
        env = required_assignment_env
        path = f"/api/v1/stakeholders/{env['assignment'].id}"
        if operation == "delete":
            response = await client.delete(path, headers=auth_headers(env["admin"]))
        else:
            response = await client.patch(
                path,
                json={"user_id": str(env["member"].id), "role": "observer"},
                headers=auth_headers(env["admin"]),
            )
        assert response.status_code == 409, response.text
        assert response.json()["detail"]["code"] == "required_stakeholder_last_holder"
        stored = await db.get(Stakeholder, env["assignment"].id, populate_existing=True)
        assert stored is not None and stored.role == "responsible"

    @pytest.mark.parametrize("remaining", ["active", "inactive", "expired", "exact_expiry"])
    async def test_only_eligible_remaining_holder_allows_removal(
        self, client, db, required_assignment_env, remaining, monkeypatch
    ):
        env = required_assignment_env
        now = datetime(2030, 1, 1, tzinfo=timezone.utc)
        other = env["viewer"]
        other.is_active = remaining != "inactive"
        other.access_expires_at = {
            "active": now + timedelta(days=1),
            "inactive": None,
            "expired": now - timedelta(seconds=1),
            "exact_expiry": now,
        }[remaining]
        db.add(Stakeholder(card_id=env["card"].id, user_id=other.id, role="responsible"))
        await db.flush()

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return now

        monkeypatch.setattr("app.services.stakeholder_service.datetime", Clock)
        response = await client.delete(
            f"/api/v1/stakeholders/{env['assignment'].id}",
            headers=auth_headers(env["admin"]),
        )
        assert response.status_code == (204 if remaining == "active" else 409), response.text

    @pytest.mark.parametrize("exemption", ["optional", "archived", "position"])
    async def test_exempt_role_can_lose_last_holder(
        self, client, db, required_assignment_env, exemption
    ):
        env = required_assignment_env
        if exemption == "optional":
            env["definition"].is_required = False
        elif exemption == "archived":
            env["definition"].is_archived = True
        else:
            env["definition"].is_position_role = True
        await db.flush()
        response = await client.delete(
            f"/api/v1/stakeholders/{env['assignment'].id}",
            headers=auth_headers(env["admin"]),
        )
        assert response.status_code == 204, response.text

    async def test_required_observer_cannot_self_unsubscribe(
        self, client, db, required_assignment_env
    ):
        env = required_assignment_env
        definition = await db.scalar(
            select(StakeholderRoleDefinition).where(
                StakeholderRoleDefinition.card_type_key == "Application",
                StakeholderRoleDefinition.key == "observer",
            )
        )
        definition.is_required = True
        db.add(Stakeholder(card_id=env["card"].id, user_id=env["viewer"].id, role="observer"))
        await db.flush()
        response = await client.delete(
            f"/api/v1/cards/{env['card'].id}/me/observe",
            headers=auth_headers(env["viewer"]),
        )
        assert response.status_code == 409, response.text
        assert response.json()["detail"]["code"] == "required_stakeholder_last_holder"

    @pytest.mark.parametrize("dry_run", [True, False])
    async def test_bulk_reports_conflict_and_keeps_valid_row(
        self, client, db, required_assignment_env, dry_run
    ):
        env = required_assignment_env
        optional = Stakeholder(card_id=env["card"].id, user_id=env["viewer"].id, role="observer")
        db.add(optional)
        await db.flush()
        original_id, optional_id = env["assignment"].id, optional.id
        response = await client.post(
            "/api/v1/stakeholders/bulk",
            json={
                "dry_run": dry_run,
                "operations": [
                    {
                        "action": "remove",
                        "card_id": str(env["card"].id),
                        "user_id": str(env["member"].id),
                        "role": "responsible",
                    },
                    {
                        "action": "remove",
                        "card_id": str(env["card"].id),
                        "user_id": str(env["viewer"].id),
                        "role": "observer",
                    },
                ],
            },
            headers=auth_headers(env["admin"]),
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert (body["failed"], body["removed"]) == (1, 1)
        assert body["results"][0]["error_code"] == "required_stakeholder_last_holder"
        assert body["results"][0]["http_status"] == 409
        assert body["results"][1]["status"] == "removed"
        ids = set(await db.scalars(select(Stakeholder.id)))
        assert original_id in ids
        assert (optional_id in ids) is dry_run

    @pytest.mark.parametrize("already_assigned", [False, True])
    async def test_atomic_replacement_preserves_required_role(
        self, client, db, required_assignment_env, already_assigned
    ):
        env = required_assignment_env
        if already_assigned:
            db.add(
                Stakeholder(card_id=env["card"].id, user_id=env["viewer"].id, role="responsible")
            )
            await db.flush()
        response = await client.post(
            f"/api/v1/stakeholders/{env['assignment'].id}/replace",
            json={"user_id": str(env["viewer"].id)},
            headers=auth_headers(env["admin"]),
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert (body["role"], body["user_id"]) == ("responsible", str(env["viewer"].id))
        rows = (await db.scalars(select(Stakeholder))).all()
        assert [(row.role, row.user_id) for row in rows] == [("responsible", env["viewer"].id)]

    async def test_replacing_with_self_is_noop(self, client, db, required_assignment_env):
        env = required_assignment_env
        original_id = env["assignment"].id
        response = await client.post(
            f"/api/v1/stakeholders/{original_id}/replace",
            json={"user_id": str(env["member"].id)},
            headers=auth_headers(env["admin"]),
        )
        assert response.status_code == 200, response.text
        assert response.json()["id"] == str(original_id)

    async def test_replacement_advertises_its_exact_success_contract(
        self, client, app, required_assignment_env
    ):
        env = required_assignment_env
        response = await client.post(
            f"/api/v1/stakeholders/{env['assignment'].id}/replace",
            json={"user_id": str(env["viewer"].id)},
            headers=auth_headers(env["admin"]),
        )
        assert response.status_code == 200, response.text
        expected_fields = {"id", "user_id", "user_display_name", "role", "role_label"}
        assert set(response.json()) == expected_fields
        spec = app.openapi()
        advertised = spec["paths"]["/api/v1/stakeholders/{stakeholder_id}/replace"]["post"][
            "responses"
        ]["200"]["content"]["application/json"]["schema"]
        assert advertised, "Replacement success must advertise its assignment response"
        if "$ref" in advertised:
            advertised = spec["components"]["schemas"][advertised["$ref"].rsplit("/", 1)[-1]]
        assert set(advertised["properties"]) == expected_fields
        assert set(advertised["required"]) == expected_fields
        for field in ("id", "user_id", "role", "role_label"):
            assert advertised["properties"][field]["type"] == "string"
        assert {
            entry["type"] for entry in advertised["properties"]["user_display_name"]["anyOf"]
        } == {
            "string",
            "null",
        }

    @pytest.mark.parametrize("definition_state", ["archived", "legacy"])
    async def test_replacement_distinguishes_archived_definition_from_legacy_fallback(
        self, client, db, stakeholders_env, definition_state
    ):
        env = stakeholders_env
        await create_role(
            db,
            key="assignment_manager",
            permissions={"inventory.view": True, "stakeholders.manage": True},
        )
        manager = await create_user(db, role="assignment_manager")
        await create_card_type(db, key="ReplacementType")
        if definition_state == "archived":
            definition = await create_stakeholder_role_def(
                db, card_type_key="ReplacementType", key="responsible"
            )
            definition.is_archived = True
        card = await create_card(db, card_type="ReplacementType")
        assignment = Stakeholder(card_id=card.id, user_id=env["member"].id, role="responsible")
        db.add(assignment)
        await db.flush()
        original_id, card_id = assignment.id, card.id
        old_holder_id, new_holder_id = env["member"].id, env["viewer"].id
        response = await client.post(
            f"/api/v1/stakeholders/{original_id}/replace",
            json={"user_id": str(new_holder_id)},
            headers=auth_headers(manager),
        )
        if definition_state == "archived":
            assert response.status_code == 422, response.text
            assert response.json()["detail"] == "Stakeholder role is unavailable for this card type"
            expected_holder = old_holder_id
        else:
            assert response.status_code == 200, response.text
            assert response.json()["user_id"] == str(new_holder_id)
            expected_holder = new_holder_id
        rows = (await db.scalars(select(Stakeholder).where(Stakeholder.card_id == card_id))).all()
        assert [(row.role, row.user_id) for row in rows] == [("responsible", expected_holder)]

    @pytest.mark.parametrize("target", ["inactive", "expired", "missing", "malformed"])
    async def test_failed_replacement_keeps_original(
        self, client, db, required_assignment_env, target
    ):
        env = required_assignment_env
        person = env["viewer"]
        if target == "inactive":
            person.is_active = False
        elif target == "expired":
            person.access_expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        await db.flush()
        person_id = (
            str(uuid.uuid4())
            if target == "missing"
            else "bad-id"
            if target == "malformed"
            else str(person.id)
        )
        original_id = env["assignment"].id
        response = await client.post(
            f"/api/v1/stakeholders/{original_id}/replace",
            json={"user_id": person_id},
            headers=auth_headers(env["admin"]),
        )
        assert response.status_code == 422, response.text
        original = await db.get(Stakeholder, original_id, populate_existing=True)
        assert original is not None and original.user_id == env["member"].id

    async def test_replacement_requires_ordinary_management(
        self, client, db, required_assignment_env
    ):
        env = required_assignment_env
        response = await client.post(
            f"/api/v1/stakeholders/{env['assignment'].id}/replace",
            json={"user_id": str(env["viewer"].id)},
            headers=auth_headers(env["viewer"]),
        )
        assert response.status_code == 403, response.text

    @pytest.mark.parametrize("dry_run", [True, False])
    async def test_bulk_remove_by_assignment_id_has_same_required_conflict(
        self, client, db, required_assignment_env, dry_run
    ):
        env = required_assignment_env
        response = await client.post(
            "/api/v1/stakeholders/bulk",
            json={
                "dry_run": dry_run,
                "operations": [
                    {
                        "action": "remove",
                        "stakeholder_id": str(env["assignment"].id),
                    }
                ],
            },
            headers=auth_headers(env["admin"]),
        )
        assert response.status_code == 200, response.text
        row = response.json()["results"][0]
        assert row["status"] == "error"
        assert row["error_code"] == "required_stakeholder_last_holder"
        assert row["http_status"] == 409

    async def test_bulk_assignment_id_cannot_mix_tuple_addressing(
        self, client, db, required_assignment_env
    ):
        env = required_assignment_env
        response = await client.post(
            "/api/v1/stakeholders/bulk",
            json={
                "operations": [
                    {
                        "action": "remove",
                        "stakeholder_id": str(env["assignment"].id),
                        "card_id": str(env["card"].id),
                        "user_id": str(env["member"].id),
                        "role": "responsible",
                    }
                ]
            },
            headers=auth_headers(env["admin"]),
        )
        assert response.status_code == 422, response.text

    async def test_bulk_add_and_noop_return_authorized_assignment_id(
        self, client, db, required_assignment_env
    ):
        env = required_assignment_env
        operation = {
            "action": "add",
            "card_id": str(env["card"].id),
            "user_id": str(env["viewer"].id),
            "role": "observer",
        }
        assignment_id = None
        for status in ("added", "noop"):
            response = await client.post(
                "/api/v1/stakeholders/bulk",
                json={"operations": [operation]},
                headers=auth_headers(env["admin"]),
            )
            assert response.status_code == 200, response.text
            row = response.json()["results"][0]
            assert row["status"] == status
            if assignment_id is None:
                assignment_id = row["stakeholder_id"]
            assert row["stakeholder_id"] == assignment_id
        stored = await db.get(Stakeholder, uuid.UUID(assignment_id))
        assert (stored.user_id, stored.role) == (env["viewer"].id, "observer")


async def test_competing_required_holder_deletes_leave_one_committed_holder(
    test_engine, monkeypatch
):
    import asyncio

    from fastapi import HTTPException
    from sqlalchemy import delete, event
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.api.v1.stakeholders import delete_stakeholder
    from app.models.card import Card
    from app.models.card_type import CardType
    from app.models.event import Event
    from app.models.mutation_batch import MutationBatch
    from app.models.role import Role
    from app.models.user import User
    from app.services.event_bus import event_bus, request_batch_id

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    suffix = uuid.uuid4().hex[:10]
    type_key, role_key = "RequiredRace" + suffix, "required_race_" + suffix
    async with sessions() as setup:
        await create_role(
            setup,
            key=role_key,
            permissions={
                "inventory.view": True,
                "stakeholders.manage": True,
            },
        )
        await create_card_type(setup, key=type_key)
        definition = await create_stakeholder_role_def(setup, card_type_key=type_key)
        definition.is_required = True
        actor = await create_user(setup, role=role_key, email=f"actor-{suffix}@example.com")
        people = [
            await create_user(setup, role=role_key, email=f"holder-{n}-{suffix}@example.com")
            for n in (1, 2)
        ]
        card = await create_card(setup, card_type=type_key, user_id=actor.id)
        assignments = [
            Stakeholder(card_id=card.id, user_id=p.id, role="responsible") for p in people
        ]
        setup.add_all(assignments)
        await setup.commit()
        card_id, actor_id = card.id, actor.id
        assignment_ids = [row.id for row in assignments]
        user_ids = [actor.id, *(p.id for p in people)]

    first_paused, second_lock, release_first = asyncio.Event(), asyncio.Event(), asyncio.Event()
    original_publish = event_bus.publish

    async def publish(event_type, data, **kwargs):
        if event_type == "stakeholder.removed" and data.get("stakeholder_id") == str(
            assignment_ids[0]
        ):
            first_paused.set()
            await release_first.wait()
        return await original_publish(event_type, data, **kwargs)

    def observe_second_lock(connection, cursor, statement, parameters, context, executemany):
        if (
            connection.info.get("required_holder_second")
            and "cards" in statement
            and "FOR NO KEY UPDATE" in statement
        ):
            second_lock.set()

    async def remove(index):
        token = request_batch_id.set(None)
        try:
            async with sessions() as writer:
                if index == 1:
                    connection = await writer.connection()
                    connection.info["required_holder_second"] = True
                current_actor = await writer.get(User, actor_id)
                try:
                    await delete_stakeholder(
                        str(assignment_ids[index]), db=writer, user=current_actor
                    )
                    return 204
                except HTTPException as error:
                    await writer.rollback()
                    assert error.detail["code"] == "required_stakeholder_last_holder"
                    return error.status_code
        finally:
            request_batch_id.reset(token)

    monkeypatch.setattr(event_bus, "publish", publish)
    event.listen(test_engine.sync_engine, "before_cursor_execute", observe_second_lock)
    tasks = []
    try:
        tasks.append(asyncio.create_task(remove(0)))
        await asyncio.wait_for(first_paused.wait(), 10)
        tasks.append(asyncio.create_task(remove(1)))
        await asyncio.wait_for(second_lock.wait(), 10)
        assert not tasks[1].done()
        release_first.set()
        assert await asyncio.wait_for(asyncio.gather(*tasks), 15) == [204, 409]
        async with sessions() as reader:
            remaining = list(
                await reader.scalars(select(Stakeholder.id).where(Stakeholder.card_id == card_id))
            )
            assert remaining == [assignment_ids[1]]
    finally:
        release_first.set()
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        event.remove(test_engine.sync_engine, "before_cursor_execute", observe_second_lock)
        async with sessions() as cleanup:
            await cleanup.execute(delete(Event).where(Event.user_id == actor_id))
            await cleanup.execute(
                delete(MutationBatch).where(MutationBatch.actor_user_id == actor_id)
            )
            await cleanup.execute(delete(Card).where(Card.id == card_id))
            await cleanup.execute(delete(User).where(User.id.in_(user_ids)))
            await cleanup.execute(
                delete(StakeholderRoleDefinition).where(
                    StakeholderRoleDefinition.card_type_key == type_key
                )
            )
            await cleanup.execute(delete(CardType).where(CardType.key == type_key))
            await cleanup.execute(delete(Role).where(Role.key == role_key))
            await cleanup.commit()


class TestListStakeholderRoles:
    async def test_list_roles_requires_auth(self, client, db):
        """The role catalogue is for signed-in pickers only, like every other read here."""
        resp = await client.get("/api/v1/stakeholder-roles")
        assert resp.status_code == 401
        resp = await client.get("/api/v1/stakeholder-roles", params={"type_key": "Application"})
        assert resp.status_code == 401

    async def test_list_roles_empty(self, client, db):
        """Returns empty list when no role definitions exist."""
        headers = await _viewer_headers(db)
        resp = await client.get("/api/v1/stakeholder-roles", headers=headers)
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_list_roles_with_definitions(self, client, db, stakeholders_env):
        """Returns all unique roles across all types — to any signed-in user."""
        headers = auth_headers(stakeholders_env["viewer"])
        resp = await client.get("/api/v1/stakeholder-roles", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        keys = {r["key"] for r in data}
        assert "responsible" in keys
        assert "observer" in keys
        for role in data:
            assert "key" in role
            assert "label" in role

    async def test_list_roles_filtered_by_type_key(self, client, db, stakeholders_env):
        """Returns only roles for the specified type_key."""
        # Create a second type with a different role
        await create_card_type(db, key="ITComponent", label="IT Component")
        await create_stakeholder_role_def(
            db, card_type_key="ITComponent", key="itOwner", label="IT Owner"
        )

        resp = await client.get(
            "/api/v1/stakeholder-roles",
            params={"type_key": "Application"},
            headers=auth_headers(stakeholders_env["viewer"]),
        )
        assert resp.status_code == 200
        keys = {r["key"] for r in resp.json()}
        assert "responsible" in keys
        assert "observer" in keys
        assert "itOwner" not in keys

    async def test_list_roles_expose_colour(self, client, db, stakeholders_env):
        """Both branches carry `color` so pickers can render the role's dot."""
        headers = auth_headers(stakeholders_env["viewer"])
        for params in ({}, {"type_key": "Application"}):
            resp = await client.get("/api/v1/stakeholder-roles", params=params, headers=headers)
            assert resp.status_code == 200
            data = resp.json()
            assert data, params
            for role in data:
                assert "color" in role, params
            assert any(r["color"] for r in data), params

    async def test_list_roles_carry_the_description(self, client, db, stakeholders_env):
        """Both branches carry `description`, so the Stakeholders tab, the role
        picker and the Inventory headers can explain a role (#1351)."""
        await create_stakeholder_role_def(
            db,
            card_type_key="Application",
            key="contractOwner",
            label="Contract Owner",
            description="Signs and renews the vendor contract.",
        )
        headers = auth_headers(stakeholders_env["viewer"])
        for params in ({}, {"type_key": "Application"}):
            resp = await client.get("/api/v1/stakeholder-roles", params=params, headers=headers)
            assert resp.status_code == 200
            by_key = {r["key"]: r for r in resp.json()}
            assert by_key["contractOwner"]["description"] == (
                "Signs and renews the vendor contract."
            ), params
            assert by_key["responsible"]["description"] is None, params

    async def test_default_roles_have_no_description(self, client, db):
        await create_card_type(db, key="Application", label="Application")
        headers = await _viewer_headers(db)
        resp = await client.get(
            "/api/v1/stakeholder-roles", params={"type_key": "Application"}, headers=headers
        )
        assert resp.status_code == 200
        assert [r["description"] for r in resp.json()] == [None, None]

    async def test_default_roles_have_no_colour_but_still_carry_the_key(self, client, db):
        """The hardcoded fallback roles have no colour — the field must still be
        present (as null) so the frontend can skip the dot rather than crash."""
        await create_card_type(db, key="Application", label="Application")
        headers = await _viewer_headers(db)
        resp = await client.get(
            "/api/v1/stakeholder-roles", params={"type_key": "Application"}, headers=headers
        )
        assert resp.status_code == 200
        for role in resp.json():
            assert role["color"] is None

    async def test_list_roles_say_which_count_toward_quality(self, client, db):
        """A card lists passive roles apart from the owners (#1439)."""
        await create_card_type(db, key="Application", label="Application")
        await create_stakeholder_role_def(
            db, card_type_key="Application", key="responsible", label="Responsible"
        )
        await create_stakeholder_role_def(
            db,
            card_type_key="Application",
            key="watcher",
            label="Watcher",
            counts_for_quality=False,
        )
        headers = await _viewer_headers(db)
        resp = await client.get(
            "/api/v1/stakeholder-roles", params={"type_key": "Application"}, headers=headers
        )
        assert resp.status_code == 200
        assert {r["key"]: r["counts_for_quality"] for r in resp.json()} == {
            "responsible": True,
            "watcher": False,
        }

    async def test_fallback_roles_treat_observer_as_passive(self, client, db):
        await create_card_type(db, key="Application", label="Application")
        await create_card_type(
            db,
            key="Legacy",
            label="Legacy",
            stakeholder_roles=[
                {"key": "owner", "label": "Owner"},
                {"key": "observer", "label": "Observer"},
            ],
        )
        headers = await _viewer_headers(db)
        for type_key, expected in (
            ("Application", {"responsible": True, "observer": False}),
            ("Legacy", {"owner": True, "observer": False}),
        ):
            resp = await client.get(
                "/api/v1/stakeholder-roles", params={"type_key": type_key}, headers=headers
            )
            assert resp.status_code == 200
            assert {r["key"]: r["counts_for_quality"] for r in resp.json()} == expected

    async def test_list_roles_filtered_by_type_key_with_no_defs(self, client, db):
        """Falls back to defaults when no definitions exist for a type."""
        await create_card_type(db, key="Application", label="Application")
        headers = await _viewer_headers(db)
        resp = await client.get(
            "/api/v1/stakeholder-roles", params={"type_key": "Application"}, headers=headers
        )
        assert resp.status_code == 200
        data = resp.json()
        # Should fall back to default roles
        keys = {r["key"] for r in data}
        assert "responsible" in keys
        assert "observer" in keys


# ---------------------------------------------------------------------------
# GET /cards/{card_id}/stakeholders  (list stakeholders on a card)
# ---------------------------------------------------------------------------


class TestListStakeholders:
    async def test_list_stakeholders_empty(self, client, db, stakeholders_env):
        """Returns empty list when no stakeholders assigned."""
        admin = stakeholders_env["admin"]
        card = stakeholders_env["card"]
        resp = await client.get(
            f"/api/v1/cards/{card.id}/stakeholders",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_list_stakeholders_after_create(self, client, db, stakeholders_env):
        """Returns stakeholder data after creating one."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]

        # Create a stakeholder first
        create_resp = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json={"user_id": str(member.id), "role": "responsible"},
            headers=auth_headers(admin),
        )
        assert create_resp.status_code == 201

        # List and verify
        resp = await client.get(
            f"/api/v1/cards/{card.id}/stakeholders",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["user_id"] == str(member.id)
        assert data[0]["role"] == "responsible"
        assert data[0]["role_label"] == "Responsible"
        assert data[0]["user_display_name"] is not None
        assert data[0]["user_email"] is not None
        assert "id" in data[0]
        assert "created_at" in data[0]

    async def test_viewer_can_list_stakeholders(self, client, db, stakeholders_env):
        """Viewer role has stakeholders.view permission."""
        viewer = stakeholders_env["viewer"]
        card = stakeholders_env["card"]
        resp = await client.get(
            f"/api/v1/cards/{card.id}/stakeholders",
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# POST /cards/{card_id}/stakeholders  (create)
# ---------------------------------------------------------------------------


class TestCreateStakeholder:
    async def test_admin_can_create_stakeholder(self, client, db, stakeholders_env):
        """Admin can assign a stakeholder to a card."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]
        resp = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json={"user_id": str(member.id), "role": "responsible"},
            headers=auth_headers(admin),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["user_id"] == str(member.id)
        assert data["role"] == "responsible"
        assert data["role_label"] == "Responsible"
        assert "id" in data
        assert "user_display_name" in data

    async def test_a_role_holding_stakeholders_manage_can_create_stakeholder(
        self, client, db, stakeholders_env
    ):
        await create_role(
            db, key="assigner", label="Assigner", permissions={"stakeholders.manage": True}
        )
        assigner = await create_user(db, email="assigner@test.com", role="assigner")
        admin = stakeholders_env["admin"]
        card = stakeholders_env["card"]
        resp = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json={"user_id": str(admin.id), "role": "observer"},
            headers=auth_headers(assigner),
        )
        assert resp.status_code == 201
        assert resp.json()["role"] == "observer"

    async def test_member_cannot_make_themselves_cost_controller(
        self, client, db, stakeholders_env
    ):
        await create_stakeholder_role_def(
            db, card_type_key="Application", key="costController", label="Cost Controller"
        )
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]
        resp = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json={"user_id": str(member.id), "role": "costController"},
            headers=auth_headers(member),
        )
        assert resp.status_code == 403

    async def test_admin_can_assign_cost_controller(self, client, db, stakeholders_env):
        await create_stakeholder_role_def(
            db, card_type_key="Application", key="costController", label="Cost Controller"
        )
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]
        resp = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json={"user_id": str(member.id), "role": "costController"},
            headers=auth_headers(stakeholders_env["admin"]),
        )
        assert resp.status_code == 201

    async def test_duplicate_stakeholder_returns_409(self, client, db, stakeholders_env):
        """Same user + same role on the same card is rejected."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]
        payload = {"user_id": str(member.id), "role": "responsible"}
        resp1 = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json=payload,
            headers=auth_headers(admin),
        )
        assert resp1.status_code == 201

        resp2 = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json=payload,
            headers=auth_headers(admin),
        )
        assert resp2.status_code == 409

    async def test_same_user_different_role_allowed(self, client, db, stakeholders_env):
        """Same user can hold a different role on the same card."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]

        resp1 = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json={"user_id": str(member.id), "role": "responsible"},
            headers=auth_headers(admin),
        )
        assert resp1.status_code == 201

        resp2 = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json={"user_id": str(member.id), "role": "observer"},
            headers=auth_headers(admin),
        )
        assert resp2.status_code == 201

    async def test_invalid_role_returns_400(self, client, db, stakeholders_env):
        """Role key must be one of the defined stakeholder roles for the type."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]
        resp = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json={"user_id": str(member.id), "role": "nonexistent_role"},
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400

    async def test_card_not_found_returns_404(self, client, db, stakeholders_env):
        """Creating a stakeholder on a non-existent card returns 404."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        fake_card_id = uuid.uuid4()
        resp = await client.post(
            f"/api/v1/cards/{fake_card_id}/stakeholders",
            json={"user_id": str(member.id), "role": "responsible"},
            headers=auth_headers(admin),
        )
        assert resp.status_code == 404

    async def test_viewer_cannot_create_stakeholder(self, client, db, stakeholders_env):
        """Viewer role does not have stakeholders.manage permission."""
        viewer = stakeholders_env["viewer"]
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]
        resp = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json={"user_id": str(member.id), "role": "responsible"},
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# PATCH /stakeholders/{stakeholder_id}  (update)
# ---------------------------------------------------------------------------


class TestUpdateStakeholder:
    async def test_update_stakeholder_role(self, client, db, stakeholders_env):
        """Admin can update a stakeholder's role."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]

        # Create stakeholder
        create_resp = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json={"user_id": str(member.id), "role": "responsible"},
            headers=auth_headers(admin),
        )
        assert create_resp.status_code == 201
        stakeholder_id = create_resp.json()["id"]

        # Update role
        resp = await client.patch(
            f"/api/v1/stakeholders/{stakeholder_id}",
            json={"user_id": str(member.id), "role": "observer"},
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["role"] == "observer"
        assert data["role_label"] == "Observer"
        assert data["id"] == stakeholder_id

    async def test_update_with_invalid_role_returns_400(self, client, db, stakeholders_env):
        """Updating to an invalid role is rejected."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]

        create_resp = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json={"user_id": str(member.id), "role": "responsible"},
            headers=auth_headers(admin),
        )
        stakeholder_id = create_resp.json()["id"]

        resp = await client.patch(
            f"/api/v1/stakeholders/{stakeholder_id}",
            json={"user_id": str(member.id), "role": "nonexistent_role"},
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400

    async def test_update_nonexistent_returns_404(self, client, db, stakeholders_env):
        """Updating a non-existent stakeholder returns 404."""
        admin = stakeholders_env["admin"]
        fake_id = uuid.uuid4()
        resp = await client.patch(
            f"/api/v1/stakeholders/{fake_id}",
            json={"user_id": str(admin.id), "role": "observer"},
            headers=auth_headers(admin),
        )
        assert resp.status_code == 404

    async def test_viewer_cannot_update_stakeholder(self, client, db, stakeholders_env):
        """Viewer role cannot update stakeholders."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        viewer = stakeholders_env["viewer"]
        card = stakeholders_env["card"]

        create_resp = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json={"user_id": str(member.id), "role": "responsible"},
            headers=auth_headers(admin),
        )
        stakeholder_id = create_resp.json()["id"]

        resp = await client.patch(
            f"/api/v1/stakeholders/{stakeholder_id}",
            json={"user_id": str(member.id), "role": "observer"},
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# DELETE /stakeholders/{stakeholder_id}
# ---------------------------------------------------------------------------


class TestDeleteStakeholder:
    async def test_delete_stakeholder(self, client, db, stakeholders_env):
        """Admin can delete a stakeholder assignment."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]

        # Create stakeholder
        create_resp = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json={"user_id": str(member.id), "role": "responsible"},
            headers=auth_headers(admin),
        )
        assert create_resp.status_code == 201
        stakeholder_id = create_resp.json()["id"]

        # Delete
        resp = await client.delete(
            f"/api/v1/stakeholders/{stakeholder_id}",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 204

        # Verify it is gone
        list_resp = await client.get(
            f"/api/v1/cards/{card.id}/stakeholders",
            headers=auth_headers(admin),
        )
        assert list_resp.status_code == 200
        assert len(list_resp.json()) == 0

    async def test_delete_nonexistent_returns_404(self, client, db, stakeholders_env):
        """Deleting a non-existent stakeholder returns 404."""
        admin = stakeholders_env["admin"]
        fake_id = uuid.uuid4()
        resp = await client.delete(
            f"/api/v1/stakeholders/{fake_id}",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 404

    async def test_viewer_cannot_delete_stakeholder(self, client, db, stakeholders_env):
        """Viewer role cannot delete stakeholders."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        viewer = stakeholders_env["viewer"]
        card = stakeholders_env["card"]

        create_resp = await client.post(
            f"/api/v1/cards/{card.id}/stakeholders",
            json={"user_id": str(member.id), "role": "observer"},
            headers=auth_headers(admin),
        )
        stakeholder_id = create_resp.json()["id"]

        resp = await client.delete(
            f"/api/v1/stakeholders/{stakeholder_id}",
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# /cards/{card_id}/me/observe  (one-click self-observe)
# ---------------------------------------------------------------------------


class TestSelfObserve:
    async def test_viewer_can_self_observe(self, client, db, stakeholders_env):
        """A viewer without stakeholders.manage can add themselves as Observer."""
        viewer = stakeholders_env["viewer"]
        card = stakeholders_env["card"]
        resp = await client.post(
            f"/api/v1/cards/{card.id}/me/observe",
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["user_id"] == str(viewer.id)
        assert data["role"] == "observer"
        assert data["role_label"] == "Observer"

    async def test_self_observe_is_idempotent(self, client, db, stakeholders_env):
        """A second POST returns the same row instead of 409."""
        viewer = stakeholders_env["viewer"]
        card = stakeholders_env["card"]
        first = await client.post(
            f"/api/v1/cards/{card.id}/me/observe",
            headers=auth_headers(viewer),
        )
        assert first.status_code == 201
        first_id = first.json()["id"]

        second = await client.post(
            f"/api/v1/cards/{card.id}/me/observe",
            headers=auth_headers(viewer),
        )
        assert second.status_code == 201
        assert second.json()["id"] == first_id

    async def test_get_my_observe_status(self, client, db, stakeholders_env):
        """GET reports current state and role availability."""
        viewer = stakeholders_env["viewer"]
        card = stakeholders_env["card"]

        before = await client.get(
            f"/api/v1/cards/{card.id}/me/observe",
            headers=auth_headers(viewer),
        )
        assert before.status_code == 200
        assert before.json() == {
            "is_observer": False,
            "observer_role_available": True,
        }

        await client.post(
            f"/api/v1/cards/{card.id}/me/observe",
            headers=auth_headers(viewer),
        )

        after = await client.get(
            f"/api/v1/cards/{card.id}/me/observe",
            headers=auth_headers(viewer),
        )
        assert after.status_code == 200
        assert after.json() == {
            "is_observer": True,
            "observer_role_available": True,
        }

    async def test_self_unobserve_removes_row(self, client, db, stakeholders_env):
        """DELETE removes the observer row and a second call still returns 204."""
        viewer = stakeholders_env["viewer"]
        card = stakeholders_env["card"]
        await client.post(
            f"/api/v1/cards/{card.id}/me/observe",
            headers=auth_headers(viewer),
        )

        first = await client.delete(
            f"/api/v1/cards/{card.id}/me/observe",
            headers=auth_headers(viewer),
        )
        assert first.status_code == 204

        second = await client.delete(
            f"/api/v1/cards/{card.id}/me/observe",
            headers=auth_headers(viewer),
        )
        assert second.status_code == 204

        status = await client.get(
            f"/api/v1/cards/{card.id}/me/observe",
            headers=auth_headers(viewer),
        )
        assert status.json()["is_observer"] is False

    async def test_self_observe_card_not_found(self, client, db, stakeholders_env):
        """Observing a non-existent card returns 404."""
        viewer = stakeholders_env["viewer"]
        fake_id = uuid.uuid4()
        resp = await client.post(
            f"/api/v1/cards/{fake_id}/me/observe",
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 404

    async def test_self_observe_when_role_absent(self, client, db, stakeholders_env):
        """POST returns 409 observer_role_unavailable when the card type has no
        active Observer role; GET reports observer_role_available=False; DELETE
        still succeeds for any stale row."""
        admin = stakeholders_env["admin"]
        viewer = stakeholders_env["viewer"]
        await create_card_type(db, key="Provider", label="Provider")
        # No observer role is defined for "Provider" — only the fallback path
        # in `_roles_for_type` would inject one, but defining a non-observer
        # role suppresses the fallback.
        await create_stakeholder_role_def(
            db, card_type_key="Provider", key="responsible", label="Responsible"
        )
        provider_card = await create_card(
            db,
            card_type="Provider",
            name="No-Observer Provider",
            user_id=admin.id,
        )

        status = await client.get(
            f"/api/v1/cards/{provider_card.id}/me/observe",
            headers=auth_headers(viewer),
        )
        assert status.status_code == 200
        assert status.json() == {
            "is_observer": False,
            "observer_role_available": False,
        }

        resp = await client.post(
            f"/api/v1/cards/{provider_card.id}/me/observe",
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 409
        assert resp.json()["detail"]["code"] == "observer_role_unavailable"

        # Stale-row cleanup path: even if the role were later removed, DELETE
        # must always succeed (returns 204 whether or not a row exists).
        delete_resp = await client.delete(
            f"/api/v1/cards/{provider_card.id}/me/observe",
            headers=auth_headers(viewer),
        )
        assert delete_resp.status_code == 204


# ---------------------------------------------------------------------------
# POST /stakeholders/bulk  (batched add/remove, spreadsheet importer)
# ---------------------------------------------------------------------------


class TestBulkStakeholders:
    @pytest.mark.parametrize("dry_run", [False, True])
    @pytest.mark.parametrize("initial_binding", [False, True])
    async def test_bulk_email_add_keeps_the_locked_account_binding(
        self, client, db, stakeholders_env, monkeypatch, dry_run, initial_binding
    ):
        from app.services import stakeholder_service

        env = stakeholders_env
        card_id = env["card"].id
        original_id = env["member"].id
        rebound_id = env["viewer"].id
        email = env["member"].email if initial_binding else "new-binding@test.com"
        real_lock = stakeholder_service.lock_stakeholder_users

        async def rebind_before_lock(session, user_ids, **kwargs):
            assert set(user_ids) == ({original_id} if initial_binding else set())
            if initial_binding:
                env["member"].email = "moved-binding@test.com"
                await session.flush()
            env["viewer"].email = email
            await session.flush()
            await real_lock(session, user_ids, **kwargs)

        monkeypatch.setattr(stakeholder_service, "lock_stakeholder_users", rebind_before_lock)
        response = await client.post(
            "/api/v1/stakeholders/bulk",
            json={
                "dry_run": dry_run,
                "operations": [
                    {"card_id": str(card_id), "user_email": email.upper(), "role": "observer"}
                ],
            },
            headers=auth_headers(env["admin"]),
        )

        assert response.status_code == 200, response.text
        assert response.json() == {
            "results": [
                {
                    "row_index": 0,
                    "status": "error",
                    "error": f"User not found: {email.upper()}",
                    "error_code": None,
                    "http_status": None,
                    "stakeholder_id": None,
                }
            ],
            "added": 0,
            "removed": 0,
            "failed": 1,
            "dry_run": dry_run,
        }
        assert (
            await db.scalar(
                select(Stakeholder.id).where(
                    Stakeholder.card_id == card_id,
                    Stakeholder.user_id.in_([original_id, rebound_id]),
                )
            )
            is None
        )

    @pytest.mark.parametrize("dry_run", [False, True])
    async def test_bulk_preloads_missing_cards_without_exposing_hidden_cards(
        self, client, db, stakeholders_env, dry_run
    ):
        from sqlalchemy import event

        from app.models.card_type import CardType

        env = stakeholders_env
        card_type = await db.scalar(select(CardType).where(CardType.key == "Application"))
        card_type.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        missing_ids = [uuid.uuid4() for _ in range(3)]
        missing_lookups = []

        def observe(connection, cursor, statement, parameters, context, executemany):
            if "FROM cards" in statement and any(
                str(card_id) in str(parameters) for card_id in missing_ids
            ):
                missing_lookups.append(statement)

        bind = db.get_bind()
        event.listen(bind, "before_cursor_execute", observe)
        try:
            response = await client.post(
                "/api/v1/stakeholders/bulk",
                json={
                    "dry_run": dry_run,
                    "operations": [
                        {
                            "card_id": str(card_id),
                            "user_id": str(env["viewer"].id),
                            "role": "observer",
                        }
                        for card_id in [env["card"].id, *missing_ids]
                    ],
                },
                headers=auth_headers(env["viewer"]),
            )
        finally:
            event.remove(bind, "before_cursor_execute", observe)

        assert response.status_code == 200, response.text
        assert response.json() == {
            "results": [
                {
                    "row_index": index,
                    "status": "error",
                    "error": "Card not found",
                    "error_code": None,
                    "http_status": 404,
                    "stakeholder_id": None,
                }
                for index in range(4)
            ],
            "added": 0,
            "removed": 0,
            "failed": 4,
            "dry_run": dry_run,
        }
        assert len(missing_lookups) == 1

    async def test_bulk_add_by_id_and_email(self, client, db, stakeholders_env):
        """Ops may reference the user by user_id or (case-insensitive) email."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        viewer = stakeholders_env["viewer"]
        card = stakeholders_env["card"]
        resp = await client.post(
            "/api/v1/stakeholders/bulk",
            json={
                "operations": [
                    {"card_id": str(card.id), "user_id": str(member.id), "role": "responsible"},
                    {"card_id": str(card.id), "user_email": "VIEWER@test.com", "role": "observer"},
                ]
            },
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["added"] == 2
        assert data["removed"] == 0
        assert data["failed"] == 0
        assert data["dry_run"] is False
        assert [r["status"] for r in data["results"]] == ["added", "added"]

        list_resp = await client.get(
            f"/api/v1/cards/{card.id}/stakeholders", headers=auth_headers(admin)
        )
        by_user = {s["user_id"]: s["role"] for s in list_resp.json()}
        assert by_user[str(member.id)] == "responsible"
        assert by_user[str(viewer.id)] == "observer"

    async def test_bulk_add_duplicate_is_noop(self, client, db, stakeholders_env):
        """Adding an assignment that already exists reports noop, not error."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]
        op = {"card_id": str(card.id), "user_id": str(member.id), "role": "responsible"}
        first = await client.post(
            "/api/v1/stakeholders/bulk",
            json={"operations": [op]},
            headers=auth_headers(admin),
        )
        assert first.json()["added"] == 1

        second = await client.post(
            "/api/v1/stakeholders/bulk",
            json={"operations": [op]},
            headers=auth_headers(admin),
        )
        data = second.json()
        assert data["added"] == 0
        assert data["results"][0]["status"] == "noop"

    async def test_bulk_remove(self, client, db, stakeholders_env):
        """Remove deletes an existing assignment; removing again is a noop."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]
        add = {"card_id": str(card.id), "user_id": str(member.id), "role": "responsible"}
        await client.post(
            "/api/v1/stakeholders/bulk",
            json={"operations": [add]},
            headers=auth_headers(admin),
        )

        remove = {**add, "action": "remove"}
        resp = await client.post(
            "/api/v1/stakeholders/bulk",
            json={"operations": [remove]},
            headers=auth_headers(admin),
        )
        data = resp.json()
        assert data["removed"] == 1
        assert data["results"][0]["status"] == "removed"

        again = await client.post(
            "/api/v1/stakeholders/bulk",
            json={"operations": [remove]},
            headers=auth_headers(admin),
        )
        assert again.json()["results"][0]["status"] == "noop"

        list_resp = await client.get(
            f"/api/v1/cards/{card.id}/stakeholders", headers=auth_headers(admin)
        )
        assert list_resp.json() == []

    async def test_bulk_mixed_batch_partial_success(self, client, db, stakeholders_env):
        """Bad rows fail individually without rolling back good rows."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]
        resp = await client.post(
            "/api/v1/stakeholders/bulk",
            json={
                "operations": [
                    {
                        "row_index": 10,
                        "card_id": str(card.id),
                        "user_id": str(member.id),
                        "role": "responsible",
                    },
                    {
                        "row_index": 11,
                        "card_id": str(card.id),
                        "user_id": str(member.id),
                        "role": "nonexistent_role",
                    },
                    {
                        "row_index": 12,
                        "card_id": str(card.id),
                        "user_email": "ghost@test.com",
                        "role": "observer",
                    },
                    {
                        "row_index": 13,
                        "card_id": str(uuid.uuid4()),
                        "user_id": str(member.id),
                        "role": "responsible",
                    },
                ]
            },
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["added"] == 1
        assert data["failed"] == 3
        by_row = {r["row_index"]: r for r in data["results"]}
        assert by_row[10]["status"] == "added"
        assert "Invalid role" in by_row[11]["error"]
        assert "User not found" in by_row[12]["error"]
        assert by_row[13]["error"] == "Card not found"

        list_resp = await client.get(
            f"/api/v1/cards/{card.id}/stakeholders", headers=auth_headers(admin)
        )
        assert len(list_resp.json()) == 1

    async def test_bulk_preview_omits_transient_ids_and_apply_returns_persisted_id(
        self, client, db, stakeholders_env
    ):
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]
        op = {"card_id": str(card.id), "user_id": str(member.id), "role": "responsible"}
        headers = auth_headers(admin)
        preview = await client.post(
            "/api/v1/stakeholders/bulk",
            json={"operations": [op, op], "dry_run": True},
            headers=headers,
        )
        assert preview.status_code == 200
        assert [row["status"] for row in preview.json()["results"]] == ["added", "noop"]
        assert all(row["stakeholder_id"] is None for row in preview.json()["results"])
        current = await client.get(f"/api/v1/cards/{card.id}/stakeholders", headers=headers)
        assert current.json() == []

        applied = await client.post(
            "/api/v1/stakeholders/bulk", json={"operations": [op, op]}, headers=headers
        )
        assert applied.status_code == 200
        [added, repeated] = applied.json()["results"]
        assert added["status"] == "added"
        assert repeated["status"] == "noop"
        assert added["stakeholder_id"] == repeated["stakeholder_id"]
        current = await client.get(f"/api/v1/cards/{card.id}/stakeholders", headers=headers)
        assert added["stakeholder_id"] == current.json()[0]["id"]

    async def test_bulk_dry_run_persists_nothing(self, client, db, stakeholders_env):
        """dry_run validates and reports but rolls everything back."""
        admin = stakeholders_env["admin"]
        member = stakeholders_env["member"]
        card = stakeholders_env["card"]
        resp = await client.post(
            "/api/v1/stakeholders/bulk",
            json={
                "operations": [
                    {"card_id": str(card.id), "user_id": str(member.id), "role": "responsible"}
                ],
                "dry_run": True,
            },
            headers=auth_headers(admin),
        )
        data = resp.json()
        assert data["dry_run"] is True
        assert data["added"] == 1

        list_resp = await client.get(
            f"/api/v1/cards/{card.id}/stakeholders", headers=auth_headers(admin)
        )
        assert list_resp.json() == []

    async def test_bulk_viewer_gets_per_op_permission_errors(self, client, db, stakeholders_env):
        """A caller without stakeholders.manage fails per-op, changes nothing."""
        admin = stakeholders_env["admin"]
        viewer = stakeholders_env["viewer"]
        card = stakeholders_env["card"]
        resp = await client.post(
            "/api/v1/stakeholders/bulk",
            json={
                "operations": [
                    {"card_id": str(card.id), "user_id": str(viewer.id), "role": "observer"}
                ]
            },
            headers=auth_headers(viewer),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["failed"] == 1
        assert data["results"][0]["error"] == "Not enough permissions"

        list_resp = await client.get(
            f"/api/v1/cards/{card.id}/stakeholders", headers=auth_headers(admin)
        )
        assert list_resp.json() == []

    async def test_bulk_requires_user_reference(self, client, db, stakeholders_env):
        """An op with neither user_id nor user_email is rejected at validation."""
        admin = stakeholders_env["admin"]
        card = stakeholders_env["card"]
        resp = await client.post(
            "/api/v1/stakeholders/bulk",
            json={"operations": [{"card_id": str(card.id), "role": "responsible"}]},
            headers=auth_headers(admin),
        )
        assert resp.status_code == 422
