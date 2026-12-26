"""One reminder per person for the requests they still owe on the surveys a scan matched.

A reminder is claimed and committed before it is sent: a crash loses it and never doubles it.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta

from app.database import async_session

from . import gateway, model, notices, repository, templating
from .survey_batch import Delivery

logger = logging.getLogger("app.services.automations")

PAGE_SIZE = 1000
#: Openable requests one scan reminds about.
REQUEST_LIMIT = 5000


def compose(rule: dict, action: dict, items: list[dict], today: date) -> dict:
    surveys = {i["survey_id"]: i["survey_name"] for i in items}
    context = {
        "rule": {"name": rule.get("name")},
        "count": len(items),
        "surveys": notices.names_line(list(surveys.values())),
        "today": today,
    }
    title, message = (
        templating.render(str(action.get(f"{key}_template") or ""), context)
        for key in ("title", "message")
    )
    rule_id = str(rule["id"])
    out = {
        "title": notices.one_line(title) or notices.one_line(str(rule.get("name") or "")),
        "message": message[: notices.MAX_MESSAGE],
    }
    if len(items) == 1:
        one = items[0]
        return {
            **out,
            "link": f"/surveys/{one['survey_id']}/respond/{one['card_id']}",
            "card_id": one["card_id"],
            "data": {"rule_id": rule_id, "survey_id": one["survey_id"]},
        }
    data = {"rule_id": rule_id, "survey_ids": list(surveys)}
    if len(surveys) == 1:  # deleting the survey finds its notifications by this
        data["survey_id"] = items[0]["survey_id"]
    return {**out, "link": "/todos?tab=surveys", "card_id": None, "data": data}


async def _openable(items: list[dict]) -> list[dict]:
    """The requests whose person can open the card."""
    cards: dict[str, list[str]] = {}
    for item in items:
        cards.setdefault(item["user_id"], []).append(item["card_id"])
    async with async_session() as db:
        readable = {u: await gateway.readable_for(db, u, c) or set() for u, c in cards.items()}
    return [i for i in items if i["card_id"] in readable[i["user_id"]]]


async def _due(
    survey_ids: Sequence[str], *, before: datetime, now: datetime, max_reminders: int
) -> tuple[list[dict], bool]:
    """Up to ``REQUEST_LIMIT`` openable requests, and whether there were more. Unopenable ones
    are read past, so they never crowd out the newer ones."""
    kept: list[dict] = []
    after = None
    while len(kept) <= REQUEST_LIMIT:
        async with async_session() as db:
            page = await repository.due_survey_requests(
                db,
                survey_ids,
                before=before,
                now=now,
                max_reminders=max_reminders,
                after=after,
                limit=PAGE_SIZE,
            )
        kept += await _openable(page)
        if len(page) < PAGE_SIZE:
            break
        after = (page[-1]["sent_at"], page[-1]["response_id"])
    return kept[:REQUEST_LIMIT], len(kept) > REQUEST_LIMIT


async def _remind(
    rule: dict,
    action: dict,
    user_id: str,
    items: list[dict],
    *,
    before: datetime,
    now: datetime,
    max_reminders: int,
) -> list[dict]:
    """Claim and send one person's reminder; returns the requests it covered."""
    async with async_session() as db:
        # Checked again: the sends before this one may have taken minutes.
        readable = await gateway.readable_for(db, user_id, [i["card_id"] for i in items]) or set()
        still_open = await gateway.open_requests(db, [i["response_id"] for i in items])
        items = [i for i in items if i["card_id"] in readable and i["response_id"] in still_open]
        claimed = await repository.claim_reminders(
            db,
            user_id,
            [i["survey_id"] for i in items],
            now=now,
            before=before,
            max_reminders=max_reminders,
        )
        await db.commit()
    items = [i for i in items if i["survey_id"] in claimed]
    if items:
        composed = compose(rule, action, items, now.astimezone(UTC).date())
        await gateway.send_notices(
            [{"user_id": user_id, **composed}], notif_type="automation_survey_reminder"
        )
    return items


async def flush(
    rule: dict,
    action: dict,
    survey_ids: Sequence[str],
    *,
    dry_run: bool,
    now: datetime,
) -> Delivery:
    """Remind, or on a test run count, the people waiting on these surveys; never raises."""
    after_days = action.get("after_days") or model.DEFAULT_AFTER_DAYS
    max_reminders = action.get("max_reminders") or model.DEFAULT_MAX_REMINDERS
    # UTC calendar days: what was sent (or reminded) before this midnight is due.
    before = datetime.combine(now.astimezone(UTC).date(), time(), UTC) - timedelta(
        days=after_days - 1
    )
    try:
        due, limited = await _due(survey_ids, before=before, now=now, max_reminders=max_reminders)
    except Exception:  # noqa: BLE001 - logged; nothing was claimed
        logger.exception("Rule %s could not read its survey requests", rule.get("id"))
        return Delivery("survey_reminder", "failed", "unexpected_error")
    people: dict[str, list[dict]] = {}
    for item in due:
        people.setdefault(item["user_id"], []).append(item)
    done: list[list[dict]] = []
    failed = False
    for user_id, items in people.items():
        if dry_run:
            done.append(items)
            continue
        try:
            sent = await _remind(
                rule,
                action,
                user_id,
                items,
                before=before,
                now=now,
                max_reminders=max_reminders,
            )
        except Exception:  # noqa: BLE001 - logged; the next person is still owed theirs
            logger.exception("Reminder of rule %s to %s failed", rule.get("id"), user_id)
            failed = True
            continue
        if sent:
            done.append(sent)
    params = {
        "people": len(done),
        "requests": sum(len(items) for items in done),
        "surveys": len({i["survey_id"] for items in done for i in items}),
        **({"limited": True} if limited else {}),
    }
    if failed:
        return Delivery("survey_reminder", "failed", "unexpected_error", params)
    if not done:
        return Delivery("survey_reminder", "done", "nobody_to_remind")
    return Delivery("survey_reminder", "done", "reminders_sent", params)
