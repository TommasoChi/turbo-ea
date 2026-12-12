"""Replay a survey proposal (cost-item or license operations) through the card services.

Both entry points run the operations in order through the same functions the card routes use, so
a proposal obeys every rule a direct edit does. ``preview_*`` runs them in a savepoint that is
always rolled back; ``apply_*`` writes for real, one ``apply_write`` per run of consecutive
operations on the same fiscal year. Nothing here commits or publishes outside ``apply_write``.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from itertools import groupby
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.schemas.survey_yearly_items import (
    CostConfirmOp,
    CostOp,
    CostOpsBody,
    CostRemoveOp,
    CostSetOp,
    LicenseConfirmOp,
    LicenseOp,
    LicenseOpsBody,
    LicenseRemoveOp,
    LicenseSetOp,
)
from app.services import card_costs, card_licenses
from app.services.card_costs import CostError, YearCosts
from app.services.card_licenses import LicenseError, YearLicenses
from app.services.fiscal_year import (
    FISCAL_YEAR_LOOKAHEAD,
    current_fiscal_year,
    get_fiscal_year_start,
)
from app.services.license_catalogue import LicenseCatalogue, load_catalogue


class ReplayError(Exception):
    """A service refused the operation at ``index``; ``code`` is the service's error code."""

    def __init__(self, index: int, code: str, message: str) -> None:
        super().__init__(message)
        self.index = index
        self.code = code
        self.message = message


class MalformedProposalError(ValueError):
    """The proposal is not a well-formed list of operations."""


def _written_year(op: CostOp | LicenseOp, start_month: int) -> int:
    if op.op == "copy_to_forecast":
        return current_fiscal_year(start_month) + FISCAL_YEAR_LOOKAHEAD
    return op.year


def _cost_old(yc: YearCosts, key: str) -> dict | None:
    line = next((i for i in yc.items if i.key == key), None)
    if line is None:
        return None
    return {
        "amount": line.amount,
        "renewal_date": line.renewal_date.isoformat() if line.renewal_date else None,
    }


def _license_old(yl: YearLicenses, metric: str, key: str) -> dict | None:
    for m in yl.metrics:
        for t in m.types:
            if m.metric == metric and t.key == key:
                return {"licensed": t.licensed, "actual": t.actual}
    return None


async def _run_cost(db: AsyncSession, card_id: uuid.UUID, op: CostOp) -> object:
    if isinstance(op, CostSetOp):
        # The provider stays UNSET: a survey never names one, the stored one is kept.
        await card_costs.upsert_item(db, card_id, op.year, op.key, op.amount, op.renewal_date)
        return None
    if isinstance(op, CostRemoveOp):
        return await card_costs.delete_item(db, card_id, op.year, op.key)
    if isinstance(op, CostConfirmOp):
        await card_costs.confirm_year(db, card_id, op.year)
        return None
    await card_costs.copy_to_forecast(db, card_id, op.year, op.key)
    return None


async def _run_license(
    db: AsyncSession, card_id: uuid.UUID, op: LicenseOp, cat: LicenseCatalogue
) -> object:
    if isinstance(op, LicenseSetOp):
        await card_licenses.merge_cell(
            db,
            card_id,
            op.year,
            op.metric,
            op.key,
            licensed=op.licensed,
            actual=op.actual,
            catalogue=cat,
        )
        return None
    if isinstance(op, LicenseRemoveOp):
        return await card_licenses.delete_cell(db, card_id, op.year, op.metric, op.key)
    if isinstance(op, LicenseConfirmOp):
        await card_licenses.confirm_year(db, card_id, op.year)
        return None
    await card_licenses.copy_to_forecast(db, card_id, op.year, op.metric, op.key, cat)
    return None


async def _lock_card(db: AsyncSession, card_id: uuid.UUID) -> None:
    await db.execute(select(Card.id).where(Card.id == card_id).with_for_update())


async def _replay_in_savepoint(
    db: AsyncSession,
    card_id: uuid.UUID,
    ops: list[Any],
    step: Callable[[Any], Awaitable[dict | None]],
    window: Callable[[], Awaitable[list[Any]]],
) -> tuple[list[Any], list[dict | None]]:
    # No ``async with``: leaving the block would commit the savepoint.
    sp = await db.begin_nested()
    try:
        await _lock_card(db, card_id)
        olds: list[dict | None] = []
        for index, op in enumerate(ops):
            try:
                olds.append(await step(op))
            except (CostError, LicenseError) as e:
                raise ReplayError(index, e.code, str(e)) from e
        return await window(), olds
    finally:
        await sp.rollback()


async def preview_costs(
    db: AsyncSession, card: Card, ops: list[CostOp]
) -> tuple[list[YearCosts], list[dict | None]]:
    """The card's cost window as it would be after ``ops``, and what each op replaced."""
    card_id = card.id
    sm = await get_fiscal_year_start(db)

    async def step(op: CostOp) -> dict | None:
        old = None
        if not isinstance(op, CostConfirmOp):
            year = _written_year(op, sm)
            old = _cost_old(await card_costs.get_year_row(db, card_id, year, sm), op.key)
        await _run_cost(db, card_id, op)
        return old

    return await _replay_in_savepoint(
        db, card_id, ops, step, lambda: card_costs.get_window(db, card_id, sm)
    )


async def preview_licenses(
    db: AsyncSession, card: Card, ops: list[LicenseOp]
) -> tuple[list[YearLicenses], list[dict | None]]:
    """The card's license window as it would be after ``ops``, and what each op replaced."""
    card_id = card.id
    sm = await get_fiscal_year_start(db)
    cat = await load_catalogue(db)

    async def step(op: LicenseOp) -> dict | None:
        old = None
        if not isinstance(op, LicenseConfirmOp):
            yl = await card_licenses.get_year(db, card, _written_year(op, sm), sm, cat)
            old = _license_old(yl, op.metric, op.key)
        await _run_license(db, card_id, op, cat)
        return old

    return await _replay_in_savepoint(
        db, card_id, ops, step, lambda: card_licenses.get_window(db, card, sm, cat)
    )


async def proposal_to_store(
    db: AsyncSession, card: Card, kind: str, new_value: object
) -> dict | None:
    """The ``{"ops": [...]}`` a respondent's proposal is stored as, each op with the value it
    replaces; None when they proposed nothing. ``kind`` is ``"cost_items"`` or ``"licenses"``.
    Raises ``MalformedProposalError``, or ``ReplayError`` for the first refused operation."""
    if kind not in ("cost_items", "licenses"):
        raise ValueError(f"Unknown proposal kind: {kind}")
    costs = kind == "cost_items"
    try:
        body = (CostOpsBody if costs else LicenseOpsBody).model_validate(
            {} if new_value is None else new_value
        )
    except ValidationError as e:
        raise MalformedProposalError("Malformed proposal") from e
    if not body.ops:
        return None
    preview = preview_costs if costs else preview_licenses
    _, olds = await preview(db, card, body.ops)  # type: ignore[arg-type]
    pairs = zip(body.ops, olds, strict=True)  # pragma: no mutate, equal lengths
    return {"ops": [op.model_dump(mode="json") | {"old": old} for op, old in pairs]}


def _runs(ops: list[Any], start_month: int) -> list[tuple[int, list[Any]]]:
    """Consecutive operations that write the same fiscal year, with that year."""
    return [
        (year, list(run)) for year, run in groupby(ops, key=lambda o: _written_year(o, start_month))
    ]


async def apply_costs(
    db: AsyncSession,
    card: Card,
    user_id: uuid.UUID,
    ops: list[CostOp],
    *,
    deferred_messages: list[dict],
    event_extra: dict | None = None,
) -> bool:
    """Write ``ops`` for real; ``True`` if anything was written. Flushes, never commits."""
    sm = await get_fiscal_year_start(db)
    wrote: list[bool] = []
    for year, run in _runs(ops, sm):

        async def op(run: list[CostOp] = run) -> bool:
            results = [await _run_cost(db, card.id, o) for o in run]
            wrote.append(written := not all(r is False for r in results))
            return written

        await card_costs.apply_write(
            db,
            card,
            user_id,
            year,
            op,
            deferred_messages=deferred_messages,
            event_extra=event_extra,
        )
    return any(wrote)


async def apply_licenses(
    db: AsyncSession,
    card: Card,
    user_id: uuid.UUID,
    ops: list[LicenseOp],
    *,
    deferred_messages: list[dict],
    event_extra: dict | None = None,
) -> bool:
    """Write ``ops`` for real; ``True`` if anything was written. Flushes, never commits."""
    await _lock_card(db, card.id)  # card_costs.apply_write locks the card; licenses do not
    sm = await get_fiscal_year_start(db)
    wrote: list[bool] = []
    for year, run in _runs(ops, sm):

        async def op(cat: LicenseCatalogue, run: list[LicenseOp] = run) -> bool:
            results = [await _run_license(db, card.id, o, cat) for o in run]
            wrote.append(written := not all(r is False for r in results))
            return written

        await card_licenses.apply_write(
            db,
            card,
            user_id,
            year,
            op,
            deferred_messages=deferred_messages,
            event_extra=event_extra,
        )
    return any(wrote)
