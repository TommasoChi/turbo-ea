"""The backend runner reaches only its own throwaway test database."""

from __future__ import annotations

import os
import shlex
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.source_scan
_REPO = Path(__file__).resolve().parents[3]


def _run(tmp_path: Path, *args: str, **env: str):
    root = tmp_path / "checkout"
    if not root.exists():
        (root / "scripts").mkdir(parents=True)
        (root / "test").mkdir()
        (root / "backend" / "venv" / "bin").mkdir(parents=True)
        (root / "backend" / "venv" / "bin" / "activate").write_text("", encoding="utf-8")
        shutil.copy(_REPO / "scripts" / "test.sh", root / "scripts" / "test.sh")
        shutil.copy(_REPO / "test" / "docker-compose.test.yml", root / "test")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    log = (tmp_path / "docker-called").as_posix()
    pytest_log = (tmp_path / "pytest-called").as_posix()
    state = (tmp_path / "state").as_posix()
    docker = f"""#!/bin/sh
printf '%s\\n' "$*" >> '{log}'
case "$*" in
    *" up -d --wait")
        if [ "$STUB_FAIL_UP" = 1 ]; then exit 13; fi
        printf '%s\\n' "$TEST_DB_PORT" > '{state}.port'
        while [ "$1" != -p ]; do shift; done
        printf '%s\\n' "$2" > '{state}.project' ;;
    *" ps -q test-db") printf '%064d\\n' 0 ;;
    inspect*)
        if [ -n "${{STUB_INSPECT:-}}" ]; then printf '%s\\n' "$STUB_INSPECT"
        else printf '%s:test-db\\n' "$(cat '{state}.project')"; fi ;;
    *" port test-db 5432")
        if [ -n "${{STUB_BINDING:-}}" ]; then printf '%s\\n' "$STUB_BINDING"
        else printf '127.0.0.1:%s\\n' "$(cat '{state}.port')"; fi ;;
esac
"""
    python = f"""#!/bin/sh
if [ "$1" = -m ] && [ "$2" = pytest ]; then
    printf '%s|%s|%s\\n' "${{POSTGRES_HOST:-}}" "${{POSTGRES_PORT:-}}" "$*" >> '{pytest_log}'
    exit 0
fi
exec {shlex.quote(sys.executable)} "$@"
"""
    for name, body in (("docker", docker), ("python", python), ("python3", python)):
        target = bin_dir / name
        target.write_text(body, encoding="utf-8")
        target.chmod(0o755)
    clean = {k: v for k, v in os.environ.items() if k != "TEST_DB_PORT"}
    bash = shutil.which("bash")
    assert bash is not None, "bash is required for the backend runner tests"
    return subprocess.run(
        [bash, str(root / "scripts" / "test.sh"), *args],
        cwd=tmp_path,
        env={**clean, "PATH": os.pathsep.join((str(bin_dir), os.environ["PATH"])), **env},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def _lines(tmp_path: Path, filename: str):
    path = tmp_path / filename
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


@pytest.mark.parametrize("port", ["8920", "5439", "5540", "0", "65536", "bad", "5440x"])
def test_invalid_port_is_rejected_before_docker_or_pytest(tmp_path: Path, port: str):
    result = _run(tmp_path, "--serial", TEST_DB_PORT=port)
    assert result.returncode != 0, result.stdout + result.stderr
    assert not _lines(tmp_path, "docker-called")
    assert not _lines(tmp_path, "pytest-called")


@pytest.mark.parametrize("port", ["5440", "5539"])
def test_range_endpoints_reach_pytest_only_through_own_database(tmp_path: Path, port: str):
    result = _run(tmp_path, "--serial", "tests/services/example.py", TEST_DB_PORT=port)
    assert result.returncode == 0, result.stdout + result.stderr
    assert _lines(tmp_path, "pytest-called") == [
        f"127.0.0.1|{port}|-m pytest tests/services/example.py"
    ]
    calls = _lines(tmp_path, "docker-called")
    assert any(" inspect " in f" {call} " for call in calls)
    assert any(" port test-db 5432" in call for call in calls)
    assert any(call.endswith(" down -v") for call in calls)
    projects = {call.split(" -p ", 1)[1].split()[0] for call in calls if " -p " in call}
    assert len(projects) == 1 and next(iter(projects)).startswith("turboea-test-")


def test_default_port_is_within_checkout_test_range(tmp_path: Path):
    result = _run(tmp_path, "--serial")
    assert result.returncode == 0, result.stdout + result.stderr
    rows = _lines(tmp_path, "pytest-called")
    assert len(rows) == 1
    assert 5440 <= int(rows[0].split("|")[1]) <= 5539


@pytest.mark.parametrize("preferred", [5440, 5539])
def test_occupied_preferred_port_selects_another_test_port(tmp_path: Path, preferred: int):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", preferred))
        listener.listen()
        result = _run(tmp_path, "--serial", TEST_DB_PORT=str(preferred))
    assert result.returncode == 0, result.stdout + result.stderr
    rows = _lines(tmp_path, "pytest-called")
    assert len(rows) == 1
    selected = int(rows[0].split("|")[1])
    assert 5440 <= selected <= 5539 and selected != preferred


def test_unit_mode_does_not_contact_docker(tmp_path: Path):
    result = _run(tmp_path, "--unit")
    assert result.returncode == 0, result.stdout + result.stderr
    assert not _lines(tmp_path, "docker-called")
    assert len(_lines(tmp_path, "pytest-called")) == 1


@pytest.mark.parametrize(
    "unsafe",
    [
        {"STUB_FAIL_UP": "1"},
        {"STUB_BINDING": "127.0.0.1:8920"},
        {"STUB_BINDING": "0.0.0.0:5440"},
        {"STUB_BINDING": "127.0.0.1:5441"},
        {"STUB_INSPECT": "unrelated:test-db"},
        {"STUB_INSPECT": "turboea-test-other:db"},
    ],
)
def test_wrong_binding_or_project_blocks_pytest(tmp_path: Path, unsafe: dict[str, str]):
    result = _run(tmp_path, "--serial", TEST_DB_PORT="5440", **unsafe)
    assert result.returncode != 0, result.stdout + result.stderr
    assert not _lines(tmp_path, "pytest-called")
    calls = _lines(tmp_path, "docker-called")
    start = next(call for call in calls if call.endswith(" up -d --wait"))
    assert start.startswith("compose -p turboea-test-")
    assert calls[-1] == start.removesuffix(" up -d --wait") + " down -v"
