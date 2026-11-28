"""Bulk permission checks keep their query cost bounded by the request."""

from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import event

from app.api.v1.cards import _ensure_permission_on_each
from app.models.app_settings import AppSettings
from app.models.stakeholder import Stakeholder
from app.services import cost_item_types
from app.services.cost_import import ImportRow, plan_import
from app.services.fiscal_year import current_fiscal_year
from tests.conftest import (
    create_card,
    create_card_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)


@pytest.fixture
async def chart(db):
    await create_role(db, key="bulk_manager", permissions={})
    await create_card_type(db, key="Organization", has_hierarchy=True)
    await create_card_type(
        db, key="Application", role_permissions={"bulk_manager": {"inventory.view": False}}
    )
    position = await create_stakeholder_role_def(
        db, card_type_key="Organization", key="position", permissions={}
    )
    position.is_position_role = True
    await create_stakeholder_role_def(
        db,
        card_type_key="Application",
        key="editor",
        permissions={
            "card.view": True,
            "card.edit": True,
            "card.view_costs": True,
            "card.edit_costs": True,
        },
    )
    manager = await create_user(db, email="bulk-manager@test.com", role="bulk_manager")
    report = await create_user(db, email="bulk-report@test.com", role="bulk_manager")
    root = await create_card(db, card_type="Organization", name="Manager")
    child = await create_card(db, card_type="Organization", name="Report", parent_id=root.id)
    root.organization_cone_state = child.organization_cone_state = "connected"
    db.add_all(
        [
            AppSettings(id="default", organization_visibility_cones=True),
            Stakeholder(card_id=root.id, user_id=manager.id, role="position"),
            Stakeholder(card_id=child.id, user_id=report.id, role="position"),
        ]
    )
    cards = [await create_card(db, name=f"Inherited target {index}") for index in range(8)]
    db.add_all(Stakeholder(card_id=card.id, user_id=report.id, role="editor") for card in cards)
    await cost_item_types.create_item(db, "lic", "Licenses")
    await db.flush()
    return SimpleNamespace(manager=manager, cards=cards)


@contextmanager
def recursive_queries(db):
    statements = []
    engine = db.sync_session.get_bind()

    def record(_connection, _cursor, statement, _parameters, _context, _many):
        if "WITH RECURSIVE" in statement:
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", record)


async def test_bulk_card_edit_checks_one_cone_per_batch_instead_of_per_card(db, chart):
    async def check(cards):
        await _ensure_permission_on_each(
            db,
            chart.manager,
            [card.id for card in cards],
            app_perm="inventory.edit",
            card_perm="card.edit",
        )

    await check(chart.cards[:1])
    with recursive_queries(db) as small:
        await check(chart.cards[:1])
    with recursive_queries(db) as large:
        await check(chart.cards)
    assert small
    assert len(large) == len(small)


async def test_cost_import_rechecks_locked_cards_with_bounded_cone_queries(db, chart):
    rows = [
        ImportRow(index + 2, str(card.id), current_fiscal_year(1), "lic", 10, None)
        for index, card in enumerate(chart.cards)
    ]
    await plan_import(db, chart.manager, rows[:1], for_apply=True)
    with recursive_queries(db) as small:
        single = await plan_import(db, chart.manager, rows[:1], for_apply=True)
    with recursive_queries(db) as large:
        batch = await plan_import(db, chart.manager, rows, for_apply=True)
    assert single.matched == 1
    assert batch.matched == 8
    assert batch.skipped == []
    assert small
    assert len(large) == len(small)


async def test_bulk_card_permission_keeps_hidden_and_missing_cards_as_404(db, chart):
    hidden = await create_card(db, name="Unreadable target")
    for card_id in (hidden.id, uuid4()):
        with pytest.raises(HTTPException) as caught:
            await _ensure_permission_on_each(
                db,
                chart.manager,
                [chart.cards[0].id, card_id],
                app_perm="inventory.edit",
                card_perm="card.edit",
            )
        assert caught.value.status_code == 404


async def test_bulk_card_permission_preserves_first_five_denied_ids(db, chart):
    with pytest.raises(HTTPException) as caught:
        await _ensure_permission_on_each(
            db,
            chart.manager,
            [card.id for card in chart.cards],
            app_perm="inventory.delete",
            card_perm="card.delete",
        )
    assert caught.value.status_code == 403
    assert caught.value.detail == (
        "Not enough permissions for cards: "
        + ", ".join(str(card.id) for card in chart.cards[:5])
        + " (and possibly more)"
    )
