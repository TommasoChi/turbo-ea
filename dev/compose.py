"""Run the development stack for this checkout, independently of the current directory."""

import argparse
import gzip
import hashlib
import os
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DUMP = (
    'export PGPASSWORD="$POSTGRES_PASSWORD"; '
    'exec pg_dump --no-password --no-owner --no-acl -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
)


def project(root):
    # Include the full path: linked worktrees often have identical leaf names.
    path = os.path.normcase(str(root.resolve()))
    return "turboea-dev-" + hashlib.sha256(os.fsencode(path)).hexdigest()[:12]


def command(root):
    if (root / ".env").resolve().parent != root.resolve():
        raise RuntimeError("The development .env must stay inside this checkout")
    name = project(root)
    suffix = name.removeprefix("turboea-dev-")
    port = int(
        os.environ.get("TURBO_EA_DEV_PORT", 20000 + 2 * (int(suffix, 16) % 10000))
    )
    if not 20000 <= port <= 39998:
        raise ValueError("TURBO_EA_DEV_PORT must be between 20000 and 39998")
    url = f"http://localhost:{port}"
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("COMPOSE_", "DOCKER_", "BUILDX_", "BUILDKIT_"))
    }
    env.update(
        COMPOSE_PROFILES="",
        TURBO_EA_DEV_TAG=f"dev-{suffix}",
        HOST_PORT=str(port),
        TLS_HOST_PORT=str(port + 1),
        TURBO_EA_PUBLIC_URL=url,
        ALLOWED_ORIGINS=url,
        MCP_PUBLIC_URL=f"{url}/mcp",
    )
    args = [
        "docker",
        "compose",
        "-p",
        name,
        "--env-file",
        ".env",
        "-f",
        "docker-compose.yml",
        "-f",
        "dev/docker-compose.dev.yml",
    ]
    return args, env


def backup(args, env, root, folder):
    folder.mkdir(parents=True, exist_ok=True)
    prefix = datetime.now().strftime("turboea_%Y%m%d_%H%M%S_")
    cmd = [*args, "exec", "-T", "db", "sh", "-c", DUMP]
    with tempfile.NamedTemporaryFile(dir=folder, prefix=prefix, delete=False) as out:
        partial = Path(out.name)
    try:
        with subprocess.Popen(cmd, cwd=root, env=env, stdout=subprocess.PIPE) as proc:
            with gzip.open(partial, "wb") as stream:
                shutil.copyfileobj(proc.stdout, stream)
                size = stream.tell()
            if code := proc.wait():
                raise subprocess.CalledProcessError(code, cmd)
            if not size:
                raise RuntimeError("Empty PostgreSQL dump")
        archive = partial.rename(partial.with_suffix(".sql.gz"))
        print(f"Backup complete: {archive}")
    finally:
        partial.unlink(missing_ok=True)


def main(argv=None, root=ROOT):
    actions = {
        "up": ["up", "-d", "--build"],
        "build": ["build"],
        "down": ["down"],
        "ps": ["ps"],
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=[*actions, "backup", "project"])
    parser.add_argument("--profile", choices=["mcp", "ai"], action="append", default=[])
    parser.add_argument("-o", "--output", type=Path)
    opts = parser.parse_args(argv)
    if opts.action == "project":
        print(project(root))
        return
    args, env = command(root)
    # Pin Compose to the verified endpoint even if the active context changes.
    endpoint = subprocess.check_output(
        ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
        cwd=root,
        env=env,
        text=True,
    ).strip()
    if not endpoint.startswith(("unix:///", "npipe:////./pipe/")):
        raise RuntimeError("A local Docker context is required")
    env["DOCKER_HOST"] = endpoint
    if opts.action == "backup":
        backup(args, env, root, opts.output or root / "backups")
        return
    profiles = ["*"] if opts.action in ("down", "ps") else opts.profile
    for profile in profiles:
        args.extend(["--profile", profile])
    print(f"{project(root)}  {env['TURBO_EA_PUBLIC_URL']}", flush=True)
    subprocess.run([*args, *actions[opts.action]], cwd=root, env=env, check=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error
