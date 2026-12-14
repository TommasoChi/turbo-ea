"""Local releases back up the exact configured database before building or deploying."""

from __future__ import annotations

import copy
import json
import os
import runpy
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.source_scan
_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "release-local.py"
_SERVICES = ("db", "backend", "frontend", "nginx", "mcp-server")
_ARCHIVE = b"PGDMP synthetic archive"


def _git(root, *args):
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Release Test",
            "-c",
            "user.email=release@example.invalid",
            "-c",
            "commit.gpgSign=false",
            "-c",
            "core.hooksPath=.no-hooks",
            *args,
        ],
        cwd=root,
        env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        check=True,
    )


@pytest.fixture(scope="module")
def clean_checkout(tmp_path_factory):
    root = tmp_path_factory.mktemp("repo")
    _git(root, "init", "-b", "main")
    (root / "VERSION").write_text("2.243.0\n", encoding="utf-8")
    _git(root, "add", "VERSION")
    _git(root, "commit", "-m", "Release")
    return root


@pytest.fixture
def release_tree(tmp_path_factory, clean_checkout):
    # Keep Git object and backup paths below Windows' path limit.
    tmp_path = tmp_path_factory.mktemp("r")
    root = shutil.copytree(clean_checkout, tmp_path / "checkout")
    conf = tmp_path / "turbo-ea-conf"
    conf.mkdir()
    (conf / ".env").write_text("COMPOSE_PROJECT_NAME=example-dev\n", encoding="utf-8")
    for name in ("docker-compose.yml", "docker-compose.override.yml"):
        (conf / name).write_text("services: {}\n", encoding="utf-8")
    return root, conf


class Docker:
    def __init__(self):
        self.calls = []
        self.dump_mode = "valid"
        self.fail_build = False
        self.change_after_build = None
        self.context = "npipe:////./pipe/dockerDesktopLinuxEngine"
        self.built = False
        self.model = {
            "name": "example-dev",
            "services": {svc: {"image": f"turboea-fork-{svc}:local"} for svc in _SERVICES},
            "volumes": {
                "postgres_data": {"name": "example-dev_postgres_data"},
                "backend_data": {"name": "example-dev_backend_data"},
            },
        }
        self.model["services"]["db"].update(
            environment={
                "POSTGRES_DB": "demo",
                "POSTGRES_USER": "role",
                "PGDATA": "/var/lib/postgresql/data",
            },
            volumes=[
                {
                    "type": "volume",
                    "source": "postgres_data",
                    "target": "/var/lib/postgresql/data",
                }
            ],
        )
        self.model["services"]["backend"].update(
            environment={
                "RESET_DB": "false",
                "POSTGRES_HOST": "db",
                "POSTGRES_PORT": "5432",
                "POSTGRES_DB": "demo",
            },
            volumes=[{"type": "volume", "source": "backend_data", "target": "/app/data"}],
        )
        self.container = {
            "Id": "a" * 64,
            "Config": {
                "Labels": {
                    "com.docker.compose.project": "example-dev",
                    "com.docker.compose.service": "db",
                },
                "Env": [
                    "POSTGRES_DB=demo",
                    "POSTGRES_USER=role",
                    "PGDATA=/var/lib/postgresql/data",
                ],
            },
            "State": {"Running": True},
            "Mounts": [
                {
                    "Type": "volume",
                    "Name": "example-dev_postgres_data",
                    "Destination": "/var/lib/postgresql/data",
                }
            ],
        }

    def __call__(self, *args, stdin=None, stdout=None):
        self.calls.append(args)
        if args[:2] == ("context", "inspect"):
            return self.context
        if args[0] == "compose" and "config" in args:
            model = copy.deepcopy(self.model)
            if self.built and self.change_after_build == "config":
                model["services"]["backend"]["environment"]["RESET_DB"] = "true"
            return json.dumps(model)
        if args[0] == "compose" and "ps" in args:
            return ("b" if self.built and self.change_after_build == "container" else "a") * 64
        if args[0] == "inspect":
            return json.dumps([self.container])
        if args[0] == "exec":
            return self._archive(args, stdin=stdin, stdout=stdout)
        if args[0] == "build":
            self.built = True
            if self.fail_build:
                raise subprocess.CalledProcessError(1, args)
            return ""
        if args[0] == "compose" and "up" in args:
            return ""
        raise AssertionError(f"Unexpected Docker command {args!r}")

    def _archive(self, args, *, stdin, stdout):
        if "pg_dump" in args:
            if self.dump_mode == "failed":
                raise subprocess.CalledProcessError(1, args)
            assert stdout is not None, "dump must stream into a new backup file"
            stdout.write(
                b""
                if self.dump_mode == "empty"
                else b"PGDMP corrupt archive"
                if self.dump_mode == "corrupt"
                else _ARCHIVE
            )
            stdout.flush()
            return ""
        if "pg_restore" in args:
            assert stdin is not None, "verify the actual newly created archive"
            assert os.lseek(stdin.fileno(), 0, os.SEEK_CUR) == 0
            assert "--file=/dev/null" in args and "--exit-on-error" in args
            assert not any(arg == "-d" or arg.startswith("--dbname") for arg in args)
            contents = stdin.read()
            if self.dump_mode == "unreadable" or contents != _ARCHIVE:
                raise subprocess.CalledProcessError(1, args)
            return ""
        raise AssertionError(f"Unexpected archive command {args!r}")


def _release(root: Path, docker, *, build_only=False, backup_only=False):
    return runpy.run_path(str(_SCRIPT))["release"](
        root, docker=docker, build_only=build_only, backup_only=backup_only
    )


def _builds(docker: Docker):
    return [call for call in docker.calls if call[0] == "build"]


def _deploys(docker: Docker):
    return [call for call in docker.calls if call[0] == "compose" and "up" in call]


@pytest.mark.parametrize("state", ["branch", "detached", "modified", "staged", "untracked"])
@pytest.mark.parametrize("build_only", [False, True])
def test_release_requires_clean_main_before_docker(release_tree, state, build_only):
    root, _ = release_tree
    if state == "branch":
        _git(root, "switch", "-c", "feature")
    elif state == "detached":
        _git(root, "switch", "--detach")
    elif state == "untracked":
        _git(root, "config", "status.showUntrackedFiles", "no")
        (root / "untracked.py").touch()
    else:
        (root / "VERSION").write_text("2.243.1\n", encoding="utf-8")
        if state == "staged":
            _git(root, "add", "VERSION")
    docker = Docker()
    with pytest.raises(RuntimeError, match="main"):
        _release(root, docker, build_only=build_only)
    assert not docker.calls


@pytest.mark.parametrize("completed_builds", [0, 1, 5])
def test_checkout_change_stops_next_build_or_deploy(release_tree, completed_builds):
    root, conf = release_tree
    docker = Docker()

    def change_checkout(*args, **kwargs):
        result = docker(*args, **kwargs)
        if completed_builds == 0 and "pg_restore" in args:
            (root / "untracked.py").touch()
        elif args[0] == "build" and len(_builds(docker)) == completed_builds:
            _git(root, "commit", "--allow-empty", "-m", "Different HEAD")
        return result

    with pytest.raises(RuntimeError, match="main"):
        _release(root, change_checkout)
    assert len(_builds(docker)) == completed_builds
    assert not _deploys(docker)
    assert not (conf / ".release-in-progress").exists()
    assert [p.read_bytes() for p in (conf / "backups").glob("*.dump")] == [_ARCHIVE]


def test_exported_project_name_is_used(release_tree):
    root, conf = release_tree
    (conf / ".env").write_text(
        '  export COMPOSE_PROJECT_NAME="example-dev" # local\n', encoding="utf-8"
    )
    docker = Docker()
    _release(root, docker)
    (deploy,) = _deploys(docker)
    assert deploy[deploy.index("-p") + 1] == "example-dev"


def test_duplicate_project_name_with_export_is_rejected_before_docker(release_tree):
    root, conf = release_tree
    (conf / ".env").write_text(
        "COMPOSE_PROJECT_NAME=example-dev\nexport COMPOSE_PROJECT_NAME=example-dev\n",
        encoding="utf-8",
    )
    docker = Docker()
    with pytest.raises(RuntimeError, match="COMPOSE_PROJECT_NAME"):
        _release(root, docker)
    assert not docker.calls


def test_backup_is_verified_before_five_builds_and_waited_deploy(release_tree):
    root, conf = release_tree
    docker = Docker()
    _release(root, docker)
    dumps = list((conf / "backups").glob("*.dump"))
    assert len(dumps) == 1 and dumps[0].read_bytes() == _ARCHIVE
    dump = next(i for i, c in enumerate(docker.calls) if "pg_dump" in c)
    verified = next(i for i, c in enumerate(docker.calls) if "pg_restore" in c)
    first_build = next(i for i, c in enumerate(docker.calls) if c[0] == "build")
    assert dump < verified < first_build
    assert {c[c.index("--target") + 1] for c in _builds(docker)} == set(_SERVICES)
    assert len(_builds(docker)) == 5
    assert len(_deploys(docker)) == 1 and "--wait" in _deploys(docker)[0]
    assert not any(c[0] in {"rm", "volume", "system"} or "down" in c for c in docker.calls)


def test_repeated_releases_keep_distinct_fresh_backups(release_tree):
    root, conf = release_tree
    _release(root, Docker())
    _release(root, Docker())
    assert len(list((conf / "backups").glob("*.dump"))) == 2


@pytest.mark.parametrize("mode", ["failed", "empty", "corrupt", "unreadable"])
def test_failed_new_backup_never_reuses_previous_file_or_builds(release_tree, mode):
    root, conf = release_tree
    backups = conf / "backups"
    backups.mkdir()
    old = backups / "previous.dump"
    old.write_bytes(_ARCHIVE)
    docker = Docker()
    docker.dump_mode = mode
    with pytest.raises((RuntimeError, subprocess.CalledProcessError)):
        _release(root, docker)
    assert old.read_bytes() == _ARCHIVE
    assert list(backups.glob("*.dump")) == [old]
    assert not list(backups.glob("*.partial"))
    assert not _builds(docker) and not _deploys(docker)


@pytest.mark.parametrize("invalid", ["volume", "project", "reset", "database", "missing_project"])
def test_ambiguous_or_destructive_destination_is_rejected(release_tree, invalid):
    root, conf = release_tree
    docker = Docker()
    if invalid == "volume":
        docker.container["Mounts"][0]["Name"] = "unrelated_data"
    elif invalid == "project":
        docker.container["Config"]["Labels"]["com.docker.compose.project"] = "unrelated"
    elif invalid == "reset":
        docker.model["services"]["backend"]["environment"]["RESET_DB"] = "true"
    elif invalid == "database":
        docker.model["services"]["backend"]["environment"]["POSTGRES_DB"] = "different"
    else:
        (conf / ".env").write_text("", encoding="utf-8")
    with pytest.raises((RuntimeError, subprocess.CalledProcessError)):
        _release(root, docker)
    assert not _builds(docker) and not _deploys(docker)
    assert not any("pg_dump" in call for call in docker.calls)


def test_remote_docker_context_is_rejected(release_tree):
    root, _ = release_tree
    docker = Docker()
    docker.context = "ssh://example.invalid"
    with pytest.raises((RuntimeError, subprocess.CalledProcessError)):
        _release(root, docker)
    assert not _builds(docker) and not _deploys(docker)
    assert not any("pg_dump" in call for call in docker.calls)


def test_build_only_still_verifies_backup_and_skips_up(release_tree):
    root, conf = release_tree
    docker = Docker()
    _release(root, docker, build_only=True)
    assert len(_builds(docker)) == 5 and not _deploys(docker)
    assert len(list((conf / "backups").glob("*.dump"))) == 1
    assert any("pg_restore" in call for call in docker.calls)


def test_build_failure_preserves_verified_backup_and_blocks_deploy(release_tree):
    root, conf = release_tree
    docker = Docker()
    docker.fail_build = True
    with pytest.raises((RuntimeError, subprocess.CalledProcessError)):
        _release(root, docker)
    assert not _deploys(docker)
    assert [p.read_bytes() for p in (conf / "backups").glob("*.dump")] == [_ARCHIVE]


@pytest.mark.parametrize("change", ["config", "container"])
def test_changed_destination_after_build_blocks_deploy(release_tree, change):
    root, _ = release_tree
    docker = Docker()
    docker.change_after_build = change
    with pytest.raises((RuntimeError, subprocess.CalledProcessError)):
        _release(root, docker)
    assert len(_builds(docker)) == 5
    assert not _deploys(docker)


def test_concurrent_release_is_rejected_before_backup_or_build(release_tree):
    root, conf = release_tree
    (conf / ".release-in-progress").mkdir()
    docker = Docker()
    with pytest.raises((RuntimeError, FileExistsError)):
        _release(root, docker)
    assert not any("pg_dump" in call for call in docker.calls)
    assert not _builds(docker) and not _deploys(docker)
    assert (conf / ".release-in-progress").is_dir()


def test_backup_only_cli_verifies_fresh_archive_without_build_or_restart(release_tree):
    root, conf = release_tree
    docker = Docker()
    (root / "untracked.py").touch()
    runpy.run_path(str(_SCRIPT))["main"](["--backup-only"], root=root, docker=docker)
    dumps = list((conf / "backups").glob("*.dump"))
    assert len(dumps) == 1 and dumps[0].read_bytes() == _ARCHIVE
    dump = next(i for i, call in enumerate(docker.calls) if "pg_dump" in call)
    verified = next(i for i, call in enumerate(docker.calls) if "pg_restore" in call)
    assert dump < verified
    assert not _builds(docker) and not _deploys(docker)
    assert not any("restart" in call or "down" in call for call in docker.calls)
    assert not (conf / ".release-in-progress").exists()
    assert not list((conf / "backups").glob("*.partial"))


def test_cli_rejects_build_only_and_backup_only_before_docker(release_tree):
    root, _ = release_tree
    docker = Docker()
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(_SCRIPT))["main"](
            ["--build-only", "--backup-only"], root=root, docker=docker
        )
    assert exc.value.code == 2
    assert not docker.calls


@pytest.mark.parametrize("mode", ["failed", "empty", "corrupt", "unreadable"])
def test_backup_only_failure_blocks_build_and_cleans_lock(release_tree, mode):
    root, conf = release_tree
    docker = Docker()
    docker.dump_mode = mode
    with pytest.raises((RuntimeError, subprocess.CalledProcessError)):
        _release(root, docker, backup_only=True)
    assert not _builds(docker) and not _deploys(docker)
    assert not (conf / ".release-in-progress").exists()
    assert not list((conf / "backups").glob("*.dump"))
    assert not list((conf / "backups").glob("*.partial"))


def test_backup_only_rejects_wrong_database_volume(release_tree):
    root, conf = release_tree
    docker = Docker()
    docker.container["Mounts"][0]["Name"] = "unrelated_data"
    with pytest.raises((RuntimeError, subprocess.CalledProcessError)):
        _release(root, docker, backup_only=True)
    assert not any("pg_dump" in call for call in docker.calls)
    assert not _builds(docker) and not _deploys(docker)
    assert not (conf / ".release-in-progress").exists()
