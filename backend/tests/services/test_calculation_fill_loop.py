"""``app.main._calculation_fill_loop``: sleeps to the next 00:15 UTC, then runs the fill."""

from __future__ import annotations

import asyncio
import datetime as real_datetime
import logging

import pytest

import app.main as main
from app.services import calculation_fill

UTC = real_datetime.timezone.utc


class _Harness:
    def __init__(self, monkeypatch, now, fail_first=False, sleeps_before_stop=2):
        self.sleeps: list[float] = []
        self.runs = 0
        self.fail_first = fail_first
        self.limit = sleeps_before_stop
        harness = self

        class FakeDatetime(real_datetime.datetime):
            @classmethod
            def now(cls, tz=None):
                assert tz is UTC
                return now

        async def run_nightly_fill():
            harness.runs += 1
            if harness.fail_first:
                harness.fail_first = False
                raise RuntimeError("boom")
            return {"examined": 5, "changed": 3, "failed": 1, "rule_errors": 2}

        async def sleep(seconds):
            harness.sleeps.append(seconds)
            if len(harness.sleeps) >= harness.limit:
                raise asyncio.CancelledError

        monkeypatch.setattr(real_datetime, "datetime", FakeDatetime)
        monkeypatch.setattr(calculation_fill, "run_nightly_fill", run_nightly_fill)
        monkeypatch.setattr(main.asyncio, "sleep", sleep)

    async def run(self):
        with pytest.raises(asyncio.CancelledError):
            await main._calculation_fill_loop()


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (real_datetime.datetime(2026, 3, 10, 0, 3, 0, tzinfo=UTC), 720.0),
        (real_datetime.datetime(2026, 3, 10, 0, 15, 0, tzinfo=UTC), 86400.0),
        (real_datetime.datetime(2026, 3, 10, 10, 30, 15, 250000, tzinfo=UTC), 49484.75),
    ],
)
async def test_calculation_fill_loop_sleeps_to_0015_utc_then_runs(
    monkeypatch, caplog, now, expected
):
    h = _Harness(monkeypatch, now)
    with caplog.at_level(logging.INFO, logger="app.main"):
        await h.run()
    assert h.sleeps == [expected, expected]
    assert h.runs == 1
    assert (
        "Calculation fill: 5 examined, 3 changed, 1 failed, 2 with rule errors" in caplog.messages
    )


async def test_calculation_fill_loop_backs_off_on_error(monkeypatch, caplog):
    h = _Harness(
        monkeypatch,
        real_datetime.datetime(2026, 3, 10, 0, 3, tzinfo=UTC),
        fail_first=True,
        sleeps_before_stop=3,
    )
    with caplog.at_level(logging.INFO, logger="app.main"):
        await h.run()
    assert h.sleeps == [720.0, 3600, 720.0]
    assert "Error in calculation fill loop" in caplog.messages
