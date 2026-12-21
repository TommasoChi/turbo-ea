"""The fill service: one locked card, and the nightly pass that records its History."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

import pytest
from sqlalchemy import event as sa_event
from sqlalchemy import select, update

from app.models.calculation import Calculation
from app.models.card import Card
from app.models.event import Event
from app.models.mutation_batch import MutationBatch
from app.models.notification import Notification
from app.models.stakeholder import Stakeholder
from app.services import calculation_fill as fill
from app.services import data_quality
from app.services.calculation_engine import RunTally, run_calculations_for_type
from app.services.card_read_scope import CardReadScope
from app.services.event_bus import event_bus, request_batch_id, request_origin
from app.services.rollback_service import execute_rollback, plan_rollback
from tests.conftest import create_card, create_card_type, create_user

T = ["Priority"]
SCHEMA = [
    {
        "section": "Main",
        "fields": [
            {"key": "Priority", "label": "P", "type": "text"},
            {"key": "Other", "label": "O", "type": "text"},
        ],
    }
]


def _calc(field="Priority", formula='"low"', *, only_when_empty=True, order=0):
    return Calculation(
        name=f"calc {field} {order}",
        formula=formula,
        target_type_key="Initiative",
        target_field_key=field,
        is_active=True,
        execution_order=order,
        only_when_empty=only_when_empty,
    )


@pytest.fixture
async def env(db):
    await create_card_type(db, key="Initiative", label="Initiative", fields_schema=SCHEMA)
    db.add(_calc())
    await db.commit()


async def _events(db, card_id=None):
    q = select(Event).where(Event.event_type == "card.updated")
    if card_id is not None:
        q = q.where(Event.card_id == card_id)
    return (await db.execute(q)).scalars().all()


async def _batches(db):
    q = select(MutationBatch).where(MutationBatch.tool_name == "Nightly calculation fill")
    return (await db.execute(q)).scalars().all()


@pytest.fixture
def score_batches(monkeypatch):
    batches: list[list[UUID]] = []
    rescore = data_quality.rescore_cards

    async def record(db, ids):
        batches.append(list(ids))
        return await rescore(db, ids)

    monkeypatch.setattr(data_quality, "rescore_cards", record)
    return batches


async def test_manual_changes_score_zero_and_clear_only_on_visible_active_cards(db, score_batches):
    fields = [{"key": f"x{i}", "type": "number", "readonly": i == 7} for i in range(10)]
    buckets = ("description", "lifecycle", "relations", "tags", "stakeholders")
    await create_card_type(
        db,
        key="Initiative",
        fields_schema=[{"section": "Main", "fields": fields}],
        section_config={"__dataQuality": dict.fromkeys(buckets, 0)},
    )
    attrs = {f"x{i}": 1 for i in range(7)}
    card = await create_card(
        db, card_type="Initiative", attributes=attrs, data_quality=70, approval_status="APPROVED"
    )
    before = card.updated_at = datetime(2020, 1, 1, tzinfo=UTC)
    hidden = await create_card(db, card_type="Initiative", subtype="hidden")
    archived = await create_card(db, card_type="Initiative", status="ARCHIVED")
    scope = CardReadScope(
        role_key="restricted",
        wildcard=False,
        base_view=True,
        denied_types=frozenset(),
        allowed_types=frozenset(),
        stakeholder_card_ids=frozenset(),
        subtype_denials=(("Initiative", frozenset({"hidden"})),),
    )
    calc = _calc("x7", "0", only_when_empty=False)
    db.add(calc)
    await db.commit()

    report = await run_calculations_for_type(db, "Initiative", scope=scope)
    await db.refresh(card)
    assert report["cards_processed"] == 1
    assert card.attributes == {**attrs, "x7": 0}
    assert card.data_quality == 80
    assert (card.updated_at, card.approval_status) == (before, "APPROVED")

    calc.formula = "None"
    await run_calculations_for_type(db, "Initiative", scope=scope)
    await db.refresh(card)
    assert card.attributes == attrs
    assert card.data_quality == 70
    assert score_batches == [[card.id], [card.id]]
    assert hidden.attributes == archived.attributes == {}


async def test_manual_changes_batch_multiple_writes_but_skip_equal_and_failed(db, score_batches):
    await create_card_type(db, key="Initiative", fields_schema=SCHEMA)
    db.add_all(
        [
            _calc("Priority", '"low"', only_when_empty=False),
            _calc("Other", '"x"', only_when_empty=False, order=1),
            _calc("Error", "1 / 0", only_when_empty=False, order=2),
        ]
    )
    changed = [await create_card(db, card_type="Initiative") for _ in range(2)]
    equal = await create_card(
        db,
        card_type="Initiative",
        attributes={"Priority": "low", "Other": "x"},
        data_quality=17,
        approval_status="APPROVED",
    )
    await db.commit()

    report = await run_calculations_for_type(db, "Initiative")
    assert report["calculations_failed"] == 3
    assert report["calculations_succeeded"] == 6
    (batch,) = score_batches
    assert sorted(batch) == sorted(card.id for card in changed)
    await db.refresh(equal)
    assert (equal.data_quality, equal.approval_status) == (17, "APPROVED")

    await run_calculations_for_type(db, "Initiative")
    assert score_batches == [batch]


@pytest.mark.parametrize("order,second_score", [(-1, True), (1, False)])
async def test_manual_changes_after_fill_only_rescore_a_later_write(
    db, env, score_batches, order, second_score
):
    # When Other runs first, Priority becomes available only on the ordinary pass.
    db.add(_calc("Other", "data.Priority", only_when_empty=False, order=order))
    card = await create_card(db, card_type="Initiative")
    await db.commit()
    tally = RunTally()
    scope = CardReadScope.everything()
    filled = await fill.fill_cards_of_type(
        db, "Initiative", actor_id=None, tally=tally, scope=scope
    )
    assert filled == 1
    fill_time = card.updated_at
    assert card.data_quality == (25 if second_score else 50)

    await run_calculations_for_type(db, "Initiative", tally=tally, scope=scope)
    await db.refresh(card)
    assert card.attributes == {"Priority": "low", "Other": "low"}
    assert card.data_quality == 50
    assert score_batches == ([[card.id]] if second_score else [])
    assert card.updated_at == fill_time
    assert len(await _events(db, card.id)) == 1


async def test_manual_changes_rollback_values_and_scores_on_scoring_error(db, monkeypatch):
    await create_card_type(db, key="Initiative", fields_schema=SCHEMA)
    card = await create_card(db, card_type="Initiative")
    db.add(_calc("Other", '"x"', only_when_empty=False))
    await db.commit()
    rescore = data_quality.rescore_cards

    async def fail_after_scoring(db, ids):
        with db.no_autoflush:
            assert await db.scalar(select(Card.attributes).where(Card.id == card.id)) == {
                "Other": "x"
            }
        await rescore(db, ids)
        await db.flush()
        assert await db.scalar(select(Card.data_quality).where(Card.id == card.id)) == 25
        raise RuntimeError("scoring failed")

    monkeypatch.setattr(data_quality, "rescore_cards", fail_after_scoring)
    with pytest.raises(RuntimeError, match="scoring failed"):
        async with db.begin():
            await run_calculations_for_type(db, "Initiative")

    await db.refresh(card)
    assert card.attributes == {}
    assert card.data_quality == 0


async def test_fill_types_lists_active_fill_targets_only(db, env):
    db.add(_calc("Other", "1", only_when_empty=False, order=1))
    inactive = _calc("Other", '"x"', order=2)
    inactive.is_active = False
    db.add(inactive)
    await db.commit()
    assert await fill.fill_types(db) == {"Initiative": ["Priority"]}


async def test_candidate_card_ids_skips_archived_and_filled_cards(db, env):
    empty = await create_card(db, card_type="Initiative", name="empty")
    blank = await create_card(db, card_type="Initiative", name="blank", attributes={"Priority": ""})
    null = await create_card(db, card_type="Initiative", name="null", attributes={"Priority": None})
    await create_card(db, card_type="Initiative", name="set", attributes={"Priority": "high"})
    archived = await create_card(db, card_type="Initiative", name="old")
    archived.status = "ARCHIVED"
    await db.commit()
    ids = await fill.candidate_card_ids(db, "Initiative", ["Priority"])
    assert set(ids) == {empty.id, blank.id, null.id}


async def test_candidate_card_ids_come_back_sorted_by_id(db, env):
    for i in range(8):
        await create_card(db, card_type="Initiative", name=f"c{i}")
    await db.commit()
    ids = await fill.candidate_card_ids(db, "Initiative", ["Priority"])
    assert len(ids) == 8
    assert ids == sorted(ids)


async def test_fill_card_publishes_whole_attributes_event(db, env):
    card = await create_card(db, card_type="Initiative", name="I", attributes={"Other": "x"})
    await db.commit()
    before = card.updated_at
    assert (await fill.fill_card(db, card.id, actor_id=None, targets=T)).filled is True
    await db.commit()
    (event,) = await _events(db, card.id)
    assert event.user_id is None
    assert event.data["source"] == "calculation_fill"
    assert event.data["changes"]["attributes"] == {
        "old": {"Other": "x"},
        "new": {"Other": "x", "Priority": "low"},
    }
    assert (await db.get(Card, card.id)).updated_at > before


async def test_fill_card_rechecks_under_lock(db, env):
    card = await create_card(db, card_type="Initiative", name="I")
    await db.commit()
    ids = await fill.candidate_card_ids(db, "Initiative", ["Priority"])
    assert ids == [card.id]
    card.attributes = {"Priority": "high"}
    await db.commit()
    assert (await fill.fill_card(db, card.id, actor_id=None, targets=T)).filled is False
    assert (await db.get(Card, card.id)).attributes["Priority"] == "high"
    assert await _events(db, card.id) == []


async def test_fill_card_without_fill_pins_updated_at(db, env):
    db.add(_calc("Other", '"o"', only_when_empty=False, order=1))
    fill_calc = (await db.execute(select(Calculation).where(Calculation.only_when_empty))).scalar()
    fill_calc.formula = "None"
    card = await create_card(
        db, card_type="Initiative", name="I", attributes={"Priority": ""}, data_quality=0.0
    )
    await db.commit()
    before = card.updated_at
    assert (await fill.fill_card(db, card.id, actor_id=None, targets=T)).filled is False
    await db.commit()
    stored = await db.get(Card, card.id)
    assert stored.attributes["Other"] == "o"
    assert stored.data_quality != 0.0
    assert stored.updated_at == before
    assert await _events(db, card.id) == []


async def test_fill_card_keeps_approval_and_sends_no_notification(db, env):
    user = await create_user(db, email="sub@test.com")
    watcher = await create_user(db, email="watcher@test.com")
    card = await create_card(db, card_type="Initiative", name="I")
    card.approval_status = "APPROVED"
    db.add(Stakeholder(card_id=card.id, user_id=watcher.id, role="owner"))
    await db.commit()
    assert (await fill.fill_card(db, card.id, actor_id=user.id, targets=T)).filled is True
    await db.commit()
    assert (await db.get(Card, card.id)).approval_status == "APPROVED"
    assert (await db.execute(select(Notification))).scalars().all() == []


async def test_fill_cards_of_type_returns_the_number_filled(db, env):
    await create_card(db, card_type="Initiative", name="A")
    await create_card(db, card_type="Initiative", name="B", attributes={"Priority": "high"})
    await db.commit()
    tally = RunTally()
    assert (
        await fill.fill_cards_of_type(
            db, "Initiative", actor_id=None, tally=tally, scope=CardReadScope.everything()
        )
        == 1
    )
    assert tally.succeeded == 1


async def test_run_nightly_fill_counts_and_survives_a_failing_card(
    db, env, patched_async_session, monkeypatch
):
    for i in range(3):
        await create_card(db, card_type="Initiative", name=f"I{i}")
    await db.commit()
    real = event_bus.publish
    calls = []

    async def publish_then_fail(*args, **kwargs):
        await real(*args, **kwargs)
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")

    monkeypatch.setattr(event_bus, "publish", publish_then_fail)
    result = await fill.run_nightly_fill()
    assert result == {"examined": 3, "changed": 2, "failed": 1, "rule_errors": 0}
    (batch,) = await _batches(db)
    events = await _events(db)
    assert len(events) == 2
    assert {e.batch_id for e in events} == {batch.id}
    assert batch.committed_at is not None
    assert batch.summary["writes"] == 2


async def test_run_nightly_fill_uses_one_batch_per_run_and_resets_context(
    db, env, patched_async_session
):
    await create_card(db, card_type="Initiative", name="A")
    await db.commit()
    assert (await fill.run_nightly_fill())["changed"] == 1
    assert request_batch_id.get() is None
    assert request_origin.get() is None
    await create_card(db, card_type="Initiative", name="B")
    await db.commit()
    assert (await fill.run_nightly_fill())["changed"] == 1
    assert request_batch_id.get() is None
    assert len({b.id for b in await _batches(db)}) == 2


async def test_run_nightly_fill_with_nothing_to_fill_leaves_no_batch(
    db, env, patched_async_session
):
    await create_card(db, card_type="Initiative", name="A", attributes={"Priority": "high"})
    await db.commit()
    assert await fill.run_nightly_fill() == {
        "examined": 0,
        "changed": 0,
        "failed": 0,
        "rule_errors": 0,
    }
    assert await _batches(db) == []


async def test_rollback_of_nightly_batch_restores_empty_field(db, env, patched_async_session):
    card = await create_card(db, card_type="Initiative", name="A")
    admin = await create_user(db, email="rb@test.com")
    await db.commit()
    card_id, admin_id = card.id, admin.id
    await fill.run_nightly_fill()
    (batch,) = await _batches(db)
    plan = await plan_rollback(db, batch)
    assert plan["unsupported_events"] == []
    await execute_rollback(db, batch, admin_id)
    await db.commit()
    db.expire_all()
    assert "Priority" not in ((await db.get(Card, card_id)).attributes or {})


async def test_workspace_import_does_not_fill(db, env):
    from app.services.workspace_io.applier import _finalize_cards

    card = await create_card(db, card_type="Initiative", name="Imported")
    await db.commit()
    await _finalize_cards(db)
    assert "Priority" not in ((await db.get(Card, card.id)).attributes or {})


async def test_fill_card_select_locks_the_row(db, env):
    card = await create_card(db, card_type="Initiative", name="I")
    await db.commit()
    statements: list[str] = []
    bind = db.sync_session.get_bind()

    @sa_event.listens_for(bind, "before_cursor_execute")
    def _record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    try:
        await fill.fill_card(db, card.id, actor_id=None, targets=T)
    finally:
        sa_event.remove(bind, "before_cursor_execute", _record)
    assert any("FROM cards" in q and q.rstrip().endswith("FOR UPDATE") for q in statements)


async def test_fill_card_rereads_a_value_changed_behind_the_loaded_card(db, env):
    card = await create_card(db, card_type="Initiative", name="I")
    await db.commit()
    await db.execute(
        update(Card)
        .where(Card.id == card.id)
        .values(attributes={"Priority": "high"})
        .execution_options(synchronize_session=False)
    )
    assert (card.attributes or {}).get("Priority") is None  # the loaded copy is stale
    assert (await fill.fill_card(db, card.id, actor_id=None, targets=T)).filled is False
    await db.refresh(card)
    assert card.attributes["Priority"] == "high"


async def test_fill_card_skips_a_card_archived_after_the_candidate_read(db, env):
    card = await create_card(db, card_type="Initiative", name="I")
    await db.commit()
    before = card.updated_at
    assert await fill.candidate_card_ids(db, "Initiative", ["Priority"]) == [card.id]
    card.status = "ARCHIVED"
    await db.commit()
    assert (await fill.fill_card(db, card.id, actor_id=None, targets=T)).filled is False
    assert (await db.get(Card, card.id)).attributes in (None, {})
    assert (await db.get(Card, card.id)).updated_at == before
    assert await _events(db, card.id) == []


async def test_nightly_fill_marks_the_card_as_a_system_write(db, env, patched_async_session):
    card = await create_card(db, card_type="Initiative", name="I")
    card.updated_via = "web"
    await db.commit()
    assert (await db.get(Card, card.id)).updated_via == "web"
    await fill.run_nightly_fill()
    assert (await db.get(Card, card.id)).updated_via == "system"


async def test_a_failing_commit_is_not_counted_as_changed(
    db, env, patched_async_session, monkeypatch
):
    await create_card(db, card_type="Initiative", name="I")
    await db.commit()
    real_commit, real_fill = db.commit, fill.fill_card
    filled = []

    async def fill_card(*args, **kwargs):
        did = await real_fill(*args, **kwargs)
        filled.append(did.filled)
        return did

    async def commit():
        if filled:  # the commit that carries the fill
            raise RuntimeError("commit failed")
        await real_commit()

    monkeypatch.setattr(fill, "fill_card", fill_card)
    monkeypatch.setattr(db, "commit", commit)
    assert await fill.run_nightly_fill() == {
        "examined": 1,
        "changed": 0,
        "failed": 1,
        "rule_errors": 0,
    }
    assert filled == [True]


async def test_a_failing_candidate_read_leaves_no_batch_and_reaches_the_caller(
    db, env, patched_async_session, monkeypatch
):
    async def boom(*args, **kwargs):
        raise RuntimeError("read failed")

    monkeypatch.setattr(fill, "candidate_card_ids", boom)
    await create_card(db, card_type="Initiative", name="I")
    await db.commit()
    with pytest.raises(RuntimeError, match="read failed"):
        await fill.run_nightly_fill()
    assert await _batches(db) == []


async def test_a_failing_batch_close_is_logged_and_does_not_mask_the_result(db, env, caplog):
    from tests.seams import session_factory_for

    ok = session_factory_for(db)
    opened = []

    def factory():
        opened.append(1)
        if len(opened) == 3:  # batch create, candidate read, then the close
            raise RuntimeError("close failed")
        return ok()

    with caplog.at_level(logging.ERROR, logger="app.services.calculation_fill"):
        result = await fill.run_nightly_fill(factory)
    assert result == {"examined": 0, "changed": 0, "failed": 0, "rule_errors": 0}
    assert "Could not close the nightly fill batch" in caplog.text


async def test_fill_card_returns_the_fill_rule_results_and_the_card_name(db, env):
    db.add(_calc("Other", '"o"', only_when_empty=False, order=1))
    card = await create_card(db, card_type="Initiative", name="Named")
    await db.commit()
    out = await fill.fill_card(db, card.id, actor_id=None, targets=T)
    assert out.filled is True
    assert out.card_name == "Named"
    assert [(r["target_field"], r["success"], r["wrote"]) for r in out.results] == [
        ("Priority", True, True)
    ]


async def test_fill_card_that_does_not_run_returns_no_results(db, env):
    card = await create_card(db, card_type="Initiative", name="I", attributes={"Priority": "x"})
    await db.commit()
    out = await fill.fill_card(db, card.id, actor_id=None, targets=T)
    assert (out.filled, out.results) == (False, [])


async def test_admin_run_fill_sets_updated_by_and_nightly_keeps_it(db, env):
    admin = await create_user(db, email="adm@test.com")
    alice = await create_user(db, email="alice@test.com")
    run_card = await create_card(db, card_type="Initiative", name="run")
    night_card = await create_card(db, card_type="Initiative", name="night")
    run_card.updated_by = night_card.updated_by = alice.id
    await db.commit()
    await fill.fill_card(db, run_card.id, actor_id=admin.id, targets=T)
    await fill.fill_card(db, night_card.id, actor_id=None, targets=T)
    await db.commit()
    assert (await db.get(Card, run_card.id)).updated_by == admin.id
    assert (await db.get(Card, night_card.id)).updated_by == alice.id


async def test_failing_fill_rule_is_tallied_with_its_error_and_settles_last_error(db, env):
    calc = (await db.execute(select(Calculation))).scalar_one()
    calc.formula = "1 / 0"
    for name in ("A", "B"):
        await create_card(db, card_type="Initiative", name=name)
    await db.commit()
    tally = RunTally()
    assert (
        await fill.fill_cards_of_type(
            db, "Initiative", actor_id=None, tally=tally, scope=CardReadScope.everything()
        )
        == 0
    )
    assert (tally.succeeded, tally.failed) == (0, 2)
    (report,) = tally.reports.values()
    assert report["name"] == calc.name
    (group,) = report["failures"]
    assert group["count"] == 2
    await tally.settle_last_error(db)
    await db.commit()
    await db.refresh(calc)
    assert calc.last_error == group["error"]


async def test_nightly_counts_cards_whose_fill_rule_raised_a_formula_error(
    db, env, patched_async_session
):
    calc = (await db.execute(select(Calculation))).scalar_one()
    calc.formula = "1 / 0"
    for name in ("A", "B"):
        await create_card(db, card_type="Initiative", name=name)
    await create_card(db, card_type="Initiative", name="set", attributes={"Priority": "x"})
    await db.commit()
    result = await fill.run_nightly_fill()
    assert result == {"examined": 2, "changed": 0, "failed": 0, "rule_errors": 2}


async def test_nightly_settles_last_error_on_the_dominant_failure_not_the_last_card(
    db, env, patched_async_session, monkeypatch
):
    calc = (await db.execute(select(Calculation))).scalar_one()
    calc.formula = "1 / data.div"
    cards = [
        await create_card(db, card_type="Initiative", name=name, attributes={"div": div})
        for name, div in (("A", 0), ("B", 0), ("C", "x"), ("D", 1))
    ]
    await db.commit()
    ids = [c.id for c in cards]

    async def ordered(_db, _type_key, _keys):
        return ids

    monkeypatch.setattr(fill, "candidate_card_ids", ordered)
    result = await fill.run_nightly_fill()
    assert (result["changed"], result["rule_errors"]) == (1, 3)
    await db.refresh(calc)
    assert calc.last_error == "Division by zero"


async def test_a_failing_settle_is_logged_and_does_not_raise_out_of_the_nightly(
    db, env, caplog, monkeypatch
):
    from tests.seams import session_factory_for

    await create_card(db, card_type="Initiative", name="A")
    await db.commit()

    async def boom(self, session):
        raise RuntimeError("settle failed")

    monkeypatch.setattr(RunTally, "settle_last_error", boom)
    with caplog.at_level(logging.ERROR, logger="app.services.calculation_fill"):
        result = await fill.run_nightly_fill(session_factory_for(db))
    assert result["changed"] == 1
    assert "Could not settle the nightly fill's last_error" in caplog.text
