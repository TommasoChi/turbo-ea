# Set up Turbo EA on Windows

Use this guide to prepare a Windows checkout for Claude Code or Codex. Claude Code works in
`claude-work` and Codex works in `chatgpt-work`. Use the tools, sessions and credentials of
the host that owns the checkout. Install tools in user space. Docker Desktop's per-user
installation needs WSL 2 already enabled on the machine.

1. [System prerequisites](#1-system-prerequisites)
2. [Clone the repository](#2-clone-the-repository)
3. [Node and frontend](#3-node-and-frontend)
4. [Python and backend](#4-python-and-backend)
5. [User-level Claude Code plugins and skills](#5-user-level-claude-code-plugins-and-skills)
6. [Project skills, agents and review workflow](#6-project-level-claude-code-skills)
7. [Graphify and Trail](#7-tools)
8. [Final verification](#8-final-verification)

```mermaid
flowchart TD
    tools["Install Windows tools and Claude Code or Codex"] --> clone["Clone Turbo EA"]
    clone --> deps["Install frontend dependencies and create the backend venv"]
    deps --> setup["Restore skills and set up Graphify and project-local Trail"]
    setup --> hooks["Review project hooks and open a fresh session"]
    hooks --> verify["Verify the checkout, agents and local checks"]
```

---

## 1. System prerequisites

| Program | Version verified on the reference checkout | Installation |
|---|---|---|
| Git for Windows | 2.54.0 | `%LOCALAPPDATA%\Programs\Git` |
| GitHub CLI (`gh`) | 2.97.0 | `%LOCALAPPDATA%\GitHub CLI\bin` |
| GNU Make | 4.4.1 | `%LOCALAPPDATA%\Programs\GNU-Make\4.4.1\bin` |
| Docker CLI and Compose | 29.9.2 and 5.6.1 | Docker Desktop in per-user mode with WSL 2 |
| Claude Code | 2.1.328 | Native Windows install |
| Codex CLI | 0.145.0 | Codex CLI or the Windows app for local chats |

Use the user installation options for [Git for Windows](https://git-scm.com/install/windows)
and the [GitHub CLI](https://cli.github.com/). Start a new terminal after
installing or changing the user PATH.

### Claude Code and Codex

Follow the [Claude Code Windows setup](https://code.claude.com/docs/en/setup#install-on-native-windows)
or use the [Codex Windows app](https://learn.chatgpt.com/docs/windows/windows-app). The
[Codex CLI](https://learn.chatgpt.com/docs/codex/cli) also provides the `/hooks` review menu.
Sign in to the host you use. For command-line installations, verify it in a new terminal.

```powershell
claude --version
claude auth status
codex --version
codex login status
```

### Git Bash for Claude Code

Claude Code's Bash tool uses `bin\bash.exe` from Git for Windows. Find it from the active Git
installation before setting the user variable.

```powershell
$gitRoot = Split-Path -Parent (Split-Path -Parent (Get-Command git.exe -ErrorAction Stop).Source)
$gitBash = Join-Path $gitRoot 'bin\bash.exe'
if (!(Test-Path -LiteralPath $gitBash -PathType Leaf)) { throw 'Find bin\bash.exe in your Git for Windows installation.' }
[Environment]::SetEnvironmentVariable('CLAUDE_CODE_GIT_BASH_PATH', $gitBash, 'User')
```

Restart Claude Code to pick up the user variable.

### `gh` and the PATH

`gh` lives in the **user** `PATH`, not the system one. Check:

```powershell
[Environment]::GetEnvironmentVariable("Path", "User") -split ";" | Select-String "GitHub CLI"
gh --version
gh auth status
```

If `gh` is installed but missing from PATH, add the folder containing `gh.exe` to the user
PATH. The reference machine uses the following folder.

```powershell
$ghBin = Join-Path $env:LOCALAPPDATA 'GitHub CLI\bin'
if (!(Test-Path -LiteralPath (Join-Path $ghBin 'gh.exe') -PathType Leaf)) { throw 'Use the actual folder containing gh.exe.' }
$p = [Environment]::GetEnvironmentVariable("Path", "User")
if (($p -split ';') -notcontains $ghBin) {
    [Environment]::SetEnvironmentVariable('Path', (@($p, $ghBin) -join ';'), 'User')
}
```

Open a new terminal and run `gh auth login` with access to `TommasoChi/turbo-ea`.

### GNU Make

Install the portable Windows build for your user. The archive is the ezwinports build listed in the
[Scoop manifest](https://github.com/ScoopInstaller/Main/blob/master/bucket/make.json).

```powershell
$makeArchive = Join-Path $env:TEMP 'make-4.4.1-without-guile-w32-bin.zip'
$makeDir = Join-Path $env:LOCALAPPDATA 'Programs\GNU-Make\4.4.1'
$makeUrl = 'https://downloads.sourceforge.net/project/ezwinports/make-4.4.1-without-guile-w32-bin.zip'
$expectedMakeHash = 'FB66A02B530F7466F6222CE53C0B602C5288E601547A034E4156A512DD895EE7'
if (Test-Path -LiteralPath $makeDir) { throw "Make is already present at $makeDir" }

curl.exe --fail --location --output $makeArchive $makeUrl
if ($LASTEXITCODE -ne 0) { throw 'GNU Make download failed.' }
if ((Get-FileHash -LiteralPath $makeArchive -Algorithm SHA256).Hash -ne $expectedMakeHash) {
    throw 'The GNU Make archive checksum does not match.'
}
Expand-Archive -LiteralPath $makeArchive -DestinationPath $makeDir
```

Open **Edit environment variables for your account** and add
`%LOCALAPPDATA%\Programs\GNU-Make\4.4.1\bin` to the user `Path`. Open a new PowerShell
and run `make --version`. Restart Claude Code or Codex if it still has the old `PATH`.

### Docker

With WSL 2 already enabled, download the latest stable
[Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/).
In the installer choose the per-user mode and use WSL 2 as the backend. Start Docker Desktop before running the checks.

Docker is needed for `./scripts/test.sh` (it starts a throwaway Postgres), for building the
`turboea-fork-*:local` images and for `scripts/docs/docker-docs.sh`. After installing, check:

```powershell
docker --version
docker compose version
docker info --format '{{.ServerVersion}}'
```

---

## 2. Clone the repository

From the workspace folder, create a clone and enter its root.

```powershell
New-Item -ItemType Directory -Path software -Force | Out-Null
git clone https://github.com/TommasoChi/turbo-ea.git software\turbo-ea
Set-Location software\turbo-ea
git status --short --branch
```

The clone configures the fork as `origin`. If you maintain the upstream sync, add the upstream
remote once with `git remote add upstream https://github.com/vincentmakes/turbo-ea.git`.

The commands in the rest of this guide start from the repository root unless they specify
another directory. Open Claude Code or Codex on this directory after installing the local
dependencies and reviewing the project hooks.

### Folders outside the repository

Keep the owner's protected local instance in `../turbo-ea-conf` and the isolated VAPT stack in
`../turbo-ea-vapt`. Their environment files, Compose configuration, backups and reports stay
in those sibling directories. The scripted Pytest database is a separate temporary Compose
project per checkout, named `turboea-test-<id>` with its own port, so two checkouts can run tests
at the same time.

### Protected local releases

Run only the operation explicitly requested for the owner's instance, from the main checkout.
For a database backup alone, use the following command. It stops after verifying the archive
and leaves all containers running as they were.

```powershell
python scripts/release-local.py --backup-only
```

For a build or deployment, verify `VERSION` first. The script requires a clean `main`
checkout with no untracked files. Keep the same commit and working tree throughout the release.

| Requested operation | Command |
|---|---|
| Back up, verify and build the five local images | `python scripts/release-local.py --build-only` |
| Back up, verify, build and deploy | `python scripts/release-local.py` |

Each run requires a running database and creates a fresh backup. A previous manual backup
never replaces the pre-build check. All three commands use the private sibling directory
`../turbo-ea-conf/` with its `.env` (one literal `COMPOSE_PROJECT_NAME`),
`docker-compose.yml` and `docker-compose.override.yml`.
The script checks the local Docker context, project, database and persistent volume before
writing a PostgreSQL custom archive under `../turbo-ea-conf/backups/`. Its name includes
the checkout version, UTC timestamp and a unique suffix. Existing archives are retained.
The script reads the entire dump with `pg_restore` without connecting to a destination database.
A failed check stops the release. Preserve the archive if a build or health check fails.

This is a database backup. Keep the private configuration, certificates and application files
in `backend_data` backed up separately. A verified archive still needs periodic restore testing
on a separate recovery instance. Never reset the protected database or remove its volumes.
Use `make backup` or `python dev/compose.py backup` only for this checkout's development
database. Neither command replaces the verified backup required for a protected release.
Test and documentation builds stay isolated.

---

## 3. Node and frontend

On the reference machine, **nvm-windows** manages Node under `%LOCALAPPDATA%\Programs\nvm`
and `%LOCALAPPDATA%\Programs\Nodejs`. If you need a portable install, extract the Windows ZIP
from [Node.js Downloads](https://nodejs.org/en/download) under your user directory and put the
folder containing `node.exe` on your user PATH.

| What | Verified version |
|---|---|
| Node | 26.13.1 |
| npm | 12.2.3 |

Use npm 11 or newer for this setup. The versions above describe the reference machine.

```powershell
node --version
npm --version
```

### User-level globals

No global (`-g`) package is needed for Turbo EA. To list the ones present: `npm ls -g --depth=0`.

### Frontend dependencies

From the repository root, install the frontend from its lockfile. `npm ci` recreates
`frontend/node_modules` and installs the pinned local Biome along with the other development
dependencies. In a linked worktree, follow
[the link instructions](#lint-checks-before-a-commit-and-a-push) instead. The root Trail installation is a separate [step](#local-install-with-telemetry-turned-off).

```powershell
Push-Location frontend
npm ci
Pop-Location
```

Use the [final verification](#8-final-verification) after installing. Reserve the full suite
for the [pre-PR workflow](#local-workflow-from-change-to-pr-and-release).
`npm run dev` starts Vite on `localhost:5173` and proxies `/api` to the backend on port 8000.

### Frontend checks during development

```mermaid
flowchart TD
    edit["Create or edit a .ts or .tsx file"] --> hook{"Did the post-edit hook run?"}
    hook -->|Yes| automatic["Run Biome lint on existing files<br/>Format and safely fix new files"]
    hook -->|No| manual["Run the Biome check using the PowerShell example below"]
    automatic --> review["Resolve findings and review the diff"]
    manual --> review
    review --> eslint["Before handoff, frontend-dev runs ESLint on touched files"]
    eslint --> types["Run the project type check once with tsc"]
    types --> tests["Run targeted Vitest once<br/>--reporter=agent"]
```

#### While editing TypeScript

The shared post-edit hook runs Biome after Claude Code's `Edit` and `Write` and Codex's `apply_patch`.
It runs read-only lint on existing `.ts` and `.tsx` files. On new files absent from `HEAD`, Biome
can format, organize imports and apply safe fixes. It uses read-only lint for patch renames and
when Git cannot confirm that a file is new.
The formatter aims for lines of about 100 columns. This setting does not affect lint-only runs.
A clean result produces no Biome feedback. On both new and edited files the agent sees one line
per remaining error or warning. Warnings are prefixed with `Warning:` and appear even when Biome
exits successfully. `useArraySortCompare` warns locally when an array sort omits its comparator.
`noFloatingPromises` warns locally about unhandled promises.
A warning alone does not fail CI. The CI command `npm run lint:biome` checks
the five selected accessibility rules and the unused imports and variables rules on `src`, `e2e`,
`scripts` and the root config files. The hook and the manual check honor existing ESLint waivers for the matching
`no-explicit-any` location. An `any` outside those waivers still produces an error.
See [project hook approval](#review-project-hooks).

For a file created or modified outside the hook, run this read-only check from the repository root.

```powershell
node scripts/quality/frontend-check.cjs frontend/src/lib/costValue.ts
```

#### Before handing off frontend work

The [frontend-dev agent](.claude/agents/frontend-dev.md) runs ESLint on the touched files, checks
the project types once, then runs the relevant Vitest files together once with the compact
`agent` reporter. Use paths relative to `frontend/` for these commands.

```powershell
Push-Location frontend
npx eslint -- src/lib/costValue.ts src/lib/costValue.test.ts
npx tsc --noEmit --pretty false -p .
npx vitest run --reporter=agent src/lib/costValue.test.ts
Pop-Location
```

When the test files are unknown, use `npx vitest related --run --reporter=agent <changed source paths>`
and report an empty selection.

---

## 4. Python and backend

The backend requires Python **3.12 or newer**. Use **Python 3.12** for the development venv,
matching the backend test jobs. The reference machine uses **uv 0.14.0**.

### uv and Python

```powershell
winget install --id astral-sh.uv --scope user
uv python install 3.12
uv python find 3.12
```

If WinGet is unavailable, use the [uv installation guide](https://docs.astral.sh/uv/getting-started/installation/)
and put `uv` on your user PATH. Install Turbo EA's Python dependencies inside the checkout's venv.

### Project: the backend venv

From the repository root, create the venv if it is missing and install the development dependencies.
Use a venv created in this checkout. If a Windows checkout moves or you create a linked worktree,
create its own venv so its launchers point at the correct absolute path.

```powershell
Push-Location backend
if (!(Test-Path -LiteralPath 'venv\Scripts\python.exe')) {
    uv venv --python 3.12 --seed venv
}
uv pip install --python .\venv\Scripts\python.exe -e '.[dev]'
.\venv\Scripts\python.exe --version
Pop-Location
```

The development dependencies are in `backend/pyproject.toml`, section `[project.optional-dependencies] dev`:
`pytest` (below 9.2), `pytest-asyncio`, `pytest-cov`, `pytest-xdist`, `mutmut` (pinned version), `httpx`,
`ruff` (pinned version), `vulture` (pinned version), `pip-audit`, `mypy`. `mutmut`, `ruff`
and `vulture` are pinned on purpose: do not upgrade them on your own.

After changing a dependency in `backend/pyproject.toml` or `mcp-server/pyproject.toml`, run
`./scripts/lock-deps.sh` (or `make lock-deps`) and commit the two `uv.lock` files: the images install
from them, and CI fails when they disagree.

CI installs these dependencies fresh on every run, so a venv left alone falls behind it, and
`python -m mypy app/` then reports errors CI does not see. Before running mypy, bring the venv level
with CI (the pinned `mutmut` and `vulture` stay where they are):

```powershell
Push-Location backend
.\venv\Scripts\python.exe -m pip install -e '.[dev]' --upgrade --upgrade-strategy eager
.\venv\Scripts\python.exe -m mypy app/
Pop-Location
```

A plain `--upgrade` keeps every dependency that already satisfies its requirement, so it changes nothing.

### Run the local development stack

Use the [local source build](README.md#development-from-source) to try a change in the browser.
From the project root, create `.env` from [.env.example](.env.example) if it is missing.

```powershell
if (!(Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
```

Set development credentials in this checkout's `.env`. Each checkout has a separate project,
images and volumes. Use Python 3.9+ and Docker Compose 2.24.4+ and open the localhost URL
printed by the launcher. See [Dev Compose](dev/README.md) for profiles and port selection.

```powershell
python dev/compose.py up
python dev/compose.py ps
python dev/compose.py backup
python dev/compose.py down
```

The backup goes to this checkout's `backups/` folder. Stopping the stack retains its volumes.
Keep the protected release, test and documentation stacks separate.

### Backend rate limiting

The backend reads `RATELIMIT_ENABLED` at startup. With the default `true`, routes with
SlowAPI limits return HTTP 429 when a client exceeds its quota. Before switching it off,
verify that the gateway or service mesh enforces equivalent limits for every caller.
The MCP server normally calls the backend directly, bypassing the edge gateway.

| Deployment | Keep backend limits (default) | Delegate to an external layer |
|---|---|---|
| Docker Compose, in the checkout's `.env` | `RATELIMIT_ENABLED=true` | `RATELIMIT_ENABLED=false` |
| Helm, in the values file under `backend` | `rateLimitEnabled: true` | `rateLimitEnabled: false` |

For local development, run `python dev/compose.py up` again to recreate the backend
with the updated environment. For Helm, apply the changed values on upgrade.
Use a boolean in Helm and remove any duplicate `RATELIMIT_ENABLED` entry from
`backend.extraEnv`. Restore `true` to re-enable the built-in limits.

This switch leaves failed-login account lockouts and extension write-batch limits
in place. It does not configure the gateway or change the published OpenAPI contract.

### Mailpit for local development (optional)

Use Mailpit to read invitations and password resets sent to synthetic accounts. These steps
are for one disposable development backend. Keep the protected instance and automated tests
on their own networks. If `mailpit_default` or port 8025 is already in use by another stack,
stop here. Never connect a second stack to that mailbox.

1. With the development stack running, identify its backend from the worktree root in PowerShell.

   ```powershell
   python dev/compose.py project
   python dev/compose.py ps
   docker ps -a --filter "label=com.docker.compose.service=backend" --format "{{.Names}}"
   ```

   The last command lists backends across all projects. Use only the running backend shown
   by `python dev/compose.py ps` for this checkout's `turboea-dev-<hash>` project.

2. Create a separate `mailpit` folder outside the repository. Save this as its `docker-compose.yml`.
   Only the web inbox is published on loopback. SMTP stays inside Docker.

   ```yaml
   name: mailpit
   services:
     mailpit:
       image: axllent/mailpit@sha256:1f1a10999bb1ff72519f4d2693b1e08d878dd90f3beeb6abb5ecf1889f960721
       ports:
         - "127.0.0.1:8025:8025"
       environment:
         MP_DISABLE_VERSION_CHECK: "true"
   ```

3. From the `mailpit` folder, start the container and its network. Replace `<backend-name>`
   with the exact name verified in step 1. Repeat the connection if the backend is recreated.

   ```powershell
   docker compose up -d
   docker network connect mailpit_default <backend-name>
   ```

4. In [Admin → Settings → General → Email](docs/admin/settings.md#email), choose
   **SMTP (username & password)**. Set **SMTP Host** to `mailpit`, **SMTP Port** to `1025`,
   **Use TLS** to off and **From Address** to `noreply@example.com`. Leave both credentials
   empty. Set **App Base URL** to the development URL printed by `python dev/compose.py up`.
   Save, send a test message and open [http://localhost:8025/](http://localhost:8025/).

To remove the temporary inbox and its messages, run these commands from the `mailpit` folder:

```powershell
docker network disconnect mailpit_default <backend-name>
docker compose down
```

**Automated tests** use a separate Mailpit per worktree. The
[E2E runner](scripts/e2e/README.md#password-emails) starts it, reads the emails and removes
the stack automatically. Run this from the worktree root in Git Bash:

```bash
bash scripts/e2e/docker-e2e.sh all e2e/password-mailpit.spec.ts
```

### Check

```mermaid
flowchart TD
    edit["Create or edit a Python file"] --> hook{"Did the post-edit hook run?"}
    hook -->|Yes| automatic["Claude or Codex runs Ruff<br/>Then Mypy for backend files only"]
    hook -->|No| manual["Run the single-file check below"]
    automatic --> review["Resolve findings and review the diff"]
    manual --> review
    review --> tests["Run targeted Pytest in the affected project"]
```

#### While editing Python

The shared Ruff hook runs after Claude Code's `Edit` and `Write` and Codex's `apply_patch`.
It applies safe fixes from the standard rule set, formats the affected Python files under
`backend/` and `mcp-server/`, then checks each whole file with the standard rules plus `B`, `S`, `C901` and `UP`.
The hook reports `F401` without removing the unused import, which an in-progress edit may still need.
`backend/pyproject.toml` exempts Pytest files under `backend/tests/` from `S101`. A clean edit produces no
Ruff feedback. Each remaining finding appears once. `Error:` means the file also fails that
check under the corresponding project’s `pyproject.toml` (for example, `F401` or `PLE2502`).
`Warning:` identifies a finding from the expanded local check (for example, `S102` in
application code). Promoting a rule in the CI configuration changes its hook label automatically.

After Ruff, both the hook and the manual command run Mypy on the selected backend Python
files, including tests. They use Python from `backend/venv`, `backend/.venv` or `PATH`, in that order.
Mypy checks imported types silently and reports local findings as `Warning: Mypy:` without
changing the Ruff exit code. Keep the full `python -m mypy app/` check before handoff.

See [project hook approval](#review-project-hooks).

For a Python file created or modified outside the hook, run this read-only check from the repository
root with that file's path. The hook and the PowerShell examples look for Ruff in the selected
project’s `venv`, then `.venv`, then on `PATH`. Mypy runs only for backend files.

```powershell
node scripts/quality/python-check.cjs backend/app/services/license_status.py
node scripts/quality/python-check.cjs mcp-server/tests/test_vulture_gate.py
```

#### Before handing off backend work

The [backend-dev agent](.claude/agents/backend-dev.md) runs the relevant Pytest files together once
from the repository root in Git Bash. Pass paths relative to `backend/`.

```bash
./scripts/test.sh tests/services/test_license_status.py
```

The runner provisions Postgres in a temporary Compose project of its own for each checkout
(`turboea-test-<id>`, on a port between 5440 and 5539, both derived from the checkout's path; set
`TEST_DB_PORT` to choose the port). Check the number of
collected tests, especially when passing a path. For the runner's built-in unit-only selection, use
`./scripts/test.sh --unit`. On its first run in a checkout the runner creates `backend/venv` and
installs the dev dependencies itself, in Git Bash too.

The backend Ruff check uses the rules in `backend/pyproject.toml`. Run it from `backend/` before
committing.

```powershell
.\venv\Scripts\ruff.exe format .
.\venv\Scripts\ruff.exe check .
```

For intentional bulk lint fixes, run these commands from `backend/` with the backend venv active,
then review the changes with `git diff -- .`.

```powershell
ruff check --fix .
ruff format .
```

---

## 5. User-level Claude Code plugins and skills

Plugins are installed once per user and apply to every project. They live in
`%USERPROFILE%\.claude\plugins`; the list of enabled ones is in `%USERPROFILE%\.claude\settings.json`
under `enabledPlugins`.

### caveman

Makes Claude answer briefly ("caveman" mode). Version 4.1.0.
GitHub: <https://github.com/JuliusBrussee/caveman> (marketplace `caveman`).
From the terminal:

```powershell
claude plugin marketplace add JuliusBrussee/caveman
claude plugin install caveman@caveman
```

Or inside Claude Code:

```text
/plugin marketplace add JuliusBrussee/caveman
/plugin install caveman@caveman
```

Check: `"caveman@caveman": true` must appear in `settings.json`, and the folder
`%USERPROFILE%\.claude\plugins\cache\caveman\caveman\<version>` must exist.

To switch it off in a chat: type `normal mode` (or `stop caveman`). To switch it off completely: set
`false` on its line in `enabledPlugins`.

The npm package `@juliusbrussee/caveman-code` is a different program (a terminal agent with its own
API keys) and must **not** be installed: the plugin does not depend on it.

### superpowers

The project's working method: brainstorming, plans, task-by-task execution, TDD, review. Version 7.0.2.
GitHub: <https://github.com/obra/superpowers> (author Jesse Vincent). Installed from the
`claude-plugins-official` marketplace: <https://github.com/anthropics/claude-plugins-official>.

```powershell
claude plugin install superpowers@claude-plugins-official
```

Check: `"superpowers@claude-plugins-official": true` in `enabledPlugins`.

### claude-md-management

A skill to audit and improve `CLAUDE.md` files. Version 1.0.0.
GitHub: <https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-md-management>
(marketplace `claude-plugins-official`, author Anthropic).

```powershell
claude plugin install claude-md-management@claude-plugins-official
```

Check: `"claude-md-management@claude-plugins-official": true` in `enabledPlugins`.

### ponytail

Keeps changes small: the "smallest change that fully solves the task" mode, plus the review and audit skills
(`ponytail:ponytail-review`, `ponytail:ponytail-audit`) that the `code-reviewer` and the development agents use.
Version 5.3.3.
GitHub: <https://github.com/DietrichGebert/ponytail> (marketplace `ponytail`, author Dietrich Gebert).

```powershell
claude plugin marketplace add DietrichGebert/ponytail
claude plugin install ponytail@ponytail
```

Check: the folder `%USERPROFILE%\.claude\plugins\cache\ponytail\ponytail\<version>` exists. The plugin is
**enabled by the project**: `.claude/settings.json` has `"ponytail@ponytail": true`, which arrives with the
clone, so its line in the user-level `enabledPlugins` may stay `false`. It adds its own context to every
session opened on Turbo EA.

### humanizer

A skill that rewrites AI-sounding text so it reads naturally without changing its meaning. It is not a
plugin: it is a user skill in `%USERPROFILE%\.claude\skills\humanizer` (repo `blader/humanizer`, version 4.0.0),
installed with the skills CLI.
GitHub: <https://github.com/blader/humanizer>.

```powershell
npx skills add blader/humanizer --global
```

Check: the folder `%USERPROFILE%\.claude\skills\humanizer` exists and `claude plugin list` shows
`humanizer@skills-dir` as loaded.

It is used on request only, for example on documents and presentations; no step of the development process
calls it. With caveman switched on, type `normal mode` first.

---

## 6. Project-level Claude Code skills

The project skills are versioned under [.claude/skills](.claude/skills). External skills have source commits and content hashes in [skills-lock.json](skills-lock.json). The commands below are for refreshing the project copies.

### Local Git checks for worktrees and private terms

Install once per trusted clone with Node.js and Git 2.54 or later. Each assistant uses its
own clone. Place the owner's private list in `turbo-ea-private-terms.txt` inside the directory
printed by the first command. Keep it outside the working tree. Save one literal term per
line as UTF-8. Blank lines are ignored. Never copy the list into a PR, a test or a CI variable.

```powershell
git rev-parse --path-format=absolute --git-common-dir
node scripts/quality/git-guards.cjs --install
git hook list --show-scope pre-commit
git hook list --show-scope pre-push
```

The installer pins a copy in the common Git directory and registers named hooks in the
clone's local config. Existing hooks and Graphify stay in place. Repeat the installation
after reviewing a change to the helper. Editing the private list takes effect immediately.

- The primary checkout refuses commits on every branch. Use a dedicated linked worktree
  for edits and commits. A fast-forward update of the primary checkout is still possible.
- Before a commit, Git checks the branch, staged paths, added text and commit message.
  Before a push it checks the outgoing ref, annotated tag and new commit messages and
  patches, including intermediate commits. Matching ignores case and uses literal substrings.
  Missing or empty lists stop the checks. Diagnostics omit the private values.
- Remove any match from the outgoing changes before publishing. Previously published
  content can be deleted without reintroducing it. For a new branch, Git uses the target
  remote's tracking refs to identify published history. Keep them up to date.
- These local hooks apply only in the configured clone. They do not inspect image pixels,
  binary attachments or changes submitted directly through a web interface. Review the
  rendered screenshots and all public artifacts separately. CI runs tests with fictitious terms.

### Lint checks before a commit and a push

[`.pre-commit-config.yaml`](.pre-commit-config.yaml) runs most CI lint checks locally: Ruff on
`backend/` and `mcp-server/`, ESLint, TypeScript and Biome's CI rule set on every commit, and
mypy before a push. Vulture and knip stay in CI only (knip loads the Playwright destination
guard, which needs the E2E stack settings). Install it once per clone:

```powershell
uv tool install pre-commit
pre-commit install
```

It installs `.git/hooks/pre-commit` and `.git/hooks/pre-push`; Git runs them after the named
hooks above, which stay in place. Each assistant installs it in its own clone. It works only
while `core.hooksPath` is unset: with the Graphify setting below, `pre-commit install` refuses
to run, and if the setting comes later Git skips these hooks silently. mypy uses the
worktree's `backend/venv` (or `.venv`), else the primary checkout's, as installed: refresh it
with the eager upgrade above, as CI installs the newest versions. The frontend checks need
`frontend/node_modules` in the worktree that commits frontend changes: link it to the primary
checkout's install instead of installing a second copy. On Windows, from the worktree's `frontend/`:

```powershell
New-Item -ItemType Junction -Path node_modules -Target '<absolute path of the primary checkout>\frontend\node_modules'
```

- Never run `npm ci` or `npm install` through the link: it empties or changes the primary
  checkout's install. A branch that changes `package-lock.json` first removes the link with
  `cmd /c rmdir node_modules`, then runs its own `npm ci`.
- A run of `scripts/e2e/docker-e2e.sh` leaves a real directory in place of the link. Delete it
  with `cmd /c "rmdir /S /Q node_modules"`, then create the link again.

### Codex project skill links

In a trusted checkout, run `node scripts/quality/restore-skills.cjs --install-hook` once per clone
with Git 2.54 or later (PowerShell equivalent `./.agents/restore-skills.ps1 -InstallHook`).
This restores the current checkout and registers a repository-local `post-checkout` hook alongside
Graphify. Git runs the helper on a fresh checkout, including a normal `git worktree add`.
Repeat the installation after reviewing changes to the helper. Git runs the installed copy in
the common Git directory, even when a branch lacks the helper.

Codex also checks for missing links at `SessionStart` in checkouts containing the project hook.
[Review the hook](#review-project-hooks) and open a fresh session to pick up newly linked skills.
For a manual repair, run `./.agents/restore-skills.ps1` or `node scripts/quality/restore-skills.cjs`.

Each ignored `.agents/skills/<name>` link points to a directory with `SKILL.md` in this checkout's
`.claude/skills/` (junction on Windows, symbolic link elsewhere). Conflicts are reported and
left intact. Each assistant uses its own plugins, including Ponytail. The helper reads no personal
plugin registry.

### Static security review skills

The pre-PR `security-reviewer` uses both project adaptations in one invocation on Claude Code and Codex.

- [Trail of Bits differential review](.claude/skills/trailofbits-differential-review-static/SKILL.md)
  compares the patch with its baseline and traces changed protections to callers and tests.
- [GetSentry security review](.claude/skills/getsentry-security-review-static/SKILL.md)
  follows data and permissions through the implementation, including authenticated roles.

Each entry includes its source revision and license. The project copies contain the
instructions needed offline. The PowerShell restore command above exposes them to Codex.

### mcp-builder

Use the [MCP guidelines](dev/MCP_GUIDELINES.md) for specification, planning,
implementation, tests, simplification and independent reviews for MCP changes, including APIs consumed by the server.
The [shared skill](.claude/skills/mcp-builder/SKILL.md) includes selected references from
both Anthropic projects. The restore command above links the same files for Codex.
Use the role matrix for conditional Python skills. Keep plugin deployment examples and
evaluation scripts out of the workflow. The MCP agent runs its own package checks.

### async-python-patterns

The [backend-dev](.claude/agents/backend-dev.md) agent loads it for asynchronous code and concurrency in Python.

- Re-import into the project with `npx skills add wshobson/agents --skill async-python-patterns --agent claude-code --copy`.
- Source on GitHub. [wshobson/agents](https://github.com/wshobson/agents/blob/9c61ab243def98f72da12abd41cfcf5bcd91af9d/plugins/python-development/skills/async-python-patterns/SKILL.md)

### python-error-handling

The [backend-dev](.claude/agents/backend-dev.md) agent loads it for validation, exceptions and handling of partial failures.

- Re-import into the project with `npx skills add wshobson/agents --skill python-error-handling --agent claude-code --copy`.
- Source on GitHub. [wshobson/agents](https://github.com/wshobson/agents/blob/9c61ab243def98f72da12abd41cfcf5bcd91af9d/plugins/python-development/skills/python-error-handling/SKILL.md)

### python-resource-management

The [backend-dev](.claude/agents/backend-dev.md) agent loads it to manage connections, files and other resources.

- Re-import into the project with `npx skills add wshobson/agents --skill python-resource-management --agent claude-code --copy`.
- Source on GitHub. [wshobson/agents](https://github.com/wshobson/agents/blob/9c61ab243def98f72da12abd41cfcf5bcd91af9d/plugins/python-development/skills/python-resource-management/SKILL.md)

### python-type-safety

Used on request for annotations, protocols and type checking in Python.

- Re-import into the project with `npx skills add wshobson/agents --skill python-type-safety --agent claude-code --copy`.
- Source on GitHub. [wshobson/agents](https://github.com/wshobson/agents/blob/9c61ab243def98f72da12abd41cfcf5bcd91af9d/plugins/python-development/skills/python-type-safety/SKILL.md)

### python-anti-patterns

The [code-reviewer](.claude/agents/code-reviewer.md) agent uses it during backend and MCP review.

- Re-import into the project with `npx skills add wshobson/agents --skill python-anti-patterns --agent claude-code --copy`.
- Source on GitHub. [wshobson/agents](https://github.com/wshobson/agents/blob/9c61ab243def98f72da12abd41cfcf5bcd91af9d/plugins/python-development/skills/python-anti-patterns/SKILL.md)

### material-ui-styling

The [frontend-dev](.claude/agents/frontend-dev.md) agent loads it to choose how to style MUI components.

- Re-import into the project with `npx skills add mui/material-ui --skill material-ui-styling --agent claude-code --copy`.
- Source on GitHub. [mui/material-ui](https://github.com/mui/material-ui/blob/80739f32f3ee8fb4e1a6cd29ccb35bac78e28cdf/skills/material-ui-styling/SKILL.md)

### material-ui-theming

The [frontend-dev](.claude/agents/frontend-dev.md) agent loads it for the MUI theme and design tokens.

- Re-import into the project with `npx skills add mui/material-ui --skill material-ui-theming --agent claude-code --copy`.
- Source on GitHub. [mui/material-ui](https://github.com/mui/material-ui/blob/05feccdf03ceca4daae2e6809db26bf006eedbce/skills/material-ui-theming/SKILL.md)

### vercel-composition-patterns

The [frontend-dev](.claude/agents/frontend-dev.md) and [code-reviewer](.claude/agents/code-reviewer.md) agents consult the relevant rules when designing or reviewing changes to component props, child composition, state or context.

- Install into the project with `npx skills add vercel-labs/agent-skills --skill vercel-composition-patterns --agent claude-code --copy`. In the repository the folder is `composition-patterns`, but the installer uses the name in the skill's frontmatter.
- Source on GitHub. [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills/tree/18e8440f8e9eebe072fe1617bf19af957e942a97/skills/composition-patterns) (MIT licence; checked at commit `18e8440f`).
- If the installer creates a separate copy in `.agents/skills/`, compare it with the project copy before moving it aside and restoring the link.

### vercel-react-best-practices

Both agents read individual rules when the change affects data requests (`async-*`, `client-*`), initial bundle size (`bundle-*`), or grids, lists and frequent renders (`rerender-*`, `rendering-*`). They use `js-*` and `advanced-*` for identifiable costs only. Turbo EA uses client-side React with Vite, so server, Next.js and hydration rules are outside this scope. The developer applies project conventions during implementation. The reviewer identifies the concrete impact of the diff.

- Refresh using the same project install command as for composition patterns, with `--skill vercel-react-best-practices`. Run `./.agents/restore-skills.ps1` to expose the project copy to Codex.
- [Vercel source at the installed revision](https://github.com/vercel-labs/agent-skills/tree/18e8440f8e9eebe072fe1617bf19af957e942a97/skills/react-best-practices).

### web-design-guidelines

Use this skill on demand to review the selected UI files for accessibility and usability.
It reads the [bundled rules](.claude/skills/web-design-guidelines/references/command.md) locally.

- Refresh using the same project install command as for composition patterns, with `--skill web-design-guidelines`. Run `./.agents/restore-skills.ps1` to expose the project copy to Codex.
- [Vercel source at the installed revision](https://github.com/vercel-labs/agent-skills/tree/18e8440f8e9eebe072fe1617bf19af957e942a97/skills/web-design-guidelines).

### interface-design

Use [Interface Design](.claude/skills/interface-design/SKILL.md) explicitly for visual work.
Invoke it with `$interface-design` in Codex or `/interface-design` in Claude Code.
The shared roles consult the relevant design guidance directly, without preloading the skill.
Both hosts use the [design index](.interface-design/system.md) and [Visual Acceptance](frontend/UI_GUIDELINES.md#12-visual-acceptance).

- [Upstream source](https://github.com/Dammyjay93/interface-design/tree/2f9be3206855bcb2d1d0af262c8bae25cba6658d/.claude/skills/interface-design) and [MIT license](.claude/skills/interface-design/LICENSE).
- To refresh, run `npx skills add Dammyjay93/interface-design --skill interface-design --agent claude-code --copy` in a temporary directory.
  Review the changes, copy the upstream guide into `references/upstream.md` inside the project skill
  and retain the license from the same commit. The lock entry identifies the upstream package.
  Preserve the local `SKILL.md` and explicit invocation settings for both hosts.
  Update the source link and lock entry, verify section links and run `./.agents/restore-skills.ps1`.

### security-audit

Used for release audits or on request, following the [release rules](.claude/rules/release-audit.md).

- Re-import into the project with `npx skills add cloudflare/security-audit-skill --skill security-audit --agent claude-code --copy`.
- Source on GitHub. [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill/blob/ff8913ca900023b4b50b7d0db54fb9c321d7d29f/skills/security-audit/SKILL.md)

### translate

The `/translate` command starts the [translator](.claude/agents/translator.md) agent to bring the locales level with the English text.

- Installed through the Turbo EA clone.
- Source on GitHub. [translate skill in the fork](https://github.com/TommasoChi/turbo-ea/tree/main/.claude/skills/translate)
- Updated by the Turbo EA maintainers, through a PR to the repository.

The specialised agents are defined in `.claude/agents/`. Per-area rules live in
`.claude/rules/`. [CLAUDE.md](CLAUDE.md) is the entry point for Claude Code and
[AGENTS.md](AGENTS.md) for Codex. Codex agents read the rules that apply to their files
explicitly when starting the task.

### Project agents for Claude Code and Codex

Each role has one shared definition in `.claude/agents/<name>.md`. Its Codex profile in `.codex/agents/<name>.toml` refers to that file and sets the model and reasoning effort. Both directories are versioned with Turbo EA.

All project agents use Ponytail at level `ultra` on both hosts. Revisit an agreed decision when new evidence changes it.

| Agent | Responsibility | Claude Code definition | Claude model | Claude effort | Codex TOML profile | Codex model | Codex effort |
| --- | --- | --- | --- | --- | --- | --- | --- |
| backend-dev | Backend implementation and regression tests | [.claude/agents/backend-dev.md](.claude/agents/backend-dev.md) | sonnet | medium | [.codex/agents/backend-dev.toml](.codex/agents/backend-dev.toml) | gpt-6.1-sol | medium |
| mcp-dev | MCP implementation and tests under `mcp-server/` | [.claude/agents/mcp-dev.md](.claude/agents/mcp-dev.md) | sonnet | high | [.codex/agents/mcp-dev.toml](.codex/agents/mcp-dev.toml) | gpt-6.1-sol | high |
| frontend-dev | Frontend implementation and regression tests | [.claude/agents/frontend-dev.md](.claude/agents/frontend-dev.md) | sonnet | medium | [.codex/agents/frontend-dev.toml](.codex/agents/frontend-dev.toml) | gpt-6.1-sol | medium |
| e2e-tester | Playwright specs for changed pages on the isolated tea-e2e stack | [.claude/agents/e2e-tester.md](.claude/agents/e2e-tester.md) | sonnet | medium | [.codex/agents/e2e-tester.toml](.codex/agents/e2e-tester.toml) | gpt-6.1-sol | medium |
| translator | Nine non-English locales and translation parity checks | [.claude/agents/translator.md](.claude/agents/translator.md) | haiku | medium | [.codex/agents/translator.toml](.codex/agents/translator.toml) | gpt-6.1-terra | low |
| docs-keeper | Manual, screenshot references and screenshot capture | [.claude/agents/docs-keeper.md](.claude/agents/docs-keeper.md) | haiku | medium | [.codex/agents/docs-keeper.toml](.codex/agents/docs-keeper.toml) | gpt-6.1-terra | low |
| code-simplifier | Simplifies the changed code without changing behaviour, then re-runs the tests of the files it touched | [.claude/agents/code-simplifier.md](.claude/agents/code-simplifier.md) | opus | high | [.codex/agents/code-simplifier.toml](.codex/agents/code-simplifier.toml) | gpt-6-sol | medium |
| code-reviewer | Independent, read-only review with ponytail-review and project rules, plus targeted Python, React composition and React performance checks | [.claude/agents/code-reviewer.md](.claude/agents/code-reviewer.md) | opus | high | [.codex/agents/code-reviewer.toml](.codex/agents/code-reviewer.toml) | gpt-6.2-astra | high |
| security-reviewer | Independent, read-only Trail of Bits and GetSentry static reviews of the same diff, including permissions and CardReadScope | [.claude/agents/security-reviewer.md](.claude/agents/security-reviewer.md) | opus | high | [.codex/agents/security-reviewer.toml](.codex/agents/security-reviewer.toml) | gpt-6.2-astra | high |
| spec-plan-reviewer | Fresh, read-only review of each spec or plan before presentation | [.claude/agents/spec-plan-reviewer.md](.claude/agents/spec-plan-reviewer.md) | opus | high | [.codex/agents/spec-plan-reviewer.toml](.codex/agents/spec-plan-reviewer.toml) | gpt-6.2-astra | high |
| guidance-reviewer | Fresh, read-only check of the diff against rules, feature map, Trail learnings and CLAUDE.md = AGENTS.md, before security-reviewer | [.claude/agents/guidance-reviewer.md](.claude/agents/guidance-reviewer.md) | opus | high | [.codex/agents/guidance-reviewer.toml](.codex/agents/guidance-reviewer.toml) | gpt-6.2-astra | high |
| vapt | Isolated security testing: shared Viewer check, passive traffic analysis and evidence review; full VAPT in Claude | [.claude/agents/vapt.md](.claude/agents/vapt.md) | opus | high | [.codex/agents/vapt.toml](.codex/agents/vapt.toml) | gpt-6.2-astra | high |

To change a role's duties on both hosts, edit the shared definition. To change its Codex model
or reasoning effort, edit its TOML profile. The calling session handles Git.

After adding or changing a role, start a fresh Codex session from the checkout that contains
the profile. Verify that the session can launch the role by name before assigning it work.
If the standalone Windows CLI rejects the configured model, verify the role from the Codex
desktop runtime. Check the model and effort used by the child session.

#### Review project hooks

The checked-in hook definitions are in [.claude/settings.json](.claude/settings.json) and
[.codex/hooks.json](.codex/hooks.json). Open the project at its repository root.
In Codex, review the exact project commands in **Settings → Hooks** or use `/hooks` in the CLI.
Under `PostToolUse`, identify the quality hook by the command `node scripts/quality/post-edit.cjs`.
Its progress message is **Ruff, Mypy e Biome: controllo dopo la modifica**. The menu can show a numbered
entry. Review changed commands again when Codex asks and open a fresh chat after changing the hook configuration.

The shared quality hook runs Ruff for backend and MCP Python files, Mypy for backend files and Biome for frontend
TypeScript files. The agent runs tests and full type checks before handoff. Graphify's Git hooks schedule graph refreshes
after Git operations. Trail's chat hooks supply project context.

#### Local workflow from change to PR and release

<details>
<summary>AI Factory Monitor · Proposed workflow from specification to PR (Italian)</summary>

[Worktree recording commands](.workflow/README.md) · The general manual lives in the separate `AREA-Workflow` repository.

The diagram shows a proposed change to the review order. For current work, follow the
[active pre-PR sequence](AGENTS.md#before-opening-a-pr-in-this-order) shown below.

[![Proposed workflow from specification to PR, including the task review loop and Owner decisions](.workflow/spec-to-pr.png)](.workflow/spec-to-pr.png)

</details>

**Current workflow**

```mermaid
flowchart TD
    plan["Update main and agree on the change<br/>Create a branch in a dedicated worktree"] --> dev["Implement with the assigned agent where applicable<br/>Run post-edit lint and targeted tests"]
    dev --> docs["Translate and verify the manual as applicable"]
    docs --> tests["Test changed files and guards<br/>Run mypy for backend changes"]
    tests --> browser["Test changed pages on the isolated browser stack"]
    browser --> visible{"Visible UI change?"}
    visible -->|Yes| inspect["Show the owner screenshots from the isolated stack"]
    inspect --> acceptance{"Visual acceptance"}
    acceptance -->|Changes requested| dev
    acceptance -->|Approved or explicitly waived| vapt["Run isolated VAPT when required"]
    visible -->|No| vapt
    vapt --> version["Update version and changelog for product changes"]
    version --> learn["Ask about learnings and save only approved notes"]
    learn --> align["Fetch origin/main and check the branch"]
    align --> current{"Does the branch include origin/main?"}
    current -->|No| integrate["Merge or rebase in the branch worktree<br/>Resolve conflicts and rerun affected checks"]
    current -->|Yes| simplify["code-simplifier<br/>Retest affected files"]
    integrate --> simplify
    simplify --> code["code-reviewer<br/>Fix findings and retest"]
    code --> guidance["guidance-reviewer<br/>Check rules, feature map, learnings and agent parity<br/>Fix findings and retest"]
    guidance --> recheck["Repeat VAPT if fixes affect routes, tables,<br/>permissions, auth or sessions"]
    recheck --> security["security-reviewer<br/>Run both checks on the final diff"]
    security --> findings{"Fixes required?"}
    findings -->|Yes| fixes["Fix findings and retest"]
    fixes --> recheck
    findings -->|No| receipt["Record both checks for the reviewed commit and diff"]
    receipt --> valid{"Same commit and diff<br/>and review within 30 minutes?"}
    valid -->|No| recheck
    valid -->|Yes| pr["Open the PR using the template"]
    pr --> merge["Merge after review and required CI checks"]
    merge --> release{"Release planned?"}
    release -->|Yes| tag["Audit the exact release commit<br/>Create and push the tag in separate commands"]
```

The [project instructions](AGENTS.md#before-opening-a-pr-in-this-order) give the full order.
See [Visual Acceptance](frontend/UI_GUIDELINES.md#12-visual-acceptance) for the evidence,
decision matrix and checklist. Recheck affected screens if later fixes change their appearance.
Have a fresh `spec-plan-reviewer` review each spec and plan before presenting it. Run
`/translate` for affected source strings and manual pages, then use `docs-keeper` for the
applicable manual checks. Select the tests and guards from the diff against `origin/main`.
Run the affected backend tests with `./scripts/test.sh <paths>` from the root and affected
frontend tests with `npm run test:run -- <paths>` from `frontend/`. Run one suite selection
at a time. For backend changes, refresh the checkout's venv as described above and run
`python -m mypy app/` from `backend/`.

For changed pages, run the named `e2e-tester` before the review chain. The agent owns the
Playwright specs and reports product bugs to the calling session. It uses
`scripts/e2e/docker-e2e.sh all <specs>` on the branch's own disposable stack: compose project
`tea-e2e-<branch slug>`, on a loopback port computed from the checkout path and branch name
(19000 to 19499, printed on the script's first line), so two branches, or two clones on one
branch, can run at once. Pass the specific specs
covering the changed pages. The run removes its containers, volumes and images when it ends;
`scripts/e2e/docker-e2e.sh list` and `prune` clean up after a run that was killed. See the [browser test guide](scripts/e2e/README.md).

GitHub Actions runs the affected full suites and mutation gate. Read the PR mutation jobs
for the score on changed lines and the module floors. The nightly reports suite and module
scores on `main`.
For backend PRs with a changed-line mutant selection, the `Mutation progress` lines in the
job log show assessed and selected mutants and elapsed time. The percentage tracks work
completed in that run. Read the score and thresholds in the job summary when it finishes.

Before starting `code-simplifier`, run `git fetch origin main` in the branch worktree and
check `git merge-base --is-ancestor origin/main HEAD`. Exit code 0 means the branch already
includes `origin/main`. On exit code 1, merge or rebase onto `origin/main` in that worktree,
resolve any conflicts and rerun the affected checks before review. If the fetch or the
ancestry check fails for another reason, resolve the error before proceeding.

Start `code-simplifier`, `code-reviewer`, `guidance-reviewer` and `security-reviewer` in that order, each in a
fresh context. The simplifier uses `ce-simplify-code` for code and tests and Ponytail for
project-maintained operational Markdown and configuration. Retest the files it touches.
The code reviewer uses `ponytail:ponytail-review`. In Codex, start read-only reviewers from a
read-only parent. Apply review fixes and rerun their tests before collecting fresh security
evidence.

Before the review chain, route, table, permission, auth and session changes trigger the isolated
[VAPT workflow](#run-the-codex-vapt-agent); then apply the project's version and changelog rules and
review proposed Trail learnings with the user. `security-reviewer` is the last step: then use the PR template. The
[release audits](#release-audits-in-codex-and-claude-chat) are a separate step when preparing a tag.

#### Approve and verify the security review before a PR

In Codex, approve **Verifica security review prima della PR** under **Settings → Hooks** in the Turbo EA project. Both hosts run the shared [PR hook](.claude/hooks/check-security-review.cjs) before a direct GitHub CLI command. Use a fresh chat after changing project hook configuration.

1. The main chat takes a snapshot with `node .claude/hooks/security-review.cjs snapshot`. The scope ID covers the checkout, merge base with `origin/main`, HEAD, index, working changes and new non-ignored files. If the helper itself is under review, use a trusted copy from outside the proposed changes. Start the named `security-reviewer` in a fresh context. On Codex, use a read-only parent, set `fork_turns="none"` and verify the child's effective sandbox before supplying evidence. Give the reviewer the snapshot, branch and working-tree diffs (including staged changes), contents of new non-ignored files, and relevant indexed Trail sources. When both passes finish, send the same reviewer a fresh snapshot so it can compare the commit and scope ID.
2. The reviewer returns one JSON report containing `commit`, `scopeId`, `completedAt` and one entry per skill in `passes`. Each entry gives its status, findings and coverage gaps. The main chat follows up on findings and repeats the review after any fixes.
3. The main chat submits the reviewer's JSON verbatim to `node .claude/hooks/security-review.cjs record` on standard input. Save the UTF-8 report outside the checkout or in an already ignored directory. For example, with the report in the project's ignored `.cache` directory, run this from PowerShell to pass its original bytes:

   ```powershell
   cmd /d /c 'node .claude/hooks/security-review.cjs record < ".cache\security-review-report.json"'
   ```

4. Run `node .claude/hooks/security-review.cjs check` to verify the receipt without opening a PR. The PR hook checks the same receipt for the checkout used by the command. It requires both passes on the current diff and a completion time within the last 30 minutes. Re-submitting the same JSON preserves the original expiry. The receipt records the reviewer's conclusions, including outstanding findings.

For a historical comparison, supply both full commit SHAs, their diff and the matching historical contents of source files, callers and tests. The reviewer returns both pass results with the base SHA in `base`, the target SHA in `commit`, and null values for `scopeId` and `completedAt`. Run `python scripts/security/test_security_review_hooks.py` to exercise the host hooks in temporary local repositories.

### Release audits in Codex and Claude chat

For a stable tag or an `-rc.N` tag, audit the exact release commit from a clean checkout. If the maintainer hasn't specified the release type, ask before preparing the version. Run the full `security-audit` and `ponytail-audit`, read the completed reports and resolve blocking findings. Save each report with its findings and conclusion. Include these three lines in each passing report, using the name of the audit and the full SHA it covered:

```text
Audit: security-audit
Commit: <full-commit-sha>
Outcome: pass
```

Record each successful report using its actual file:

```text
node .claude/hooks/release-audits.cjs record security-audit <commit-sha> <security-report-file>
node .claude/hooks/release-audits.cjs record ponytail-audit <commit-sha> <ponytail-report-file>
```

Recording a report attests that the release chat checked its scope and outcome. The hook checks the two records and their report digests for the target commit. A later commit requires new audits. In chat, issue tag creation and the explicit tag push as separate, direct Git commands. A maintainer working directly in a terminal follows the release checklist in the manual.

Codex lists the command under the project's **Settings → Hooks**, where it can request approval for the new command. Run `node --test scripts/security/release-audits.test.cjs` to exercise the gate with temporary repositories.

On Windows, run the PR and release hook tests from an ordinary terminal. If Git's shell aliases
exit with code 66 inside a restricted agent shell, repeat the check in the ordinary terminal.

#### Run a read-only spec or plan review in Codex

The `spec-plan-reviewer` inherits the calling turn's filesystem permissions. Its TOML declares `sandbox_mode = "read-only"`, but starting the agent from a `workspace-write` turn still gives it write access.

1. Before delegating, select read-only permissions in the calling session. To keep working in a writable development chat, open a separate PowerShell terminal at the Turbo EA project root and start a review session:

   ```powershell
   codex -s read-only
   ```

2. Call `spawn_agent` with `agent_type="spec-plan-reviewer"` and **`fork_turns="none"`**. The default forwards the parent chat's history. Give the reviewer the repository-relative path to the committed spec and the review request. For the plan, start a separate instance with the same options and give it the plan and spec paths. Leave the design discussion in the parent chat.
3. To verify the effective settings, inspect the child session's `turn_context` record. The verified values are `model = gpt-6.2-astra`, `effort = high` and `sandbox_policy.type = read-only`. A `workspace-write` value means the review must be relaunched from a read-only turn.

See the [spec and plan review rule](.claude/rules/spec-and-plan-review.md) for what each review must cover.

#### Run the Codex VAPT agent

The `vapt` profile can run the [standalone Viewer check](.claude/agents/vapt.md#standalone-viewer-check-claude-code-and-codex) against the running `turboea-vapt` stack at `http://localhost:8930`, analyse its recorded traffic passively with ZAP, and review the diff and existing evidence. Its output belongs in `../turbo-ea-vapt/reports/`. The child inherits the parent session's permissions. Use a dedicated parent with a read-only filesystem and one writable directory.

From the Turbo EA checkout in PowerShell, launch the Codex desktop runtime. The default session keeps networking restricted. For the live check, approve only the individual fixture or test command after verifying its target and cleanup. A shell escalation runs outside the default sandbox. Keep the client on the fixed origin and disable redirects. Evidence-only reviews need no network approval.

```powershell
$codex = (Get-Command codex.exe -All | Where-Object Source -Like '*WindowsApps*' | Select-Object -First 1).Source
$reports = (Resolve-Path -LiteralPath '../turbo-ea-vapt/reports').Path
$vaptPermissions = @(
    '-c', "approval_policy='on-request'",
    '-c', "permissions.vapt_reports.extends=':read-only'",
    '-c', "permissions.vapt_reports.filesystem={'$reports'='write'}",
    '-c', 'permissions.vapt_reports.network.enabled=false',
    '-c', "default_permissions='vapt_reports'"
)
& $codex @vaptPermissions
```

Ask that session to start a fresh `vapt` by name. For a startup check, ask the child to reply `READY` without running any tools. In its `turn_context`, verify `gpt-6.2-astra`, `high`, and the resolved reports directory as the only writable filesystem entry. If the parent has broader permissions, start a session with the settings above before delegating.

For a change review, use the [Codex coverage instructions](.claude/agents/vapt.md#coverage-to-report-in-codex). The report must connect every triggering change to its evidence and identify gaps. A successful launch or Viewer check alone leaves other changed surfaces unverified.

---

## 7. Tools

### Graphify (code graph)

Builds a knowledge graph of the code (code only, no model calls). The Git hooks and worktree refresh instructions below describe when the graph updates.
`graphify-out/` stays untracked and is never referenced in a PR. Python package `graphifyy` (with two "y"), version 0.9.112, installed with **uv** as a
user tool; it exposes the `graphify` and `graphify-mcp` commands.
GitHub: <https://github.com/Graphify-Labs/graphify> (Apache-2.0 license; site <https://graphify.com>,
documentation <https://docs.graphify.com>, issues <https://github.com/Graphify-Labs/graphify/issues>).

```powershell
uv tool install graphifyy
graphify install
graphify install --platform codex
graphify install --platform agents
```

`graphify install` creates the user skill `%USERPROFILE%\.claude\skills\graphify`; the two variants with
`--platform` do the same for Codex and for the agents (`%USERPROFILE%\.agents\skills\graphify`).

Check:

```powershell
graphify --version
```

#### Git hooks that keep the graph current

The four Graphify hooks are versioned in [.githooks](.githooks). In a fresh clone with Graphify installed, select that directory for this repository:

```powershell
git config --local core.hooksPath .githooks
```

Check the effective hook directory with `git rev-parse --git-path hooks`. Use `git config --show-origin --get core.hooksPath` to identify an override. With no override, Git uses the hooks directory under its common Git directory. An existing installation there can keep using it. Check for other hooks before switching directories.

The four supplied hooks schedule background updates in the primary checkout and skip linked worktrees. A successful Git command can finish before its graph is current. In a linked worktree, or to include uncommitted changes, run `graphify update .` from the worktree you are investigating and wait for it to finish before querying its graph.

#### Graphify search reminder for Claude Code and Codex

Both tools use the same [search reminder](.claude/hooks/graphify-search.cjs). For an exact string or
filename, continue the search. For callers, dependencies or the impact of a change, consult Graphify
first. The reminder allows the search to proceed.

The project registers this handler in [.claude/settings.json](.claude/settings.json) for Claude's `Grep` and `Glob` and in [.codex/hooks.json](.codex/hooks.json) for Codex shell commands. In Codex it matches direct `rg` and `grep` commands, including `rg --files`.

In Codex, open **Settings → Hooks** for Turbo EA and approve the `PreToolUse` entry that runs
`graphify-search.cjs`.

### Trail

Trail reads the project's shared notes and builds a map of the code.
The project's `package-lock.json` pins `@trailhq/trail-code` (0.30.5) and its dependencies for both local and web installs. Trail runs from `node_modules/` at the root of Turbo EA. [Official source and documentation](https://github.com/trailhq/Trail-Code#readme).

The [`.trail/`](.trail/README.md) folder already comes with the repository: `learnings/` holds the shared notes,
`hook.cjs` is the entry point shared by Claude and Codex, and
`.gitignore` excludes the local cache. The hook finds the package in the
`node_modules/` at the project root.

#### Local install with telemetry turned off

Run it from PowerShell at the project root and finish all the commands before opening new Claude
or Codex chats on the project: hooks that are already configured can start
automatically when a session opens.

```powershell
# Start this PowerShell in the Turbo EA project root.

# This also protects the first command, before the persistent preference exists.
$env:DO_NOT_TRACK = '1'

# npm ci replaces node_modules. Use a fresh checkout or move existing packages aside first.
if (Test-Path -LiteralPath node_modules) { throw 'Preserve the existing node_modules before running npm ci.' }
npm.cmd ci --ignore-scripts --no-audit --no-fund
if ($LASTEXITCODE -ne 0) { throw 'Trail installation failed.' }

& .\node_modules\.bin\trail.cmd telemetry disable
if ($LASTEXITCODE -ne 0) { throw 'Turning telemetry off failed.' }

$trailTelemetryPath = Join-Path $env:USERPROFILE '.graft\telemetry.json'
$trailTelemetry = Get-Content -LiteralPath $trailTelemetryPath -Raw | ConvertFrom-Json
if ($trailTelemetry.enabled -ne $false) {
    throw 'Telemetry does not appear to be turned off persistently.'
}

& .\node_modules\.bin\trail.cmd --version
& .\node_modules\.bin\trail.cmd telemetry status
```

`npm ci` installs the exact dependency tree recorded in the lockfile and verifies the package integrity hashes. `--ignore-scripts` skips automatic install scripts. Invoke `node_modules/.bin/trail.cmd` relative to the project root. [npm ci reference](https://docs.npmjs.com/cli/commands/npm-ci/).

`DO_NOT_TRACK=1` applies to this PowerShell and the processes it starts.
`telemetry disable` instead saves `enabled: false` in
`%USERPROFILE%\.graft\telemetry.json`: this choice stays valid in new
sessions, even without the variable. The name `.graft` is still used by Trail
for this file. Do not run `telemetry enable`.

The shared Trail startup hook for Codex and Claude reads Markdown from
`.trail/learnings/` directly. It skips Trail's automatic configuration refresh,
which can overwrite project hooks and settings. Other Trail events and the
status line load only the package in the checkout. Without that package they
do nothing. Review the working tree after running Trail setup commands manually.

#### Claude Code web sessions

The [web startup hook](.claude/hooks/session-start.sh) installs from the committed lockfile in a temporary directory and moves the completed install into the project root. It reuses its install while the npm manifests match. When the root already contains an unrecognized installation, or the manifests change, the hook preserves that directory and asks for a fresh web checkout. A fresh container needs Node, npm and access to the registry or a populated npm cache. Startup proceeds asynchronously, so the first prompt can arrive before the index is ready. Install and build failures go to the hook log. `DO_NOT_TRACK=1` disables telemetry for the bootstrap and the session.

The October learning about web sessions describes a disposable home directory. On persistent workstations, personal machine workarounds can be saved with `trail note --personal`. Shared team decisions belong in the repository.

#### Project-only PATH and Trail mode

These settings apply to Claude and Codex sessions opened on Turbo EA. They do
not change the Windows user or system PATH, or the environment of an ordinary
PowerShell opened separately. Changing directory to the project does not make
the bare `trail` command available in that terminal.

`TRAIL_INVOKED_AS=trail` selects Trail mode explicitly. The automatic detection
excludes `node_modules/.bin`, so adding that directory to PATH alone does not
enable all note automations. Keep `DO_NOT_TRACK=1` alongside it, in addition to
the persistent `telemetry disable` preference above.

From the project root, prepare the values for this installation. These commands
only calculate values; they do not write configuration files or change Windows
environment variables:

```powershell
$projectRoot = (Get-Location).Path
if (-not (Test-Path -LiteralPath '.\.trail\hook.cjs')) {
    throw 'Open PowerShell at the Turbo EA project root first.'
}
$trailBin = Join-Path $projectRoot 'node_modules\.bin'
$windowsPath = @(
    [Environment]::GetEnvironmentVariable('Path', 'Machine')
    [Environment]::GetEnvironmentVariable('Path', 'User')
) -join [IO.Path]::PathSeparator
$trailEnvironment = [ordered]@{
    TRAIL_INVOKED_AS = 'trail'
    DO_NOT_TRACK = '1'
    PATH = $trailBin + [IO.Path]::PathSeparator + $windowsPath
}
```

**Claude — `.claude/settings.local.json`.** The checked-in settings already set
`TRAIL_INVOKED_AS` and `DO_NOT_TRACK`. To make the bare `trail` command available to Claude's shell,
print the JSON below and merge its `env` values into the local file, preserving the other settings.

```powershell
[ordered]@{ env = $trailEnvironment } | ConvertTo-Json -Depth 3
```

**Codex.** The committed [.codex/config.toml](.codex/config.toml) sets `TRAIL_INVOKED_AS` and `DO_NOT_TRACK`. The Windows hooks put the checkout's `node_modules/.bin` on their own PATH. Use `.\node_modules\.bin\trail.cmd` for direct shell commands. To make the bare command available when launching Codex from this PowerShell session, prepend the local bin directory before launching it:

```powershell
$env:PATH = "$trailBin;$env:PATH"
codex
```

#### Verify from an ordinary PowerShell

Run these commands from the Turbo EA project root, including when Claude
and Codex are closed:

```powershell
$env:DO_NOT_TRACK = '1'
& .\node_modules\.bin\trail.cmd --version
& .\node_modules\.bin\trail.cmd telemetry status
```

The version check must print the installed version; the telemetry status must
report that collection is disabled. A bare `trail --version` in an ordinary
PowerShell may still report "command not found": the project-only agent
settings do not apply to it.

#### Shared hook for Claude and Codex

Claude uses the `SessionStart` entry already present in `.claude/settings.json`:

```sh
node "${CLAUDE_PROJECT_DIR:-.}/.trail/hook.cjs" session-start || exit 0
```

Codex loads the Windows command hooks from the versioned [.codex/hooks.json](.codex/hooks.json). Open the project from its root so the commands resolve the shared hook and local executable. The file also registers the Graphify search reminder.

All nine Trail handlers use the same `.trail/hook.cjs`:

| Codex event | Matcher | Trail handler | Purpose |
| --- | --- | --- | --- |
| `SessionStart` | `startup\|resume\|clear\|compact\|fork` | `session-start` | List up to 12 active project learnings, with standing notes first. |
| `UserPromptSubmit` | All prompts | `prompt` | Retrieve notes and code pointers relevant to the request. |
| `PreToolUse` | `^apply_patch$` | `pre-edit` | Recall relevant notes before a patch. |
| `PreToolUse` | `^Bash$` | `pre-edit` | Recall notes for files named by a shell command, including PowerShell reads through `exec_command`. |
| `PreToolUse` | `^Bash$` | `pre-bash` | Apply Trail's command checks before execution. |
| `PostToolUse` | `^Bash$` | `codex-post-bash` | Read the exit status and record successful and failed commands correctly. |
| `PostToolUse` | `^apply_patch$` | `post-edit` | Mark the map as needing an update and recall notes not already shown. |
| `Stop` | Every completed turn | `stop` | Run end-of-turn bookkeeping and start a local background index update when an edit marked it dirty. |
| `SessionEnd` | All session endings | `session-end` | Call Trail's closing handler; its telemetry flush stays disabled by `DO_NOT_TRACK=1`. |

Codex exposes shell commands as `Bash` to its hooks even on Windows.
Unlike Claude, Codex reports failed commands through `PostToolUse`, so it
uses Trail's existing `codex-post-bash` handler instead of `post-bash-fail`.
The existing `pre-edit` handler also accepts shell commands and delivers
file notes before execution. This replaces the earlier `tool-savings`
entry: running both post-command handlers could record one result twice
and treat a failed command as successful. No custom script or change to
the shared hook is needed. Each command keeps `TRAIL_INVOKED_AS=trail`,
`DO_NOT_TRACK=1` and the local bin path.

Open **Settings → Hooks** for Turbo EA and approve the project commands you have reviewed. Codex may request approval again when a command changes.

Claude's project events and status-line command are in [.claude/settings.json](.claude/settings.json). Keep personal permissions and any machine-specific PATH in `.claude/settings.local.json`.

Both hosts call the same script. Matching event coverage does not make every
upstream behavior identical: some note-saving reminders and command warnings
in the installed Trail version are specific to Claude. No automatic note
creation is enabled by this configuration.

#### Code map and check

If the map does not exist yet, from the project root:

```powershell
& .\node_modules\.bin\trail.cmd build --no-gitignore --no-ignore
```

The map is written to `.trail/cache/`, excluded from Git through
`.trail/.gitignore`. The flags tell Trail to leave `.gitignore` and `.ignore` as they are.
If the index is already there, check it without rebuilding:

```powershell
& .\node_modules\.bin\trail.cmd status
& .\node_modules\.bin\trail.cmd ask 'CardReadScope' --no-refresh --limit 3
& .\node_modules\.bin\trail.cmd telemetry status
```

The test search must find `backend/app/services/card_read_scope.py`.
`--no-refresh` is only meant to try the existing index; leave it out of
normal searches.

Before committing, run `trail check` against the intended branch base. The default is the remote's
default branch. For a working change stacked on a separate alignment branch, use
`trail check --base <ref>` to check the diff from that branch point. On large diffs, check for
the warning that only the first 400 KB were analysed.

#### When the index is updated

- Before searches (`ask`, `grep`, `skeleton`, `map` and other lookup commands),
  Trail checks whether the code has changed and updates the graph when
  needed. The structural update is local, with no LLM calls.
- In Claude and Codex, the edit hooks report that the map needs updating;
  the `Stop` hook can start a local structural update in the background at
  the end of a turn. This update makes no LLM calls. In Codex the edit event
  is `apply_patch`; changes made through other tools are still checked by
  the next Trail search.
- `SessionStart` reads the local notes without rebuilding the code map.

`--no-refresh` or `GRAFT_NO_REFRESH=1` turn off the update before the
search. If an update fails or is already running, Trail may answer
with the available graph and a warning: check the output.

#### When notes in learnings are saved and read

**Saving into the folder.** The shared notes are Markdown files in
`.trail/learnings/`, recorded with the `trail note` command when a conclusion,
a choice or a solution is worth keeping. Notes from other
collaborators arrive with the clone or with Git updates. `build`
builds the code map and does not copy sources into `learnings/`.
Notes saved with `--personal` live under `%USERPROFILE%\.trail\` instead.

**Reading into the agent's context.** At startup the hook presents the map and
the availability of the notes; it does not insert the contents of all the Markdown files.
Trail searches retrieve the notes that bear on the request. The Codex hooks
above also recall notes before shell commands and patches, and after patches,
that name a file listed in a note's `touches`. Repeated reads and the
pre/post pair do not repeat a note already shown in the session. Commands
that do not name a matching file do not receive file-related notes.

**Automatic note recall with the project settings above.**
Claude's configured file hooks also recall notes
relevant to a file read or edit. Codex receives file-related notes through
the file and command hooks above; the environment variable alone would not
register those events. `UserPromptSubmit` also retrieves notes relevant to
the message.

For a live check, open a fresh chat on the project with its normal settings. Ask about an area
that has a shared learning and check the title returned in the chat. If you change the package
or hook configuration, repeat the check on every host you use.

#### Update

To upgrade Trail, test the exact version in a fresh checkout with telemetry disabled. Update
the root `package.json` and `package-lock.json` together. The web bootstrap reads those files;
verify it with `scripts/test_trail_web_start.sh`. Verify the local executable, the persistent
telemetry setting and the shared hook in a fresh chat. An index rebuild uses the installed package.

---

## 8. Final verification

From an ordinary PowerShell at the repository root, confirm the checkout and the local binaries.

```powershell
git status --short --branch
make --version
node --version
& .\backend\venv\Scripts\ruff.exe --version
& .\frontend\node_modules\.bin\biome.cmd --version
& .\node_modules\.bin\trail.cmd --version
node -p "require.resolve('@trailhq/trail-code/package.json')"
```

The resolved Trail module should be under this checkout's `node_modules`. Check persistent
telemetry separately as shown in [Trail setup](#local-install-with-telemetry-turned-off).
Run the Ruff and Biome contract tests after installing both development environments.

```powershell
node --test scripts/quality/python-check.test.cjs scripts/quality/frontend-check.test.cjs
```

Open a fresh chat from the project root in the host that owns the checkout. Verify that it
can start the named project agents, including `e2e-tester`. Try one clean and one failing
edit in that checkout. A clean edit produces no quality-hook feedback. For a remaining
error, verify that the agent receives a diagnostic in `concise` format. Remove the probe
files afterwards.

For ordinary development, use the [frontend](#frontend-checks-during-development) and
[backend](#while-editing-python) handoff checks. Use the
[full workflow](#local-workflow-from-change-to-pr-and-release) when preparing a PR.
