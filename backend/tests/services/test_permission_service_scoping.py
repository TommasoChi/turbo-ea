"""``PermissionService``: whose rows count, and how long an answer is cached.

The other permission suites check what a grant allows. These check the
*scoping* around it, which a wrong ``where`` clause would break silently: a
stakeholder role held on another card, or by another user, must not count;
a wildcard role is never overridden. They also pin the caches, whose expiry
decides how long a revoked grant keeps working.
"""

from __future__ import annotations

import sys
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models.card_type import CardType
from app.models.stakeholder import Stakeholder
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.services import permission_service as ps
from app.services.card_read_scope import CardReadScope
from app.services.permission_service import PermissionService
from tests.conftest import (
    create_card,
    create_card_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)


@pytest.fixture(autouse=True)
def _fresh_caches():
    def clear():
        PermissionService.invalidate_role_cache()
        PermissionService.invalidate_srd_cache()
        PermissionService.invalidate_type_permission_cache()

    clear()
    yield
    clear()


@pytest.fixture
async def world(db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(db, key="plain", label="Plain", permissions={"inventory.view": False})
    await create_card_type(db, key="Application", label="Application")
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="owner", permissions={"card.edit": True}
    )
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="watcher", permissions={"card.view": True}
    )
    admin = await create_user(db, email="admin@test.com", role="admin")
    me = await create_user(db, email="me@test.com", role="plain")
    other = await create_user(db, email="other@test.com", role="plain")
    cards = [
        await create_card(db, card_type="Application", name=f"App {i}", user_id=admin.id)
        for i in range(3)
    ]
    return {"me": me, "other": other, "cards": cards}


async def hold(db, card, user, role):
    db.add(Stakeholder(card_id=card.id, user_id=user.id, role=role))
    await db.flush()


async def app_type(db) -> CardType:
    return (await db.execute(select(CardType).where(CardType.key == "Application"))).scalar_one()


# ── stakeholder scoping ─────────────────────────────────────────────────────


async def test_direct_grant_queries_keep_identity_and_resolve_permissions(db, world):
    me, other, (card, outside, _) = world["me"], world["other"], world["cards"]
    await hold(db, card, me, "watcher")
    await hold(db, card, me, "undefined")
    await hold(db, outside, other, "owner")
    await create_card_type(db, key="Provider", label="Provider")
    provider = await create_card(db, card_type="Provider", name="Other type")
    await create_stakeholder_role_def(
        db, card_type_key="Provider", key="watcher", permissions={"card.edit": True}
    )
    await create_stakeholder_role_def(
        db,
        card_type_key="Application",
        key="retired",
        permissions={"card.edit": True},
        is_archived=True,
    )
    await create_stakeholder_role_def(db, card_type_key="Application", key="empty", permissions={})
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="false_only", permissions={"card.edit": False}
    )
    await hold(db, provider, me, "watcher")
    await hold(db, card, me, "retired")
    await hold(db, card, me, "empty")
    await hold(db, card, me, "false_only")

    raw = await db.execute(PermissionService.direct_stakeholder_roles(me.id))
    assert set(raw) == {
        (card.id, "watcher"),
        (card.id, "undefined"),
        (card.id, "retired"),
        (card.id, "empty"),
        (card.id, "false_only"),
        (provider.id, "watcher"),
    }
    typed = await db.execute(PermissionService.direct_stakeholder_card_roles(me.id))
    rows = [(cid, type_key, role) for cid, type_key, role in typed]
    assert set(rows) == {
        (card.id, "Application", "watcher"),
        (card.id, "Application", "undefined"),
        (card.id, "Application", "retired"),
        (card.id, "Application", "empty"),
        (card.id, "Application", "false_only"),
        (provider.id, "Provider", "watcher"),
    }
    grants = [grant async for grant in PermissionService.iter_stakeholder_grants(db, rows)]
    assert len(grants) == 3
    assert {(cid, role): perms for cid, role, perms in grants} == {
        (card.id, "watcher"): {"card.view": True},
        (card.id, "false_only"): {"card.edit": False},
        (provider.id, "watcher"): {"card.edit": True},
    }
    eff = await PermissionService.get_effective_card_permissions(db, me, card.id)
    assert set(eff["stakeholder_roles"]) == {
        "watcher",
        "undefined",
        "retired",
        "empty",
        "false_only",
    }
    assert eff["card_level"] == {"card.view": True}


async def test_domain_app_grant_skips_stakeholder_query(db, world, monkeypatch):
    await create_role(db, key="cost_reader", label="Cost reader", permissions={"costs.view": True})
    user = await create_user(db, email="cost-reader@test.com", role="cost_reader")

    def unexpected_query(_user_id):
        raise AssertionError("stakeholder query should not be built")

    monkeypatch.setattr(PermissionService, "direct_stakeholder_card_roles", unexpected_query)
    ids = {card.id for card in world["cards"]}
    assert await PermissionService.card_ids_with_cost_access(db, user, ids) == ids


async def test_a_role_on_another_card_or_held_by_someone_else_does_not_count(db, world):
    me, other, (c0, c1, _) = world["me"], world["other"], world["cards"]
    await hold(db, c1, me, "owner")  # me, but another card
    await hold(db, c0, other, "owner")  # this card, but another user

    assert await PermissionService.has_card_permission(db, me, c0.id, "card.edit") is False
    eff = await PermissionService.get_effective_card_permissions(db, me, c0.id)
    assert eff["stakeholder_roles"] == [] and eff["card_level"] == {}
    assert eff["effective"]["can_edit"] is False
    assert eff["effective"]["can_view_costs"] is False

    assert await PermissionService.has_card_permission(db, me, c1.id, "card.edit") is True


async def test_two_roles_on_one_card_are_both_collected(db, world):
    me, (c0, *_) = world["me"], world["cards"]
    await hold(db, c0, me, "owner")
    await hold(db, c0, me, "watcher")
    eff = await PermissionService.get_effective_card_permissions(db, me, c0.id)
    assert sorted(eff["stakeholder_roles"]) == ["owner", "watcher"]
    assert eff["card_level"] == {"card.edit": True, "card.view": True}


async def test_cost_access_is_limited_to_the_users_own_candidate_cards(db, world):
    # "funder" shows costs; "owner" and "watcher" do not grant the key (#1412).
    await create_stakeholder_role_def(
        db, card_type_key="Application", key="funder", permissions={"card.view_costs": True}
    )
    me, other, (c0, c1, c2) = world["me"], world["other"], world["cards"]
    await hold(db, c0, me, "funder")
    await hold(db, c2, me, "funder")  # held, but not a candidate
    await hold(db, c1, other, "funder")  # a candidate, but someone else's
    await hold(db, c1, me, "owner")  # mine, but the role does not show costs
    got = await PermissionService.card_ids_with_cost_access(db, me, [c0.id, c1.id, None])
    assert got == {c0.id}

    eff = await PermissionService.get_effective_card_permissions(db, me, c1.id)
    assert eff["stakeholder_roles"] == ["owner"]
    assert eff["effective"]["can_view_costs"] is False
    eff = await PermissionService.get_effective_card_permissions(db, me, c0.id)
    assert eff["effective"]["can_view_costs"] is True


async def test_cost_access_for_nothing_is_nothing(db, world):
    assert await PermissionService.card_ids_with_cost_access(db, world["me"], [None]) == set()


# ── get_effective_card_permissions: the result's shape ──────────────────────


async def test_a_disabled_wildcard_is_neither_admin_nor_listed(db, world):
    await create_role(db, key="half", label="Half", permissions={"*": False, "bpm.edit": True})
    user = await create_user(db, email="half@test.com", role="half")
    eff = await PermissionService.get_effective_card_permissions(db, user, world["cards"][0].id)
    assert eff["app_level"] == {"bpm.edit": True}
    assert eff["effective"]["can_bpm_edit"] is True
    assert eff["effective"]["can_edit"] is False


async def test_a_role_that_no_longer_exists_grants_nothing(db, world):
    user = await create_user(db, email="ghost@test.com", role="plain")
    user.role = "deleted-role"
    eff = await PermissionService.get_effective_card_permissions(db, user, world["cards"][0].id)
    assert eff["app_level"] == {}
    assert not any(eff["effective"].values())


async def test_an_unknown_card_has_no_type_overrides(db, world):
    eff = await PermissionService.get_effective_card_permissions(db, world["me"], uuid.uuid4())
    assert eff["type_overrides"] == {}
    assert eff["card_level"] == {}


# ── type cells ──────────────────────────────────────────────────────────────


async def test_type_permissions_for_role_lists_only_cells_for_that_role(db, world):
    ct = await app_type(db)
    ct.role_permissions = {"plain": {"inventory.edit": True}, "other": {"x": False}}
    await create_card_type(db, key="ITComponent", label="IT Component")
    await db.flush()
    assert await PermissionService.type_permissions_for_role(db, "plain") == {
        "Application": {"inventory.edit": True}
    }


async def test_a_wildcard_role_is_never_overridden(db, world):
    ct = await app_type(db)
    ct.role_permissions = {"admin": {"inventory.view": False}}
    await db.flush()
    assert await PermissionService.type_permissions_for_role(db, "admin") == {}
    admin = (
        await db.execute(select(ps.User).where(ps.User.email == "admin@test.com"))
    ).scalar_one()
    assert (
        await PermissionService.is_type_denied(db, admin, "inventory.view", "Application") is False
    )


async def test_an_unknown_role_has_no_cells_and_no_denials(db, world):
    ct = await app_type(db)
    ct.role_permissions = {"nobody": {"inventory.view": False}}
    await db.flush()
    assert await PermissionService.type_permissions_for_role(db, "nobody") == {}
    user = world["me"]
    user.role = "nobody"
    assert (
        await PermissionService.is_type_denied(db, user, "inventory.view", "Application") is False
    )


async def test_is_type_denied_only_for_a_stored_false(db, world):
    ct = await app_type(db)
    ct.role_permissions = {"plain": {"inventory.edit": False, "inventory.create": True}}
    await db.flush()
    me = world["me"]
    assert await PermissionService.is_type_denied(db, me, "inventory.edit", "Application") is True
    assert (
        await PermissionService.is_type_denied(db, me, "inventory.create", "Application") is False
    )
    assert (
        await PermissionService.is_type_denied(db, me, "inventory.delete", "Application") is False
    )


# ── caches: answers are reused for exactly CACHE_TTL seconds ────────────────


@pytest.fixture
def clock(monkeypatch):
    now = [1_000_000.0]
    monkeypatch.setattr(ps.time, "time", lambda: now[0])
    return now


async def test_the_type_override_cache(db, world, clock):
    ct = await app_type(db)
    ct.role_permissions = {"plain": {"a": True}}
    await db.flush()
    assert await PermissionService.load_type_role_permissions(db, "Application") == {
        "plain": {"a": True}
    }
    ct.role_permissions = {"plain": {"a": False}}
    await db.flush()
    clock[0] += PermissionService.CACHE_TTL - 1
    assert await PermissionService.load_type_role_permissions(db, "Application") == {
        "plain": {"a": True}
    }  # still cached
    clock[0] += 1  # exactly CACHE_TTL after the read
    assert await PermissionService.load_type_role_permissions(db, "Application") == {
        "plain": {"a": False}
    }


async def test_the_type_override_cache_is_per_type(db, world, clock):
    ct = await app_type(db)
    ct.role_permissions = {"plain": {"a": True}}
    await db.flush()
    assert await PermissionService.load_type_role_permissions(db, "Nope") == {}
    assert await PermissionService.load_type_role_permissions(db, "Application") == {
        "plain": {"a": True}
    }


async def test_the_all_types_cache(db, world, clock):
    ct = await app_type(db)
    ct.role_permissions = {"plain": {"a": True}}
    await db.flush()
    first = await PermissionService.load_all_type_role_permissions(db)
    assert first == {"Application": {"plain": {"a": True}}}
    ct.role_permissions = {}
    await db.flush()
    clock[0] += PermissionService.CACHE_TTL - 1
    assert await PermissionService.load_all_type_role_permissions(db) == first
    clock[0] += 1
    assert await PermissionService.load_all_type_role_permissions(db) == {"Application": {}}


async def test_invalidating_one_type_drops_it_and_the_all_types_map(db, world, clock):
    ct = await app_type(db)
    other = await create_card_type(db, key="Other", label="Other")
    ct.role_permissions = {"plain": {"a": True}}
    other.role_permissions = {"plain": {"b": True}}
    await db.flush()
    for key in ("Application", "Other"):
        await PermissionService.load_type_role_permissions(db, key)
    await PermissionService.load_all_type_role_permissions(db)
    ct.role_permissions = {}
    other.role_permissions = {}
    await db.flush()

    PermissionService.invalidate_type_permission_cache("Application")
    assert await PermissionService.load_type_role_permissions(db, "Application") == {}
    assert await PermissionService.load_type_role_permissions(db, "Other") == {
        "plain": {"b": True}
    }  # another type's entry stays cached
    assert await PermissionService.load_all_type_role_permissions(db) == {
        "Application": {},
        "Other": {},
    }
    # A type nobody has read is not an error.
    PermissionService.invalidate_type_permission_cache("NeverRead")


async def test_the_stakeholder_role_cache(db, world, clock):
    assert await PermissionService.stakeholder_role_permissions(db, "Application", "owner") == {
        "card.edit": True
    }
    srd = (
        await db.execute(
            select(StakeholderRoleDefinition).where(StakeholderRoleDefinition.key == "owner")
        )
    ).scalar_one()
    srd.permissions = {"card.edit": False}
    await db.flush()
    clock[0] += PermissionService.CACHE_TTL - 1
    assert await PermissionService.stakeholder_role_permissions(db, "Application", "owner") == {
        "card.edit": True
    }
    # another role on the same type is its own entry
    assert await PermissionService.stakeholder_role_permissions(db, "Application", "watcher") == {
        "card.view": True
    }
    clock[0] += 1
    assert await PermissionService.stakeholder_role_permissions(db, "Application", "owner") == {
        "card.edit": False
    }


async def test_an_archived_stakeholder_role_grants_nothing(db, world):
    srd = (
        await db.execute(
            select(StakeholderRoleDefinition).where(StakeholderRoleDefinition.key == "watcher")
        )
    ).scalar_one()
    srd.is_archived = True
    await db.flush()
    assert (
        await PermissionService.stakeholder_role_permissions(db, "Application", "watcher") is None
    )


async def test_the_role_cache(db, world, clock):
    role = (await db.execute(select(ps.Role).where(ps.Role.key == "plain"))).scalar_one()
    assert await PermissionService.load_role(db, "plain") == {
        "label": "Plain",
        "color": role.color,
        "permissions": {"inventory.view": False},
    }
    role.label = "Renamed"
    await db.flush()
    clock[0] += PermissionService.CACHE_TTL - 1
    assert (await PermissionService.load_role(db, "plain"))["label"] == "Plain"  # still cached
    # another role is its own entry
    assert (await PermissionService.load_role(db, "admin"))["label"] == "Admin"
    clock[0] += 1  # exactly CACHE_TTL after the read
    assert (await PermissionService.load_role(db, "plain"))["label"] == "Renamed"


async def test_fresh_role_read_refreshes_cached_orm_instance(db, world):
    from sqlalchemy import update

    role = (await db.execute(select(ps.Role).where(ps.Role.key == "plain"))).scalar_one()
    assert (await PermissionService.load_role(db, "plain"))["permissions"] == {
        "inventory.view": False
    }
    await db.execute(
        update(ps.Role)
        .where(ps.Role.key == "plain")
        .values(permissions={"inventory.view": True})
        .execution_options(synchronize_session=False)
    )
    assert role.permissions == {"inventory.view": False}
    assert (await PermissionService.load_role(db, "plain"))["permissions"] == {
        "inventory.view": False
    }
    assert (await PermissionService.load_role(db, "plain", fresh=True))["permissions"] == {
        "inventory.view": True
    }


async def test_a_role_stored_with_null_permissions_grants_nothing(db, world):
    role = (await db.execute(select(ps.Role).where(ps.Role.key == "plain"))).scalar_one()
    role.permissions = None
    await db.flush()
    assert (await PermissionService.load_role(db, "plain"))["permissions"] == {}
    assert await PermissionService.has_app_permission(db, world["me"], "inventory.view") is False


# ── check_permission: the card's type is looked up once, and only when needed ──


@pytest.fixture
def type_lookups(monkeypatch):
    """Count ``_card_type_and_subtype`` calls, still answering from the database.

    ``check_permission`` resolves the card's type and subtype once (type+subtype
    overrides are both per-type/subtype aware) and threads the type key into the
    stakeholder branch, so this single resolver is what "looked up once for both
    branches" now counts.
    """
    calls: list[uuid.UUID | None] = []
    real = PermissionService._card_type_and_subtype

    async def counted(db, card_id):
        calls.append(card_id)
        return await real(db, card_id)

    monkeypatch.setattr(PermissionService, "_card_type_and_subtype", staticmethod(counted))
    return calls


async def test_the_card_type_is_resolved_once_for_both_branches(db, world, type_lookups):
    me, card = world["me"], world["cards"][0]
    await hold(db, card, me, "owner")
    assert await PermissionService.check_permission(db, me, "inventory.edit", card.id, "card.edit")
    assert type_lookups == [card.id]


async def test_a_type_the_caller_passes_is_not_looked_up_again(db, world, type_lookups):
    me, card = world["me"], world["cards"][0]
    await hold(db, card, me, "owner")
    assert await PermissionService.check_permission(
        db, me, "inventory.edit", card.id, "card.edit", card_type_key="Application"
    )
    assert type_lookups == []


async def test_without_a_card_no_stakeholder_check_runs(db, world, monkeypatch):
    async def must_not_run(*args, **kwargs):
        raise AssertionError("no card, so no stakeholder lookup")

    monkeypatch.setattr(PermissionService, "has_card_permission", staticmethod(must_not_run))
    me = world["me"]
    assert await PermissionService.check_permission(db, me, "inventory.edit") is False
    assert (
        await PermissionService.check_permission(db, me, "inventory.edit", None, "card.edit")
        is False
    )


# ── require_permission: the card branch, and what a refusal says ────────────


async def test_require_permission_admits_a_stakeholder_on_that_card(db, world):
    me, (c0, c1, _) = world["me"], world["cards"]
    await hold(db, c0, me, "owner")
    await PermissionService.require_permission(db, me, "inventory.edit", c0.id, "card.edit")
    with pytest.raises(HTTPException) as refused:
        await PermissionService.require_permission(db, me, "inventory.edit", c1.id, "card.edit")
    assert (refused.value.status_code, refused.value.detail) == (403, "Insufficient permissions")


# ── is_stakeholder_of ───────────────────────────────────────────────────────


async def test_is_stakeholder_of_is_about_this_user_on_this_card(db, world):
    me, other, (c0, c1, _) = world["me"], world["other"], world["cards"]
    await hold(db, c1, me, "owner")
    await hold(db, c0, other, "owner")
    assert await PermissionService.is_stakeholder_of(db, me, c0.id) is False


async def test_is_stakeholder_of_with_two_roles_on_the_card(db, world):
    me, (c0, *_) = world["me"], world["cards"]
    await hold(db, c0, me, "owner")
    await hold(db, c0, me, "watcher")
    assert await PermissionService.is_stakeholder_of(db, me, c0.id) is True


# ── role locks: provisioning holds the role until the account commits ───────


async def test_the_default_role_lookup_share_locks_only_its_candidates(
    db, world, statements, monkeypatch
):
    await create_role(db, key="viewer", permissions={})
    await create_role(db, key="starter", permissions={}, is_default=True)
    retired = await create_role(db, key="retired", permissions={}, is_default=True)
    retired.is_archived = True
    await db.flush()
    locked: list[str] = []
    real = ps.automatic_role_key

    def spy(roles):
        roles = list(roles)
        locked.extend(role.key for role in roles)
        return real(roles)

    monkeypatch.setattr(ps, "automatic_role_key", spy)
    statements.clear()
    assert await ps.active_default_role_key(db) == "starter"
    assert sorted(locked) == ["starter", "viewer"]
    assert statements[-1].endswith("FOR SHARE")


async def test_the_named_role_lookup_takes_a_share_lock(db, world, statements):
    assert await ps.active_role_key(db, "plain") == "plain"
    assert statements[-1].endswith("FOR SHARE")


# ── role_can_approve: never decided from a cached role ──────────────────────


async def _approver(db, **type_cells):
    role = await create_role(
        db,
        key="approver",
        permissions={"inventory.view": True, "inventory.approval_status": True},
    )
    user = await create_user(db, email="approver@test.com", role="approver")
    if type_cells:
        (await app_type(db)).role_permissions = {"approver": type_cells}
        await db.flush()
    assert await PermissionService.load_role(db, "approver")  # now cached
    return role, user


async def test_role_approval_reads_the_current_view_grant(db, world):
    role, user = await _approver(db)
    role.permissions = {"inventory.approval_status": True}
    await db.flush()
    assert await ps.role_can_approve(db, user, "Application", None) is False


async def test_role_approval_ignores_the_cache_of_a_deleted_role(db, world):
    # The type cell keeps the type readable, so only the second role read can refuse.
    role, user = await _approver(db, **{"inventory.view": True})
    await db.delete(role)
    await db.flush()
    assert await ps.role_can_approve(db, user, "Application", None) is False


async def test_role_approval_reads_no_stakeholder_rows(db, world, statements):
    role, user = await _approver(db, **{"inventory.view": True})
    role.permissions = {"inventory.approval_status": True}
    await db.flush()
    statements.clear()
    assert await ps.role_can_approve(db, user, "Application", None) is True
    assert not [s for s in statements if "stakeholders" in s]


async def test_role_approval_asks_for_a_fresh_role_wide_answer(db, world, monkeypatch):
    _, user = await _approver(db)
    calls = []

    def spy(owner, name, wrap=lambda f: f):
        real = getattr(owner, name)

        def record(*args, **kwargs):
            if "role_can_approve" in sys._getframe(1).f_code.co_name:
                calls.append((name, args[1:], kwargs))
            return real(*args, **kwargs)

        monkeypatch.setattr(owner, name, wrap(record))

    spy(CardReadScope, "load", staticmethod)
    spy(PermissionService, "load_role", staticmethod)
    spy(CardReadScope, "readable")

    assert await ps.role_can_approve(db, user, "Application", None) is True
    assert calls == [
        ("load", (user,), {"include_stakeholders": False, "fresh": True}),
        ("load_role", ("approver",), {"fresh": True}),
        ("readable", (None, "Application"), {"subtype": None, "mode": "inventory"}),
    ]
    assert calls[0][2]["include_stakeholders"] is False
