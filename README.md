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

> **Docker runtime note:** The bundled Docker stack uses custom non-root images for Turbo EA services and defaults to running as uid:gid `1000:1000`, including PostgreSQL, edge nginx, and the MCP server. The optional Ollama container is upstream's own image and runs as upstream ships it, with capabilities dropped and no host port.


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

**Deploy only a published stable [release](https://github.com/TommasoChi/turbo-ea/releases).** Choose an exact `vX.Y.Z` release with a successful [image publication](.github/workflows/docker-publish.yml). Check that its `VERSION` file contains `X.Y.Z`. Use the same release for the deployment files, all Turbo EA images and the Helm chart. Branch builds, commit tags, prereleases, `latest` and moving major/minor tags are excluded.

| Where | Value for that release |
|---|---|
| Git tag and raw file URLs | `vX.Y.Z` |
| Compose `.env` and GHCR image tags | `TURBO_EA_TAG=X.Y.Z` (omit the leading `v`) |
| Helm chart | `--version X.Y.Z` with no image tag overrides |

[Software quality and security](#software-quality-and-security) · [Test thresholds and E2E inventory](#automated-tests-and-minimum-thresholds) · [Environment variables](#environment-variables) · [Upgrades](#updating)

The deployment examples use Bash, Docker with Compose v2 or newer, curl and cosign 2.6 or newer. Use a separate deployment directory. For an existing installation, start with [Updating](#updating). For isolated development, use [Development from source](#development-from-source).

### 1. Download the files for the release

Run this in a fresh Bash session. Enter the published tag when prompted. Keep the same shell for the remaining steps.

```bash
set -euo pipefail
umask 077
read -r -p 'Published release tag (vX.Y.Z): ' release
[[ "$release" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 1
version=${release#v}
base="https://raw.githubusercontent.com/TommasoChi/turbo-ea/$release"
[[ "$(curl -fsSL "$base/VERSION" | tr -d '\r')" == "$version" ]] || exit 1
mkdir turbo-ea-deploy
cd turbo-ea-deploy
curl -fsSLo docker-compose.yml "$base/docker-compose.yml"
curl -fsSLo .env.example "$base/.env.example"
sed '/^TURBO_EA_TAG=/d' .env.example > .env
printf '\nTURBO_EA_TAG=%s\n' "$version" >> .env
```

### 2. Configure the instance

Edit `.env` before starting anything. Replace both example credentials. Generate an independent `POSTGRES_PASSWORD` and a long random `SECRET_KEY` (for example with `python3 -c "import secrets; print(secrets.token_urlsafe(64))"`). Keep these values private and stable across upgrades. Set the public URL and matching origins for your deployment. See [Environment Variables](#environment-variables).

Example for direct HTTPS with an operator-provided certificate and private key in `./certs`:

```dotenv
HOST_PORT=80
TLS_HOST_PORT=443
TURBO_EA_PUBLIC_URL=https://ea.example.com
ALLOWED_ORIGINS=https://ea.example.com
MCP_PUBLIC_URL=https://ea.example.com/mcp
TURBO_EA_TLS_ENABLED=true
TLS_CERTS_DIR=./certs
TURBO_EA_TLS_CERT_FILE=cert.pem
TURBO_EA_TLS_KEY_FILE=key.pem
```

Compose starts PostgreSQL, the backend, frontend and edge nginx. For an [external database](#use-an-existing-postgresql-server), adapt the deployment file before the next step. Set `COMPOSE_PROFILES=mcp` to add just the MCP server. The separate `ai` profile adds Ollama. With no profiles both are off. Keep the same profiles for verification, pull and startup.

### 3. Verify and start the release

Run these checks in the deployment directory. A shell variable can override the value in `.env`. Stop if any Turbo EA image has a different version or the signature check fails.

```bash
unset TURBO_EA_TAG
docker compose config --quiet
images=$(docker compose config --images)
printf '%s\n' "$images"
[[ "$images" == *"ghcr.io/tommasochi/turbo-ea/backend:$version"* ]] || exit 1
while IFS= read -r image; do
  case "$image" in
    ghcr.io/tommasochi/turbo-ea/*)
      [[ "${image##*:}" == "$version" ]] || exit 1
      cosign verify \
        --certificate-identity "https://github.com/TommasoChi/turbo-ea/.github/workflows/docker-publish.yml@refs/tags/$release" \
        --certificate-oidc-issuer https://token.actions.githubusercontent.com "$image"
      ;;
    ollama/ollama:*) ;; # separate third-party image pinned by the release
    *) exit 1 ;;
  esac
done <<< "$images"
docker compose pull
docker compose up -d --no-build
docker compose ps
```

Check service health and open the configured public URL. Restrict access during initial setup. With local registration, the first registered user becomes administrator. The database and application files live in separate volumes (`postgres_data` and `backend_data`).

### Run from pre-built images (GHCR)

The [Docker workflow](.github/workflows/docker-publish.yml) publishes multi-architecture images for `db`, `backend`, `frontend`, `nginx` and `mcp-server` under `ghcr.io/tommasochi/turbo-ea/`. The release procedure above checks the tag and signing workflow on the active services. This is an operator policy. The shipped Compose file still falls back to `latest` if the pin is missing. A successful build on `main` alone does not qualify as a release.

### Kubernetes (Helm)

Set `version` to the same validated release number without the leading `v` as in [step 1](#1-download-the-files-for-the-release). Wait for the matching [Helm publication](.github/workflows/helm-publish.yml). Use an external PostgreSQL instance. Set `publicUrl`, `postgresql.host` and `existingSecret` in your private values file. Remove any component-specific tag and global `image.tag` overrides so the chart selects the release images.

```bash
helm upgrade --install turbo-ea oci://ghcr.io/tommasochi/turbo-ea/charts/turbo-ea \
  --version "$version" --namespace turbo-ea --create-namespace \
  --values values.production.yaml --wait
```

See the [chart examples](charts/turbo-ea/examples/) and [Kubernetes guide](docs/admin/kubernetes.md) for secret keys, ingress and storage.

### Managed container services (no Kubernetes)

Azure Container Apps, Google Cloud Run and AWS ECS Fargate can run the same images as one container group — the edge nginx, frontend, backend and optional MCP server as sidecars sharing `localhost` — against a managed PostgreSQL. Pin the exact release version in Azure `imageTag`, ECS `ImageTag` or every Cloud Run image reference. Ready-to-edit templates live under [`deploy/`](deploy/) (Bicep, a Cloud Run service manifest, CloudFormation) and the walkthroughs, including what each platform can and cannot do, are at [docs/admin/managed-containers.md](docs/admin/managed-containers.md).

### Terraform

Every deployment above also exists as a Terraform root module under [`deploy/terraform/`](deploy/terraform/): `ecs-fargate`, `azure-container-apps` and `cloud-run` build the same container group as the templates and create the managed PostgreSQL by default (with a bring-your-own switch), and `kubernetes` installs the Helm chart through `helm_release`. Networks are inputs, never created; use `chart_version` for Kubernetes and `image_tag` for the other modules, both with the exact release number. Mock-provider tests, `terraform validate` and `tflint` run in CI. Guide: [Terraform](docs/admin/terraform.md).

### Verifying images

[Step 3](#3-verify-and-start-the-release) checks each selected Turbo EA image with cosign against the exact release tag and the Docker publication workflow. For the OCI chart, verify `ghcr.io/tommasochi/turbo-ea/charts/turbo-ea:$version` using the same issuer and the identity ending in `helm-publish.yml@refs/tags/$release`. See [supply chain verification](docs/admin/supply-chain.md) for signing and SBOM details.

### Development from source

Source builds are for isolated development only. Set development credentials in this checkout's `.env`. The [development launcher](dev/README.md) assigns a separate project, images, database and loopback ports to each checkout. Use Python 3.9+ and Docker Compose 2.24.4+.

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

3. In the deployment copy of `docker-compose.yml`, remove the bundled `db` service and the backend's `depends_on.db` entry (remove the empty `depends_on` block too). Setting `POSTGRES_HOST` alone leaves that dependency active. Confirm that PostgreSQL is reachable from the backend, then follow [step 3](#3-verify-and-start-the-release). Use the external database's backup procedure.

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

From the repository root, with the corresponding development dependencies installed, run the checks relevant to the change, one at a time. The backend launcher uses a disposable database. See [SETUP.md](SETUP.md) for Windows and the [test matrix](#automated-tests-and-minimum-thresholds) for CI.

```bash
(cd backend && ruff format --check . && ruff check .)
bash scripts/test.sh tests/services/test_data_quality.py
(cd frontend && npm run lint && npm run lint:biome && npm run build)
(cd frontend && npm run test:run -- src/features/admin/metamodel/DataQualityPanel.test.tsx)
(cd mcp-server && python -m pytest -q tests/test_config.py)
```

## Software Quality and Security

1. [Static analysis, dependencies and Docker images](#static-analysis-sast-and-supply-chain-security)
2. [Automated tests and minimum thresholds](#automated-tests-and-minimum-thresholds)
3. [Dynamic application security testing](#dynamic-application-security-testing-dast)

### Static analysis (SAST) and supply chain security

[CodeQL](#codeql) and [SonarQube Cloud](#sonarqube-cloud) analyse source code. [OpenAPI Spec](#openapi-spec-in-ci) checks that the API reference matches the backend. [Dependency audits and Dependabot](#dependency-checks-and-dependabot) flag vulnerable packages and propose updates. [Trivy and Docker Scout](#docker-image-scanning) inspect the built images. See the [security pipeline](.github/SECURITY_PIPELINE.md) for alert handling and release checks.

#### Code quality checks

| Tool | Scope | Agent edit | Git hook | CI |
|---|---|---|---|---|
| Ruff | Backend and MCP Python | Safe fixes, format and expanded lint | Pre-commit lint and format | Lint and format required |
| Mypy | Backend Python | Warnings on edited files, including tests | Pre-push checks `app/` | `app/` report only |
| Biome | Frontend TypeScript and TSX | Full local rules | Pre-commit runs seven rules | Same seven rules required |
| ESLint | Frontend TypeScript and TSX | – | Pre-commit runs `npm run lint` | Same lint required |
| TypeScript | Frontend `src/` excluding tests | – | Pre-commit runs `tsc --noEmit` for source changes | Type check during build |
| Vulture | Backend and MCP packages | – | – | Checks unused code at 80% confidence |
| Knip | Frontend | – | – | Checks unused files, exports and dependencies |
| Gitleaks | Secrets | – | Scans staged changes | Secret Scan uses the same [allowlist](.gitleaks.toml) |
| CodeQL | Python, JavaScript/TypeScript, GitHub Actions | – | – | Pull requests, `main` and weekly |
| SonarQube Cloud | Backend, MCP, frontend and Dockerfile | – | – | Reports on `main` after merge |

[Install the Git hooks](SETUP.md#lint-checks-before-a-commit-and-a-push) once per clone. The [shared edit hook](scripts/quality/post-edit.cjs) gives Codex and Claude feedback after supported edits. An **Error** in the edit column tells the agent to fix the file. An **Error** at commit or in CI blocks that check. A **Warning** is advisory. A dash means the check does not run at that stage.

#### Python rules

Backend and MCP use the same Ruff selection in [backend/pyproject.toml](backend/pyproject.toml) and [mcp-server/pyproject.toml](mcp-server/pyproject.toml). Each project defines its own exceptions, including test files. The edit hook preserves unused imports for review. The [pre-commit hook](.pre-commit-config.yaml) applies safe fixes and formatting. If it changes a file, inspect and stage the change before retrying the commit.

| Ruff rule | Meaning | Agent edit | Pre-commit | CI |
|---|---|---|---|---|
| `E`, `W`, `F`, `I`, `N` | Style, code errors, import order, naming | Error | Error | Error |
| `S101` | `assert` in product code | Error | Error | Error |
| `S104` | Listening on all network interfaces | Error | Error | Error |
| `S105`, `S106`, `S107` | Hardcoded passwords | Error | Error | Error |
| `S108`, `S324` | Unsafe temporary paths, weak hashes | Error | Error | Error |
| `S110`, `S112` | Silently ignored exceptions | Error | Error | Error |
| `S314`, `S608` | Unsafe XML parsing, SQL built from strings | Error | Error | Error |
| `S603`, `S607` | Unsafe process launches | Error | Error | Error |
| `B007`, `B018`, `B023` | Unused loop variable, useless expression, loop variable captured by a function | Error | Error | Error |
| `B008` | Function call as a default argument | Error | Error | Error |
| `B010`, `B017` | `setattr` with a fixed name, test expecting any exception | Error | Error | Error |
| `B904`, `B905` | `raise` without its cause, `zip()` without `strict` | Error | Error | Error |
| `RET501` | Needless `return None` | Error | Error | Error |
| `UP007`, `UP017`, `UP018`, `UP031`, `UP034`, `UP035`, `UP037`, `UP041`, `UP042`, `UP045`, `UP046`, `UP047` | Outdated Python syntax | Error | Error | Error |
| `PLE2502` | Invisible bidirectional controls. Use explicit escapes such as `\u202e` in Python strings, including test fixtures. | Error | Error | Error |
| `C901` | Function too complex | Warning | – | – |
| Remaining `B`, `S` and `UP` rules | Additional bug, security and modernization checks | Warning | – | – |

#### Frontend rules

[Biome](frontend/biome.json) lints existing files and applies safe fixes and formatting to new files. The [frontend scripts](frontend/package.json) select the seven Biome rules for commits and CI. [ESLint](frontend/eslint.config.js) uses the JavaScript, TypeScript and React Hooks recommended sets with the overrides below.

| Rule | Meaning | Agent edit | Pre-commit | CI |
|---|---|---|---|---|
| Biome `useSemanticElements`, `noStaticElementInteractions`, `noSvgWithoutTitle`, `useKeyWithClickEvents`, `useAriaPropsSupportedByRole` | Accessibility, keyboard support, roles and SVG titles | Error | Error | Error |
| Biome `noUnusedImports`, `noUnusedVariables` | Unused code | Error | Error | Error |
| Biome `noExplicitAny`, `useExhaustiveDependencies` | Explicit `any` and missing hook dependencies | Error | – | – |
| Biome `noExcessiveCognitiveComplexity`, `noDangerouslySetInnerHtml` | Complexity above 10 and raw HTML | Warning | – | – |
| Biome `useArraySortCompare`, `noFloatingPromises` | Missing sort comparator and unhandled promises | Warning | – | – |
| ESLint recommended errors, `no-restricted-syntax`, `no-restricted-imports` | Code and React hook errors, UTC date slicing and icon imports | – | Error | Error |
| ESLint `@typescript-eslint/no-explicit-any`, `@typescript-eslint/no-unused-vars`, `@typescript-eslint/no-unused-expressions`, `prefer-const`, `prefer-rest-params`, `react-refresh/only-export-components`, `react-hooks/exhaustive-deps` | Type safety, unused expressions, preferences, component exports and hook dependencies | – | Warning | Warning |

#### Running the checks

| From the repository root | Checks |
|---|---|
| `make lint` | Runs `lint-backend`, `lint-mcp` and `lint-frontend` with the required lint rules. |
| `make lint-backend` or `make lint-mcp` | Ruff lint and format checks for one Python project. |
| `make typecheck` | Mypy on `backend/app/`, as in the pre-push hook for backend changes. |
| `make python-check FILE=backend/app/services/license_status.py` | Expanded Ruff checks and advisory Mypy for one backend file. |
| `make python-check FILE=mcp-server/tests/test_vulture_gate.py` | Expanded Ruff checks for one MCP file. |
| `make lint-frontend` | ESLint and the seven required Biome rules. |
| `make frontend-check FILE=frontend/src/lib/costValue.ts` | Full local Biome check for one file. |

The single-file commands are read-only. `make python-check` fails on Ruff findings, including those the edit hook labels as warnings. Mypy warnings remain advisory. See the [Python](SETUP.md#while-editing-python) and [frontend](SETUP.md#while-editing-typescript) PowerShell examples for use without Make.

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

#### OpenAPI Spec in CI

The [OpenAPI Spec job](.github/workflows/ci.yml) runs when CI selects backend checks or the [OpenAPI document](docs/api/openapi.json) changes. It [regenerates the document from FastAPI](scripts/dump_openapi.py) and compares it with the committed file.

| Event | If the generated document differs |
|---|---|
| Pull request | The job fails. From the repository root with the backend environment active, run `python scripts/dump_openapi.py` and commit the updated file. |
| Push to `main` | GitHub Actions commits the refreshed document to `main` with `[skip ci]`. |

This job checks for drift. A separate [backend test](backend/tests/services/test_openapi_security.py) compares the authentication documented for each operation with its FastAPI dependencies and known exceptions. It distinguishes a Bearer token or session cookie from optional sign-in, public access and service credentials. [Route checks](backend/tests/services/test_route_auth_guard.py) and [API integration tests](backend/tests/api/) cover authentication and permissions in the application.

For local OpenAPI linting, Spectral uses the OWASP ruleset (CLI 6.17.1, ruleset 2.0.1). Spectral runs separately from CI. See [`.spectral.yaml`](.spectral.yaml) for the documented exclusions and their rationale.

#### Dependency checks and Dependabot

[CI](.github/workflows/ci.yml) runs `pip-audit` on the locked runtime dependencies of both the backend and MCP server. The frontend security job first installs dependencies from the lockfile with `npm ci`, then runs `audit-ci` separately. Any advisory in a frontend production dependency fails the job unless listed in the [npm exceptions](.github/audit-ci.jsonc).

[Dependabot](.github/dependabot.yml) proposes changes through pull requests. Security updates are enabled in the repository settings. The schedule below governs routine version updates.

| Dependency | Frequency | What gets updated |
|---|---|---|
| Python (`uv`) | Weekly | One group each for the backend and MCP lockfiles, excluding major upgrades. |
| Frontend (`npm`) | Security fixes only | Routine version PRs are disabled. Dependabot can still propose fixes for vulnerable packages. |
| Docker base images | Weekly | Grouped updates for the root Dockerfile. Major upgrades are excluded. Python and nginx accept patches only. |
| Docker Compose | Weekly | The pinned optional Ollama image, excluding major upgrades. |
| GitHub Actions | Monthly | One group for action version updates. |

On the first day of each month at 06:00 UTC, a separate [workflow](.github/workflows/dependency-bump.yml) checks Draw.io, AG Grid, bpmn-js, bpmn-js-color-picker and the offline GeoNames place list. It proposes changes in one PR. The npm packages and `geonamescache` stay within their current major versions.

The [GeoNames updater](scripts/update_geonames.py) regenerates the place list when a newer package is available. It keeps the existing Natural Earth boundaries from `world-atlas`. The dashboard still resolves locations offline.

#### Docker image scanning

GitHub lists image vulnerabilities from Trivy and Docker Scout alongside [CodeQL](#codeql) alerts under **Security → Code scanning**. Filter by **Docker Scout** to see HIGH and CRITICAL findings from the weekly scan of `db`, `backend`, `frontend`, `nginx` and `mcp-server`.

| Scanner | When and what | Effect of a finding |
|---|---|---|
| [Trivy at publication](.github/workflows/docker-publish.yml) | Every build checks the signed image digest on Linux AMD64 and ARM64 before tagging. | A fixable CRITICAL vulnerability outside the [allowlist](.github/trivy-allowlist) blocks tagging that image. HIGH findings are advisory. |
| [Trivy on published images](.github/workflows/security-scan-published.yml) | Daily at 06:00 UTC on `:latest`, including HIGH and CRITICAL findings without a fix. | The same fixable CRITICAL threshold fails the daily scan. |
| [Docker Scout](.github/workflows/docker-publish.yml) | Monday at 06:00 UTC, after the scheduled rebuild tags each verified digest. | Reports HIGH and CRITICAL findings without blocking publication. A scanner failure produces a warning. |

Scout skips the scan if either repository secret, `DOCKERHUB_USER` or `DOCKERHUB_PAT`, is missing. See [Scout troubleshooting](.github/SECURITY_PIPELINE.md#docker-scout-did-not-complete).

### Automated tests and minimum thresholds

[CI](.github/workflows/ci.yml) selects jobs by changed paths on pull requests and pushes to `main`. Changes to `.github/workflows/**` or `scripts/ci/**` select all three application areas. On a PR, [cached verdicts](scripts/ci/verdicts.py) can reuse a pass when a job's inputs are unchanged. A skipped job does not represent a new test run.

[Unit and integration](#unit-and-integration-tests) · [End-to-end](#end-to-end-tests) · [Mutation](#mutation-tests)

#### Unit and integration tests

All selected tests must pass. On PRs, **at least 80% of changed lines** must be covered in each measured area. This check is separate from the full-suite thresholds.

| Area | Test scope | Full-suite minimum |
|---|---|---|
| Backend unit | pytest runs `tests/core` and `tests/services`. | No separate unit-only floor. |
| Backend integration | Four PostgreSQL 16 shards run the full pytest suite, including `tests/api`. CI combines their coverage. | [93% overall](backend/pyproject.toml) across unit and integration tests. |
| Frontend unit and component integration | Vitest and Testing Library run in three shards. | [88% lines, 87% statements, 82% branches and 85% functions](frontend/vitest.config.ts). |
| MCP unit and integration | One pytest job covers tools, protocol and API client behaviour. | [88% overall](mcp-server/pyproject.toml) across both kinds of tests. |

Frontend PRs can run [related tests](frontend/scripts/pr-test-scope.mjs) plus source scans. The 80% changed-line check still applies to a subset. Shared setup, locale or configuration changes can require a full run. Selected pushes to `main` run the full suite.

The frontend **race probe** varies timing on PRs to expose missing waits. Failures block the PR. The backend migration rollback check runs separately and is informational.

#### End-to-end tests

[Playwright](frontend/playwright.config.ts) drives Chromium against a seeded test backend with **one worker and zero retries**. All selected cases must pass. When the full Vitest suite runs and E2E passes, the combined Vitest and Chromium report must cover **[88.2% of lines](frontend/package.json)**. Statement, branch and function thresholds use Vitest alone.

| Where | Selection |
|---|---|
| GitHub Actions | The full browser suite runs for changes to `frontend/**`, `scripts/e2e/**`, `Dockerfile`, `.github/workflows/**` or `scripts/ci/**`. Backend-only changes do not select E2E. CI can reuse a PR verdict only when fresh browser coverage is unnecessary. |
| Local worktree | Use the [isolated E2E runner](scripts/e2e/README.md) with synthetic data. Run an affected spec with `bash scripts/e2e/docker-e2e.sh all e2e/approval-requirements.spec.ts`. |
| Local suites | `make e2e` selects the whole suite. The default `make e2e-stack` runs the five PPM specs and the [Mailpit password flow](scripts/e2e/README.md#password-emails). On a running isolated stack, `bash scripts/e2e/docker-e2e.sh test --list` lists cases without executing them. |

##### Browser tests by feature

The browser suite contains **311 Chromium cases in 46 spec files**. Each parameter or theme variant counts once. The inventory excludes two authentication setup cases and the optional legacy case enabled by `E2E_PML_LEGACY_ID`. These counts describe the suite, not a particular CI result.

<details>
<summary>Show the 311 cases by feature and spec file</summary>

| Feature | Cases | [Spec files](frontend/e2e/) without `.spec.ts` |
|---|---:|---|
| Card approval and mandatory roles | 17 | `approval-actions` (11), `approval-requirements` (4), `required-stakeholder-roles` (2) |
| ArchiMate Studio | 27 | `archimate-editor` (11), `archimate-metamodel-shapes` (13), `archimate-sync` (3) |
| Automations | 12 | `automations-notify` (5), `automations-rules` (6), `automations-run` (1) |
| Process modelling | 9 | `bpmn-modeler` (2), `process-revisions` (7) |
| Calculated fields | 8 | `calculations-fill-when-empty` |
| Cost and licensing reports | 5 | `cost-report` (1), `cost-report-refresh` (1), `licensing-report` (3) |
| Dashboards | 12 | `dashboard-sync` |
| Dependency view | 14 | `dependency-view` |
| Draw.io diagrams | 18 | `diagram-archimate` (6), `diagram-draft` (3), `diagram-editor` (5), `diagram-pages` (3), `diagram-versions` (1) |
| Architecture delivery | 4 | `ea-delivery-copy` |
| Extensions | 4 | `extension-store-state` |
| File preview | 28 | `file-preview` |
| Grid tooltips | 10 | `grid-hover-title` |
| Initiative card | 20 | `initiative-card-page` |
| Inventory and workspace transfers | 9 | `inventory-transfer` (6), `workspace-transfer` (3) |
| Login, password emails, viewer access and visibility | 10 | `login` (1), `password-links` (4), `password-mailpit` (1), `viewer-access` (3), `visibility-cones` (1) |
| Metamodel graph | 2 | `metamodel-graph` |
| Navigation | 4 | `navigation-hierarchy` |
| Financials | 11 | `pml-financials` |
| PPM build costs and budget | 33 | `ppm-build-cost` (19), `ppm-plan-budget` (14) |
| PPM planning and portfolio | 27 | `ppm-gantt` (8), `ppm-overview` (16), `ppm-portfolio-dates` (3) |
| PPM risk permissions | 11 | `ppm-risk-access` |
| Print | 3 | `report-print` |
| Shared appearance | 12 | `shared-appearance` |
| Surveys | 1 | `survey-costs-licenses` |

</details>

#### Mutation tests

Mutation testing changes the code and checks whether a test catches the change. The [scoring script](scripts/mutation/gate.py) calculates `killed / (killed + survived)`. An uncovered mutant counts as a survivor. A timed-out job gives no passing verdict.

| Area | Engine | PR minimum on changed lines | Nightly minimum on the full suite |
|---|---|---:|---:|
| Backend | mutmut | 60% | 76% |
| Frontend | StrykerJS | 60% | 59% |
| MCP | mutmut | 60% | 97% |

**Pull requests.** Each affected suite must meet 60% once it has at least 10 scored mutants. Below 10, account for each survivor in the Test Plan. Pending mutants fail the PR check. Changes to `scripts/mutation/**` can select all three suites. A push to `main` does not run the PR mutation jobs.

**Per-file thresholds.** Files listed in [`floors.toml`](scripts/mutation/floors.toml) must also meet their own minimum, even for one scored mutant on a PR. CI compares the unrounded score. For example, 48 out of 49 displays as 98.0% but falls short of a 98% minimum.

**[Nightly runs](.github/workflows/mutation-nightly.yml).** The workflow runs on `main` Sunday through Thursday at 17:13 UTC and supports manual dispatch. The default budget is 280 minutes per shard. Results accumulate until a suite or module is complete, then its threshold applies. A PR changing the nightly workflow itself triggers a 15-minute budget per shard. See the [mutation guide](scripts/mutation/README.md) for reports and local runs.

### Dynamic application security testing (DAST)

The [DAST workflow](.github/workflows/dast-scan.yml) runs **Tuesday at 06:00 UTC** after Monday’s image rebuild. GitHub Actions starts a temporary Compose stack from the published `:latest` images with demo data. A manual run can select another published tag.

| Check | What CI does |
|---|---|
| Anonymous and signed-in access | OWASP ZAP runs two baseline scans against the same stack, first anonymously and then as the demo administrator. |
| Scope | The traditional and AJAX spiders visit pages. Passive rules check headers, cookies, content security policy and information disclosure. Active attacks and fuzzing are outside this workflow. |
| Pass criteria | Both scans must finish with exit code 0. An unaccepted warning or failure, a missing result or a scan error fails the DAST run. Accepted alerts and their reasons are in [`zap-rules.tsv`](.github/zap-rules.tsv). |
| Evidence | The run summary contains both reports. GitHub Actions retains the `zap-anonymous` and `zap-signed-in` artifacts in HTML, JSON and Markdown for 30 days. |

DAST runs independently of the PR checks. The workflow removes its temporary stack after the scan.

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

Use the settings for the release you deploy. The **Compose** tables show the fallback in [docker-compose.yml](docker-compose.yml) when no value is supplied. The [example file](.env.example) sets some values explicitly, including ports 80/443 and URLs on `http://localhost`. Shell exports can take precedence. Check resolved images with `docker compose config --images` and avoid sharing full configuration output, which can include secrets.

**Where to set a variable.** Compose substitutes the names it references. Putting a service-only name in `.env` has no effect unless the service receives it. For example, to disable MCP writes add this to a private `docker-compose.override.yml` alongside the release file, and use both files on every deployment:

```yaml
services:
  mcp-server:
    environment:
      MCP_WRITES_ENABLED: "false"
```

For Helm, use the [chart values](charts/turbo-ea/values.yaml) and the matching `backend.extraEnv`, `mcp.extraEnv` or `nginx.extraEnv` for additional inputs. The chart sets `HOME=/tmp` and `PYTHONDONTWRITEBYTECODE=1` for the Python containers.

[Compose and database](#compose-and-database) · [Edge](#edge-and-tls) · [Authentication](#authentication-and-sessions) · [Email](#email) · [Extensions](#extensions-and-catalogues) · [AI](#ai-and-search) · [MCP](#mcp-server) · [Development and tests](#development-and-tests)

### Compose and database

| Compose variable | Default | Purpose |
|---|---|---|
| `TURBO_EA_TAG` | `latest` | **Replace before deployment** with the exact stable release number, without `v`. |
| `COMPOSE_PROFILES` | empty | Compose profile list. Use `mcp`, `ai`, or `ai,mcp` if needed. |
| `APP_UID`, `APP_GID` | `1000`, `1000` | Runtime user and group of the Turbo EA images. Match volume ownership. |
| `BACKEND_MEMORY_LIMIT`, `FRONTEND_MEMORY_LIMIT` | `2G`, `256M` | Container memory limits. |
| `MCP_MEMORY_LIMIT`, `OLLAMA_MEMORY_LIMIT` | `768M`, `4G` | Optional service memory limits. |
| `ENVIRONMENT` | `production` | Backend mode. Running Python directly defaults to `development` with Swagger at `/api/docs`. |
| `POSTGRES_HOST`, `POSTGRES_PORT` | `db`, `5432` | Database address as seen by the backend. The standalone backend defaults to `localhost`. |
| `POSTGRES_DB`, `POSTGRES_USER` | both `turboea` | Database and login role. |
| `POSTGRES_PASSWORD` | required | Database credential. Changing the environment alone does not rotate a password in an existing volume. |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | `20`, `10` | Persistent and extra database connections per process. Allow for both when sizing PostgreSQL. |
| `DB_POOL_TIMEOUT` | `30` | Seconds to wait for a connection. |
| `RESET_DB` | `false` | Destructive reset. Keep false on any persistent installation. |
| `SEED_DEMO`, `SEED_BPM`, `SEED_PPM` | all `false` | Demo data and BPM/PPM sample content for disposable databases only. |

Backend only: `MUTATION_BATCH_RETENTION_DAYS` (15, minimum 1) controls mutation history retention. `SEED_SECURITY` (false) is a test seed. The bundled database fixes `PGDATA` to `/var/lib/postgresql/data`.

### Edge and TLS

| Compose variable | Default | Purpose |
|---|---|---|
| `HOST_PORT`, `TLS_HOST_PORT` | `8920`, `9443` | Host ports mapped to 8080 and 8443. The example uses 80 and 443. |
| `TURBO_EA_PUBLIC_URL` | `http://localhost:8920` at the edge | Browser-facing origin. MCP can also derive it from its public URL. Pass it separately to the backend for workspace export metadata. |
| `ALLOWED_ORIGINS` | `http://localhost:8920` | Comma-separated backend CORS origins, including scheme and any nonstandard port. |
| `TURBO_EA_EMBED_ALLOWED_ORIGINS` | empty | Additional origins allowed to embed the application. |
| `TURBO_EA_TLS_ENABLED` | `false` | Terminate HTTPS at the bundled edge and redirect HTTP. |
| `TLS_CERTS_DIR` | `./certs` | Host directory mounted read-only at `/certs`. Supply and renew your own certificates. |
| `TURBO_EA_TLS_CERT_FILE`, `TURBO_EA_TLS_KEY_FILE` | `cert.pem`, `key.pem` | Certificate chain and private key filenames in that directory. |
| `NGINX_ENABLE_IPV6` | `false` | Enable IPv6 listeners where supported. |
| `NGINX_RESOLVER` | empty | Override automatic DNS resolver selection. |
| `NGINX_TRUSTED_PROXIES` | empty | Trusted proxy addresses or CIDRs for forwarded client IPs. |
| `TRUST_PROXY_HEADERS` | `true` | Backend trust in forwarded headers behind the edge. Restrict direct backend access. Standalone Python defaults to false. |
| `RATELIMIT_ENABLED` | `true` | Apply IP-based SlowAPI limits to selected backend routes. Helm uses `backend.rateLimitEnabled`. See the [rate limiting guide](docs/admin/rate-limiting.md) and [setup](SETUP.md#backend-rate-limiting). |

| Scenario | Application rate limiting | External rate limiting |
|---|---|---|
| Standalone Docker | Enabled | None |
| Docker with an API gateway | Can be disabled | API gateway |
| Kubernetes with a service mesh | Can be disabled | Istio/Envoy |
| Microservices with both | Can be disabled | API gateway and service mesh |

Clients sharing one IP can share a quota. Per-user limits are currently unavailable.
Set `RATELIMIT_ENABLED=false` only after verifying that external policies cover all
protected routes, including direct calls from the MCP server to the backend.

[Edge image](Dockerfile) inputs for custom topologies: `NGINX_BACKEND_UPSTREAM` (`http://backend:8000`), `NGINX_FRONTEND_UPSTREAM` (`http://frontend:8080`), `NGINX_MCP_UPSTREAM` (`http://mcp-server:8001`), `NGINX_HTTP_PORT` (8080), `NGINX_SERVER_NAME` and `NGINX_FORWARDED_PROTO` (derived from the public URL). Compose supplies `NGINX_TLS_HOST_PORT` from `TLS_HOST_PORT`. The entrypoint generates `NGINX_TLS_CERT_PATH`, `NGINX_TLS_KEY_PATH`, `NGINX_EMBED_FRAME_ANCESTORS`, `NGINX_HTTP_SERVER_BLOCK` and `NGINX_HTTPS_SERVER_BLOCK`. Leave these derived settings to the image.

### Authentication and sessions

| Compose variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | required | Shared secret for backend and MCP. Preserve it securely across upgrades. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` | Access token lifetime in minutes. |
| `MCP_SESSION_IDLE_DAYS`, `MCP_SESSION_MAX_DAYS` | `30`, `180` | Inactivity and absolute session limits. Zero disables only the absolute limit. |
| `TURBO_EA_PROXY_AUTH_ENABLED` | `false` | Accept identity from an explicitly trusted authentication proxy. |
| `TURBO_EA_PROXY_AUTH_MODE` | `azure_easyauth` | Choose Azure Easy Auth or generic `header` mode. |
| `TURBO_EA_PROXY_AUTH_SHARED_SECRET`, `TURBO_EA_PROXY_AUTH_SECRET_HEADER` | empty, `X-Turbo-EA-Proxy-Secret` | Shared proof and its header for a trusted proxy. Required in header mode. |
| `TURBO_EA_PROXY_AUTH_TRUST_PLATFORM_HEADERS` | `false` | Trust platform-provided identity only when the platform guarantees header isolation. |
| `TURBO_EA_PROXY_AUTH_EMAIL_HEADER`, `TURBO_EA_PROXY_AUTH_NAME_HEADER`, `TURBO_EA_PROXY_AUTH_SUBJECT_HEADER` | `X-Forwarded-Email`, `X-Forwarded-User`, `X-Forwarded-Subject` | Email, display name and stable subject in header mode. |
| `TURBO_EA_PROXY_AUTH_VERIFY_ID_TOKEN` | `false` | Require verification of the forwarded ID token. |
| `TURBO_EA_PROXY_AUTH_ISSUER`, `TURBO_EA_PROXY_AUTH_AUDIENCE`, `TURBO_EA_PROXY_AUTH_JWKS_URI` | empty | Expected issuer, audience and signing key endpoint for ID token validation. |
| `TURBO_EA_PROXY_AUTH_ALLOWED_DOMAINS`, `TURBO_EA_PROXY_AUTH_ALLOW_ANY_DOMAIN` | empty, `false` | Comma-separated email domain allowlist and explicit unrestricted-domain opt-in. |
| `TURBO_EA_PROXY_AUTH_BOOTSTRAP_ADMIN_EMAIL` | empty | Designate the first proxy administrator during bootstrap. |
| `TURBO_EA_PROXY_AUTH_ROLE_CLAIM`, `TURBO_EA_PROXY_AUTH_ROLE_HEADER` | `roles`, `X-Forwarded-Groups` | Directory role claim or proxy group header. |
| `TURBO_EA_PROXY_AUTH_ROLE_MAP` | empty | Comma-separated `directory-role:application-role` mappings. |
| `TURBO_EA_PROXY_AUTH_LOGOUT_URL` | empty | Proxy logout target. |

Backend only: `PORTAL_TOKEN_EXPIRE_MINUTES` (480) sets portal token lifetime. `OPS_PUBLIC_KEY` (empty) enables signed control-plane requests when configured. Leave it empty for self-hosting.

### Email

| Compose variable | Default | Purpose |
|---|---|---|
| `SMTP_HOST`, `SMTP_PORT` | empty, `587` | Outbound mail server and port. |
| `SMTP_USER`, `SMTP_PASSWORD` | empty | SMTP login. |
| `SMTP_FROM`, `SMTP_TLS` | `noreply@turboea.local`, `true` | Sender and TLS setting. |

The template also lists the following **backend-only** settings. Supply them to the backend or configure email under Admin → Settings. Saved settings take precedence.

| Backend variable | Default | Purpose |
|---|---|---|
| `EMAIL_METHOD`, `EMAIL_OAUTH_PROVIDER` | `smtp_basic`, `microsoft` | Other transports are `smtp_oauth` and `graph_api`. Google Workspace uses `google` with SMTP OAuth. |
| `EMAIL_OAUTH_TENANT_ID`, `EMAIL_OAUTH_CLIENT_ID`, `EMAIL_OAUTH_CLIENT_SECRET` | empty | Dedicated email application registration. |
| `EMAIL_OAUTH_SCOPE`, `EMAIL_OAUTH_TOKEN_ENDPOINT` | empty | Override provider defaults. |
| `EMAIL_GRAPH_SENDER` | empty | Microsoft Graph mailbox identifier. |
| `EMAIL_SERVICE_ACCOUNT_JSON` | empty | Private Google Workspace service account JSON. |

### Extensions and catalogues

| Variable | Set in | Default and effect |
|---|---|---|
| `EXTENSION_COMMUNITY_URL` | Compose | Empty disables Community. Set the full trusted `index.json` URL to enable browsing, downloads and applicable daily revocation checks independently of the Store. |
| `EXTENSION_LOCAL_PUBLIC_KEYS` | Compose | Empty adds no operator trust. Register only trusted public keys. Use bare keys for local bundles or `publisher=key` entries for approved publishers. Separate entries with commas or whitespace. Recreate the backend after changes. |
| `EXTENSION_IN_APP_PUBLISHER_TRUST` | Compose | `false`. Allow authorised users to trust publishers through Community. Configure the catalogue separately. Keep the sealed file and the original secret for [recovery](docs/admin/operations.md). |
| `EXTENSION_WRITES_ENABLED` | Backend | `true`. Controls extension write operations through the SDK. |
| `EXTENSION_MAX_WRITES_PER_BATCH`, `EXTENSION_MAX_BATCHES_PER_MINUTE` | Backend | `500` writes per batch and `60` batches per minute. |
| `LANGUAGE_CATALOGUE_URL` | Compose | Empty disables the language pack index. Set a full index URL for an approved source. |
| `I18N_EN_DIR` | Backend | Empty uses the built-in lookup for English locale files. |
| `CAPABILITY_CATALOGUE_PYPI_URL` | Backend | Capability catalogue metadata endpoint. Defaults to `https://pypi.org/pypi/turbo-ea-capabilities/json`. |
| `NVD_API_KEY` | Compose | Empty. Forwarded by Compose, currently unused by the application. |

`EXTENSION_STORE_URL` is a fixed empty constant in [backend configuration](backend/app/config.py). A value in `.env` cannot activate the Store. Internal file installation remains available under the [extension trust policy](docs/admin/extensions.md). The signing CLI accepts `TEAX_SIGNING_KEY` separately. `TEAX_PRIVATE_KEY` and `TEAX_PUBLIC_KEY` label the output of key generation. `SIGNING_KEY_FILE` in the [authoring guide](docs/admin/extension-authoring.md) is a shell variable passed to `--key-file`. Keep private signing material out of application containers.

### AI and search

| Compose variable | Default | Purpose |
|---|---|---|
| `AI_PROVIDER_URL`, `AI_MODEL` | empty | AI endpoint and model for initial setup. The bundled Ollama endpoint is `http://ollama:11434`. |
| `AI_AUTO_CONFIGURE` | `false` | Allow initial AI configuration from the environment. |
| `AI_SEARCH_PROVIDER`, `AI_SEARCH_URL` | `duckduckgo`, empty | Read by configuration. The current bootstrap uses DuckDuckGo and an empty URL. Configure search in the application. |
| `OLLAMA_KEEP_ALIVE` | `5m` | Model retention in memory for the optional AI profile. The container stores models at `OLLAMA_MODELS=/models`. |

### MCP server

| Compose variable | Default | Purpose |
|---|---|---|
| `TURBO_EA_URL` | `http://backend:8000` | Internal API base. Standalone MCP defaults to `http://localhost:8000`. |
| `MCP_PORT` | `8001` | Listener. Changing this also requires matching the health check and nginx upstream. |
| `MCP_PUBLIC_URL` | `http://localhost:8920/mcp` | External MCP endpoint for OAuth metadata. Standalone defaults to localhost on the MCP port. |
| `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS` | empty | Additional comma-separated hosts and browser origins beyond the public URLs. |
| `MCP_OAUTH_ALLOWED_REDIRECT_URIS` | empty | Comma-separated exact redirect URIs for clients without dynamic registration. |
| `MCP_LOGO_FETCH_ENABLED`, `MCP_LOGO_FETCH_HOSTS` | `true`, built-in list | Remote logo fetching. An empty list selects the [default hosts](mcp-server/turbo_ea_mcp/config.py). Disable the flag to prevent fetching. |
| `MCP_ALLOW_RELATION_DELETE`, `MCP_ALLOW_EXTENSION_DESTRUCTIVE` | both `false` | Opt into relation deletion or destructive extension operations separately. |
| `MCP_FILE_CONTENT_ENABLED` | `false` | Opt into reading file contents, subject to normal access checks. |
| `MCP_MAX_FILE_CHARS_PER_CALL`, `MCP_MAX_FILE_IMAGE_BYTES` | `50000`, `3145728` | Text character limit and image byte limit. |
| `MCP_MAX_TRANSLATIONS_PER_CALL`, `MCP_MAX_PPM_ROWS_PER_CALL` | `2000`, `200` | Translation and PPM row limits. |

| MCP service only | Default | Purpose |
|---|---|---|
| `MCP_WRITES_ENABLED`, `MCP_REQUIRE_DRYRUN_FIRST` | both `true` | Enable writes and require a preview for applicable operations. |
| `MCP_MAX_CARDS_PER_CALL`, `MCP_MAX_RELATIONS_PER_CALL`, `MCP_MAX_LOGOS_PER_CALL` | `200`, `500`, `50` | Per-call batch limits. |
| `MCP_BATCH_CONFIRMATION_THRESHOLD` | `20` | MCP confirmation threshold. The backend still enforces its own confirmation rules. |
| `TURBO_EA_EMAIL`, `TURBO_EA_USERNAME`, `TURBO_EA_PASSWORD` | empty | Stdio login only. Email takes precedence over the username alias. HTTP clients use OAuth. |

See the [MCP guide](docs/admin/mcp.md) for authentication and write controls.

### Development and tests

These are inputs to local tools or test runners. Keep them out of the deployment environment. Use the launchers to generate isolated targets.

| Tool | Variables |
|---|---|
| [Development](dev/README.md) | `TURBO_EA_DEV_PORT` selects a port in the development range. The launcher owns `TURBO_EA_DEV_TAG`. `VITE_DRAWIO_URL` (default `/drawio/index.html`) selects the editor and viewer at build time. `VITE_DRAWIO_EMBED_URL` (default `/drawio-embed/index.html`) selects the public viewer. |
| Backend tests | `TEST_DB_PORT` is assigned by [scripts/test.sh](scripts/test.sh). `TEST_DB_REQUIRED=1` fails if the test database is unavailable. `TEST_POSTGRES_DB` selects the test database. |
| [Browser tests](scripts/e2e/README.md) | `E2E_HOST_PORT`, `E2E_TLS_PORT` select port preferences. The runner manages `E2E_PROJECT`, `E2E_BASE_URL`, `E2E_PML_DISPOSABLE` and `E2E_IMAGE_PREFIX`. Keep the destination checks enabled. `E2E_PW_IMAGE` and `E2E_CHROMIUM_PATH` choose the runtime. `E2E_COVERAGE` enables coverage and `E2E_PML_LEGACY_ID` selects the optional legacy fixture. |
| [Manual and screenshots](scripts/docs/docker-docs.sh) | `DOCS_HOST_PORT`, `DOCS_TLS_PORT`, `DOCS_PY_IMAGE`, `DOCS_NODE_IMAGE` control the sandbox. The launcher owns `DOCS_ORIGIN`, `BASE_URL` and `TURBOEA_DOCS_FIXTURE_ORIGIN`. Leave these unset. `SCREENSHOT_EMAIL` and `SCREENSHOT_PASSWORD` override synthetic login credentials. |
| [Mutation tooling](scripts/mutation/README.md) | `MUTATION_PY_IMAGE`, `MUTATION_PG_IMAGE` select the Python and PostgreSQL images. The runners manage `MUTATION_SANDBOX`, `MUTMUT_VMEM_KB` and `MUTANT_UNDER_TEST`. |

> **API Documentation**: Swagger UI is available at `/api/docs` when running in development mode (`ENVIRONMENT=development`).

---

## Database Management

### Migrations

Alembic migrations run automatically on startup:

- **Fresh database** — Tables are created and stamped at the latest migration.
- **Existing database** — Pending migrations are applied automatically.
- **Persistent deployments** — keep `RESET_DB=false`. Reserve resets and demo seeding for disposable test instances.

### Backups

Back up the database and application files before every upgrade. For a bundled database, run from the deployment directory:

```bash
set -euo pipefail
umask 077
backup="turbo-ea-$(date -u +%Y%m%dT%H%M%SZ).dump"
docker compose exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$backup"
docker compose exec -T db pg_restore --list < "$backup" > /dev/null
```

This checks that the archive directory is readable. Validate a restore in a separate database. Include the `backend_data` volume in the same backup window and store the backups securely off-host. See [Operations](docs/admin/operations.md) for recovery.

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

1. Read the target [release notes](https://github.com/TommasoChi/turbo-ea/releases). Record the running tag, Compose files, enabled profiles and private configuration. Back up PostgreSQL and `backend_data` together. **Stop if the backup cannot be verified.**
2. Follow [step 1](#1-download-the-files-for-the-release) in a separate staging directory to validate the new tag and fetch the matching files. Keep `release` and `version` in the same shell. Compare the new template with the current configuration. Preserve credentials, the database target, persistent volumes, profiles and local overrides.
3. Return to the original deployment directory and install the reviewed Compose file there. In the existing `.env`, change `TURBO_EA_TAG` to the new exact `X.Y.Z`. Keep the existing Compose project name. Repeat [step 3](#3-verify-and-start-the-release) to verify signatures, pull and start that release. Check service health, startup logs, sign-in and the installed version.
4. For Kubernetes, use the [Helm command](#kubernetes-helm) with the matching chart release and reviewed values instead. For rollback after a migration, restore the matching pre-upgrade data and configuration before starting the previous release. Never reset the database or remove volumes to upgrade.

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
