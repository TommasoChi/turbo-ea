"""RunTally: the per-calculation counts and grouped failures a bulk run reports."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models.calculation import Calculation
from app.services.calculation_engine import MAX_SAMPLE_CARDS, RunTally


def _res(calc_id, *, error=None, name="calc", target="Priority"):
    return {
        "calculation_id": str(calc_id),
        "name": name,
        "target_field": target,
        "success": error is None,
        "error": error,
        "only_when_empty": False,
        "wrote": False,
    }


def test_add_counts_successes_and_failures_per_calculation():
    calc_id, other = uuid.uuid4(), uuid.uuid4()
    tally = RunTally()
    tally.add(uuid.uuid4(), "A", [_res(calc_id), _res(other, error="bad", name="o", target="X")])
    tally.add(uuid.uuid4(), "B", [_res(calc_id, error="bad")])
    assert (tally.succeeded, tally.failed) == (1, 2)
    first, second = tally.reports.values()
    assert (first["calculation_id"], first["name"], first["target_field"]) == (
        str(calc_id),
        "calc",
        "Priority",
    )
    assert (first["succeeded"], first["failed"]) == (1, 1)
    assert (second["succeeded"], second["failed"]) == (0, 1)


def test_distinct_errors_are_grouped_with_their_cards():
    calc_id = uuid.uuid4()
    a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    tally = RunTally()
    tally.add(a, "A", [_res(calc_id, error="one")])
    tally.add(b, "B", [_res(calc_id, error="two")])
    tally.add(c, "C", [_res(calc_id, error="one")])
    groups = tally.reports[str(calc_id)]["failures"]
    assert [(g["error"], g["count"]) for g in groups] == [("one", 2), ("two", 1)]
    assert groups[0]["cards"] == [{"id": str(a), "name": "A"}, {"id": str(c), "name": "C"}]
    assert groups[0]["cards_truncated"] is False


def test_failing_card_sample_is_capped_and_flagged():
    calc_id = uuid.uuid4()
    tally = RunTally()
    for i in range(MAX_SAMPLE_CARDS + 1):
        tally.add(uuid.uuid4(), f"C{i}", [_res(calc_id, error="bad")])
    (group,) = tally.reports[str(calc_id)]["failures"]
    assert group["count"] == MAX_SAMPLE_CARDS + 1
    assert len(group["cards"]) == MAX_SAMPLE_CARDS
    assert group["cards_truncated"] is True


async def _calc(db, last_error):
    calc = Calculation(
        name="c",
        formula="1",
        target_type_key="Application",
        target_field_key="Priority",
        is_active=True,
        last_error=last_error,
    )
    db.add(calc)
    await db.flush()
    return calc


async def test_settle_last_error_stores_the_most_common_failure(db):
    calc = await _calc(db, None)
    tally = RunTally()
    for error in ("rare", "common", "common", None):
        tally.add(uuid.uuid4(), "C", [_res(calc.id, error=error)])
    await tally.settle_last_error(db)
    stored = (await db.execute(select(Calculation.last_error))).scalar_one()
    assert stored == "common"


async def test_settle_last_error_clears_a_run_without_failures(db):
    calc = await _calc(db, "old")
    tally = RunTally()
    tally.add(uuid.uuid4(), "C", [_res(calc.id)])
    await tally.settle_last_error(db)
    assert (await db.execute(select(Calculation.last_error))).scalar_one() is None


async def test_settle_last_error_leaves_calculations_that_did_not_run(db):
    calc = await _calc(db, "kept")
    await RunTally().settle_last_error(db)
    await db.refresh(calc)
    assert calc.last_error == "kept"
