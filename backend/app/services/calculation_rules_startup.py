"""Startup pass: switch off stored active calculations whose formula is now refused."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.calculation import Calculation
from app.services import audit_log
from app.services.calculation_needs import formula_error


async def deactivate_forbidden_calculations(db: AsyncSession) -> int:
    """Deactivate each active calculation with a refused formula and log it. Never commits."""
    result = await db.execute(
        select(Calculation).where(Calculation.is_active.is_(True)).order_by(Calculation.id)
    )
    switched_off = 0
    # No per-row guard: formula_error cannot raise on a str and the column is NOT NULL.
    for calc in result.scalars().all():
        error = formula_error(calc.formula)
        if error is None:
            continue
        calc.is_active = False
        calc.last_error = error
        await audit_log.record(
            db,
            action="admin.calculation.deactivated",
            category="admin",
            actor=None,
            target=("calculation", str(calc.id), calc.name),
            context={"error": error},
        )
        switched_off += 1
    return switched_off
