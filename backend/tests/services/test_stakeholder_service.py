"""Unit tests for ``app/services/stakeholder_service.py``."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.exc import SAWarning

from app.models.card import Card
from app.models.event import Event
from app.models.stakeholder import Stakeholder
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.models.user import User
from app.services import stakeholder_service
from app.services.permission_service import PermissionService
from app.services.stakeholder_service import remove_user_assignments, role_label_for
from tests.conftest import (
    create_card,
    create_card_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
    write_behind_session,
)


class TestRolesForType:
    async def test_definitions_ordered_active_only_with_exact_shape(self, db):
        await create_card_type(db, key="Application", label="Application")
        await create_card_type(db, key="Other", label="Other")
        b = await create_stakeholder_role_def(
            db, card_type_key="Application", key="bRole", label="B", sort_order=1, color="#111111"
        )
        b.translations = {"it": "Bi"}
        b.is_required = True
        await create_stakeholder_role_def(
            db, card_type_key="Application", key="aRole", label="A", sort_order=2, color="#222222"
        )
        await create_stakeholder_role_def(
            db, card_type_key="Application", key="gone", label="G", sort_order=0, is_archived=True
        )
        await create_stakeholder_role_def(
            db, card_type_key="Other", key="elsewhere", label="E", sort_order=0
        )
        await db.flush()

        roles = await stakeholder_service.roles_for_type(db, "Application")
        assert roles == [
            {
                "key": "bRole",
                "label": "B",
                "color": "#111111",
                "description": None,
                "translations": {"it": "Bi"},
                "is_required": True,
                "counts_for_quality": True,
            },
            {
                "key": "aRole",
                "label": "A",
                "color": "#222222",
                "description": None,
                "translations": {},
                "is_required": False,
                "counts_for_quality": True,
            },
        ]

    async def test_falls_back_to_legacy_jsonb_when_no_definitions(self, db):
        legacy = [{"key": "custom", "label": "Custom"}]
        await create_card_type(db, key="Application", label="Application", stakeholder_roles=legacy)
        assert await stakeholder_service.roles_for_type(db, "Application") == [
            {"key": "custom", "label": "Custom", "counts_for_quality": True, "is_required": False}
        ]

    async def test_all_archived_falls_back_to_legacy(self, db):
        legacy = [{"key": "custom", "label": "Custom"}]
        await create_card_type(db, key="Application", label="Application", stakeholder_roles=legacy)
        await create_stakeholder_role_def(
            db, card_type_key="Application", key="old", label="Old", is_archived=True
        )
        assert await stakeholder_service.roles_for_type(db, "Application") == [
            {"key": "custom", "label": "Custom", "counts_for_quality": True, "is_required": False}
        ]

    async def test_builtin_defaults_when_nothing_defined(self, db):
        await create_card_type(db, key="Application", label="Application", stakeholder_roles=[])
        expected = [
            {
                "key": "responsible",
                "label": "Responsible",
                "counts_for_quality": True,
                "is_required": False,
            },
            {
                "key": "observer",
                "label": "Observer",
                "counts_for_quality": False,
                "is_required": False,
            },
        ]
        assert await stakeholder_service.roles_for_type(db, "Application") == expected
        assert await stakeholder_service.roles_for_type(db, "NoSuchType") == expected


def test_role_labels_maps_key_to_label():
    roles = [{"key": "a", "label": "A"}, {"key": "b", "label": "B", "color": "x"}]
    assert stakeholder_service.role_labels(roles) == {"a": "A", "b": "B"}
    assert stakeholder_service.role_labels([]) == {}


class _Bus:
    def __init__(self):
        self.calls = []

    async def publish(self, event_type, payload, **kwargs):
        self.calls.append((event_type, payload, kwargs))


class TestPublishStakeholderEvent:
    async def _row(self, db):
        card = await create_card(db, name="App")
        user = await create_user(db, role="member")
        row = Stakeholder(card_id=card.id, user_id=user.id, role="responsible")
        db.add(row)
        await db.flush()
        return card, user, row

    async def test_payload_and_kwargs(self, db, monkeypatch):
        bus = _Bus()
        monkeypatch.setattr(stakeholder_service, "event_bus", bus)
        card, user, row = await self._row(db)
        actor = uuid.uuid4()

        await stakeholder_service.publish_stakeholder_event(
            db,
            "stakeholder.added",
            row,
            role_label="Responsible",
            user_display_name="Ada",
            actor_id=actor,
        )
        [(event_type, payload, kwargs)] = bus.calls
        assert event_type == "stakeholder.added"
        assert payload == {
            "stakeholder_id": str(row.id),
            "user_id": str(user.id),
            "user_display_name": "Ada",
            "role": "responsible",
            "role_label": "Responsible",
            "summary": "Ada · Responsible",
        }
        assert kwargs == {"db": db, "card_id": card.id, "user_id": actor, "deferred_messages": None}

    async def test_summary_falls_back_to_user_and_extra_merges(self, db, monkeypatch):
        bus = _Bus()
        monkeypatch.setattr(stakeholder_service, "event_bus", bus)
        _, _, row = await self._row(db)
        await stakeholder_service.publish_stakeholder_event(
            db,
            "stakeholder.role_changed",
            row,
            role_label="Observer",
            user_display_name=None,
            actor_id=None,
            extra={"old_role": "responsible", "role": "overridden"},
        )
        [(_, payload, kwargs)] = bus.calls
        assert payload["summary"] == "User · Observer"
        assert payload["user_display_name"] is None
        assert payload["old_role"] == "responsible"
        assert payload["role"] == "overridden"
        assert kwargs["user_id"] is None

    async def test_empty_extra_changes_nothing(self, db, monkeypatch):
        bus = _Bus()
        monkeypatch.setattr(stakeholder_service, "event_bus", bus)
        _, _, row = await self._row(db)
        await stakeholder_service.publish_stakeholder_event(
            db, "x", row, role_label="R", user_display_name="A", actor_id=None, extra={}
        )
        assert set(bus.calls[0][1]) == {
            "stakeholder_id",
            "user_id",
            "user_display_name",
            "role",
            "role_label",
            "summary",
        }


class TestFindAssignment:
    async def test_matches_only_exact_triple(self, db):
        card = await create_card(db, name="A")
        other_card = await create_card(db, name="B")
        user = await create_user(db, role="member")
        other_user = await create_user(db, role="member")
        row = Stakeholder(card_id=card.id, user_id=user.id, role="responsible")
        db.add(row)
        await db.flush()

        found = await stakeholder_service.find_assignment(db, card.id, user.id, "responsible")
        assert found is not None and found.id == row.id
        assert (
            await stakeholder_service.find_assignment(db, other_card.id, user.id, "responsible")
            is None
        )
        assert (
            await stakeholder_service.find_assignment(db, card.id, other_user.id, "responsible")
            is None
        )
        assert await stakeholder_service.find_assignment(db, card.id, user.id, "observer") is None


async def test_rescore_after_change_rescores_that_card(db, monkeypatch):
    seen = []

    async def fake(db_, ids):
        seen.append((db_, ids))

    monkeypatch.setattr(stakeholder_service, "rescore_cards", fake)
    cid = uuid.uuid4()
    await stakeholder_service.rescore_after_stakeholder_change(db, cid)
    assert seen == [(db, [cid])]


class TestRolesForTypeLegacyFallback:
    async def test_non_dict_legacy_entries_are_ignored(self, db):
        await create_card_type(
            db,
            key="Application",
            label="Application",
            stakeholder_roles=["owner", None, {"key": "lead", "label": "Lead"}],
        )
        await db.flush()

        roles = await stakeholder_service.roles_for_type(db, "Application")
        assert [r["key"] for r in roles] == ["lead"]


async def test_custom_type_even_with_builtin_key_has_no_implicit_owner_approval(db):
    from sqlalchemy import select

    from app.models.stakeholder_role_definition import StakeholderRoleDefinition

    await create_card_type(db, key="Application", built_in=False)
    explicit = await create_stakeholder_role_def(
        db,
        card_type_key="Application",
        key="businessOwner",
        permissions={"card.approval_status": True},
    )
    roles = [{"key": key} for key in ("businessOwner", "technicalApplicationOwner", "responsible")]
    added = await stakeholder_service.ensure_role_definitions(db, "Application", roles)
    assert added == ["technicalApplicationOwner", "responsible"]
    permissions = {
        row.key: row.permissions
        for row in await db.scalars(
            select(StakeholderRoleDefinition).filter_by(card_type_key="Application")
        )
    }
    assert permissions["businessOwner"] == explicit.permissions == {"card.approval_status": True}
    assert permissions["responsible"]["card.approval_status"]
    assert not permissions["technicalApplicationOwner"].get("card.approval_status")


class TestAssignAndRemove:
    @staticmethod
    def _allow(_type_key: str) -> None:
        return None

    @staticmethod
    async def _env(db, *, required: bool = False):
        await create_card_type(db, key="Application", label="Application")
        card = await create_card(db, card_type="Application", name="Billing")
        role = await create_stakeholder_role_def(
            db, card_type_key="Application", key="owner", label="Owner"
        )
        role.is_required = required
        user = await create_user(db, role="member", display_name="Uma")
        await db.flush()
        return card, user

    async def test_assign_is_idempotent(self, db):
        card, user = await self._env(db)
        first, created = await stakeholder_service.assign_stakeholder(
            db,
            card_id=card.id,
            user_id=user.id,
            role="owner",
            actor_id=None,
            check_card_type=self._allow,
        )
        again, created_again = await stakeholder_service.assign_stakeholder(
            db,
            card_id=card.id,
            user_id=user.id,
            role="owner",
            actor_id=None,
            check_card_type=self._allow,
        )
        assert (created, created_again) == (True, False)
        assert again.id == first.id
        rows = (await db.execute(select(Stakeholder).where(Stakeholder.card_id == card.id))).all()
        assert len(rows) == 1

    async def test_assign_refuses_role_not_on_type(self, db):
        card, user = await self._env(db)
        with pytest.raises(stakeholder_service.StakeholderWriteError, match="Invalid role 'ceo'"):
            await stakeholder_service.assign_stakeholder(
                db,
                card_id=card.id,
                user_id=user.id,
                role="ceo",
                actor_id=None,
                check_card_type=self._allow,
            )
        assert stakeholder_service.StakeholderWriteError.__mro__[1] is ValueError
        assert await stakeholder_service.find_assignment(db, card.id, user.id, "ceo") is None
        assert (
            await db.execute(select(Event).where(Event.event_type == "stakeholder.added"))
        ).first() is None

    async def test_remove_refuses_last_required_holder(self, db):
        card, user = await self._env(db, required=True)
        await stakeholder_service.assign_stakeholder(
            db,
            card_id=card.id,
            user_id=user.id,
            role="owner",
            actor_id=None,
            check_card_type=self._allow,
        )
        with pytest.raises(HTTPException) as refused:
            await stakeholder_service.remove_stakeholder(
                db,
                card_id=card.id,
                user_id=user.id,
                role="owner",
                actor_id=None,
                check_card_type=self._allow,
            )
        assert refused.value.detail["code"] == "required_stakeholder_last_holder"
        assert await stakeholder_service.find_assignment(db, card.id, user.id, "owner")

    async def test_remove_returns_whether_a_row_went(self, db):
        card, user = await self._env(db)
        kwargs = {
            "card_id": card.id,
            "user_id": user.id,
            "role": "owner",
            "actor_id": None,
            "check_card_type": self._allow,
        }
        assert await stakeholder_service.remove_stakeholder(db, **kwargs) is False
        await stakeholder_service.assign_stakeholder(db, **kwargs)
        assert await stakeholder_service.remove_stakeholder(db, **kwargs) is True
        assert await stakeholder_service.find_assignment(db, card.id, user.id, "owner") is None

    async def test_assign_publishes_event_and_rescores(self, db, monkeypatch):
        card, user = await self._env(db)
        rescored: list[uuid.UUID] = []
        real = stakeholder_service.rescore_after_stakeholder_change

        async def spy(session, card_id):
            rescored.append(card_id)
            await real(session, card_id)

        monkeypatch.setattr(stakeholder_service, "rescore_after_stakeholder_change", spy)
        actor = await create_user(db, role="admin", display_name="Ada")
        await stakeholder_service.assign_stakeholder(
            db,
            card_id=card.id,
            user_id=user.id,
            role="owner",
            actor_id=actor.id,
            check_card_type=self._allow,
        )
        event = (
            await db.execute(select(Event).where(Event.event_type == "stakeholder.added"))
        ).scalar_one()
        assert event.card_id == card.id
        assert event.user_id == actor.id
        assert event.data["role_label"] == "Owner"
        assert event.data["user_display_name"] == "Uma"
        assert "ext" not in event.data
        assert rescored == [card.id]

    async def test_check_card_type_refusal_writes_nothing(self, db):
        card, user = await self._env(db)
        seen: list[str] = []

        def refuse(type_key: str) -> None:
            seen.append(type_key)
            raise ValueError("no")

        with pytest.raises(ValueError, match="no"):
            await stakeholder_service.assign_stakeholder(
                db,
                card_id=card.id,
                user_id=user.id,
                role="owner",
                actor_id=None,
                check_card_type=refuse,
            )
        assert seen == ["Application"]
        assert await stakeholder_service.find_assignment(db, card.id, user.id, "owner") is None
        assert (
            await db.execute(select(Event).where(Event.event_type == "stakeholder.added"))
        ).first() is None

    async def test_check_card_type_refusal_after_the_locks_writes_nothing(self, db):
        card, user = await self._env(db)
        calls: list[str] = []

        def refuse_second(type_key: str) -> None:
            calls.append(type_key)
            if len(calls) == 2:
                raise ValueError("changed under the lock")

        with pytest.raises(ValueError, match="changed under the lock"):
            await stakeholder_service.assign_stakeholder(
                db,
                card_id=card.id,
                user_id=user.id,
                role="owner",
                actor_id=None,
                check_card_type=refuse_second,
            )
        assert calls == ["Application", "Application"]
        assert await stakeholder_service.find_assignment(db, card.id, user.id, "owner") is None
        assert (
            await db.execute(select(Event).where(Event.event_type == "stakeholder.added"))
        ).first() is None

    async def test_check_card_type_runs_before_and_after_the_locks(self, db):
        card, user = await self._env(db)
        seen: list[str] = []
        await stakeholder_service.assign_stakeholder(
            db,
            card_id=card.id,
            user_id=user.id,
            role="owner",
            actor_id=None,
            check_card_type=seen.append,
        )
        await stakeholder_service.remove_stakeholder(
            db,
            card_id=card.id,
            user_id=user.id,
            role="owner",
            actor_id=None,
            check_card_type=seen.append,
        )
        assert seen == ["Application"] * 4

    async def test_event_extra_reaches_the_event(self, db):
        card, user = await self._env(db)
        kwargs = {
            "card_id": card.id,
            "user_id": user.id,
            "role": "owner",
            "actor_id": None,
            "check_card_type": self._allow,
            "event_extra": {"origin_tag": "x"},
        }
        await stakeholder_service.assign_stakeholder(db, **kwargs)
        await stakeholder_service.remove_stakeholder(db, **kwargs)
        events = (
            (
                await db.execute(
                    select(Event).where(
                        Event.event_type.in_(["stakeholder.added", "stakeholder.removed"])
                    )
                )
            )
            .scalars()
            .all()
        )
        assert {e.event_type for e in events} == {"stakeholder.added", "stakeholder.removed"}
        assert all(e.data["origin_tag"] == "x" for e in events)


LABELS = {"Application": {"owner": "Business Owner"}, "Bare": {}}


# ── role_label_for ──────────────────────────────────────────────────────


def test_a_defined_role_is_named_by_its_label():
    assert role_label_for(LABELS, "Application", "owner") == "Business Owner"


def test_a_role_the_type_does_not_define_is_named_by_its_key():
    assert role_label_for(LABELS, "Application", "ghost") == "ghost"
    assert role_label_for(LABELS, "Bare", "owner") == "owner"


def test_a_type_the_map_does_not_hold_names_the_role_by_its_key():
    assert role_label_for(LABELS, "Retired", "owner") == "owner"


# ── remove_user_assignments ─────────────────────────────────────────────


@pytest.fixture
async def env(db):
    await create_card_type(db, key="Application", label="Application")
    await create_stakeholder_role_def(db, card_type_key="Application", key="owner", label="Owner")
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="responsible", label="Accountable"
    )
    # No definition row: the two default roles stand in.
    await create_card_type(db, key="Bare", label="Bare")
    # Hidden: not among the types whose roles are read at all.
    await create_card_type(db, key="Retired", label="Retired", is_hidden=True)
    actor = await create_user(db, email="admin@test.com", role="admin")
    leaver = await create_user(db, email="leaver@test.com", display_name="Lee")
    return actor, leaver


async def _hold(db, user, card, *roles):
    for role in roles:
        db.add(Stakeholder(card_id=card.id, user_id=user.id, role=role))
    await db.flush()


async def _removed(db):
    rows = await db.execute(
        select(Event.card_id, Event.user_id, Event.data)
        .where(Event.event_type == "stakeholder.removed")
        .order_by(Event.created_at)
    )
    return rows.all()


async def test_each_removal_is_evented_by_the_acting_user_with_the_role_label(db, env):
    actor, leaver = env
    app = await create_card(db, card_type="Application", name="App")
    bare = await create_card(db, card_type="Bare", name="Bare card")
    retired = await create_card(db, card_type="Retired", name="Old card")
    await _hold(db, leaver, app, "owner", "ghost")
    await _hold(db, leaver, bare, "responsible", "ghost")
    await _hold(db, leaver, retired, "owner")

    touched = await remove_user_assignments(db, [leaver], actor_id=actor.id, deferred_messages=[])

    assert touched == {app.id, bare.id, retired.id}
    await db.flush()
    events = await _removed(db)
    assert {(cid, data["role"]): data["role_label"] for cid, _, data in events} == {
        (app.id, "owner"): "Owner",
        # Not a role of the type: its key names it.
        (app.id, "ghost"): "ghost",
        # A type without definition rows is labelled from the defaults.
        (bare.id, "responsible"): "Responsible",
        (bare.id, "ghost"): "ghost",
        # A hidden type's roles are not read: the key names it.
        (retired.id, "owner"): "owner",
    }
    assert {uid for _, uid, _ in events} == {actor.id}
    assert {data["user_display_name"] for _, _, data in events} == {"Lee"}
    left = await db.execute(select(Stakeholder).where(Stakeholder.user_id == leaver.id))
    # Users and assignments are deleted together by the caller, after the events.
    assert len(left.all()) == 5


async def test_removals_are_evented_card_by_card_then_role_by_role(db, env):
    actor, leaver = env
    first = await create_card(db, card_type="Application", name="First")
    second = await create_card(db, card_type="Application", name="Second")
    # Held in the reverse of the event order, on both cards.
    for card in (second, first):
        await _hold(db, leaver, card, "responsible", "owner")

    await remove_user_assignments(db, [leaver], actor_id=actor.id, deferred_messages=[])

    await db.flush()
    by_id = sorted([first.id, second.id])
    assert [(cid, data["role"]) for cid, _, data in await _removed(db)] == [
        (by_id[0], "owner"),
        (by_id[0], "responsible"),
        (by_id[1], "owner"),
        (by_id[1], "responsible"),
    ]


async def test_no_users_and_no_assignments_touch_nothing(db, env):
    actor, leaver = env
    assert await remove_user_assignments(db, [], actor_id=actor.id, deferred_messages=[]) == set()
    assert (
        await remove_user_assignments(db, [leaver], actor_id=actor.id, deferred_messages=[])
        == set()
    )
    assert await _removed(db) == []


# ── exact refusals and the edges of each write ──────────────────────────


def _refusal(exc_info):
    return exc_info.value.status_code, exc_info.value.detail


@pytest.fixture
def instants(monkeypatch):
    """The cutoffs handed to the eligibility rule."""
    seen: list[datetime] = []
    real = stakeholder_service.eligible_stakeholder_user

    def spy(now):
        seen.append(now)
        return real(now)

    monkeypatch.setattr(stakeholder_service, "eligible_stakeholder_user", spy)
    return seen


@pytest.fixture
def rescored(monkeypatch):
    seen: list[tuple] = []
    real = stakeholder_service.rescore_cards

    async def spy(db, ids, **kwargs):
        seen.append((ids, kwargs))
        return await real(db, ids, **kwargs)

    monkeypatch.setattr(stakeholder_service, "rescore_cards", spy)
    return seen


async def _events(db, event_type):
    return list(await db.scalars(select(Event).where(Event.event_type == event_type)))


@pytest.mark.parametrize("passed, fresh", [({}, False), ({"fresh": True}, True)])
async def test_creation_management_asks_for_this_type_and_subtype(db, monkeypatch, passed, fresh):
    asked = []

    async def deny(*args, **kwargs):
        asked.append((args, kwargs))
        return False

    monkeypatch.setattr(PermissionService, "has_app_permission", deny)
    body = SimpleNamespace(type="Application", subtype="saas")
    actor = object()
    with pytest.raises(HTTPException) as refused:
        await stakeholder_service._require_creation_management(db, actor, body, **passed)
    assert asked == [
        (
            (db, actor, "stakeholders.manage"),
            {"card_type_key": "Application", "subtype": "saas", "fresh": fresh},
        )
    ]
    assert _refusal(refused) == (
        403,
        {
            "code": "stakeholder_assignment_permission_required",
            "message": "Managing stakeholders is required for optional or additional holders",
        },
    )


async def test_assign_names_the_missing_card_and_the_valid_roles(db):
    card = await create_card(db, name="A")
    await create_card_type(db, key="Application", label="Application")
    await create_stakeholder_role_def(db, card_type_key="Application", key="zed")
    await create_stakeholder_role_def(db, card_type_key="Application", key="alpha")
    user = await create_user(db, role="member")
    missing = uuid.uuid4()
    kwargs = {"user_id": user.id, "role": "ceo", "actor_id": None, "check_card_type": str}

    with pytest.raises(stakeholder_service.StakeholderWriteError) as refused:
        await stakeholder_service.assign_stakeholder(db, card_id=missing, **kwargs)
    assert str(refused.value) == f"Card {missing} not found"
    with pytest.raises(stakeholder_service.StakeholderWriteError) as refused:
        await stakeholder_service.assign_stakeholder(db, card_id=card.id, **kwargs)
    assert str(refused.value) == "Invalid role 'ceo' for Application (one of: alpha, zed)"


async def test_definitions_added_for_a_built_in_type(db):
    await create_card_type(db, key="Custom", built_in=False)
    await create_card_type(db, key="Application", built_in=True)
    long_key, long_label = "k" * 50, "L" * 201
    roles = [
        {"key": ""},
        {"key": 5},
        {"key": "technicalApplicationOwner"},
        {"key": long_key, "label": long_label},
    ]
    added = await stakeholder_service.ensure_role_definitions(db, "Application", roles)

    assert added == ["technicalApplicationOwner", long_key]
    rows = {
        row.key: row
        for row in await db.scalars(
            select(StakeholderRoleDefinition).filter_by(card_type_key="Application")
        )
    }
    assert set(rows) == set(added)
    assert rows["technicalApplicationOwner"].permissions["card.approval_status"] is True
    assert rows["technicalApplicationOwner"].translations == {}
    assert rows[long_key].label == "L" * 200


async def test_locked_assignment_answers_404_for_an_unknown_id(db):
    with pytest.raises(HTTPException) as refused:
        await stakeholder_service.locked_assignment(db, uuid.uuid4(), object())
    assert _refusal(refused) == (404, "Stakeholder not found")


async def _admin_and_row(db, role="responsible"):
    await create_role(db, key="admin", permissions={"*": True})
    admin = await create_user(db, role="admin")
    card = await create_card(db, name="A")
    holder = await create_user(db, role="member", display_name="Uma")
    row = Stakeholder(card_id=card.id, user_id=holder.id, role=role)
    db.add(row)
    await db.flush()
    return admin, card, holder, row


async def test_locked_assignment_returns_the_row_as_it_is_under_the_lock(db):
    admin, _, _, row = await _admin_and_row(db)
    await write_behind_session(db, row, role="observer")
    assert row.role == "responsible"
    assert (await stakeholder_service.locked_assignment(db, row.id, admin)).role == "observer"


async def test_locked_assignment_answers_404_when_the_row_went_before_the_lock(db, monkeypatch):
    admin, _, _, row = await _admin_and_row(db)

    async def remove_meanwhile(session, _card_ids):
        await session.execute(
            delete(Stakeholder)
            .where(Stakeholder.id == row.id)
            .execution_options(synchronize_session=False)
        )

    monkeypatch.setattr(stakeholder_service, "lock_stakeholder_cards", remove_meanwhile)
    with pytest.raises(HTTPException) as refused:
        await stakeholder_service.locked_assignment(db, row.id, admin)
    assert _refusal(refused) == (404, "Stakeholder not found")


async def _required_env(db):
    await create_card_type(db, key="Application", label="Application")
    await create_card_type(db, key="Other", label="Other")
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="owner", is_required=True
    )
    await create_stakeholder_role_def(db, card_type_key="Application", key="observer")
    await create_stakeholder_role_def(db, card_type_key="Other", key="observer", is_required=True)
    card = await create_card(db, name="A")
    holder = await create_user(db, role="member")
    for role in ("owner", "observer"):
        db.add(Stakeholder(card_id=card.id, user_id=holder.id, role=role))
    await db.flush()
    return card, holder


async def test_a_role_required_only_elsewhere_can_be_emptied_without_reading_holders(
    db, statements
):
    card, holder = await _required_env(db)
    # Without it the join on the card type would have nothing to match.
    await create_card(db, card_type="Other", name="B")
    statements.clear()
    await stakeholder_service.require_required_holders(db, card.id, [("observer", holder.id)])
    assert statements
    assert not [s for s in statements if "FROM stakeholders" in s]


async def test_a_holder_on_another_card_does_not_keep_the_role_filled(db, instants):
    card, holder = await _required_env(db)
    other_card = await create_card(db, name="B")
    colleague = await create_user(db, role="member")
    db.add(Stakeholder(card_id=other_card.id, user_id=colleague.id, role="owner"))
    await db.flush()
    with pytest.raises(HTTPException) as refused:
        await stakeholder_service.require_required_holders(db, card.id, [("owner", holder.id)])
    assert _refusal(refused) == (
        409,
        {
            "code": "required_stakeholder_last_holder",
            "message": "Replace the last eligible holder of a required stakeholder role.",
        },
    )
    assert [now.utcoffset() for now in instants] == [timedelta(0)]


async def test_replacing_one_role_leaves_the_optional_ones_out_of_the_check(db):
    card, holder = await _required_env(db)
    successor = await create_user(db, role="member")
    await stakeholder_service.require_required_holders(
        db,
        card.id,
        [("owner", holder.id), ("observer", holder.id)],
        added=[("owner", successor.id)],
    )


async def test_an_ineligible_successor_does_not_fill_a_required_role(db):
    card, holder = await _required_env(db)
    successor = await create_user(db, role="member")
    successor.access_expires_at = datetime.now(UTC) - timedelta(days=1)
    await db.flush()
    with pytest.raises(HTTPException) as refused:
        await stakeholder_service.require_required_holders(
            db, card.id, [("owner", holder.id)], added=[("owner", successor.id)]
        )
    assert refused.value.status_code == 409


async def test_replace_refuses_an_ineligible_user_and_a_missing_card(db):
    _, _, holder, row = await _admin_and_row(db)
    successor = await create_user(db, role="member")
    with pytest.raises(HTTPException) as refused:
        await stakeholder_service.replace_assignment(db, row, uuid.uuid4(), actor_id=holder.id)
    assert _refusal(refused) == (422, "Stakeholder user is not eligible")
    orphan = Stakeholder(card_id=uuid.uuid4(), user_id=holder.id, role="responsible")
    with pytest.raises(HTTPException) as refused:
        await stakeholder_service.replace_assignment(db, orphan, successor.id, actor_id=holder.id)
    assert _refusal(refused) == (404, "Card not found")


async def test_replace_writes_both_events_and_checks_and_rescores_the_card(
    db, instants, rescored, monkeypatch
):
    admin, card, _, row = await _admin_and_row(db, role="owner")
    await create_card_type(db, key="Application", label="Application")
    await create_stakeholder_role_def(db, card_type_key="Application", key="owner", label="Owner")
    successor = await create_user(db, role="member", display_name="Sol")
    checks: list[tuple] = []
    real = stakeholder_service.require_required_holders

    async def spy(*args, **kwargs):
        checks.append((args[1], kwargs["now"]))
        await real(*args, **kwargs)

    monkeypatch.setattr(stakeholder_service, "require_required_holders", spy)
    await stakeholder_service.replace_assignment(db, row, successor.id, actor_id=admin.id)

    now = instants[0]
    assert now.utcoffset() == timedelta(0)
    assert checks == [(card.id, now)]
    assert [ids for ids, _ in rescored] == [[card.id]]
    assert rescored[0][1]["now"] == now
    for event_type, name in (("stakeholder.added", "Sol"), ("stakeholder.removed", "Uma")):
        [written] = await _events(db, event_type)
        assert (written.card_id, written.user_id) == (card.id, admin.id)
        assert written.data["role_label"] == "Owner"
        assert written.data["user_display_name"] == name


@pytest.mark.parametrize(
    "change, refused",
    [({"label": "Renamed"}, False), ({"is_archived": True}, True)],
)
async def test_replace_reads_the_live_role_definition(db, change, refused):
    admin, _, _, row = await _admin_and_row(db, role="owner")
    await create_card_type(db, key="Application", label="Application")
    definition = await create_stakeholder_role_def(
        db, card_type_key="Application", key="owner", label="Owner"
    )
    successor = await create_user(db, role="member")
    await write_behind_session(db, definition, **change)
    if refused:
        with pytest.raises(HTTPException) as error:
            await stakeholder_service.replace_assignment(db, row, successor.id, actor_id=admin.id)
        assert error.value.status_code == 422
    else:
        await stakeholder_service.replace_assignment(db, row, successor.id, actor_id=admin.id)
        [written] = await _events(db, "stakeholder.added")
        assert written.data["role_label"] == "Renamed"


async def test_replace_does_not_borrow_another_roles_definition(db):
    admin, _, _, row = await _admin_and_row(db, role="ghost")
    await create_card_type(db, key="Application", label="Application")
    await create_stakeholder_role_def(db, card_type_key="Application", key="owner")
    successor = await create_user(db, role="member")
    with pytest.raises(HTTPException) as refused:
        await stakeholder_service.replace_assignment(db, row, successor.id, actor_id=admin.id)
    assert refused.value.status_code == 422


async def test_replace_takes_a_legacy_role_from_the_cards_own_type(db):
    admin, _, _, row = await _admin_and_row(db, role="custom")
    await create_card_type(
        db,
        key="Application",
        label="Application",
        stakeholder_roles=[{"key": "custom", "label": "Legacy"}],
    )
    successor = await create_user(db, role="member")
    await stakeholder_service.replace_assignment(db, row, successor.id, actor_id=admin.id)
    [written] = await _events(db, "stakeholder.added")
    assert written.data["role_label"] == "Legacy"


@pytest.mark.parametrize("role, label", [("owner", "Owner"), ("ghost", "ghost")])
async def test_remove_names_the_role_and_the_person_and_rescores(db, rescored, role, label):
    _, card, holder, _ = await _admin_and_row(db, role=role)
    await create_card_type(db, key="Application", label="Application")
    await create_stakeholder_role_def(db, card_type_key="Application", key="owner", label="Owner")
    assert await stakeholder_service.remove_stakeholder(
        db,
        card_id=card.id,
        user_id=holder.id,
        role=role,
        actor_id=None,
        check_card_type=str,
    )
    [written] = await _events(db, "stakeholder.removed")
    assert written.data["role_label"] == label
    assert written.data["user_display_name"] == "Uma"
    assert [ids for ids, _ in rescored] == [[card.id]]


async def test_removals_of_one_role_on_one_card_are_evented_by_user(db, env, monkeypatch):
    actor, leaver = env
    second = await create_user(db, email="second@test.com")
    low, high = sorted([leaver, second], key=lambda user: user.id)
    card = await create_card(db, card_type="Application", name="App")
    await _hold(db, high, card, "owner")
    await _hold(db, low, card, "owner")
    order: list[uuid.UUID] = []

    async def capture(_db, _type, row, **_kwargs):
        order.append(row.user_id)

    monkeypatch.setattr(stakeholder_service, "publish_stakeholder_event", capture)
    await remove_user_assignments(db, [high, low], actor_id=actor.id, deferred_messages=[])
    assert order == [low.id, high.id]


async def test_eligibility_is_read_from_the_live_account(db, instants):
    user = await create_user(db, role="member")
    await write_behind_session(db, user, access_expires_at=datetime.now(UTC) - timedelta(days=1))
    with pytest.raises(stakeholder_service.StakeholderWriteError) as refused:
        await stakeholder_service.require_eligible_stakeholder_user(db, user.id)
    assert (str(refused.value), refused.value.code) == (
        f"User {user.id} has expired",
        "expired_user",
    )
    assert instants[0].utcoffset() == timedelta(0)
    assert user.is_active
    await write_behind_session(db, user, is_active=False)
    with pytest.raises(stakeholder_service.StakeholderWriteError) as refused:
        await stakeholder_service.require_eligible_stakeholder_user(db, user.id)
    assert refused.value.code == "inactive_user"


async def test_remove_tolerates_a_card_that_appears_after_the_first_lookup(db, monkeypatch):
    holder = await create_user(db, role="member", display_name="Uma")
    card_id = uuid.uuid4()

    async def commit_meanwhile(session, _card_ids):
        session.add(Card(id=card_id, type="Application", name="Late"))
        await session.flush()
        session.add(Stakeholder(card_id=card_id, user_id=holder.id, role="owner"))
        await session.flush()

    monkeypatch.setattr(stakeholder_service, "lock_stakeholder_cards", commit_meanwhile)
    checked: list[str] = []

    assert await stakeholder_service.remove_stakeholder(
        db,
        card_id=card_id,
        user_id=holder.id,
        role="owner",
        actor_id=None,
        check_card_type=checked.append,
    )
    [written] = await _events(db, "stakeholder.removed")
    assert written.data["role_label"] == "owner"
    assert written.data["user_display_name"] == "Uma"
    assert checked == []


def _delete_user_during_the_holder_check(monkeypatch, user):
    """Delete the account (and, by cascade, its assignment) just before its name is read."""
    real = stakeholder_service.require_required_holders

    async def check_then_delete(db, *args, **kwargs):
        await real(db, *args, **kwargs)
        db.expunge(user)
        await db.execute(
            delete(User).where(User.id == user.id).execution_options(synchronize_session=False)
        )

    monkeypatch.setattr(stakeholder_service, "require_required_holders", check_then_delete)


async def test_replace_events_no_name_for_a_holder_deleted_meanwhile(db, monkeypatch):
    admin, _, holder, row = await _admin_and_row(db)
    successor = await create_user(db, role="member")
    _delete_user_during_the_holder_check(monkeypatch, holder)

    with pytest.warns(SAWarning):  # the cascade already took the row
        await stakeholder_service.replace_assignment(db, row, successor.id, actor_id=admin.id)

    [written] = await _events(db, "stakeholder.removed")
    assert written.data["user_display_name"] is None


async def test_remove_events_no_name_for_a_holder_deleted_meanwhile(db, monkeypatch):
    _, card, holder, _ = await _admin_and_row(db)
    _delete_user_during_the_holder_check(monkeypatch, holder)

    with pytest.warns(SAWarning):
        assert await stakeholder_service.remove_stakeholder(
            db,
            card_id=card.id,
            user_id=holder.id,
            role="responsible",
            actor_id=None,
            check_card_type=str,
        )

    [written] = await _events(db, "stakeholder.removed")
    assert written.data["user_display_name"] is None
