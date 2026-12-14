# Dev Compose

This folder contains the local-development compose delta.

## Why this file exists

The root [docker-compose.yml](../docker-compose.yml) pulls published images.
Turbo EA services use GHCR images. Ollama uses the official `ollama/ollama`
image in both production and development.

The development file [docker-compose.dev.yml](./docker-compose.dev.yml) adds
local builds for these services:

- `db`
- `backend`
- `frontend`
- `nginx`
- `mcp-server`

## How to use it

From the repository root, copy [.env.example](../.env.example) to `.env` if needed and
set development credentials. Keep this file inside the checkout. Use only disposable data. Install Python 3.9 or later
and [Docker Compose 2.24.4 or later](https://docs.docker.com/reference/compose-file/merge/#replace-value)
for the port override.

Select a local Docker context first. The launcher ignores inherited Docker and
builder overrides and checks for a local Unix socket or Windows named pipe
before it runs Compose. A remote context stops the operation.

```bash
python dev/compose.py up
python dev/compose.py ps
python dev/compose.py backup
python dev/compose.py down
```

Use `python dev/compose.py build` to build without starting containers. Add
`--profile mcp` or `--profile ai` to `up` or `build` for the optional services.
`ps` and `down` include all profiles. Stopping keeps the volumes.

The launcher hashes the checkout's absolute path. Its `turboea-dev-<id>` project owns
the network, PostgreSQL, application and model volumes. The five local builds use
`turboea-local/<service>:dev-<id>`. Renaming or moving the checkout changes this
identity. A previously shared stack and its data stay separate. Use
`python dev/compose.py project` to print the name without contacting Docker.

Use the printed localhost URL. The launcher assigns two consecutive loopback ports
from 20000 through 39999. If either is busy, set `TURBO_EA_DEV_PORT` in your shell
to the first of a free pair in that range and run `up` again. Development overrides
the published stack's port, URL, image and database settings. It always connects to
the project's `db` service and disables `RESET_DB`. Do not pass the override directly
to Compose or set the internal `TURBO_EA_DEV_TAG` yourself.

`make up-dev`, `make build-dev`, `make down-dev` and `make backup` call the same launcher.
The older `docker-up`, `docker-build` and `docker-down` targets are development aliases.
Backup writes compressed SQL into this checkout's ignored `backups/` directory.
This is separate from the [protected local release procedure](../SETUP.md).

## Why this is not named "override"

Compose only auto-discovers `docker-compose.override.yml` when it sits next to the
base compose file. Because this file lives under `dev/`, it must always be passed
explicitly with `-f`, so an explicit name is less misleading.
