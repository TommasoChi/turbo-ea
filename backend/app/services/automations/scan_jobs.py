"""Starting a scan as a background job a person polls: a test run (writes nothing) or Run now.

The job runs in a fresh ``contextvars.Context``, so the starting request's origin, batch and
impersonation stamps never reach the rule's own events. It opens its own short sessions through the
engine; it never holds the request's. The read scope that limits its cards is built by the request
and handed in: it is a frozen value that holds no session.
"""

from __future__ import annotations

import asyncio
import contextvars
import logging

from app.services.card_read_scope import CardReadScope

from . import engine, jobs

logger = logging.getLogger("app.services.automations")

#: Cards a test run looks at, whatever the scan cap setting says.
TEST_RUN_CAP = 5000
KIND_TEST_RUN = "simulate"
KIND_RUN = "run"
_TRIGGER_KINDS = {KIND_TEST_RUN: "test_run", KIND_RUN: "run_now"}

_tasks: dict[str, asyncio.Task] = {}


def running(slot: str) -> jobs.Job | None:
    """The job running in ``slot``, if any."""
    return next((j for j in jobs.registry.running() if j.slot == slot), None)


def start(
    rule: dict,
    *,
    kind: str,
    slot: str,
    owner: str,
    scope: CardReadScope,
    rule_id: str = "",
    again: bool = False,
) -> jobs.Job:
    """Start a scan of ``rule`` for ``owner``; ``rule_id`` is empty for a draft that was never
    saved. Raises :class:`jobs.JobBusy` when the slot is taken."""
    job = jobs.registry.start(
        rule_id,
        kind,
        slot=slot,
        definition_key=jobs.fingerprint(rule.get("definition")),
        owner=owner,
    )
    task = contextvars.Context().run(
        asyncio.create_task, _scan(job.id, rule, kind=kind, scope=scope, again=again)
    )
    _tasks[job.id] = task
    task.add_done_callback(lambda _: _tasks.pop(job.id, None))
    return job


async def _scan(job_id: str, rule: dict, *, kind: str, scope: CardReadScope, again: bool) -> None:
    dry_run = kind == KIND_TEST_RUN
    try:
        result = await engine.scan(
            rule,
            trigger_kind=_TRIGGER_KINDS[kind],
            dry_run=dry_run,
            force=again,
            max_subjects=TEST_RUN_CAP if dry_run else None,
            scope=scope,
            progress=lambda p: jobs.registry.update(job_id, p),
        )
        jobs.registry.finish(job_id, result.as_dict())
    except Exception:
        logger.exception("Scan job %s failed", job_id)
        jobs.registry.fail(job_id, "scan_failed")


async def wait(job_id: str) -> None:
    """Wait for a job to end (tests, and anything that must see its result)."""
    task = _tasks.get(job_id)
    if task is not None:
        await asyncio.shield(task)
