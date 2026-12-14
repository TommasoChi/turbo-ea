"""Back up the protected local database, then build and deploy unless told to stop earlier."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

SERVICES = ("db", "backend", "frontend", "nginx", "mcp-server")
PGDATA = "/var/lib/postgresql/data"


def run_docker(*args, stdin=None, stdout=None):
    # Compose gives shell variables precedence over --env-file. Pass only CLI essentials.
    keep = {
        "PATH",
        "HOME",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "SYSTEMROOT",
        "TEMP",
        "TMP",
        "TMPDIR",
        "XDG_RUNTIME_DIR",
        "LANG",
        "PROGRAMFILES",
        "PROGRAMW6432",
        "PROGRAMFILES(X86)",
        "PROGRAMDATA",
        "HOMEDRIVE",
        "HOMEPATH",
        "COMSPEC",
        "PATHEXT",
        "WINDIR",
    }
    result = subprocess.run(
        ["docker", *args],
        env={k: v for k, v in os.environ.items() if k.upper() in keep},
        stdin=stdin if stdin is not None else subprocess.DEVNULL,
        stdout=stdout if stdout is not None else subprocess.PIPE,
        check=True,
    )
    return result.stdout.decode("utf-8").strip() if stdout is None else ""


def clean_main(root, expected=None):
    # Read the branch, commit and working tree together, ignoring shell overrides of Git's paths.
    status = subprocess.check_output(
        [
            "git",
            "status",
            "--porcelain=v2",
            "--branch",
            "--no-ahead-behind",
            "--untracked-files=all",
            "--ignore-submodules=none",
        ],
        cwd=root,
        env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
    ).splitlines()
    commit = next((line for line in status if line.startswith(b"# branch.oid ")), b"")
    if (
        b"# branch.head main" not in status
        or not re.fullmatch(rb"# branch\.oid [0-9a-f]+", commit)
        or any(not line.startswith(b"# ") for line in status)
        or (expected is not None and commit != expected)
    ):
        raise RuntimeError(
            "Release requires an unchanged, clean main branch with no untracked files"
        )
    return commit


def project_name(env_file):
    lines = env_file.read_text(encoding="utf-8-sig").splitlines()
    entries = [
        line.strip() for line in lines if re.match(r"\s*(?:export\s+)?COMPOSE_PROJECT_NAME\b", line)
    ]
    match = re.fullmatch(
        r"""(?:export\s+)?COMPOSE_PROJECT_NAME\s*=\s*(["']?)([a-z0-9][a-z0-9_-]*)\1(?:\s+#.*)?""",
        entries[0] if len(entries) == 1 else "",
    )
    if not match:
        raise RuntimeError("Expected one explicit COMPOSE_PROJECT_NAME in the private .env")
    return match[2]


def verify_stack(model, project, container):
    if model["name"] != project:
        raise RuntimeError("Unexpected Compose project")
    services = model["services"]
    for service in SERVICES:
        if services[service]["image"] != f"turboea-fork-{service}:local":
            raise RuntimeError(f"Unexpected image for {service}")

    db = services["db"]["environment"]
    backend = services["backend"]["environment"]
    if str(backend.get("RESET_DB", "")).lower() not in ("false", "0", "no"):
        raise RuntimeError("RESET_DB must be explicitly disabled")
    if (
        backend["POSTGRES_HOST"] != "db"
        or str(backend["POSTGRES_PORT"]) != "5432"
        or backend["POSTGRES_DB"] != db["POSTGRES_DB"]
        or not re.fullmatch(r"[a-zA-Z0-9_.-]+", db["POSTGRES_DB"])
        or db["PGDATA"] != PGDATA
    ):
        raise RuntimeError("The backend and backup must use the same local database")

    for service, volume, target in (
        ("db", "postgres_data", PGDATA),
        ("backend", "backend_data", "/app/data"),
    ):
        mounts = [v for v in services[service]["volumes"] if v["target"] == target]
        if (
            len(mounts) != 1
            or mounts[0]["type"] != "volume"
            or mounts[0]["source"] != volume
            or model["volumes"][volume]["name"] != f"{project}_{volume}"
        ):
            raise RuntimeError(f"Unexpected persistent volume for {service}")

    labels = container["Config"]["Labels"]
    live = dict(item.split("=", 1) for item in container["Config"]["Env"] if "=" in item)
    if (
        not container["State"]["Running"]
        or labels["com.docker.compose.project"] != project
        or labels["com.docker.compose.service"] != "db"
        or any(
            not db[k] or live.get(k) != db[k] for k in ("POSTGRES_DB", "POSTGRES_USER", "PGDATA")
        )
        or not any(
            mount["Type"] == "volume"
            and mount["Destination"] == PGDATA
            and mount["Name"] == model["volumes"]["postgres_data"]["name"]
            for mount in container["Mounts"]
        )
    ):
        raise RuntimeError("Running database does not match the protected project")


def backup(docker, db_id, directory, version):
    directory.mkdir(mode=0o700, exist_ok=True)
    prefix = f"before-{version}-{datetime.now(UTC):%Y%m%dT%H%M%SZ}-"
    stream = tempfile.NamedTemporaryFile(
        dir=directory, prefix=prefix, suffix=".partial", delete=False
    )
    partial = Path(stream.name)
    try:
        with stream:
            docker(
                "exec",
                db_id,
                "sh",
                "-ec",
                'export PGPASSWORD="$POSTGRES_PASSWORD"; '
                'exec "$@" -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
                "sh",
                "pg_dump",
                "--format=custom",
                "--host=/var/run/postgresql",
                "--no-password",
                stdout=stream,
            )
            stream.flush()
            os.fsync(stream.fileno())
        # Use an unbuffered descriptor. Docker inherits the OS offset, not Python's read buffer.
        with partial.open("rb", buffering=0) as stream:
            if stream.read(5) != b"PGDMP" or not stream.read(1):
                raise RuntimeError("Empty or invalid database archive")
            stream.seek(0)
            # Decode every data block without executing SQL or connecting to a database.
            docker(
                "exec",
                "-i",
                db_id,
                "pg_restore",
                "--exit-on-error",
                "--file=/dev/null",
                stdin=stream,
            )
        archive = partial.with_suffix(".dump")
        if archive.exists():
            raise RuntimeError("Backup filename already exists")
        partial.rename(archive)
        print(f"Verified backup: {archive}")
    finally:
        partial.unlink(missing_ok=True)


def release(root, docker=run_docker, build_only=False, backup_only=False):
    conf = root.parent / "turbo-ea-conf"
    files = [conf / name for name in (".env", "docker-compose.yml", "docker-compose.override.yml")]
    if not (root / ".git").is_dir() or not all(p.is_file() for p in files):
        raise RuntimeError("Use the main checkout with the dedicated sibling configuration")
    commit = None if backup_only else clean_main(root)
    project = project_name(files[0])
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?", version):
        raise RuntimeError("Invalid target VERSION")

    endpoint = docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
    if not endpoint.startswith(("npipe://", "unix://")):
        raise RuntimeError("A local Docker context is required")
    compose = (
        "compose",
        "--project-directory",
        str(conf),
        "--env-file",
        str(files[0]),
        "-p",
        project,
        "-f",
        str(files[1]),
        "-f",
        str(files[2]),
        "--profile",
        "mcp",
    )

    def target():
        model = json.loads(docker(*compose, "config", "--format", "json"))
        db_id = docker(*compose, "ps", "-q", "db")
        if not re.fullmatch(r"[0-9a-f]{64}", db_id):
            raise RuntimeError("Expected exactly one running database")
        (container,) = json.loads(docker("inspect", db_id))
        if container["Id"] != db_id:
            raise RuntimeError("The inspected container does not match the database")
        verify_stack(model, project, container)
        return model, db_id

    if (conf / "backups").resolve() != conf.resolve() / "backups":
        raise RuntimeError("Backup directory must stay inside the private configuration folder")
    lock = conf / ".release-in-progress"
    lock.mkdir()
    try:
        model, db_id = target()
        backup(docker, db_id, conf / "backups", version)
        if backup_only:
            return
        for service in SERVICES:
            clean_main(root, commit)
            print(f"Building {service}", flush=True)
            docker(
                "build", "--target", service, "-t", model["services"][service]["image"], str(root)
            )
        if not build_only:
            if target() != (model, db_id):
                raise RuntimeError("Configuration or database changed after backup")
            clean_main(root, commit)
            docker(
                *compose,
                "up",
                "-d",
                "--no-build",
                "--pull",
                "never",
                "--wait",
                "--wait-timeout",
                "300",
                *SERVICES,
            )
            print("Local services ready")
    finally:
        lock.rmdir()


def main(argv=None, *, root=None, docker=run_docker):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--backup-only", action="store_true", help="Stop after verifying the backup")
    mode.add_argument("--build-only", action="store_true", help="Stop after backup and build")
    args = parser.parse_args(argv)
    if root is None:
        root = Path(__file__).resolve().parents[1]
    release(root, docker=docker, build_only=args.build_only, backup_only=args.backup_only)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError, ValueError, KeyError) as exc:
        sys.exit(f"Release stopped: {exc}")
