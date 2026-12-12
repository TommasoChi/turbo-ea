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

Run all commands from the repository root:

```bash
docker compose -f docker-compose.yml -f dev/docker-compose.dev.yml up -d --build
```

With MCP enabled:

```bash
docker compose -f docker-compose.yml -f dev/docker-compose.dev.yml --profile mcp up -d --build
```

Or use the Makefile shortcuts:

```bash
make up-dev
make down-dev
make build-dev
```

## Why this is not named "override"

Compose only auto-discovers `docker-compose.override.yml` when it sits next to the
base compose file. Because this file lives under `dev/`, it must always be passed
explicitly with `-f`, so an explicit name is less misleading.
