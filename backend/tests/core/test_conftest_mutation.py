"""What ``tests/conftest.py`` does for mutation runs.

mutmut forks several pytest runs at once, so each needs its own Postgres
schema; a mutation run must fail, not skip, when the database is gone — a
skipped suite kills no mutant and still exits 0; and tests that read app/ as
text are left out, because under mutmut app/ is a rewritten copy.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests import mutation_plugin
from tests.conftest import _worker_schema

pytest_plugins = ["pytester"]

BACKEND = Path(__file__).resolve().parents[2]
DB_TEST = "tests/api/test_auth.py::TestRegister::test_first_user_gets_admin_role"


class TestWorkerSchema:
    def test_xdist_workers_keep_their_names(self, monkeypatch):
        monkeypatch.setenv("PYTEST_XDIST_WORKER", "gw3")
        monkeypatch.setenv("MUTANT_UNDER_TEST", "app.x.x_f__mutmut_1")
        assert _worker_schema() == "test_gw3"

    def test_each_mutmut_process_gets_its_own_schema(self, monkeypatch):
        monkeypatch.delenv("PYTEST_XDIST_WORKER", raising=False)
        monkeypatch.setenv("MUTANT_UNDER_TEST", "stats")
        assert _worker_schema() == f"test_mut_{os.getpid()}"

    def test_a_plain_run_uses_the_default_schema(self, monkeypatch):
        monkeypatch.delenv("PYTEST_XDIST_WORKER", raising=False)
        monkeypatch.delenv("MUTANT_UNDER_TEST", raising=False)
        assert _worker_schema() is None


def run_against_a_closed_port(**extra: str) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "POSTGRES_HOST": "127.0.0.1",
        "POSTGRES_PORT": "1",  # nothing listens there
        **extra,
    }
    for key in ("PYTEST_XDIST_WORKER", "MUTANT_UNDER_TEST", "TEST_DB_REQUIRED"):
        if key not in extra:
            env.pop(key, None)
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rs", DB_TEST],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


@pytest.mark.parametrize(
    "extra, code, message",
    [
        ({}, 0, "Test database not available"),  # a laptop without Docker: skip
        ({"TEST_DB_REQUIRED": "1"}, 1, "TEST_DB_REQUIRED is set"),  # a mutation run: fail
    ],
)
def test_a_missing_database_skips_unless_it_is_required(extra, code, message):
    result = run_against_a_closed_port(**extra)
    assert result.returncode == code, result.stdout[-2000:]
    assert message in result.stdout


@pytest.mark.parametrize(
    "env, expected",
    [
        ({}, {"test_scan", "test_runs", "test_module_scan"}),
        ({"MUTANT_UNDER_TEST": "stats"}, {"test_runs"}),
        # mutmut's clean pass: set, but empty
        ({"MUTANT_UNDER_TEST": ""}, {"test_runs"}),
    ],
)
def test_source_scans_are_left_out_only_under_mutmut(pytester, monkeypatch, env, expected):
    monkeypatch.delenv("MUTANT_UNDER_TEST", raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    pytester.syspathinsert(BACKEND)
    pytester.makeconftest(
        "from tests import mutation_plugin\n"
        "def pytest_configure(config):\n"
        "    config.addinivalue_line('markers', mutation_plugin.DESCRIPTION)\n"
        "    config.pluginmanager.register(mutation_plugin, 'turbo-ea-mutation')\n"
    )
    pytester.makepyfile(
        test_mixed=(
            "import pytest\n"
            "@pytest.mark.source_scan\n"
            "def test_scan():\n    pass\n"
            "def test_runs():\n    pass\n"
        ),
        test_scans=(
            "import pytest\n"
            "pytestmark = pytest.mark.source_scan\n"
            "def test_module_scan():\n    pass\n"
        ),
    )
    result = pytester.runpytest(
        "-v",
        "-p",
        "no:cacheprovider",
        "--strict-markers",
        "-o",
        "asyncio_default_fixture_loop_scope=function",
    )
    passed = {line.split("::")[1].split(" ")[0] for line in result.outlines if " PASSED" in line}
    assert passed == expected


@pytest.fixture
def fake_resource(monkeypatch):
    calls = []
    state = [(-1, -1)]

    def setrlimit(kind, limits):
        assert kind == 9
        calls.append(limits)
        state[0] = limits

    resource = SimpleNamespace(
        RLIMIT_AS=9,
        RLIM_INFINITY=-1,
        getrlimit=lambda kind: state[0],
        setrlimit=setrlimit,
    )
    monkeypatch.setitem(sys.modules, "resource", resource)
    monkeypatch.delenv("MUTMUT_VMEM_KB", raising=False)
    monkeypatch.delenv("MUTANT_UNDER_TEST", raising=False)
    return calls, state


@pytest.mark.parametrize("context", ["collect", "stats", "", "app.x.x_f__mutmut_1"])
@pytest.mark.parametrize("inherited", [(-1, -1), (-1, 2 * 1024**3), (1024**3, 5 * 1024**3)])
def test_nightly_limit_is_soft_temporary_and_preserves_stricter_limits(
    monkeypatch, fake_resource, context, inherited
):
    calls, state = fake_resource
    state[0] = inherited
    monkeypatch.setenv("MUTMUT_VMEM_KB", "3145728")
    monkeypatch.setenv("MUTANT_UNDER_TEST", context)
    cleanups = []
    config = SimpleNamespace(add_cleanup=cleanups.append)
    mutation_plugin.pytest_configure(config)
    bounds = [3 * 1024**3, *(x for x in inherited if x != -1)]
    assert state[0] == (min(bounds), inherited[1])
    assert len(cleanups) == 1
    cleanups.pop()()
    assert state[0] == inherited
    assert calls == [(min(bounds), inherited[1]), inherited]


@pytest.mark.parametrize("opt_in,context", [(None, "stats"), ("3145728", None), (None, None)])
def test_limit_requires_both_nightly_opt_in_and_mutmut_context(
    monkeypatch, fake_resource, opt_in, context
):
    calls, _ = fake_resource
    if opt_in is not None:
        monkeypatch.setenv("MUTMUT_VMEM_KB", opt_in)
    if context is not None:
        monkeypatch.setenv("MUTANT_UNDER_TEST", context)
    cleanups = []
    mutation_plugin.pytest_configure(SimpleNamespace(add_cleanup=cleanups.append))
    assert calls == cleanups == []


@pytest.mark.parametrize("value", ["", "oops", "0", "-1", "3.5"])
def test_explicit_invalid_nightly_limit_fails_clearly(monkeypatch, fake_resource, value):
    calls, _ = fake_resource
    monkeypatch.setenv("MUTMUT_VMEM_KB", value)
    monkeypatch.setenv("MUTANT_UNDER_TEST", "")
    with pytest.raises(pytest.UsageError, match="MUTMUT_VMEM_KB.*positive integer"):
        mutation_plugin.pytest_configure(SimpleNamespace(add_cleanup=lambda _: None))
    assert calls == []


@pytest.mark.parametrize("failure", ["none", "test", "collection", "configure"])
def test_pytest_cleanup_restores_limit_in_two_sessions(
    pytester, monkeypatch, fake_resource, failure
):
    calls, state = fake_resource
    monkeypatch.setenv("MUTMUT_VMEM_KB", "3145728")
    monkeypatch.setenv("MUTANT_UNDER_TEST", "stats")
    pytester.syspathinsert(BACKEND)
    conftest = 'pytest_plugins = ["tests.mutation_plugin"]\n'
    if failure == "configure":
        conftest += (
            "import pytest\n@pytest.hookimpl(trylast=True)\n"
            "def pytest_configure(config):\n    raise pytest.UsageError('configuration failed')\n"
        )
    pytester.makeconftest(conftest)
    pytester.makepyfile(
        "raise RuntimeError('collection failed')"
        if failure == "collection"
        else f"def test_example():\n    assert {failure != 'test'}\n"
    )
    for _ in range(2):
        result = pytester.runpytest(
            "-q", "-p", "no:cacheprovider", "-o", "asyncio_default_fixture_loop_scope=function"
        )
        assert result.ret == (
            0
            if failure == "none"
            else 4
            if failure == "configure"
            else 2
            if failure == "collection"
            else 1
        )
        assert state[0] == (-1, -1)
    assert calls == [(3 * 1024**3, -1), (-1, -1)] * 2
