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
import yaml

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
    state = (tmp_path / "stack-ports").as_posix()
    (stub_dir / "docker").write_text(
        f"""#!/bin/sh
printf '%s\\n' "$*" >> '{log}'
if [ "$1" = compose ]; then
    printf '%s %s %s profiles=%s\\n' "$E2E_IMAGE_PREFIX" "$MCP_PUBLIC_URL" \
        "$MCP_WRITES_ENABLED" "$COMPOSE_PROFILES" >> '{(tmp_path / "compose-env").as_posix()}'
fi
case "$*" in "${{STUB_FAIL:-no such call}}"*) exit 1 ;; esac
case "$*" in "ps -q "*) printf '%s' "${{STUB_PS:-}}" ;; esac
case "$*" in
    *" up -d") printf '%s\\n%s\\n' "$HOST_PORT" "$TLS_HOST_PORT" > '{state}' ;;
esac
if [ -f '{state}' ] || [ "${{STUB_UP:-}}" = 1 ]; then
    case "$*" in
        *" ps -q nginx") echo fake-nginx ;;
        *" logs --no-color nginx") printf '%s\\n' "$STUB_NGINX_LOG" ;;
        *" port nginx 8080")
            if [ -f '{state}' ]; then sed -n 1p '{state}'
            else printf '%s\\n' "$STUB_BIND_HTTP"; fi ;;
        *" port nginx 8443")
            if [ -f '{state}' ]; then sed -n 2p '{state}'
            else printf '%s\\n' "$STUB_BIND_TLS"; fi ;;
    esac
fi
exit {docker_exit}
""",
        encoding="utf-8",
    )
    (stub_dir / "docker").chmod(0o755)
    (stub_dir / "curl").write_text(
        f"#!/bin/sh\necho \"$*\" >> '{(tmp_path / 'curl-called').as_posix()}'\nexit 0\n",
        encoding="utf-8",
    )
    (stub_dir / "curl").chmod(0o755)
    excluded = {"E2E_HOST_PORT", "E2E_TLS_PORT", "E2E_CONSENT_MODE", "MCP_WRITES_ENABLED"}
    clean = {k: v for k, v in os.environ.items() if k not in excluded}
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
    first = _info(tmp_path, "feat/x")
    assert first[1] == "feat/x"
    assert _info(tmp_path, "feat/x", COMPOSE_PROJECT_NAME="another-project") == first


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
    _, _, http, tls = _info(tmp_path, "feat/x", E2E_HOST_PORT="19499", E2E_TLS_PORT="19999")
    assert (http, tls) == (19499, 19999)


@pytest.mark.parametrize(
    ("var", "value"),
    [
        ("E2E_HOST_PORT", "8920"),
        ("E2E_TLS_PORT", "18920"),
        ("E2E_HOST_PORT", "80"),
        ("E2E_HOST_PORT", "18999"),
        ("E2E_HOST_PORT", "19500"),
        ("E2E_TLS_PORT", "19499"),
        ("E2E_TLS_PORT", "20000"),
    ],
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


_CONSENT_SPEC = "e2e/mcp-consent.pw.ts"


@pytest.mark.parametrize(
    ("mode", "args"),
    [
        (None, ("all", _CONSENT_SPEC)),
        (None, ("test", "e2e/login.spec.ts", _CONSENT_SPEC)),
        ("", ("all", _CONSENT_SPEC)),
        ("", ("test", "e2e/login.spec.ts", _CONSENT_SPEC)),
        ("invalid", ("all", _CONSENT_SPEC)),
        ("read", ("all",)),
        ("write", ("all", "e2e/login.spec.ts")),
        ("read", ("test", _CONSENT_SPEC)),
        ("write", ("all", _CONSENT_SPEC, "e2e/login.spec.ts")),
        ("read", ("all", _CONSENT_SPEC, "--pass-with-no-tests")),
        ("read", ("all", _CONSENT_SPEC, "--repeat-each=2")),
        ("write", ("all", _CONSENT_SPEC, "--repeat-each=3", "e2e/login.spec.ts")),
    ],
)
def test_invalid_consent_invocation_stops_before_docker(
    tmp_path: Path, mode: str | None, args: tuple[str, ...]
):
    if mode is None:
        result = _run(tmp_path, "plain-1", *args)
    else:
        result = _run(tmp_path, "plain-1", *args, E2E_CONSENT_MODE=mode)
    assert result.returncode != 0
    assert not _calls(tmp_path)
    assert not _curl_calls(tmp_path)


def test_default_suite_keeps_mcp_optional(tmp_path: Path):
    result = _run(tmp_path, "plain-1", "all", docker_exit=0, COMPOSE_PROFILES="mcp")
    assert result.returncode == 0, result.stdout + result.stderr
    calls = _calls(tmp_path)
    assert all("--profile mcp" not in call for call in calls)
    assert all("docker-compose.consent.yml" not in call for call in calls)
    assert all(" exec -T nginx " not in c and " logs --no-color nginx" not in c for c in calls)
    (runner,) = [c for c in calls if c.startswith("run ")]
    assert "E2E_CONSENT_MODE" not in runner
    assert "e2e/ppm-overview.spec.ts" in " ".join(calls)
    assert _CONSENT_SPEC not in " ".join(calls)
    assert "profiles=mcp" not in (tmp_path / "compose-env").read_text("utf-8")


@pytest.mark.parametrize(
    ("mode", "writes", "extra"),
    [("read", "false", ()), ("write", "true", ()), ("write", "true", ("--repeat-each=3",))],
)
def test_consent_uses_its_own_mcp_stack_and_cleans_up_on_runner_failure(
    tmp_path: Path, mode: str, writes: str, extra: tuple[str, ...]
):
    project = _info(tmp_path, "plain-1")[0]
    prefix = f"turboea-e2e-{project.removeprefix('tea-e2e-')}"
    result = _run(
        tmp_path,
        "plain-1",
        "all",
        _CONSENT_SPEC,
        *extra,
        docker_exit=0,
        E2E_CONSENT_MODE=mode,
        MCP_WRITES_ENABLED="true" if mode == "read" else "false",
        COMPOSE_PROFILES="other",
        E2E_IMAGE_PREFIX="other",
        MCP_PUBLIC_URL="https://other.invalid",
        STUB_FAIL="run ",
    )
    assert result.returncode != 0
    calls = _calls(tmp_path)
    compose = [c for c in calls if c.startswith("compose ")]
    assert any(c.endswith(" up -d") for c in compose)
    assert all(f"-p {project} " in c and "--profile mcp " in c for c in compose)
    settings = (tmp_path / "compose-env").read_text("utf-8").splitlines()
    assert settings == [f"{prefix} http://{project}:8080/mcp {writes} profiles="] * len(compose)
    assert any(f"--target mcp-server -t {prefix}-mcp-server:local " in c for c in calls)
    (runner,) = [c for c in calls if c.startswith("run ")]
    assert f"--network {project}_default " in runner
    assert f"-e E2E_BASE_URL=http://{project}:8080 " in runner
    assert f"-e E2E_CONSENT_MODE={mode} " in runner
    assert " ".join((_CONSENT_SPEC, *extra)) in " ".join(calls)
    _assert_own_stack_removed(tmp_path, project)


def test_consent_rejects_a_logged_code_without_printing_it(tmp_path: Path):
    project = _info(tmp_path, "plain-1")[0]
    marker = "synthetic-consent-marker"
    result = _run(
        tmp_path,
        "plain-1",
        "all",
        _CONSENT_SPEC,
        docker_exit=0,
        E2E_CONSENT_MODE="read",
        STUB_NGINX_LOG=f"nginx | GET /mcp/oauth/callback?code={marker} HTTP/1.1",
    )
    assert result.returncode != 0
    assert "Consent code found" in result.stderr
    assert marker not in result.stdout + result.stderr
    calls = _calls(tmp_path)
    compose = [c for c in calls if c.startswith("compose ")]
    assert all("docker-compose.consent.yml" in c and "--profile mcp " in c for c in compose)
    (check,) = [c for c in compose if " exec -T nginx grep -qF " in c]
    assert "location /mcp/ { access_log off;" in check
    (runner,) = [c for c in calls if c.startswith("run ")]
    (logs,) = [c for c in compose if c.endswith(" logs --no-color nginx")]
    assert calls.index(check) < calls.index(runner) < calls.index(logs)
    _assert_own_stack_removed(tmp_path, project)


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


@pytest.mark.parametrize("occupied_index", [2, 3])
@pytest.mark.parametrize("override", [False, True])
def test_up_selects_a_free_port_when_preferred_port_is_occupied(
    tmp_path: Path, occupied_index: int, override: bool
):
    initial = _info(tmp_path, "plain-1")
    occupied = initial[occupied_index]
    env = {}
    if override:
        env["E2E_HOST_PORT" if occupied_index == 2 else "E2E_TLS_PORT"] = str(occupied)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", occupied))
        listener.listen()
        result = _run(tmp_path, "plain-1", "up", docker_exit=0, **env)
    assert result.returncode == 0, result.stdout + result.stderr
    actual = (tmp_path / "stack-ports").read_text("utf-8").splitlines()
    http, tls = (int(binding.rsplit(":", 1)[1]) for binding in actual)
    assert 19000 <= http <= 19499 and 19500 <= tls <= 19999
    assert (http, tls)[occupied_index - 2] != occupied
    assert all(f":{occupied}/" not in call for call in _curl_calls(tmp_path))


def _curl_calls(tmp_path: Path) -> list[str]:
    log = tmp_path / "curl-called"
    return log.read_text("utf-8").splitlines() if log.exists() else []


def test_mailpit_is_private_to_the_stack_and_pinned_to_the_same_image_in_ci():
    compose = yaml.safe_load(_SCRIPT.with_name("docker-compose.e2e.yml").read_text("utf-8"))
    mail = compose["services"]["mailpit"]
    assert re.fullmatch(r"axllent/mailpit(?::[\w.-]+)?@sha256:[0-9a-f]{64}", mail["image"])
    assert not {"ports", "volumes", "container_name", "network_mode", "networks"} & mail.keys()
    assert "networks" not in compose

    smtp = compose["services"]["backend"]["environment"]
    assert smtp["SMTP_HOST"] == "mailpit"
    assert smtp["SMTP_PORT"] == "1025"
    assert smtp["SMTP_TLS"] == "false"
    assert smtp["SMTP_FROM"] == "noreply@example.com"
    assert smtp["SMTP_USER"] == smtp["SMTP_PASSWORD"] == ""

    jobs = yaml.safe_load((_REPO / ".github/workflows/ci.yml").read_text("utf-8"))["jobs"]
    assert [name for name, job in jobs.items() if "mailpit" in job.get("services", {})] == [
        "frontend-e2e"
    ]
    ci = jobs["frontend-e2e"]
    assert ci["services"]["mailpit"]["image"] == mail["image"]
    server = next(step for step in ci["steps"] if "uvicorn app.main:app" in step.get("run", ""))
    assert server["env"]["SMTP_HOST"] == "127.0.0.1"
    for key in ("SMTP_PORT", "SMTP_TLS", "SMTP_FROM"):
        assert server["env"][key] == smtp[key]


@pytest.mark.parametrize("specs", [(), ("e2e/example.spec.ts",), ("e2e/password-mailpit.spec.ts",)])
def test_test_discovers_running_stack_ports_and_uses_its_network(
    tmp_path: Path, specs: tuple[str, ...]
):
    project = _info(tmp_path, "plain-1")[0]
    result = _run(
        tmp_path,
        "plain-1",
        "test",
        *specs,
        docker_exit=0,
        STUB_UP="1",
        STUB_BIND_HTTP="127.0.0.1:19498",
        STUB_BIND_TLS="127.0.0.1:19998",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    runs = [call for call in _calls(tmp_path) if call.startswith("run ")]
    assert len(runs) == 1
    expected = specs or (
        "e2e/initiative-card-page.spec.ts",
        "e2e/ppm-overview.spec.ts",
        "e2e/ppm-plan-budget.spec.ts",
        "e2e/pml-financials.spec.ts",
        "e2e/ppm-build-cost.spec.ts",
    )
    args = _calls(tmp_path)[-1].split()
    assert tuple(args[args.index("_") + 1 :]) == expected
    assert f"--network {project}_default" in runs[0]
    assert f"E2E_PROJECT={project}" in runs[0]
    assert f"E2E_BASE_URL=http://{project}:8080" in runs[0]
    assert "E2E_HOST_PORT=19498" in runs[0]
    assert "host-gateway" not in runs[0]
    assert _curl_calls(tmp_path)
    assert all("http://127.0.0.1:19498/" in call for call in _curl_calls(tmp_path))


@pytest.mark.parametrize(
    ("http", "tls"),
    [
        ("127.0.0.1:8920", "127.0.0.1:19998"),
        ("0.0.0.0:19498", "127.0.0.1:19998"),
        ("127.0.0.1:19498", "127.0.0.1:9443"),
        ("127.0.0.1:19498", ""),
        ("", "127.0.0.1:19998"),
    ],
)
def test_test_refuses_unsafe_or_missing_bindings_before_http_or_runner(
    tmp_path: Path, http: str, tls: str
):
    result = _run(
        tmp_path,
        "plain-1",
        "test",
        docker_exit=0,
        STUB_UP="1",
        STUB_BIND_HTTP=http,
        STUB_BIND_TLS=tls,
    )
    assert result.returncode != 0, result.stdout + result.stderr
    assert not _curl_calls(tmp_path)
    assert not any(call.startswith("run ") for call in _calls(tmp_path))


@pytest.mark.parametrize(
    "name", ["turbo-ea-owner", "turboea-vapt", "tea-e2e", "tea-docs", "tea-e2e-Upper", "tea-e2e-"]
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
