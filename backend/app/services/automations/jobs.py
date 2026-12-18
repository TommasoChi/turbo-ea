"""Scan jobs — Run now and Simulate as background work the UI polls.

A scan over a large card type takes minutes. Run inside the request it
showed a bare spinner for the whole time and, behind a proxy, was cut off
at 100 s. So ``POST /rules/{id}/run`` and ``/simulate`` start a job, answer
202 with its id, and the dialog polls ``GET /jobs/{id}`` for
``{scanned, total, matched, fired}`` while the scan runs on.

The registry is module state: the backend runs one uvicorn process (its
Dockerfile passes no ``--workers``), so there is exactly one of it. A
backend restart forgets running jobs — the poll then answers 404 and the
dialog says so; the run itself is recorded in the Runs tab whatever
happened to the dialog. Pure stdlib.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

#: ``maintain`` is the background pass a lifecycle inheritance rule's save
#: starts (a full reconcile when it is enabled or edited, a release when it is
#: disabled or deleted).
KINDS = ("run", "simulate", "maintain")
STATES = ("running", "done", "failed")
#: Finished jobs are kept this long so a dialog that polls late still finds
#: its result, then dropped.
KEEP_SECONDS = 15 * 60
#: Hard cap on remembered jobs, oldest finished first.
MAX_JOBS = 200


class JobBusy(Exception):  # noqa: N818 - the name later callers and tests use
    """The rule already has a running job; ``job_id`` names it so the UI
    can attach to that run instead of starting a second one — but only when
    it is the same work (:attr:`same_definition`)."""

    def __init__(self, job_id: str, *, same_definition: bool = True) -> None:
        super().__init__("this rule is already running")
        self.job_id = job_id
        self.same_definition = same_definition


def fingerprint(definition: object) -> str:
    """A stable digest of a (normalised) rule definition: two simulate
    requests for the same slot are the same work only when it matches."""
    raw = json.dumps(definition, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _iso(ts: float | None) -> str | None:
    return datetime.fromtimestamp(ts, UTC).isoformat() if ts is not None else None


@dataclass
class Job:
    id: str
    rule_id: str
    kind: str
    started_at: float
    state: str = "running"
    finished_at: float | None = None
    progress: dict = field(default_factory=dict)
    result: dict | None = None
    error: str | None = None
    #: What "one job at a time" is keyed on — the rule id, or for a rule
    #: that was never saved the person simulating it (``draft:<user id>``).
    slot: str = ""
    #: :func:`fingerprint` of the definition the job works on.
    definition_key: str | None = None
    #: Who started it: the only person its result is shown to.
    owner: str | None = None

    def as_dict(self) -> dict:
        return {
            "job_id": self.id,
            "rule_id": self.rule_id,
            "kind": self.kind,
            "state": self.state,
            "progress": dict(self.progress),
            "result": self.result,
            "error": self.error,
            "started_at": _iso(self.started_at),
            "finished_at": _iso(self.finished_at),
        }


class Registry:
    def __init__(self, now: Callable[[], float] = time.time) -> None:
        self._jobs: dict[str, Job] = {}
        self._now = now

    def start(
        self,
        rule_id: str,
        kind: str,
        *,
        slot: str | None = None,
        definition_key: str | None = None,
        owner: str | None = None,
    ) -> Job:
        """Start a job for ``rule_id``. One job runs per ``slot`` (the rule id
        unless given): a second start raises :class:`JobBusy`, which says
        whether the running job works on the same definition."""
        if kind not in KINDS:
            raise ValueError(f"unknown job kind {kind!r}")
        self.prune()
        key = slot or rule_id
        for job in self._jobs.values():
            if job.slot == key and job.state == "running":
                raise JobBusy(job.id, same_definition=job.definition_key == definition_key)
        job = Job(
            id=str(uuid.uuid4()),
            rule_id=rule_id,
            kind=kind,
            started_at=self._now(),
            slot=key,
            definition_key=definition_key,
            owner=owner,
        )
        self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def update(self, job_id: str, progress: dict) -> None:
        job = self._jobs.get(job_id)
        if job is not None and job.state == "running":
            job.progress = dict(progress)

    def finish(self, job_id: str, result: dict) -> None:
        self._close(job_id, "done", result=result)

    def fail(self, job_id: str, error: str) -> None:
        self._close(job_id, "failed", error=error)

    def _close(
        self, job_id: str, state: str, *, result: dict | None = None, error: str | None = None
    ) -> None:
        job = self._jobs.get(job_id)
        if job is None:
            return
        job.state = state
        job.result = result
        job.error = error
        job.finished_at = self._now()

    def running(self) -> list[Job]:
        return [j for j in self._jobs.values() if j.state == "running"]

    def prune(self) -> int:
        """Drop finished jobs older than ``KEEP_SECONDS``, then the oldest
        finished ones past ``MAX_JOBS``. Running jobs are never dropped."""
        now = self._now()
        stale = [
            j.id
            for j in self._jobs.values()
            if j.state != "running"
            and j.finished_at is not None
            and now - j.finished_at > KEEP_SECONDS
        ]
        for job_id in stale:
            del self._jobs[job_id]
        finished = sorted(
            (j for j in self._jobs.values() if j.state != "running"),
            key=lambda j: j.finished_at or 0.0,
        )
        while len(self._jobs) > MAX_JOBS and finished:
            del self._jobs[finished.pop(0).id]
        return len(stale)


registry = Registry()
