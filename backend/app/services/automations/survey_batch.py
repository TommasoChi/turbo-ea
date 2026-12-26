"""The one survey a scan sends about its cards, and the Activity row of a delivery."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session

from . import gateway, notices, repository, templating

logger = logging.getLogger("app.services.automations")


@dataclass(frozen=True)
class Delivery:
    """What a scan sent at its end: a survey or reminders. ``code`` and ``params`` only."""

    kind: str
    state: str
    code: str
    params: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def compose(rule: dict, action: dict, today: date) -> dict[str, str]:
    context = {"rule": {"name": rule.get("name")}, "today": today}
    name, message, description = (
        templating.render(str(action.get(f"{key}_template") or ""), context)
        for key in ("name", "message", "description")
    )
    return {
        "name": notices.one_line(name) or notices.one_line(str(rule.get("name") or "")),
        "message": message,
        "description": description,
    }


async def flush(
    rule: dict,
    action: dict,
    card_ids: Sequence[str],
    *,
    once: bool,
    dry_run: bool,
    today: date,
) -> tuple[Delivery, str | None]:
    """Send the survey and close the cards' holds; never raises."""

    async def settle(db: AsyncSession, ids: list[str]) -> None:
        await repository.settle_holds(db, rule["id"], ids)

    try:
        sent = await gateway.send_survey(
            **compose(rule, action, today),
            card_type=rule.get("subject_type") or rule["definition"]["subject_type"],
            card_ids=card_ids,
            roles=action["roles"],
            fields=action["fields"],
            settle=settle if once and not dry_run else None,
            dry_run=dry_run,
        )
    except gateway.Refused as e:
        return Delivery("survey", "failed", e.code), None
    except Exception:  # noqa: BLE001 - logged; the holds stay pending
        logger.exception("Rule %s could not send its survey", rule.get("id"))
        return Delivery("survey", "failed", "unexpected_error"), None
    if not sent.people:
        return Delivery("survey", "done", "nobody_to_ask", {"cards": sent.cards}), None
    return Delivery("survey", "done", "survey_sent", asdict(sent)), sent.survey_id


async def record(
    rule_id: str,
    execution_id: str,
    delivery: Delivery,
    *,
    subject_type: str | None = None,
    batch_id: str | None = None,
) -> None:
    """The delivery's Activity row. Never raises: the rule may have been deleted since."""
    try:
        async with async_session() as db:
            await repository.record_delivery_run(
                db,
                rule_id=rule_id,
                execution_id=execution_id,
                trigger_kind=delivery.kind,
                state=delivery.state,
                summary={"code": delivery.code, **delivery.params},
                subject_type=subject_type,
                error=delivery.code if delivery.state == "failed" else None,
                batch_id=batch_id,
            )
            await db.commit()
    except Exception:  # noqa: BLE001 - logged; what was sent is already out
        logger.exception("No delivery row for rule %s", rule_id)
