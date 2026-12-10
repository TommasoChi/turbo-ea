"""``scripts/e2e/docker-e2e.sh`` gives every branch its own stack.

Two sessions on two branches once shared the fixed project ``tea-e2e``: each build overwrote the
other's images and each ``all`` tore the other's stack down. The script now derives the compose
project, the image names and the default ports from the checkout path and the branch name.
``info`` prints them without reaching docker, which is what these tests read, each from a
throwaway repository on its own branch.
"""

from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]
_SCRIPT = _REPO / "scripts" / "e2e" / "docker-e2e.sh"
_INFO = re.compile(
    r"^==> e2e stack (\S+) \(branch (.+)\): http://localhost:(\d+), TLS port (\d+)$", re.M
)


def _run(
    tmp_path: Path, branch: str | None, *mode: str, docker_exit: int = 97, **env: str
) -> subprocess.CompletedProcess[str]:
    """Run ``mode`` (default ``info``) from a copy of the script in a repo on ``branch``.

    The repo is created under ``tmp_path`` on the first call and reused after, so two calls with
    one ``tmp_path`` are one checkout. ``branch`` None is a detached HEAD.
    ``docker`` is a stub that appends its arguments to ``docker-called`` and exits
    ``docker_exit``; it exits 1 on a call starting with ``STUB_FAIL`` and prints ``STUB_PS``
    for ``docker ps -q``.
    """
    bash = shutil.which("bash")
    assert bash is not None, "bash is required to run docker-e2e.sh"
    repo = tmp_path / "repo"
    stub_dir = tmp_path / "bin"
    if not repo.exists():
        (repo / "scripts" / "e2e").mkdir(parents=True)
        (repo / "frontend").mkdir()
        shutil.copy(_SCRIPT, repo / "scripts" / "e2e" / "docker-e2e.sh")
        shutil.copy(_SCRIPT.with_name("docker-compose.e2e.yml"), repo / "scripts" / "e2e")
        (repo / "docker-compose.yml").write_text("services: {}\n", encoding="utf-8")
        (repo / "frontend" / "package-lock.json").write_text(
            '"node_modules/@playwright/test": {\n"version": "1.63.0",\n', encoding="utf-8"
        )
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run([*git, "init", "-q", "-b", branch or "main"], check=True)
        if branch is None:
            subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
            subprocess.run([*git, "checkout", "-q", "--detach"], check=True)
        stub_dir.mkdir()
    log = (tmp_path / "docker-called").as_posix()
    (stub_dir / "docker").write_text(
        f"#!/bin/sh\necho \"$*\" >> '{log}'\n"
        'case "$*" in "${STUB_FAIL:-no such call}"*) exit 1 ;; esac\n'
        'case "$*" in "ps -q "*) printf "%s" "${STUB_PS:-}" ;; esac\n'
        f"exit {docker_exit}\n"
    )
    (stub_dir / "docker").chmod(0o755)
    clean = {k: v for k, v in os.environ.items() if k not in ("E2E_HOST_PORT", "E2E_TLS_PORT")}
    return subprocess.run(
        [bash, str(repo / "scripts" / "e2e" / "docker-e2e.sh"), *(mode or ("info",))],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=tmp_path,
        env={**clean, "PATH": os.pathsep.join([str(stub_dir), os.environ["PATH"]]), **env},
    )


def _info(tmp_path: Path, branch: str | None, **env: str) -> tuple[str, str, int, int]:
    result = _run(tmp_path, branch, **env)
    assert result.returncode == 0, result.stdout + result.stderr
    match = _INFO.search(result.stdout)
    assert match, result.stdout
    assert not (tmp_path / "docker-called").exists(), "info reached docker"
    return match[1], match[2], int(match[3]), int(match[4])


def test_two_branches_get_different_projects_and_ports(tmp_path: Path):
    a = _info(tmp_path / "a", "feat/survey-cost-items")
    b = _info(tmp_path / "b", "fix/saved-report")
    assert a[0] != b[0]
    assert a[2] != b[2] and a[3] != b[3]
    for _, _, http, tls in (a, b):
        assert 19000 <= http <= 19499
        assert tls == http + 500


def test_the_same_checkout_and_branch_always_get_the_same_stack(tmp_path: Path):
    assert _info(tmp_path, "feat/x") == _info(tmp_path, "feat/x")


def test_two_clones_on_the_same_branch_get_different_stacks(tmp_path: Path):
    a = _info(tmp_path / "a", "main")
    b = _info(tmp_path / "b", "main")
    assert a[0] != b[0]
    assert re.fullmatch(r"tea-e2e-main-[0-9a-f]{8}", a[0]), a[0]


def test_slashes_and_upper_case_are_sanitised(tmp_path: Path):
    project, branch, _, _ = _info(tmp_path, "Feat/Some_Thing")
    assert branch == "Feat/Some_Thing"
    assert re.fullmatch(r"tea-e2e-feat-some-thing-[0-9a-f]{8}", project), project


def test_names_that_sanitise_alike_stay_apart(tmp_path: Path):
    assert _info(tmp_path / "a", "feat/x")[0] != _info(tmp_path / "b", "feat-x")[0]


def test_shell_metacharacters_in_a_branch_name_are_never_run(tmp_path: Path):
    project, branch, _, _ = _info(tmp_path, "feat/$(touch${IFS}pwned);x")
    assert branch == "feat/$(touch${IFS}pwned);x"
    assert re.fullmatch(r"tea-e2e-feat-touch-ifs-pwned-x-[0-9a-f]{8}", project), project
    assert not list(tmp_path.rglob("pwned"))


def test_a_long_name_is_cut_and_hashed(tmp_path: Path):
    project = _info(tmp_path, "a" * 80)[0]
    assert re.fullmatch(r"tea-e2e-a{32}-[0-9a-f]{8}", project), project


def test_a_detached_head_is_named_after_its_commit(tmp_path: Path):
    project = _info(tmp_path, None)[0]
    assert re.fullmatch(r"tea-e2e-detached-[0-9a-f]{4,}-[0-9a-f]{8}", project), project


def test_forced_ports_win(tmp_path: Path):
    _, _, http, tls = _info(tmp_path, "feat/x", E2E_HOST_PORT="20001", E2E_TLS_PORT="02002")
    assert (http, tls) == (20001, 2002)


@pytest.mark.parametrize(
    ("var", "value"),
    [("E2E_HOST_PORT", "8920"), ("E2E_TLS_PORT", "18920"), ("E2E_HOST_PORT", "80")],
)
def test_a_forbidden_port_is_refused_before_docker(tmp_path: Path, var: str, value: str):
    result = _run(tmp_path, "feat/x", **{var: value})
    assert result.returncode != 0
    assert f"{var}=" in result.stdout, result.stdout + result.stderr
    assert not (tmp_path / "docker-called").exists(), "docker was reached before the port check"


_SERVICES = ("db", "backend", "frontend", "nginx", "mcp-server")


def _calls(tmp_path: Path) -> list[str]:
    log = tmp_path / "docker-called"
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def _assert_own_stack_removed(tmp_path: Path, project: str) -> None:
    calls = _calls(tmp_path)
    assert any(re.fullmatch(rf"compose -p {project} .* down -v", c) for c in calls), calls
    assert f"volume rm {project}-nm" in calls
    slug = project.removeprefix("tea-e2e-")
    removed = sorted(c.removeprefix("image rm ") for c in calls if c.startswith("image rm "))
    assert removed == sorted(f"turboea-e2e-{slug}-{svc}:local" for svc in _SERVICES)
    assert not any("prune" in c for c in calls), "must not prune what other branches own"


def test_down_removes_the_containers_volumes_and_images_of_this_branch_only(tmp_path: Path):
    project = _info(tmp_path, "plain-1")[0]
    result = _run(tmp_path, "plain-1", "down", docker_exit=0)
    assert result.returncode == 0, result.stdout + result.stderr
    _assert_own_stack_removed(tmp_path, project)


def test_all_removes_everything_even_when_the_run_fails(tmp_path: Path):
    project = _info(tmp_path, "plain-1")[0]
    result = _run(tmp_path, "plain-1", "all", docker_exit=0, STUB_FAIL="build")
    assert result.returncode != 0
    _assert_own_stack_removed(tmp_path, project)


def test_up_refuses_a_port_something_else_listens_on(tmp_path: Path):
    port = _info(tmp_path, "plain-1")[2]
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", port))
        listener.listen()
        result = _run(tmp_path, "plain-1", "up", docker_exit=0)
    assert result.returncode != 0
    assert f"127.0.0.1:{port} is already in use" in result.stdout, result.stdout + result.stderr
    assert "E2E_HOST_PORT" in result.stdout
    assert not any(c.startswith("build") for c in _calls(tmp_path)), "built before the port check"


@pytest.mark.parametrize(
    "name", ["turbo-ea-aruba", "turboea-vapt", "tea-e2e", "tea-docs", "tea-e2e-Upper", "tea-e2e-"]
)
def test_prune_refuses_a_name_that_is_not_an_e2e_branch_project(tmp_path: Path, name: str):
    result = _run(tmp_path, "plain-1", "prune", "tea-e2e-other", name, docker_exit=0)
    assert result.returncode != 0
    assert "not a tea-e2e-<slug> project" in result.stdout, result.stdout + result.stderr
    assert not any(" rm " in f" {c} " for c in _calls(tmp_path)), "removed before validating"


def test_prune_refuses_a_running_project(tmp_path: Path):
    result = _run(tmp_path, "plain-1", "prune", "tea-e2e-other", docker_exit=0, STUB_PS="abc123")
    assert result.returncode != 0
    assert "tea-e2e-other is running" in result.stdout, result.stdout + result.stderr
    assert not any(" rm " in f" {c} " for c in _calls(tmp_path))


def test_prune_removes_only_what_the_named_project_owns(tmp_path: Path):
    result = _run(tmp_path, "plain-1", "prune", "tea-e2e-other", docker_exit=0)
    assert result.returncode == 0, result.stdout + result.stderr
    removals = [c for c in _calls(tmp_path) if " rm " in f" {c} "]
    assert removals == [
        "volume rm tea-e2e-other-nm",
        *(f"image rm turboea-e2e-other-{svc}:local" for svc in _SERVICES),
    ]
