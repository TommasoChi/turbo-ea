from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, select

from app.models.card_cost import CardCost
from app.models.card_license import CardLicense
from app.models.event import Event
from app.schemas.survey_yearly_items import (
    CostConfirmOp,
    CostCopyOp,
    CostOp,
    CostOpsBody,
    CostRemoveOp,
    CostSetOp,
    LicenseConfirmOp,
    LicenseCopyOp,
    LicenseOpsBody,
    LicenseRemoveOp,
    LicenseSetOp,
)
from app.services import card_costs, card_licenses
from app.services import cost_item_types as cost_cat
from app.services import survey_yearly_items as svc
from app.services.event_bus import event_bus
from app.services.fiscal_year import current_fiscal_year
from tests.conftest import create_card, create_card_type, create_license_type, create_user

SM = 1
CUR = current_fiscal_year(SM)
FC = CUR + 1


async def _cost_card(db, *, rows=True):
    for key in ("licenses", "maintenance", "A", "B", "X"):
        await cost_cat.create_item(db, key, key, None)
    await create_card_type(
        db,
        key="Application",
        fields_schema=[
            {"section": "Cost", "fields": [{"key": "costTotalAnnual", "type": "cost", "weight": 0}]}
        ],
    )
    card = await create_card(db)
    if rows:
        db.add(
            CardCost(
                card_id=card.id,
                fiscal_year=CUR,
                items={
                    "licenses": {"amount": 1200, "renewal_date": None},
                    "maintenance": {"amount": 400, "renewal_date": None},
                },
            )
        )
        await db.flush()
    return card


async def _license_card(db):
    for key in ("admin", "prod"):
        await create_license_type(db, key, key.upper(), metric_key="users")
    await create_card_type(db, key="Application")
    card = await create_card(db)
    db.add(
        CardLicense(
            card_id=card.id,
            fiscal_year=CUR,
            items={"users": {"admin": {"licensed": 10, "actual": 4}}},
        )
    )
    await db.flush()
    return card


def _amounts(window, year):
    yc = next(y for y in window if y.fiscal_year == year)
    return {i.key: i.amount for i in yc.items}


def _cells(window, year):
    yl = next(y for y in window if y.fiscal_year == year)
    return {(m.metric, t.key): (t.licensed, t.actual) for m in yl.metrics for t in m.types}


def _window_snapshot(window):
    return [
        (y.fiscal_year, y.confirmed, sorted(_amounts(window, y.fiscal_year).items()))
        for y in window
    ]


async def _events(db, card, event_type):
    return (
        await db.execute(
            select(func.count())
            .select_from(Event)
            .where(Event.card_id == card.id, Event.event_type == event_type)
        )
    ).scalar_one()


def _set(key, amount, year=CUR):
    return CostSetOp(op="set", year=year, key=key, amount=amount)


# ---------------------------------------------------------------- costs preview


async def test_preview_costs_with_no_ops_is_the_card_as_it_is(db):
    card = await _cost_card(db)
    window, olds = await svc.preview_costs(db, card, [])
    assert olds == []
    assert _window_snapshot(window) == _window_snapshot(
        await card_costs.get_window(db, card.id, SM)
    )


async def test_preview_costs_returns_the_draft_and_writes_nothing(db):
    card = await _cost_card(db)
    card_id = card.id
    before = _window_snapshot(await card_costs.get_window(db, card_id, SM))
    ops = [_set("licenses", 1500), CostRemoveOp(op="remove", year=CUR, key="maintenance")]
    window, olds = await svc.preview_costs(db, card, ops)
    assert _amounts(window, CUR) == {"licenses": 1500}
    assert olds == [
        {"amount": 1200.0, "renewal_date": None},
        {"amount": 400.0, "renewal_date": None},
    ]
    assert _window_snapshot(await card_costs.get_window(db, card_id, SM)) == before


async def test_preview_costs_order_matters(db):
    card = await _cost_card(db)
    forward = [_set("X", 10), CostCopyOp(op="copy_to_forecast", year=CUR, key="X")]
    window, olds = await svc.preview_costs(db, card, forward)
    assert _amounts(window, FC) == {"X": 10}
    assert olds == [None, None]
    with pytest.raises(svc.ReplayError) as e:
        await svc.preview_costs(db, card, list(reversed(forward)))
    assert (e.value.index, e.value.code) == (0, "unknown_item")


async def test_preview_costs_old_of_copy_is_the_forecast_row(db):
    card = await _cost_card(db)
    db.add(CardCost(card_id=card.id, fiscal_year=FC, items={"licenses": {"amount": 7}}))
    await db.flush()
    _, olds = await svc.preview_costs(
        db, card, [CostCopyOp(op="copy_to_forecast", year=CUR, key="licenses")]
    )
    assert olds == [{"amount": 7.0, "renewal_date": None}]


async def test_preview_costs_confirm_has_no_old(db):
    card = await _cost_card(db)
    window, olds = await svc.preview_costs(db, card, [CostConfirmOp(op="confirm", year=CUR - 1)])
    assert olds == [None]
    assert next(y for y in window if y.fiscal_year == CUR - 1).confirmed


async def test_preview_costs_publishes_no_event(db, monkeypatch):
    card = await _cost_card(db)
    publish, fanout = AsyncMock(), MagicMock()
    monkeypatch.setattr(event_bus, "publish", publish)
    monkeypatch.setattr(event_bus, "fanout", fanout)
    await svc.preview_costs(db, card, [_set("licenses", 1)])
    publish.assert_not_called()
    fanout.assert_not_called()
    assert (await db.execute(select(func.count()).select_from(Event))).scalar_one() == 0


async def test_preview_costs_surfaces_the_service_error(db):
    card = await _cost_card(db)
    await cost_cat.update_item(db, "A", archived=True)
    with pytest.raises(svc.ReplayError) as e:
        await svc.preview_costs(db, card, [_set("A", 5)])
    assert (e.value.index, e.value.code) == (0, "archived_item")
    assert str(e.value) == e.value.message and e.value.message


# ----------------------------------------------------------------- costs apply


async def test_apply_costs_writes_and_groups_runs(db):
    card = await _cost_card(db, rows=False)
    user = await create_user(db)
    ops = [
        _set("A", 10),
        _set("B", 5),
        CostCopyOp(op="copy_to_forecast", year=CUR, key="A"),
        CostConfirmOp(op="confirm", year=CUR),
    ]
    deferred: list[dict] = []
    assert await svc.apply_costs(db, card, user.id, ops, deferred_messages=deferred) is True
    window = await card_costs.get_window(db, card.id, SM)
    assert _amounts(window, CUR) == {"A": 10, "B": 5}
    assert _amounts(window, FC) == {"A": 10}
    assert await _events(db, card, "card.costs_updated") == 3
    assert len(deferred) == 3
    assert card.attributes["costTotalAnnual"] == 15


async def test_apply_costs_keeps_the_stored_provider(db):
    card = await _cost_card(db, rows=False)
    user = await create_user(db)
    db.add(
        CardCost(
            card_id=card.id,
            fiscal_year=CUR,
            items={"A": {"amount": 1, "renewal_date": None, "provider_id": "p-1"}},
        )
    )
    await db.flush()
    await svc.apply_costs(db, card, user.id, [_set("A", 99)], deferred_messages=[])
    row = (await db.execute(select(CardCost).where(CardCost.card_id == card.id))).scalar_one()
    assert row.items["A"]["provider_id"] == "p-1" and row.items["A"]["amount"] == 99


async def test_apply_costs_noop_remove_publishes_nothing(db):
    card = await _cost_card(db)
    user = await create_user(db)
    deferred: list[dict] = []
    ops = [CostRemoveOp(op="remove", year=CUR, key="A")]
    assert await svc.apply_costs(db, card, user.id, ops, deferred_messages=deferred) is False
    assert await _events(db, card, "card.costs_updated") == 0
    assert deferred == []


async def test_apply_costs_propagates_service_errors(db):
    card = await _cost_card(db)
    user = await create_user(db)
    with pytest.raises(card_costs.CostError) as e:
        await svc.apply_costs(
            db,
            card,
            user.id,
            [CostCopyOp(op="copy_to_forecast", year=CUR, key="A")],
            deferred_messages=[],
        )
    assert e.value.code == "unknown_item"


# ------------------------------------------------------------- licenses preview


def _lset(metric, key, licensed, actual=None, year=CUR):
    return LicenseSetOp(
        op="set", year=year, metric=metric, key=key, licensed=licensed, actual=actual
    )


async def test_preview_licenses_with_no_ops_is_the_card_as_it_is(db):
    card = await _license_card(db)
    window, olds = await svc.preview_licenses(db, card, [])
    assert olds == []
    assert _cells(window, CUR) == _cells(await card_licenses.get_window(db, card, SM), CUR)


async def test_preview_licenses_returns_the_draft_and_writes_nothing(db):
    card = await _license_card(db)
    card_id = card.id
    ops = [
        _lset("users", "prod", 3, 1),
        LicenseRemoveOp(op="remove", year=CUR, metric="users", key="admin"),
    ]
    window, olds = await svc.preview_licenses(db, card, ops)
    assert _cells(window, CUR) == {("users", "prod"): (3, 1)}
    assert olds == [None, {"licensed": 10, "actual": 4}]
    row = (await db.execute(select(CardLicense).where(CardLicense.card_id == card_id))).scalar_one()
    assert row.items == {"users": {"admin": {"licensed": 10, "actual": 4}}}


async def test_preview_licenses_order_matters(db):
    card = await _license_card(db)
    copy = LicenseCopyOp(op="copy_to_forecast", year=CUR, metric="users", key="prod")
    window, _ = await svc.preview_licenses(db, card, [_lset("users", "prod", 6), copy])
    assert _cells(window, FC) == {("users", "prod"): (6, None)}
    with pytest.raises(svc.ReplayError) as e:
        await svc.preview_licenses(db, card, [copy, _lset("users", "prod", 6)])
    assert (e.value.index, e.value.code) == (0, "unknown_type")


async def test_preview_licenses_actual_absent_is_none_and_confirm_has_no_old(db):
    card = await _license_card(db)
    window, olds = await svc.preview_licenses(
        db, card, [_lset("users", "admin", 11), LicenseConfirmOp(op="confirm", year=CUR - 1)]
    )
    assert _cells(window, CUR)[("users", "admin")] == (11, None)
    assert olds == [{"licensed": 10, "actual": 4}, None]


async def test_preview_licenses_old_of_copy_is_the_forecast_row(db):
    card = await _license_card(db)
    db.add(
        CardLicense(card_id=card.id, fiscal_year=FC, items={"users": {"admin": {"licensed": 2}}})
    )
    await db.flush()
    _, olds = await svc.preview_licenses(
        db, card, [LicenseCopyOp(op="copy_to_forecast", year=CUR, metric="users", key="admin")]
    )
    assert olds == [{"licensed": 2, "actual": None}]


async def test_preview_licenses_publishes_no_event(db, monkeypatch):
    card = await _license_card(db)
    publish, fanout = AsyncMock(), MagicMock()
    monkeypatch.setattr(event_bus, "publish", publish)
    monkeypatch.setattr(event_bus, "fanout", fanout)
    await svc.preview_licenses(db, card, [_lset("users", "prod", 1)])
    publish.assert_not_called()
    fanout.assert_not_called()
    assert (await db.execute(select(func.count()).select_from(Event))).scalar_one() == 0


async def test_preview_licenses_surfaces_forecast_actual(db):
    card = await _license_card(db)
    with pytest.raises(svc.ReplayError) as e:
        await svc.preview_licenses(db, card, [_lset("users", "prod", 1, 1, year=FC)])
    assert (e.value.index, e.value.code) == (0, "forecast_actual")


# -------------------------------------------------------------- licenses apply


async def test_apply_licenses_writes_and_groups_runs(db):
    card = await _license_card(db)
    user = await create_user(db)
    ops = [
        _lset("users", "prod", 3, 1),
        _lset("users", "admin", 12, 5),
        LicenseCopyOp(op="copy_to_forecast", year=CUR, metric="users", key="prod"),
        LicenseConfirmOp(op="confirm", year=CUR),
    ]
    deferred: list[dict] = []
    assert await svc.apply_licenses(db, card, user.id, ops, deferred_messages=deferred) is True
    window = await card_licenses.get_window(db, card, SM)
    assert _cells(window, CUR) == {("users", "prod"): (3, 1), ("users", "admin"): (12, 5)}
    assert _cells(window, FC) == {("users", "prod"): (3, None)}
    assert await _events(db, card, "card.licenses_updated") == 3
    assert len(deferred) == 3


async def test_apply_licenses_keeps_unmentioned_cells(db):
    card = await _license_card(db)
    user = await create_user(db)
    await svc.apply_licenses(db, card, user.id, [_lset("users", "prod", 1)], deferred_messages=[])
    assert _cells(await card_licenses.get_window(db, card, SM), CUR)[("users", "admin")] == (10, 4)


async def test_apply_licenses_noop_remove_publishes_nothing(db):
    card = await _license_card(db)
    user = await create_user(db)
    ops = [LicenseRemoveOp(op="remove", year=CUR, metric="users", key="prod")]
    deferred: list[dict] = []
    assert await svc.apply_licenses(db, card, user.id, ops, deferred_messages=deferred) is False
    assert await _events(db, card, "card.licenses_updated") == 0
    assert deferred == []


async def test_apply_licenses_propagates_service_errors(db):
    card = await _license_card(db)
    user = await create_user(db)
    with pytest.raises(card_licenses.LicenseError) as e:
        await svc.apply_licenses(
            db, card, user.id, [_lset("users", "prod", 1, 1, year=FC)], deferred_messages=[]
        )
    assert e.value.code == "forecast_actual"


# ------------------------------------------------------------- pure validation


def test_ops_body_rejects_201_ops():
    ops = [{"op": "confirm", "year": 2025}] * 201
    with pytest.raises(ValidationError):
        CostOpsBody(ops=ops)
    with pytest.raises(ValidationError):
        LicenseOpsBody(ops=ops)
    assert len(CostOpsBody(ops=ops[:200]).ops) == 200


def test_cost_set_rejects_amount_above_card_cap():
    with pytest.raises(ValidationError):
        CostSetOp(op="set", year=2025, key="A", amount=1e16)
    with pytest.raises(ValidationError):
        CostSetOp(op="set", year=2025, key="A", amount=-1)
    with pytest.raises(ValidationError):
        CostSetOp(op="set", year=2025, key="A", amount=float("nan"))
    with pytest.raises(ValidationError):
        CostSetOp(op="set", year=2025, key="A", amount=1e15 + 1)
    assert CostSetOp(op="set", year=2025, key="A", amount=1e15).amount == 1e15


def test_license_set_requires_licensed():
    with pytest.raises(ValidationError):
        LicenseSetOp(op="set", year=2025, metric="users", key="admin")
    assert LicenseSetOp(op="set", year=2025, metric="users", key="admin", licensed=1).actual is None


def test_client_sent_old_is_dropped():
    op = TypeAdapter(CostOp).validate_python(
        {"op": "remove", "year": 2025, "key": "A", "old": {"amount": 1}}
    )
    assert "old" not in op.model_dump()


def test_year_and_key_are_bounded():
    for bad in (
        {"year": 1899, "key": "A"},
        {"year": 2201, "key": "A"},
        {"year": 2025, "key": "1a"},
    ):
        with pytest.raises(ValidationError):
            CostRemoveOp(op="remove", **bad)


# ------------------------------------------------------------ stored proposals


async def test_proposal_to_store_costs_keeps_each_old_value(db):
    card = await _cost_card(db)
    ops = [
        {"op": "set", "year": CUR, "key": "licenses", "amount": 1500},
        {"op": "remove", "year": CUR, "key": "maintenance"},
        {"op": "set", "year": CUR, "key": "A", "amount": 5},
    ]
    stored = await svc.proposal_to_store(db, card, "cost_items", {"ops": ops})
    assert stored == {
        "ops": [
            {**ops[0], "renewal_date": None, "old": {"amount": 1200, "renewal_date": None}},
            {**ops[1], "old": {"amount": 400, "renewal_date": None}},
            {**ops[2], "renewal_date": None, "old": None},
        ]
    }


async def test_proposal_to_store_keeps_a_renewal_date_as_json_text(db):
    # Stored in a JSONB column: a date object would not serialise.
    card = await _cost_card(db)
    op = {"op": "set", "year": CUR, "key": "A", "amount": 5, "renewal_date": "2026-03-31"}
    stored = await svc.proposal_to_store(db, card, "cost_items", {"ops": [op]})
    assert stored == {"ops": [{**op, "old": None}]}


async def test_proposal_to_store_licenses_keeps_each_old_value(db):
    card = await _license_card(db)
    op = {"op": "set", "year": CUR, "metric": "users", "key": "admin", "licensed": 12}
    stored = await svc.proposal_to_store(db, card, "licenses", {"ops": [op]})
    assert stored == {"ops": [{**op, "actual": None, "old": {"licensed": 10, "actual": 4}}]}


@pytest.mark.parametrize("kind", ["cost_items", "licenses"])
@pytest.mark.parametrize("empty", [None, {}, {"ops": []}])
async def test_proposal_to_store_nothing_is_none(db, kind, empty):
    card = await _cost_card(db)
    assert await svc.proposal_to_store(db, card, kind, empty) is None


@pytest.mark.parametrize("kind", ["cost_items", "licenses"])
@pytest.mark.parametrize("bad", [[], "", 0, [1], {"ops": [{"op": "nope"}]}, {"ops": "x"}])
async def test_proposal_to_store_malformed_is_refused(db, kind, bad):
    card = await _cost_card(db)
    with pytest.raises(svc.MalformedProposalError):
        await svc.proposal_to_store(db, card, kind, bad)


async def test_proposal_to_store_names_the_refused_op(db):
    card = await _cost_card(db)
    ops = [
        {"op": "set", "year": CUR, "key": "A", "amount": 1},
        {"op": "set", "year": CUR, "key": "unknown_key", "amount": 1},
    ]
    with pytest.raises(svc.ReplayError) as exc:
        await svc.proposal_to_store(db, card, "cost_items", {"ops": ops})
    assert exc.value.index == 1


async def test_proposal_to_store_refuses_an_unknown_kind(db):
    card = await _cost_card(db)
    with pytest.raises(ValueError, match="kind"):
        await svc.proposal_to_store(db, card, "costs", {"ops": []})
