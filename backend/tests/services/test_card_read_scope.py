"""The card read scope: one answer to "may this user read this card?".

Four things answer that question and must never disagree:

- ``CardReadScope.clause`` — the SQL predicate every list/report query adds;
- ``CardReadScope.readable`` — its Python twin for rows already loaded;
- ``is_card_readable`` — the single-card guard (no scope load);
- ``PermissionService.check_permission("inventory.view", card, "card.view")``
  — the long-standing card read check, which inventory mode must equal.

The parity matrix below runs all four over every combination of the role's
global View grant, the type's View cell, the user's stakeholder standing on the
card and the read mode, and pins them to one independently-computed truth.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import String, cast, select

from app.models.card import Card
from app.models.card_type import CardType
from app.models.stakeholder import Stakeholder
from app.services.card_read_scope import (
    CardReadScope,
    is_card_readable,
    require_card_readable,
    require_inventory_browse,
)
from app.services.event_bus import request_impersonation
from app.services.permission_service import PermissionService
from tests.conftest import (
    create_card,
    create_card_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)

MODES = ("inventory", "module")


@pytest.fixture
async def cone_world(db):
    from types import SimpleNamespace

    from app.models.app_settings import AppSettings

    settings = AppSettings(id="default", organization_visibility_cones=True)
    db.add(settings)
    await create_role(db, key="cone_reader", permissions={"inventory.view": True})
    await create_card_type(db, key="Organization")
    await create_card_type(
        db, key="ConeSecret", role_permissions={"cone_reader": {"inventory.view": False}}
    )
    await create_card_type(
        db,
        key="ConeScoped",
        role_permissions={
            "cone_reader": {"inventory.view": {"value": False, "subtypes": ["hidden"]}}
        },
    )
    position_role = await create_stakeholder_role_def(
        db, card_type_key="Organization", key="position", permissions={}
    )
    position_role.is_position_role = True
    for key, permissions, archived in (
        ("reader", {"card.view": True}, False),
        ("editor", {"card.edit": True}, False),
        ("retired", {"card.view": True}, True),
    ):
        for card_type in ("ConeSecret", "ConeScoped"):
            await create_stakeholder_role_def(
                db, card_type_key=card_type, key=key, permissions=permissions, is_archived=archived
            )
    manager = await create_user(db, role="cone_reader")
    report = await create_user(db, role="cone_reader")
    peer = await create_user(db, role="cone_reader")
    root = await create_card(db, card_type="Organization", name="Manager")
    vacant = await create_card(db, card_type="Organization", name="Vacant", parent_id=root.id)
    child = await create_card(db, card_type="Organization", name="Report", parent_id=vacant.id)
    peer_position = await create_card(db, card_type="Organization", name="Peer")
    for position in (root, vacant, child, peer_position):
        position.organization_cone_state = "connected"
    for position, holder in ((root, manager), (child, report), (peer_position, peer)):
        db.add(Stakeholder(card_id=position.id, user_id=holder.id, role="position"))
    cards = {}
    for name, card_type, holder, role in (
        ("inherited", "ConeSecret", report, "reader"),
        ("subtype", "ConeScoped", report, "reader"),
        ("direct", "ConeSecret", manager, "reader"),
        ("write_only", "ConeSecret", report, "editor"),
        ("retired", "ConeSecret", report, "retired"),
        ("peer", "ConeSecret", peer, "reader"),
        ("hidden", "ConeSecret", None, None),
    ):
        card = await create_card(db, card_type=card_type, name=name, subtype="hidden")
        cards[name] = card
        if holder:
            db.add(Stakeholder(card_id=card.id, user_id=holder.id, role=role))
    await db.flush()
    return SimpleNamespace(
        manager=manager,
        report=report,
        peer=peer,
        root=root,
        child=child,
        vacant=vacant,
        settings=settings,
        cards=cards,
    )


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("enabled", [False, True])
async def test_cone_sql_python_point_and_reference_answers_agree(db, cone_world, mode, enabled):
    from sqlalchemy import literal

    w = cone_world
    w.settings.organization_visibility_cones = enabled
    await db.flush()
    scope = await CardReadScope.load(db, w.manager)
    ids = {card.id for card in w.cards.values()}
    expected = {w.cards["direct"].id}
    if enabled:
        expected |= {w.cards["inherited"].id, w.cards["subtype"].id}
    found = set(
        await db.scalars(select(Card.id).where(Card.id.in_(ids), *scope.where(Card, mode=mode)))
    )
    assert found == expected
    assert await scope.readable_card_ids(db, ids, mode=mode) == expected
    assert await scope.hidden_card_ids(db, ids, mode=mode) == ids - expected
    bounded = await scope.with_candidate_grants(db, ids, mode=mode)
    for card in w.cards.values():
        assert bounded.readable(card.id, card.type, mode=mode, subtype=card.subtype) is (
            card.id in expected
        )
        assert await is_card_readable(db, w.manager, card.id, mode=mode) is (card.id in expected)
        reference = scope.ref_clause(literal(card.type), literal(str(card.id)), mode=mode)
        assert await db.scalar(select(literal(True)).where(reference)) is (
            True if card.id in expected else None
        )
    target = w.cards["inherited"]
    for value in ("not-a-uuid", "", None, "a" * 36):
        clause = scope.ref_clause(literal("ConeSecret"), literal(value, String), mode=mode)
        assert await db.scalar(select(literal(True)).where(clause)) is None
    mismatch = scope.ref_clause(literal("ConeScoped"), literal(str(target.id)), mode=mode)
    assert await db.scalar(select(literal(True)).where(mismatch)) is None
    no_reference = scope.ref_clause(literal(None, String), literal(None, String), mode=mode)
    assert await db.scalar(select(literal(True)).where(no_reference)) is True
    application_only = await CardReadScope.load(db, w.manager, include_stakeholders=False)
    assert not set(
        await db.scalars(
            select(Card.id).where(Card.id.in_(ids), *application_only.where(Card, mode=mode))
        )
    )


async def test_two_cone_subjects_can_share_one_sql_statement(db, cone_world):
    from sqlalchemy import literal, union_all

    w = cone_world
    manager_scope = await CardReadScope.load(db, w.manager)
    peer_scope = await CardReadScope.load(db, w.peer)
    ids = {card.id for card in w.cards.values()}
    query = union_all(
        select(literal("manager"), Card.id).where(
            Card.id.in_(ids), *manager_scope.where(Card, mode="inventory")
        ),
        select(literal("peer"), Card.id).where(
            Card.id.in_(ids), *peer_scope.where(Card, mode="inventory")
        ),
    )
    assert set(await db.execute(query)) == {
        ("manager", w.cards["inherited"].id),
        ("manager", w.cards["subtype"].id),
        ("manager", w.cards["direct"].id),
        ("peer", w.cards["peer"].id),
    }


async def test_relation_events_keep_both_endpoint_types_scoped_after_card_deletion(db, cone_world):
    from app.models.event import Event
    from app.services.card_read_scope import event_read_filters
    from app.services.card_write_service import _emit_relation_events
    from tests.conftest import create_relation, create_relation_type

    hidden = cone_world.cards["hidden"]
    direct = cone_world.cards["direct"]
    inherited = cone_world.cards["inherited"]
    await create_relation_type(
        db, key="cone_links", source_type_key="ConeSecret", target_type_key="ConeSecret"
    )
    visible = await create_relation(
        db, type_key="cone_links", source_id=direct.id, target_id=inherited.id
    )
    hidden_relation = await create_relation(
        db, type_key="cone_links", source_id=hidden.id, target_id=inherited.id
    )
    visible_id = str(visible.id)
    hidden_id = str(hidden_relation.id)
    for relation, source in ((visible, direct), (hidden_relation, hidden)):
        await _emit_relation_events(
            db,
            event_type="relation.created",
            rel=relation,
            source_card=source,
            target_card=inherited,
            actor_id=None,
        )
    await db.flush()
    await db.delete(hidden)
    await db.flush()

    event_ids = (Event.data["id"].astext, Event.data["direction"].astext)
    query = select(*event_ids).where(Event.data["id"].astext.in_((visible_id, hidden_id)))
    stored = set((await db.execute(query.where(Event.card_id.is_(None)))).all())
    assert (hidden_id, "outgoing") in stored

    scope = await CardReadScope.load(db, cone_world.manager, include_subtype_denials=False)
    assert scope.subtype_denials == ()
    actual = set((await db.execute(query.where(*event_read_filters(scope)))).all())
    assert actual == {(visible_id, "outgoing"), (visible_id, "incoming")}


@pytest.mark.parametrize("include_subtype_denials", [False, True])
async def test_event_predicates_share_one_recursive_membership_tree(
    db, cone_world, include_subtype_denials
):
    import re

    from sqlalchemy.dialects import postgresql

    from app.models.event import Event
    from app.services.card_read_scope import event_read_filters

    scope = await CardReadScope.load(
        db, cone_world.manager, include_subtype_denials=include_subtype_denials
    )
    query = select(Event.id).where(*event_read_filters(scope))
    sql = str(query.compile(dialect=postgresql.dialect()))
    assert len(re.findall(r"\b\w+\(id\) AS\s*\(", sql)) == 1
    assert len(re.findall(r"\b\w+\(id, path\) AS\s*\(", sql)) == 1


@pytest.mark.parametrize("mode", MODES)
async def test_empty_candidate_enrichment_clears_previous_grants_without_sql(db, cone_world, mode):
    from sqlalchemy import event

    inherited = cone_world.cards["inherited"]
    direct = cone_world.cards["direct"]
    scope = await CardReadScope.load(db, cone_world.manager)
    enriched = await scope.with_candidate_grants(db, [inherited.id], mode=mode)
    assert enriched.readable(inherited.id, inherited.type, mode=mode)
    cone_world.settings.organization_visibility_cones = False
    await db.flush()
    statements = []
    engine = db.sync_session.get_bind()

    def record(_connection, _cursor, statement, _parameters, _context, _many):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        cleared = await enriched.with_candidate_grants(db, [], mode=mode)
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert statements == []
    assert cleared.inherited_candidate_ids == frozenset()
    assert not cleared.readable(inherited.id, inherited.type, mode=mode)
    assert cleared.readable(direct.id, direct.type, mode=mode)


async def test_prefetched_grants_never_become_direct_sql_evidence(db, cone_world):
    from sqlalchemy import literal

    w = cone_world
    inherited = w.cards["inherited"]
    direct = w.cards["direct"]
    scope = await CardReadScope.load(db, w.manager)
    enriched = await scope.with_candidate_grants(db, [inherited.id], mode="inventory")
    assert enriched.readable(inherited.id, inherited.type, mode="inventory")
    assert inherited.id not in enriched.stakeholder_card_ids
    mismatched = enriched.ref_clause(
        literal("ConeScoped"), literal(str(inherited.id)), mode="inventory"
    )
    assert await db.scalar(select(literal(True)).where(mismatched)) is None

    w.settings.organization_visibility_cones = False
    await db.flush()
    ids = {inherited.id, direct.id}
    assert set(
        await db.scalars(
            select(Card.id).where(Card.id.in_(ids), *enriched.where(Card, mode="inventory"))
        )
    ) == {direct.id}
    reference = enriched.ref_clause(
        literal(inherited.type), literal(str(inherited.id)), mode="inventory"
    )
    assert await db.scalar(select(literal(True)).where(reference)) is None
    refreshed = await enriched.with_candidate_grants(db, ids, mode="inventory")
    assert not refreshed.readable(inherited.id, inherited.type, mode="inventory")
    assert refreshed.readable(direct.id, direct.type, mode="inventory")


@pytest.mark.parametrize("value", ["true", 1, [True], {"value": True}])
async def test_malformed_legacy_inherited_grants_fail_closed_everywhere(db, cone_world, value):
    w = cone_world
    await create_stakeholder_role_def(
        db,
        card_type_key="ConeSecret",
        key="malformed",
        permissions={"card.view": value, "card.edit": value, "card.view_costs": value},
    )
    target = w.cards["hidden"]
    db.add(Stakeholder(card_id=target.id, user_id=w.report.id, role="malformed"))
    await db.flush()
    scope = await CardReadScope.load(db, w.manager)
    assert await scope.readable_card_ids(db, [target.id], mode="inventory") == set()
    assert not await is_card_readable(db, w.manager, target.id, mode="inventory")
    assert not await PermissionService.has_card_permission(db, w.manager, target.id, "card.edit")
    assert await PermissionService.card_ids_with_cost_access(db, w.manager, [target.id]) == set()
    result = await PermissionService.get_effective_card_permissions(db, w.manager, target.id)
    assert result["card_level"] == {}
    assert result["effective"]["can_view"] is False
    assert result["effective"]["can_edit"] is False


async def test_candidate_enrichment_stays_bounded_when_the_subtree_grows(db, cone_world):
    from sqlalchemy import event

    w = cone_world
    scope = await CardReadScope.load(db, w.manager)
    target = w.cards["inherited"]
    measured = []
    engine = db.sync_session.get_bind()

    def record(_connection, _cursor, statement, parameters, _context, _many):
        measured.append((statement, len(parameters)))

    async def measure():
        measured.clear()
        event.listen(engine, "before_cursor_execute", record)
        try:
            bounded = await scope.with_candidate_grants(db, [target.id], mode="inventory")
        finally:
            event.remove(engine, "before_cursor_execute", record)
        assert bounded.readable(target.id, target.type, mode="inventory", subtype=target.subtype)
        assert not bounded.readable(
            w.cards["subtype"].id, "ConeScoped", mode="inventory", subtype="hidden"
        )
        assert len(measured) == 1
        return measured[0][1]

    small_parameters = await measure()
    for index in range(12):
        card = await create_card(db, card_type="ConeSecret", name=f"Extra {index}")
        db.add(Stakeholder(card_id=card.id, user_id=w.report.id, role="reader"))
    await db.flush()
    assert await measure() == small_parameters
    assert target.id not in scope.stakeholder_card_ids


@pytest.mark.parametrize("mode", MODES)
async def test_unrestricted_scope_does_no_cone_work(db, cone_world, mode):
    from sqlalchemy import event

    await create_role(db, key="unrestricted", permissions={"inventory.view": True})
    user = await create_user(db, role="unrestricted")
    await CardReadScope.load(db, user)
    statements = []
    engine = db.sync_session.get_bind()

    def record(_connection, _cursor, statement, _parameters, _context, _many):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        scope = await CardReadScope.load(db, user)
        assert scope.clause(Card, mode=mode) is None
        assert (
            await scope.with_candidate_grants(db, [cone_world.cards["inherited"].id], mode=mode)
            is scope
        )
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert statements == []


async def _set_cells(db, type_key: str, overrides: dict) -> None:
    ct = (await db.execute(select(CardType).where(CardType.key == type_key))).scalar_one()
    ct.role_permissions = overrides
    await db.flush()
    PermissionService.invalidate_type_permission_cache()


async def _hold(db, card, user, role: str) -> None:
    db.add(Stakeholder(card_id=card.id, user_id=user.id, role=role))
    await db.flush()


def _expected(*, base_view: bool, cell, mode: str, held: bool) -> bool:
    if cell is False:
        type_ok = False
    elif cell is True:
        type_ok = True
    else:
        type_ok = mode == "module" or base_view
    return type_ok or held


@pytest.fixture
async def world(db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_card_type(db, key="Open", label="Open")
    await create_card_type(db, key="Secret", label="Secret")
    await create_stakeholder_role_def(
        db, card_type_key="Secret", key="grants", permissions={"card.view": True}
    )
    await create_stakeholder_role_def(
        db, card_type_key="Secret", key="nogrant", permissions={"card.edit": True}
    )
    await create_stakeholder_role_def(
        db,
        card_type_key="Secret",
        key="archived",
        permissions={"card.view": True},
        is_archived=True,
    )
    open_card = await create_card(db, card_type="Open", name="Open card")
    secret_plain = await create_card(db, card_type="Secret", name="Secret plain")
    secret_held = await create_card(db, card_type="Secret", name="Secret held")
    return {"open": open_card, "plain": secret_plain, "held": secret_held}


class TestParityMatrix:
    @pytest.mark.parametrize("base_view", [True, False])
    @pytest.mark.parametrize("cell", [None, True, False])
    @pytest.mark.parametrize("standing", [None, "grants", "nogrant", "archived"])
    async def test_every_answer_agrees(self, db, world, base_view, cell, standing):
        await create_role(db, key="r", label="R", permissions={"inventory.view": base_view})
        user = await create_user(db, email=f"{uuid.uuid4().hex[:6]}@t.com", role="r")
        if cell is not None:
            await _set_cells(db, "Secret", {"r": {"inventory.view": cell}})
        if standing:
            await _hold(db, world["held"], user, standing)

        scope = await CardReadScope.load(db, user)
        cards = [
            (world["open"], None, False),
            (world["plain"], cell, False),
            (world["held"], cell, standing == "grants"),
        ]
        ids = [c.id for c, _, _ in cards]
        for mode in MODES:
            sql = set(
                (
                    await db.execute(
                        select(Card.id).where(Card.id.in_(ids), *scope.where(Card, mode=mode))
                    )
                ).scalars()
            )
            for card, card_cell, held in cards:
                want = _expected(base_view=base_view, cell=card_cell, mode=mode, held=held)
                label = f"{card.name} mode={mode}"
                assert (card.id in sql) is want, f"SQL disagrees: {label}"
                assert scope.readable(card.id, card.type, mode=mode) is want, f"Python: {label}"
                assert (await is_card_readable(db, user, card.id, mode=mode)) is want, (
                    f"single-card guard disagrees: {label}"
                )
                if mode == "inventory":
                    legacy = await PermissionService.check_permission(
                        db, user, "inventory.view", card.id, "card.view"
                    )
                    assert legacy is want, f"check_permission disagrees: {label}"


class TestFastPath:
    async def test_stakeholder_reference_and_lazy_role_lookup(self, db, world, monkeypatch):
        await create_role(db, key="r", label="R", permissions={"inventory.view": True})
        user = await create_user(db, email="u@t.com", role="r")
        await _set_cells(db, "Secret", {"r": {"inventory.view": False}})
        await _hold(db, world["held"], user, "grants")
        await _hold(db, world["held"], user, "nogrant")
        original = PermissionService.stakeholder_role_permissions
        original_query = PermissionService.direct_stakeholder_card_roles
        seen = []

        async def record(db, type_key, role_key):
            seen.append(role_key)
            return await original(db, type_key, role_key)

        monkeypatch.setattr(PermissionService, "stakeholder_role_permissions", record)
        monkeypatch.setattr(
            PermissionService,
            "direct_stakeholder_card_roles",
            lambda user_id: original_query(user_id).order_by(Stakeholder.role),
        )
        scope = await CardReadScope.load(db, user)
        assert seen == ["grants"]
        for mode in MODES:
            ids = set(
                (
                    await db.execute(
                        select(Card.id).where(
                            Card.id.in_([world["held"].id, world["plain"].id]),
                            scope.ref_clause(Card.type, cast(Card.id, String), mode=mode),
                        )
                    )
                ).scalars()
            )
            assert ids == {world["held"].id}

    async def test_wildcard_ignores_stored_cells(self, db, world):
        admin = await create_user(db, email="a@t.com", role="admin")
        await _set_cells(db, "Secret", {"admin": {"inventory.view": False}})
        scope = await CardReadScope.load(db, admin)
        assert scope.wildcard
        for mode in MODES:
            assert scope.clause(Card, mode=mode) is None
            assert scope.readable(world["plain"].id, "Secret", mode=mode)

    async def test_no_cells_means_no_clause(self, db, world):
        """Every install until an admin sets a View cell runs unchanged SQL."""
        await create_role(db, key="r", label="R", permissions={"inventory.view": True})
        user = await create_user(db, email="u@t.com", role="r")
        scope = await CardReadScope.load(db, user)
        assert scope.clause(Card, mode="inventory") is None
        assert scope.clause(Card, mode="module") is None
        assert scope.stakeholder_card_ids == frozenset()

    async def test_module_mode_unrestricted_without_global_view(self, db, world):
        """A reports-only role keeps its reports: module mode subtracts only denies."""
        await create_role(db, key="r", label="R", permissions={"reports.ea_dashboard": True})
        user = await create_user(db, email="u@t.com", role="r")
        scope = await CardReadScope.load(db, user)
        assert scope.clause(Card, mode="module") is None
        assert not scope.can_browse_inventory

    async def test_everything_scope(self):
        scope = CardReadScope.everything()
        assert scope.is_unrestricted(mode="inventory")
        assert scope.is_unrestricted(mode="module")
        assert scope.can_browse_inventory


class TestScopeQuestions:
    async def test_allow_cell_opens_the_inventory(self, db, world):
        await create_role(db, key="r", label="R", permissions={})
        user = await create_user(db, email="u@t.com", role="r")
        await _set_cells(db, "Secret", {"r": {"inventory.view": True}})
        scope = await CardReadScope.load(db, user)
        assert scope.can_browse_inventory
        assert scope.type_readable("Secret", mode="inventory")
        assert not scope.type_readable("Open", mode="inventory")
        # Returned by the route helper, not refused.
        assert (await require_inventory_browse(db, user)).allowed_types == {"Secret"}

    async def test_no_view_no_allow_refuses_browse(self, db, world):
        from fastapi import HTTPException

        await create_role(db, key="r", label="R", permissions={})
        user = await create_user(db, email="u@t.com", role="r")
        with pytest.raises(HTTPException) as exc:
            await require_inventory_browse(db, user)
        assert exc.value.status_code == 403

    async def test_type_created_after_load_is_readable_in_module_mode(self, db, world):
        await create_role(db, key="r", label="R", permissions={"inventory.view": True})
        user = await create_user(db, email="u@t.com", role="r")
        await _set_cells(db, "Secret", {"r": {"inventory.view": False}})
        scope = await CardReadScope.load(db, user)
        await create_card_type(db, key="Later", label="Later")
        later = await create_card(db, card_type="Later", name="Later card")
        found = (
            await db.execute(
                select(Card.id).where(Card.id == later.id, *scope.where(Card, mode="module"))
            )
        ).scalar_one_or_none()
        assert found == later.id
        assert scope.readable(later.id, "Later", mode="module")

    async def test_readable_card_ids(self, db, world):
        await create_role(db, key="r", label="R", permissions={"inventory.view": True})
        user = await create_user(db, email="u@t.com", role="r")
        await _set_cells(db, "Secret", {"r": {"inventory.view": False}})
        scope = await CardReadScope.load(db, user)
        ids = {world["open"].id, world["plain"].id, uuid.uuid4()}
        assert await scope.readable_card_ids(db, ids, mode="module") == {world["open"].id}

    async def test_keep_hidden_merges_back_what_the_caller_never_saw(self, db, world):
        await create_role(db, key="r", label="R", permissions={"inventory.view": True})
        user = await create_user(db, email="u@t.com", role="r")
        await _set_cells(db, "Secret", {"r": {"inventory.view": False}})
        scope = await CardReadScope.load(db, user)
        existing = {world["open"].id: "Open", world["plain"].id: "Secret"}
        # The client saw only the Open card and removed it.
        assert scope.keep_hidden(existing, set(), mode="module") == {world["plain"].id}

    async def test_unknown_card_is_404(self, db, world):
        from fastapi import HTTPException

        await create_role(db, key="r", label="R", permissions={"inventory.view": True})
        user = await create_user(db, email="u@t.com", role="r")
        with pytest.raises(HTTPException) as exc:
            await require_card_readable(db, user, uuid.uuid4(), mode="module")
        assert exc.value.status_code == 404

    async def test_impersonation_uses_the_impersonated_role(self, db, world):
        await create_role(db, key="r", label="R", permissions={"inventory.view": True})
        admin = await create_user(db, email="a@t.com", role="admin")
        await _set_cells(db, "Secret", {"r": {"inventory.view": False}})
        token = request_impersonation.set((str(admin.id), "r"))
        try:
            scope = await CardReadScope.load(db, admin)
        finally:
            request_impersonation.reset(token)
        assert not scope.wildcard
        assert not scope.readable(world["plain"].id, "Secret", mode="module")

    async def test_cells_of_another_role_do_not_apply(self, db, world):
        await create_role(db, key="r", label="R", permissions={"inventory.view": True})
        await create_role(db, key="other", label="O", permissions={"inventory.view": True})
        user = await create_user(db, email="u@t.com", role="r")
        await _set_cells(db, "Secret", {"other": {"inventory.view": False}})
        scope = await CardReadScope.load(db, user)
        assert scope.clause(Card, mode="inventory") is None


class TestViewDenyRemovesLandscapeAuthority:
    """An explicit View deny takes every landscape-wide grant on the type away."""

    @pytest.fixture
    async def member(self, db, world):
        await create_role(
            db,
            key="r",
            label="R",
            permissions={
                "inventory.view": True,
                "inventory.edit": True,
                "comments.create": True,
                "ppm.view": True,
            },
        )
        user = await create_user(db, email="u@t.com", role="r")
        await _set_cells(db, "Secret", {"r": {"inventory.view": False, "inventory.edit": True}})
        return user

    async def test_has_app_permission(self, db, member):
        for perm in ("inventory.view", "inventory.edit", "comments.create", "ppm.view"):
            assert not await PermissionService.has_app_permission(
                db, member, perm, card_type_key="Secret"
            ), perm
            assert await PermissionService.has_app_permission(
                db, member, perm, card_type_key="Open"
            ), perm

    async def test_is_type_denied(self, db, member):
        assert await PermissionService.is_type_denied(db, member, "inventory.edit", "Secret")
        assert await PermissionService.is_type_denied(db, member, "comments.create", "Secret")
        assert not await PermissionService.is_type_denied(db, member, "inventory.edit", "Open")

    async def test_effective_card_permissions(self, db, world, member):
        eff = await PermissionService.get_effective_card_permissions(db, member, world["plain"].id)
        assert eff["effective"]["can_view"] is False
        assert eff["effective"]["can_edit"] is False
        assert eff["effective"]["can_create_comments"] is False

    async def test_stakeholder_authority_survives(self, db, world, member):
        await _hold(db, world["held"], member, "grants")
        eff = await PermissionService.get_effective_card_permissions(db, member, world["held"].id)
        assert eff["effective"]["can_view"] is True

    async def test_lacking_global_view_does_not_strip_other_grants(self, db, world):
        """Only an explicit deny cell strips; a role without View keeps its writes."""
        await create_role(db, key="w", label="W", permissions={"inventory.edit": True})
        user = await create_user(db, email="w@t.com", role="w")
        assert await PermissionService.has_app_permission(
            db, user, "inventory.edit", card_type_key="Secret"
        )
