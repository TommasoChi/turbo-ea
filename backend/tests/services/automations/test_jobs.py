"""The scan-job registry: one running job per rule, progress while it runs,
an outcome the dialog can read afterwards, and a bounded memory."""

from __future__ import annotations

import pytest

from app.services.automations import jobs


class Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


def test_start_update_finish_round_trip():
    clock = Clock()
    reg = jobs.Registry(now=clock)
    job = reg.start("rule-1", "run")
    assert job.state == "running" and job.progress == {} and reg.get(job.id) is job
    reg.update(job.id, {"scanned": 3, "total": 10, "matched": 1, "fired": 1})
    assert reg.get(job.id).progress["scanned"] == 3
    clock.now += 5
    reg.finish(job.id, {"fired": 2})
    payload = reg.get(job.id).as_dict()
    assert payload["state"] == "done" and payload["result"] == {"fired": 2}
    assert payload["started_at"].startswith("1970-01-01T00:16:40") and payload["finished_at"]
    # A finished job no longer takes progress updates.
    reg.update(job.id, {"scanned": 99})
    assert reg.get(job.id).progress["scanned"] == 3


def test_a_second_job_for_a_running_rule_is_refused_with_the_running_id():
    reg = jobs.Registry(now=Clock())
    first = reg.start("rule-1", "run")
    with pytest.raises(jobs.JobBusy) as excinfo:
        reg.start("rule-1", "simulate")
    assert excinfo.value.job_id == first.id
    # Another rule is unaffected, and the rule is free again once done.
    reg.start("rule-2", "run")
    reg.finish(first.id, {})
    assert reg.start("rule-1", "run").id != first.id


def test_failure_records_the_error():
    reg = jobs.Registry(now=Clock())
    job = reg.start("rule-1", "simulate")
    reg.fail(job.id, "RuntimeError: boom")
    assert reg.get(job.id).as_dict()["state"] == "failed"
    assert reg.get(job.id).error == "RuntimeError: boom"


def test_unknown_kind_is_refused():
    with pytest.raises(ValueError):
        jobs.Registry(now=Clock()).start("rule-1", "nightly")


def test_finished_jobs_are_pruned_after_the_keep_window_never_running_ones():
    clock = Clock()
    reg = jobs.Registry(now=clock)
    done = reg.start("rule-1", "run")
    reg.finish(done.id, {})
    running = reg.start("rule-2", "run")
    clock.now += jobs.KEEP_SECONDS + 1
    assert reg.prune() == 1
    assert reg.get(done.id) is None and reg.get(running.id) is running


def test_the_registry_is_capped_oldest_finished_first():
    clock = Clock()
    reg = jobs.Registry(now=clock)
    ids = []
    for i in range(jobs.MAX_JOBS + 5):
        job = reg.start(f"rule-{i}", "run")
        reg.finish(job.id, {})
        clock.now += 1
        ids.append(job.id)
    reg.prune()
    assert len(reg._jobs) == jobs.MAX_JOBS
    assert all(reg.get(old) is None for old in ids[:5])
    assert reg.get(ids[-1]) is not None


def test_a_lifecycle_inheritance_save_runs_as_its_own_job_kind():
    """Saving an enabled lifecycle inheritance rule reconciles its type in the
    background (kind ``maintain``) and blocks a second job on the rule
    meanwhile, like any other."""
    assert jobs.KINDS == ("run", "simulate", "maintain")
    reg = jobs.Registry(now=Clock())
    job = reg.start("rule-1", "maintain")
    assert job.as_dict()["kind"] == "maintain"
    with pytest.raises(jobs.JobBusy) as excinfo:
        reg.start("rule-1", "simulate")
    assert excinfo.value.job_id == job.id


def test_a_busy_answer_says_whether_the_running_job_is_the_same_definition():
    """A draft simulate must not attach to the running simulate of ANOTHER
    definition and offer Enable for an unpreviewed draft."""
    reg = jobs.Registry(now=Clock())
    first = jobs.fingerprint({"phases": ["active"], "name": "x"})
    assert first == jobs.fingerprint({"name": "x", "phases": ["active"]}), (
        "key order does not matter"
    )
    second = jobs.fingerprint({"phases": ["endOfLife"], "name": "x"})
    job = reg.start("rule-1", "simulate", definition_key=first)
    with pytest.raises(jobs.JobBusy) as same:
        reg.start("rule-1", "simulate", definition_key=first)
    assert same.value.job_id == job.id and same.value.same_definition is True
    with pytest.raises(jobs.JobBusy) as other:
        reg.start("rule-1", "simulate", definition_key=second)
    assert other.value.same_definition is False
    with pytest.raises(jobs.JobBusy) as unkeyed:
        reg.start("rule-1", "simulate")
    assert unkeyed.value.same_definition is False


def test_unsaved_drafts_share_one_slot_per_person():
    """Every unsaved draft has a fresh id, so the one-job-per-rule guard
    must key on the person simulating it."""
    reg = jobs.Registry(now=Clock())
    job = reg.start("draft-id-1", "simulate", slot="draft:user-1")
    assert job.as_dict()["rule_id"] == "draft-id-1"
    with pytest.raises(jobs.JobBusy) as busy:
        reg.start("draft-id-2", "simulate", slot="draft:user-1")
    assert busy.value.job_id == job.id
    assert reg.start("draft-id-3", "simulate", slot="draft:user-2").state == "running"
    reg.finish(job.id, {})
    assert reg.start("draft-id-4", "simulate", slot="draft:user-1").state == "running"


def test_a_job_remembers_who_started_it_and_does_not_show_it():
    reg = jobs.Registry(now=Clock())
    job = reg.start("rule-1", "run", owner="user-1")
    assert reg.get(job.id).owner == "user-1"
    assert "owner" not in job.as_dict()
    assert reg.start("rule-2", "run").owner is None
