"""One audited mutation batch per scan — not one per matched card.

A scan (schedule, nightly catch-up, run-now, the demo seed) runs every
fired subject inside **one** batch, so the Audit Log shows one row per scan
and one Rollback undoes every card and relation write the scan made.

Two deliberate exceptions, both decided here:

* The batch opens **lazily**, on the first subject that actually fires
  (the engine asks its provider only once conditions matched and the
  episode check passed) — a scan that matches nothing leaves no empty row.
* It **rotates** into a fresh batch before it can reach the per-batch
  write cap (500), so a very large scan appears as a few consecutive
  batches rather than one that failed part-way. :class:`BatchBudget`
  decides when, from the engine's own count of what each run wrote
  (:func:`writes_in`).

Event-triggered runs and simulate are unchanged: one subject, one batch,
and a dry run opens none. Notifications never join a batch (they are not
audited writes), so their counters are ignored here — and a rule whose
actions are ALL notifications or webhooks opens no batch at all
(:func:`needs_batch`): nothing would land in it, and the Audit Log would
list an empty row with a Rollback that reversed nothing.

Pure, so the unit tests need no database.
"""

from __future__ import annotations

# The write that would take a batch past 500 is refused; the estimate
# below counts items where the cap counts calls, so it runs high, and
# the gap leaves room for the cascades a single call can carry.
BATCH_WRITE_BUDGET = 400

# Counters that are not audited writes: notifications (never in a batch)
# and outbound webhooks.
#: ``survey_cards`` counts cards queued for the scan's survey; the survey
#: itself is the write (``surveys``), one per action and scan.
#: ``reminder_surveys`` / ``reminded`` / ``reminder_requests`` count survey
#: reminders — notifications, never audited.
NOT_WRITES = frozenset(
    {
        "notified",
        "queued",
        "digests",
        "webhooks",
        "survey_cards",
        "reminder_surveys",
        "reminded",
        "reminder_requests",
    }
)

LABEL_MAX = 100

#: Action kinds that make no audited write: a notification is in no batch,
#: a webhook is an outbound call, ``stop`` ends the run, and a survey
#: reminder is a notification.
NOT_AUDITED_KINDS = frozenset({"notify", "webhook", "stop", "remind_survey"})


def needs_batch(definition: dict | None) -> bool:
    """Does any action of the rule make an audited write?

    A rule that only notifies or calls a webhook opens no batch: nothing
    would land in it, and the Audit Log would list an empty row with a
    Rollback that reverses nothing. An unknown kind counts as a write —
    opening a batch nobody needed is the cheaper mistake.
    """
    for action in (definition or {}).get("actions") or []:
        kind = str((action or {}).get("kind") or "")
        if kind and kind not in NOT_AUDITED_KINDS:
            return True
    return False


def writes_in(counters: dict | None) -> int:
    """The engine's estimate of how many audited writes a run made: every
    counter except the notification and webhook ones. Over-estimates on
    purpose (a todo per assignee is one call per todo, a relation created
    with its card is two counters for two calls) — rotating a little early
    costs one extra audit row; rotating late fails a run."""
    total = 0
    for key, value in (counters or {}).items():
        if key in NOT_WRITES:
            continue
        try:
            total += max(0, int(value))
        except (TypeError, ValueError):
            continue
    return total


class BatchBudget:
    """How much of the current batch's write budget a scan has used."""

    def __init__(self, budget: int = BATCH_WRITE_BUDGET) -> None:
        self.budget = max(1, int(budget))
        self.used = 0

    def add(self, n: int) -> None:
        self.used += max(0, int(n))

    def would_exceed(self, n: int) -> bool:
        """Would a run writing ``n`` more cross the budget? A fresh batch
        (``used == 0``) always takes the run, however large its estimate —
        rotating an empty batch gains nothing."""
        if self.used == 0:
            return False
        return self.used + max(0, int(n)) > self.budget

    def reset(self) -> None:
        self.used = 0


def label(rule: dict, trigger_kind: str) -> str:
    """The batch label: ``"<rule name> · <trigger kind>"``, clipped."""
    name = str(rule.get("name") or (rule.get("definition") or {}).get("name") or "").strip()
    kind = str(trigger_kind or "").strip()
    text = f"{name} · {kind}" if name and kind else name or kind or "automations"
    if len(text) > LABEL_MAX:
        text = text[: LABEL_MAX - 1] + "…"
    return text
