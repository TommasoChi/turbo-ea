# Turbo EA


[![CI](https://github.com/TommasoChi/turbo-ea/actions/workflows/ci.yml/badge.svg)](https://github.com/TommasoChi/turbo-ea/actions/workflows/ci.yml)
[![Backend coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/TommasoChi/turbo-ea/coverage/backend.json)](https://github.com/TommasoChi/turbo-ea/actions/workflows/ci.yml?query=branch%3Amain)
[![Frontend coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/TommasoChi/turbo-ea/coverage/frontend.json)](https://github.com/TommasoChi/turbo-ea/actions/workflows/ci.yml?query=branch%3Amain)
[![MCP server coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/TommasoChi/turbo-ea/coverage/mcp.json)](https://github.com/TommasoChi/turbo-ea/actions/workflows/ci.yml?query=branch%3Amain)
[![License: FSL-1.1-MIT](https://img.shields.io/badge/license-FSL--1.1--MIT-blue)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB.svg)](https://www.python.org/)
[![React 19](https://img.shields.io/badge/react-19-61DAFB.svg)](https://react.dev/)
[![GHCR pulls](https://img.shields.io/badge/dynamic/json?url=https://raw.githubusercontent.com/TommasoChi/turbo-ea/ghcr-stats/backend.json&query=$.downloads_compact&label=ghcr%20pulls&color=blue)](https://github.com/TommasoChi/turbo-ea/pkgs/container/turbo-ea%2Fbackend)


Self-hosted Enterprise Architecture Management platform that creates a **digital twin of your IT landscape**. Inspired by LeanIX, with a fully admin-configurable metamodel — card types, fields, subtypes, and relations are all data, not code.

> **Docker runtime note:** The bundled Docker stack uses custom non-root images for all services and defaults to running as uid:gid `1000:1000`, including PostgreSQL, edge nginx, and the MCP server. The optional Ollama container is upstream's own image and runs as upstream ships it, with capabilities dropped and no host port.


## Features

Every feature is documented in the user manual under [`docs/`](docs/index.md).

| Area | What it does | Manual |
|---|---|---|
| Inventory | Grid of every card with filters, column freeze, drag-fill, mass edit and Excel import/export | [Inventory](docs/guide/inventory.md) |
| Card details | Fields, lifecycle, hierarchy, relations, stakeholders, comments, documents, risks, decisions and history | [Card Details](docs/guide/card-details.md) |
| Metamodel | Card types, fields, subtypes, relation types and stakeholder roles, all configured from the admin UI | [Metamodel](docs/admin/metamodel.md) |
| Dashboard | KPI trends, recent activity and a personal workspace | [Dashboard](docs/guide/dashboard.md) |
| Reports | Portfolio, capability heatmap, lifecycle roadmap, dependencies (Layered Dependency View), costs, matrix, data quality, end of life and licensing | [Reports](docs/guide/reports.md), [Saved Reports](docs/guide/saved-reports.md) |
| Diagrams | Self-hosted DrawIO editor linked to cards, published diagrams | [Diagrams](docs/guide/diagrams.md) |
| ArchiMate | ArchiMate 3 diagrams mapped to cards and relations | [ArchiMate](docs/guide/archimate.md) |
| Value chain | Value chain and value stream maps | [Value Chain](docs/guide/value-chain.md) |
| Reference catalogues | Capability, process, value stream and principles catalogues to seed the model | [Capabilities](docs/guide/capability-catalogue.md), [Processes](docs/guide/process-catalogue.md), [Value Streams](docs/guide/value-stream-catalogue.md), [Principles](docs/guide/principles-catalogue.md) |
| Business Process Management | BPMN 2.0 editor, process versions with approval, element linking and assessments | [BPM](docs/guide/bpm.md) |
| Project portfolio | Initiatives, Gantt, status reports, work breakdown, tasks, budget, costs and risks | [PPM](docs/guide/ppm.md) |
| Governance, risk and compliance | Risk register, compliance scanner, principles and decisions | [GRC](docs/guide/grc.md), [Risk Register](docs/guide/risks.md), [Compliance](docs/guide/compliance.md) |
| EA delivery | Architecture Decision Records and Statements of Architecture Work | [EA Delivery](docs/guide/delivery.md) |
| TurboLens | AI analysis: vendors, duplicates, modernization and architecture proposals | [TurboLens](docs/guide/turbolens.md) |
| Tasks and surveys | Todos linked to cards and data maintenance surveys | [Tasks & Surveys](docs/guide/tasks.md), [Surveys](docs/admin/surveys.md) |
| Notifications | In-app and email notifications, per user and per type | [Notifications](docs/guide/notifications.md) |
| Calculations | Formula engine for calculated fields, with optional nightly recalculation | [Calculations](docs/admin/calculations.md) |
| End of life | Lifecycle tracking against endoflife.date | [EOL](docs/admin/eol.md) |
| Tags | Tag groups with per-type restrictions | [Tags](docs/admin/tags.md) |
| Users and roles | Built-in and custom roles with granular permissions | [Users & Roles](docs/admin/users.md) |
| Authentication | Local accounts, SSO (Entra ID, Google, Okta, generic OIDC) and proxy headers | [Authentication & SSO](docs/admin/sso.md) |
| AI | Description suggestions with local or commercial providers | [AI Features](docs/admin/ai.md) |
| MCP server | AI tools (Claude, Copilot, Cursor) work on your EA data under your permissions | [MCP](docs/admin/mcp.md) |
| ServiceNow | Two-way sync with the ServiceNow CMDB | [ServiceNow](docs/admin/servicenow.md) |
| Web portals | Public, read-only views of cards, the portfolio and processes | [Web Portals](docs/admin/web-portals.md) |
| Audit log | Every MCP and extension write, with rollback | [Audit Log](docs/admin/audit-log.md) |
| Workspace transfer | Move a whole workspace to another instance | [Workspace Transfer](docs/admin/workspace-transfer.md) |
| Platform migration | Import a LeanIX workspace export | [Platform Migration](docs/admin/migration.md) |
| Resources | Every attachment and link in one view | [Resources](docs/admin/resources.md) |
| Settings and languages | Branding, currency, date format, SMTP, UI languages and custom languages | [Settings](docs/admin/settings.md), [Custom Languages](docs/admin/custom-languages.md) |
| REST API | Documented OpenAPI spec | [API Reference](docs/admin/api.md) |

### Internal extensions

Administrators can install signed internal packages from a file. The Store and Community catalogues are disabled by default. See the [extension authoring guide](docs/admin/extension-authoring.md) and [sample project](examples/extensions/local-hello). The backend SDK is 1.23 and the UI SDK is 1.48.

New to Turbo EA? Start with the [beginner's guide](docs/beginners-guide/index.md).

---

## Quick Start

The recommended way to deploy Turbo EA. The bundled `docker-compose.yml` stack starts PostgreSQL, the backend, the frontend, and the public edge nginx, and it can terminate HTTPS directly when you provide certificate files.

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) (v20.10+)
- [Docker Compose](https://docs.docker.com/compose/install/) (v2.0+)

### 1. Create a deployment directory and fetch the compose file

```bash
mkdir turbo-ea && cd turbo-ea
curl -O https://raw.githubusercontent.com/TommasoChi/turbo-ea/main/docker-compose.yml
curl -O https://raw.githubusercontent.com/TommasoChi/turbo-ea/main/.env.example
```

### 2. Create your environment file

```bash
cp .env.example .env
```

Edit `.env` and configure:

```dotenv
# PostgreSQL credentials
POSTGRES_PASSWORD=<choose-a-strong-password>

# JWT signing key — generate one with:
#   python3 -c "import secrets; print(secrets.token_urlsafe(64))"
SECRET_KEY=<your-generated-secret>

# Port the app will be available on over HTTP (default: 8920)
HOST_PORT=8920
```

For direct HTTPS from the bundled docker stack, also set:

> The Turbo EA compose file does **not** include a certbot container. You must provide the certificate and private key yourself, either by placing them in a local `./certs` directory or by pointing `TLS_CERTS_DIR` at a sibling certbot / letsencrypt folder that another process manages.

```dotenv
HOST_PORT=80
TLS_HOST_PORT=443
TURBO_EA_PUBLIC_URL=https://ea.yourdomain.com
ALLOWED_ORIGINS=https://ea.yourdomain.com
TURBO_EA_TLS_ENABLED=true

# If you use a companion certbot repo or sibling letsencrypt folder:
TLS_CERTS_DIR=../certbot/certs
TURBO_EA_TLS_CERT_FILE=cert.pem
TURBO_EA_TLS_KEY_FILE=key.pem
```

### 3. Start the app

```bash
docker compose pull
docker compose up -d
```

This uses the single `docker-compose.yml` stack, which includes PostgreSQL and the public nginx edge. Data is persisted in the `postgres_data` Docker volume.

That's it. Open **http://localhost:8920** in your browser, or `https://your-domain` if you enabled direct TLS. When TLS is enabled, the bundled nginx serves both HTTP and HTTPS and redirects HTTP traffic to HTTPS automatically.

The **first user to register** automatically gets the **admin** role.

The production stack supports optional profiles:

| Profile | Command flag | What it adds |
|---------|-------------|-------------|
| `ai` | `--profile ai` | Bundled Ollama container for AI description suggestions |
| `mcp` | `--profile mcp` | MCP server for AI tool integration (Claude Desktop, Cursor, etc.) |

Example combining everything:

```bash
docker compose --profile ai --profile mcp pull
docker compose --profile ai --profile mcp up -d
```

### Run from pre-built images (GHCR)

Every push to `main` and every `v*.*.*` tag automatically publishes multi-arch (`amd64` + `arm64`) images to the [GitHub Container Registry](https://ghcr.io):

- `ghcr.io/tommasochi/turbo-ea/db`
- `ghcr.io/tommasochi/turbo-ea/backend`
- `ghcr.io/tommasochi/turbo-ea/frontend`
- `ghcr.io/tommasochi/turbo-ea/nginx`
- `ghcr.io/tommasochi/turbo-ea/mcp-server`
- `ghcr.io/tommasochi/turbo-ea/charts/turbo-ea` *(the Helm chart, as an OCI artifact — published on release tags only)*

The root compose file is production-only and pulls published images from GHCR:

```bash
docker compose pull
docker compose up -d
```

Pin a specific version with `TURBO_EA_TAG` (defaults to `latest`):

```bash
TURBO_EA_TAG=<X.Y.Z> docker compose up -d
```

### Kubernetes (Helm)

For EKS, AKS, GKE or any conformant cluster, the published Helm chart installs the same images in one command against a PostgreSQL server you provide (a managed database is the recommended setup):

```bash
helm install turbo-ea oci://ghcr.io/tommasochi/turbo-ea/charts/turbo-ea \
  --version <X.Y.Z> --namespace turbo-ea --create-namespace \
  --set publicUrl=https://ea.example.com \
  --set postgresql.host=postgres.example.internal \
  --set postgresql.password='…' \
  --set secretKey="$(openssl rand -base64 48)"
```

The chart version is the Turbo EA version. Cloud-specific starting points (ALB, App Routing, GCE Ingress, storage classes, managed-database notes) live in [`charts/turbo-ea/examples/`](charts/turbo-ea/examples/), and the full guide — including the AWS, Azure and GCP walkthroughs — is at [docs/admin/kubernetes.md](docs/admin/kubernetes.md).

### Managed container services (no Kubernetes)

Azure Container Apps, Google Cloud Run and AWS ECS Fargate can run the same images as one container group — the edge nginx, frontend, backend and optional MCP server as sidecars sharing `localhost` — against a managed PostgreSQL. Ready-to-edit templates live under [`deploy/`](deploy/) (Bicep, a Cloud Run service manifest, CloudFormation) and the walkthroughs, including what each platform can and cannot do, are at [docs/admin/managed-containers.md](docs/admin/managed-containers.md).

### Terraform

Every deployment above also exists as a Terraform root module under [`deploy/terraform/`](deploy/terraform/): `ecs-fargate`, `azure-container-apps` and `cloud-run` build the same container group as the templates and create the managed PostgreSQL by default (with a bring-your-own switch), and `kubernetes` installs the Helm chart through `helm_release`. Networks are inputs, never created; the release is an explicit `image_tag`. Mock-provider tests, `terraform validate` and `tflint` run in CI. Guide: [Terraform](docs/admin/terraform.md).

### Verifying images

Every published image is signed with [cosign](https://github.com/sigstore/cosign) using GitHub's keyless OIDC flow — no shared signing key, the certificate is bound to the publish workflow identity. Verification before pulling into production is one command, with **cosign 2.6 or newer (or any 3.x)**:

```bash
cosign verify \
  --certificate-identity-regexp 'https://github.com/TommasoChi/turbo-ea/.+' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' \
  ghcr.io/tommasochi/turbo-ea/backend:<version>
```

The same command works for `db`, `frontend`, `nginx`, `mcp-server` and the Helm chart (`ghcr.io/tommasochi/turbo-ea/charts/turbo-ea:<version>`). Releases since 1.37.0 store the signature as a Sigstore bundle, which cosign 2.5 and older cannot see (they report `no signatures found`); every publish verifies its own signature with cosign 2.6 before it goes green. A buildkit-generated SPDX SBOM is attached to each image as an OCI referrer; pull it with `docker buildx imagetools inspect --format '{{ json .SBOM }}' <image>:<tag>`. See [`docs/admin/supply-chain.md`](docs/admin/supply-chain.md) for details.

### Development from source

Set development credentials in this checkout's `.env`. The [development launcher](dev/README.md) assigns a separate project, images, database and loopback ports to each checkout. Use Python 3.9+ and Docker Compose 2.24.4+.

```bash
python dev/compose.py up
```

The repository Makefile wraps that as:

```bash
make up-dev
```

### Use an existing PostgreSQL server

If you already run a managed or shared PostgreSQL instance, you can skip the bundled `db` service and point the backend at your existing server:

1. Create a database and user for Turbo EA:

   ```sql
   CREATE USER turboea WITH PASSWORD 'your-password';
   CREATE DATABASE turboea OWNER turboea;
   ```

2. In `.env`, point `POSTGRES_HOST` at your server (and update credentials):

   ```dotenv
   POSTGRES_HOST=your-postgres-host
   POSTGRES_PORT=5432
   POSTGRES_DB=turboea
   POSTGRES_USER=turboea
   POSTGRES_PASSWORD=your-password
   ```

3. Start everything except the bundled database:

   ```bash
   docker compose up -d backend frontend nginx
   ```

   (Add `mcp-server` / `ollama` to the list, or use `--profile mcp --profile ai`, as needed.)

The backend can reach external hosts via the host's network. If your PostgreSQL is in another container on the same Docker host, attach it to the same network or use `host.docker.internal`.

---

## Local Development (Without Docker)

For active development with hot-reload on both frontend and backend.

### Prerequisites

- Python 3.12+
- Node.js 24+ (LTS)
- PostgreSQL (running and accessible)

### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -e ".[dev]"

# Set environment variables
export POSTGRES_HOST=localhost
export POSTGRES_DB=turboea
export POSTGRES_USER=turboea
export POSTGRES_PASSWORD=your-db-password
export SECRET_KEY=dev-secret-key

uvicorn app.main:app --reload --port 8000
```

The API will be available at `http://localhost:8000`. Swagger docs at `http://localhost:8000/api/docs`.

### Frontend

```bash
cd frontend
npm install

# For local dev, DrawIO is loaded from the public CDN instead of self-hosted
echo 'VITE_DRAWIO_URL=https://embed.diagrams.net' > .env.development

npm run dev
```

The dev server starts at `http://localhost:5173` and proxies `/api` requests to the backend on port 8000.

### Linting & Testing

```bash
# Backend
cd backend
ruff check .          # Lint
ruff format .         # Auto-format
pytest                # Run tests

# Frontend
cd frontend
npm run lint          # ESLint
npm run build         # TypeScript check + production build
```

### Code quality checks

| Tool | Scope | What it checks | Local | CI |
|---|---|---|---|---|
| Ruff | `backend/`, `mcp-server/` | Python errors, security patterns, style, formatting | On commit | Yes |
| mypy | `backend/app/` | Python type consistency | On push | Reported only |
| ESLint | `frontend/` | TypeScript and React errors | On commit | Yes |
| TypeScript | `frontend/src/`, without tests | Frontend type consistency | On commit | Yes |
| Biome | `frontend/` | Accessibility, unused code | On commit | Yes |
| Vulture | `backend/app/`, `mcp-server/turbo_ea_mcp/` | Unused Python code | – | Yes |
| Knip | `frontend/` | Unused files, exports, dependencies | – | Yes |
| CodeQL | Python, TypeScript/JavaScript, GitHub Actions | Security flaws found by following data through the code, such as injection, path traversal and cross-site scripting | – | Pull requests, `main` and weekly |
| SonarQube Cloud | `backend/app/`, `mcp-server/`, `frontend/src/`, `Dockerfile` | Probable bugs, duplicated code, complexity, security | – | `main` only, after the merge |

The local checks need a one-time install: see [Lint checks before a commit and a push](SETUP.md#lint-checks-before-a-commit-and-a-push).

In the tables below, **Error** stops the commit locally and fails the CI job. **Warning** is only reported. **Edit hook** marks a finding shown only when an AI agent edits the file.

| Ruff rule | Meaning | Local | CI |
|---|---|---|---|
| `E`, `W`, `F`, `I`, `N` | Style, code errors, import order, naming | Error | Error |
| `S101` | `assert` in product code | Error | Error |
| `S104` | Listening on all network interfaces | Error | Error |
| `S105`, `S106`, `S107` | Hardcoded passwords | Error | Error |
| `S108`, `S324` | Unsafe temporary paths, weak hashes | Error | Error |
| `S110`, `S112` | Silently ignored exceptions | Error | Error |
| `S314`, `S608` | Unsafe XML parsing, SQL built from strings | Error | Error |
| `S603`, `S607` | Unsafe process launches | Error | Error |
| `B007`, `B018`, `B023` | Unused loop variable, useless expression, loop variable captured by a function | Error | Error |
| `B008` | Function call as a default argument | Error | Error |
| `B010`, `B017` | `setattr` with a fixed name, test expecting any exception | Error | Error |
| `B904`, `B905` | `raise` without its cause, `zip()` without `strict` | Error | Error |
| `RET501` | Needless `return None` | Error | Error |
| `UP007`, `UP017`, `UP018`, `UP031`, `UP034`, `UP035`, `UP037`, `UP041`, `UP042`, `UP045`, `UP046`, `UP047` | Outdated Python syntax | Error | Error |
| `C901` | Function too complex | Warning (edit hook, `backend/` only) | – |
| Other `B`, `S` and `UP` rules | Not enforced yet | Warning (edit hook, `backend/` only) | – |

Tests and historical migrations are exempt from some of these rules. The enforced list and its exemptions live in [`backend/pyproject.toml`](backend/pyproject.toml) and [`mcp-server/pyproject.toml`](mcp-server/pyproject.toml).

| Frontend rule | Meaning | Local | CI |
|---|---|---|---|
| Biome: `useSemanticElements`, `noStaticElementInteractions`, `noSvgWithoutTitle`, `useKeyWithClickEvents`, `useAriaPropsSupportedByRole` | Accessibility: keyboard, roles, SVG titles | Error | Error |
| Biome: `noUnusedImports`, `noUnusedVariables` | Unused code | Error | Error |
| Biome: `noExplicitAny`, `useExhaustiveDependencies` | `any` types, missing hook dependencies | Error (edit hook) | – |
| Biome: `noExcessiveCognitiveComplexity`, `noDangerouslySetInnerHtml` | Complex functions, raw HTML | Warning (edit hook) | – |
| ESLint: recommended rules, `no-restricted-syntax`, `no-restricted-imports` | Code errors, React hooks, UTC dates, icon imports | Error | Error |
| ESLint: `no-explicit-any`, `no-unused-vars`, `no-unused-expressions`, `prefer-const`, `prefer-rest-params`, `only-export-components`, `exhaustive-deps` | Cleanup, missing hook dependencies | Warning | Warning |

#### CodeQL

CodeQL runs only on GitHub: on pull requests, on `main` and once a week. It uses GitHub's default setup with the `extended` query suite, without custom rules.

| Area | What it looks for | Python | TypeScript/JavaScript | GitHub Actions |
|---|---|---|---|---|
| Injection | User input that reaches SQL, commands, code or templates | Yes | Yes | Yes |
| Cross-site scripting | User input rendered as HTML | Yes | Yes | – |
| Files and paths | Access to files outside the intended folder | Yes | Yes | – |
| Requests and redirects | Server requests to user-chosen addresses, unchecked redirects | Yes | Yes | – |
| Sensitive data | Passwords and private data exposed in logs, files or errors | Yes | Yes | Yes |
| Cryptography | Weak algorithms, keys and TLS versions | Yes | Yes | – |
| Cookies and CSRF | Unprotected cookies, missing CSRF protection | Yes | Yes | – |
| XML and deserialization | Files crafted to read data or exhaust the server | Yes | Yes | – |
| Regular expressions | Very slow or easily bypassed patterns | Yes | Yes | – |
| Workflows | Untrusted code, poisoned caches, missing permissions | – | – | Yes |

The `extended` suite also includes less precise checks, which can report more false positives. The most relevant here are:

| Extended check | Python | TypeScript/JavaScript | GitHub Actions |
|---|---|---|---|
| Server requests where user input controls part of the address | Yes | – | – |
| User input written to logs without cleaning | Yes | Yes | – |
| HTTPS requests that skip certificate validation | Yes | – | – |
| `postMessage` handlers that do not check the sender | – | Yes | – |
| Actions not pinned to a fixed version | – | – | Yes |

A new alert with severity error, high or critical fails the `CodeQL` check of the pull request that introduces it. The problem is then fixed before the merge, or dismissed with a reason if it is a false positive. Milder alerts do not fail it. All alerts on `main` are listed under **Security → Code scanning**.

#### SonarQube Cloud

SonarQube Cloud analyses `main` after every merge. It is informational: it does not analyse pull requests and never blocks a merge. Results are on the [project page](https://sonarcloud.io/project/overview?id=TommasoChi_turbo-ea).

| Area | What it measures |
|---|---|
| Reliability | Code that is probably wrong, such as a missing value used as if it were there |
| Security | Unsafe use of user input, a second opinion next to CodeQL |
| Maintainability | Code that is hard to read or change, function complexity |
| Duplication | Blocks of code repeated in several places |

Coverage is not measured here, because CI already checks it. A false positive gets a bare `NOSONAR` on its line and a `Sonar Sxxxx: <reason>` comment above it. In the `Dockerfile`, `# NOSONAR` goes on its own line above the instruction.

---

## Architecture

```
┌───────────────────────────────────────────────────────────┐
│  Browser                                                  │
│  React 19 + MUI 6 + React Router 8 + ECharts + AG Grid    │
│  Vite dev server (port 5173) / Nginx in production        │
└──────────────────────────┬────────────────────────────────┘
                           │  /api/* (proxy)
┌──────────────────────────▼────────────────────────────────┐
│  FastAPI Backend (Python 3.12, uvicorn, port 8000)        │
│  SQLAlchemy 2 (async) + Alembic migrations                │
│  JWT auth (HMAC-SHA256, bcrypt passwords) + RBAC          │
│  SSE event stream for real-time updates                   │
│  Fernet field encryption + signed extension loader        │
└──────────────────────────┬────────────────────────────────┘
                           │
┌──────────────────────────▼────────────────────────────────┐
│  PostgreSQL 18 (asyncpg driver)                           │
└───────────────────────────────────────────────────────────┘
```

**DrawIO** is self-hosted inside the frontend Docker image (cloned at build time from `jgraph/drawio` v32.7.10) and served under `/drawio/` by Nginx.

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `POSTGRES_HOST` | `db` | PostgreSQL hostname |
| `POSTGRES_PORT` | `5432` | PostgreSQL port |
| `POSTGRES_DB` | `turboea` | Database name |
| `POSTGRES_USER` | `turboea` | Database user |
| `POSTGRES_PASSWORD` | *(required)* | Database password |
| `SECRET_KEY` | *(required)* | HMAC key for JWT signing |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` | JWT token lifetime (24h default) |
| `HOST_PORT` | `8920` | Public HTTP port exposed on the host by the bundled edge nginx. Set `80` for direct HTTPS deployments with redirect support. |
| `TLS_HOST_PORT` | `9443` | Public HTTPS port exposed on the host when direct TLS is enabled. Set `443` for standard HTTPS deployments. |
| `ALLOWED_ORIGINS` | `http://localhost:8920` | CORS allowed origins (comma-separated) |
| `TURBO_EA_TLS_ENABLED` | `false` | Enable direct TLS termination in the bundled edge nginx. Turbo EA does not bundle certbot; you must provide certificate files yourself. |
| `TLS_CERTS_DIR` | `./certs` | Host path mounted read-only at `/certs` inside the nginx container. Point this at your own certbot / letsencrypt output directory if another process manages renewal. |
| `TURBO_EA_TLS_CERT_FILE` | `cert.pem` | Certificate filename inside `TLS_CERTS_DIR` |
| `TURBO_EA_TLS_KEY_FILE` | `key.pem` | Private-key filename inside `TLS_CERTS_DIR` |
| `RESET_DB` | `false` | Drop all tables and re-seed on startup |
| `ENVIRONMENT` | `production` | Runtime environment (`development` enables API docs) |
| `SMTP_HOST` | *(empty)* | SMTP server hostname (optional) |
| `SMTP_PORT` | `587` | SMTP server port |
| `SMTP_USER` | *(empty)* | SMTP username |
| `SMTP_PASSWORD` | *(empty)* | SMTP password |
| `SMTP_FROM` | `noreply@turboea.local` | Sender email address |
| `SMTP_TLS` | `true` | Use TLS for SMTP |
| `AI_PROVIDER_URL` | *(empty)* | Ollama-compatible LLM provider URL |
| `AI_MODEL` | *(empty)* | LLM model name (e.g., `gemma3:4b`) |
| `AI_SEARCH_PROVIDER` | `duckduckgo` | Web search provider: `duckduckgo`, `google`, or `searxng` |
| `AI_SEARCH_URL` | *(empty)* | Search provider URL (SearXNG URL or `API_KEY:CX` for Google) |
| `AI_AUTO_CONFIGURE` | `false` | Auto-enable AI on startup if provider is reachable |
| `LANGUAGE_CATALOGUE_URL` | *(empty)* | `index.json` of a community language library listed in Custom Languages; empty switches it off |
| `OLLAMA_MEMORY_LIMIT` | `4G` | Memory limit for bundled Ollama container |
| `MCP_PUBLIC_URL` | `http://localhost:8920/mcp` (docker compose; code default `http://localhost:8001`) | (MCP server) Public URL for OAuth metadata |
| `TURBO_EA_PUBLIC_URL` | `http://localhost:8920` | Public-facing Turbo EA URL (also drives bundled nginx hostname/proto, and is the base of links MCP tools return; unset, the MCP server uses the origin of `MCP_PUBLIC_URL`) |
| `NGINX_BACKEND_UPSTREAM` | `http://backend:8000` | Edge nginx: address of the backend. Override with a fully-qualified Service name on Kubernetes, where nginx's resolver ignores DNS search domains (the Helm chart sets all three) |
| `NGINX_FRONTEND_UPSTREAM` | `http://frontend:8080` | Edge nginx: address of the frontend |
| `NGINX_MCP_UPSTREAM` | `http://mcp-server:8001` | Edge nginx: address of the MCP server |
| `NGINX_HTTP_PORT` | `8080` | Edge nginx: port its HTTP server listens on. Only a sidecar layout where the frontend image already owns 8080 changes it (the managed-container templates use 8920) |

> **API Documentation**: Swagger UI is available at `/api/docs` when running in development mode (`ENVIRONMENT=development`).

---

## Database Management

### Migrations

Alembic migrations run automatically on startup:

- **Fresh database** — Tables are created and stamped at the latest migration.
- **Existing database** — Pending migrations are applied automatically.
- **Reset** — Set `RESET_DB=true` to drop all tables and re-create from scratch.

### Backups

The bundled PostgreSQL container stores data in the `postgres_data` Docker volume.

```bash
# Backup
docker compose exec db \
  pg_dump -U turboea turboea > backup.sql

# Restore
docker compose exec -T db \
  psql -U turboea turboea < backup.sql
```

---

## Deployment Notes

### TLS / HTTPS

The bundled edge nginx can terminate TLS directly (`TURBO_EA_TLS_ENABLED=true` plus certificate files — see Quick Start). On Kubernetes, TLS terminates at the Ingress or cloud load balancer. Otherwise deploy behind a TLS-terminating reverse proxy such as:

- [Caddy](https://caddyserver.com/) (automatic HTTPS)
- [Traefik](https://traefik.io/)
- Nginx with [Let's Encrypt](https://letsencrypt.org/)
- Cloudflare Tunnel

Update `ALLOWED_ORIGINS` to match your domain:

```dotenv
ALLOWED_ORIGINS=https://ea.yourdomain.com
```

### Updating

```bash
docker compose pull
docker compose up -d
```

On Kubernetes: `helm upgrade turbo-ea oci://ghcr.io/tommasochi/turbo-ea/charts/turbo-ea --version <new>`.

Migrations run automatically on startup, so the database schema is updated as needed.

---

## Project Structure

```
turbo-ea/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # All API route handlers
│   │   ├── core/            # JWT, password hashing, permissions, calculation engine
│   │   ├── models/          # SQLAlchemy ORM models
│   │   ├── schemas/         # Pydantic request/response models
│   │   ├── services/        # Business logic, seeding, events, notifications, email
│   │   ├── config.py        # Settings from env vars
│   │   ├── database.py      # Async engine + session factory
│   │   └── main.py          # FastAPI app entrypoint
│   ├── alembic/             # Database migrations
│   ├── tests/
│   ├── pyproject.toml
│   └── Dockerfile
│
├── frontend/
│   ├── src/
│   │   ├── api/             # Fetch wrapper with JWT
│   │   ├── hooks/           # Auth, metamodel, SSE, currency, timeline hooks
│   │   ├── components/      # Shared UI components
│   │   ├── features/
│   │   │   ├── admin/       # Metamodel, users & roles, settings, surveys,
│   │   │   │                # EOL, web portals, integrations, card layout,
│   │   │   │                # calculations, tags, extension store, audit log,
│   │   │   │                # resources, platform migration, workspace transfer
│   │   │   ├── auth/        # Login, SSO callback, password setup
│   │   │   ├── bpm/         # BPMN editor, viewer, process navigator,
│   │   │   │                # assessments, element linker, BPM reports
│   │   │   ├── ppm/         # Portfolio dashboard, initiative detail,
│   │   │   │                # task board, risk matrix, cost tracking, WBS
│   │   │   ├── cards/       # Card detail page
│   │   │   ├── dashboard/   # KPI cards + recent activity
│   │   │   ├── diagrams/    # DrawIO editor, shape system, published diagrams
│   │   │   ├── ea-delivery/ # SoAW + ADR editors, DOCX export
│   │   │   ├── grc/         # Risk Register, compliance scanner, governance
│   │   │   ├── inventory/   # AG Grid table + Excel import/export
│   │   │   ├── reports/     # 11 report types + saved reports + LDV renderer
│   │   │   ├── turbolens/   # AI-powered EA intelligence (vendors, duplicates,
│   │   │   │                # modernization, architecture AI)
│   │   │   ├── capability-catalogue/   # Industry capability catalogue browser
│   │   │   ├── process-catalogue/      # Business process reference set
│   │   │   ├── value-stream-catalogue/ # Value stream reference set
│   │   │   ├── principles-catalogue/   # EA principles reference set
│   │   │   ├── reference-catalogue/    # Shared catalogue shell
│   │   │   ├── surveys/     # Survey response page
│   │   │   ├── todos/       # Todos + surveys combined page
│   │   │   └── web-portals/ # Public portal viewer
│   │   ├── lib/             # Extension host (window.TurboEA.sdk), route permissions
│   │   ├── types/           # TypeScript interfaces
│   │   └── App.tsx          # Routes + MUI theme
│   ├── drawio-config/       # DrawIO customization
│   ├── nginx.conf           # Production reverse proxy config
│   ├── package.json
│   └── Dockerfile           # Multi-stage: node build → drawio clone → nginx
│
├── mcp-server/              # MCP server for AI tool integration
│   ├── turbo_ea_mcp/        # Server implementation (FastMCP + OAuth 2.1)
│   ├── tests/
│   ├── pyproject.toml
│   └── Dockerfile
│
├── Dockerfile               # Multi-target root build (backend, frontend, mcp-server)
├── docker-compose.yml       # Production stack; pulls images from GHCR
├── dev/
│   ├── docker-compose.dev.yml        # Dev-only build file for local source builds
│   └── README.md                     # Explains how dev compose is meant to be used
├── test/
│   ├── docker-compose.test.yml       # Test-only Postgres harness used by scripts/test.sh
│   └── README.md                     # Explains the test compose workflow
├── .env.example             # Template for environment variables
└── CLAUDE.md                # AI assistant context file
```

---

## License

Turbo EA is licensed under the [Functional Source License 1.1 with MIT Future License (FSL-1.1-MIT)](LICENSE).

**What this means in practice:**

- ✅ **Use it freely.** Self-host Turbo EA in your company, for any internal purpose, commercial or not. No fees, no seat limits, no strings.
- ✅ **Modify it.** Fork it, adapt it, build on it for your own use.
- ✅ **Consult with it.** Professional services helping organizations adopt and run Turbo EA are explicitly permitted.
- ✅ **It becomes MIT.** Each release automatically converts to the MIT license two years after publication. The code always returns to fully permissive open source.
- ❌ **Don't resell it.** You may not offer Turbo EA (or a derivative) to third parties as a competing commercial product, or as a hosted/managed service.

Versions up to and including v1.66.x remain under the MIT license.

Third-party components incorporated into Turbo EA keep their own licenses — see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

This repository is a fork of [Turbo EA](https://github.com/vincentmakes/turbo-ea) by Vincent Verdet. Many thanks to Vincent for creating the project and sharing it.
