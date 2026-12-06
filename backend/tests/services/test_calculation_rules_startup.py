"""Stored active calculations with a refused formula are switched off at startup."""

from __future__ import annotations

from sqlalchemy import select

from app.models.audit_log import AuditLogEntry
from app.models.calculation import Calculation
from app.services.calculation_needs import RELATIONS_WITHOUT_TYPE
from app.services.calculation_rules_startup import deactivate_forbidden_calculations

ACTION = "admin.calculation.deactivated"


def _calc(name: str, formula: str, *, active: bool = True) -> Calculation:
    return Calculation(
        name=name,
        target_type_key="Application",
        target_field_key="score",
        formula=formula,
        is_active=active,
    )


async def _entries(db) -> list[AuditLogEntry]:
    result = await db.execute(select(AuditLogEntry).where(AuditLogEntry.action == ACTION))
    return list(result.scalars().all())


async def _setup(db) -> dict[str, Calculation]:
    calcs = {
        "forbidden": _calc("forbidden", "len(relations)"),
        "syntax": _calc("syntax", "data.x +"),
        "fine": _calc("fine", "data.x"),
        "already_off": _calc("already_off", "len(relations)", active=False),
    }
    db.add_all(calcs.values())
    await db.flush()
    return calcs


async def test_forbidden_and_broken_active_calculations_are_switched_off(db):
    calcs = await _setup(db)

    assert await deactivate_forbidden_calculations(db) == 2

    await db.refresh(calcs["forbidden"])
    await db.refresh(calcs["syntax"])
    assert calcs["forbidden"].is_active is False
    assert calcs["forbidden"].last_error == RELATIONS_WITHOUT_TYPE
    assert calcs["syntax"].is_active is False
    assert calcs["syntax"].last_error.startswith("Formula has a syntax error on line 1")


async def test_calculations_that_are_fine_or_already_off_are_untouched(db):
    calcs = await _setup(db)

    await deactivate_forbidden_calculations(db)

    await db.refresh(calcs["fine"])
    await db.refresh(calcs["already_off"])
    assert calcs["fine"].is_active is True
    assert calcs["fine"].last_error is None
    assert calcs["already_off"].is_active is False
    assert calcs["already_off"].last_error is None


async def test_each_switch_off_leaves_one_log_entry_without_actor(db):
    calcs = await _setup(db)

    await deactivate_forbidden_calculations(db)

    entries = await _entries(db)
    assert len(entries) == 2
    errors = {e.target_label: e.details["context"]["error"] for e in entries}
    assert errors == {
        "forbidden": calcs["forbidden"].last_error,
        "syntax": calcs["syntax"].last_error,
    }
    assert all(e.actor_user_id is None and e.category == "admin" for e in entries)
    assert {e.target_type for e in entries} == {"calculation"}
    assert {e.target_id for e in entries} == {str(calcs[k].id) for k in ("forbidden", "syntax")}


async def test_a_second_call_switches_off_nothing_and_logs_nothing(db):
    await _setup(db)
    await deactivate_forbidden_calculations(db)

    assert await deactivate_forbidden_calculations(db) == 0
    assert len(await _entries(db)) == 2
