# Software quality: zero lint warnings, one rule at a time

**Status:** approved by the owner on 2026-12-11.
**Branch of the first PR:** `fix/software-quality-1`.

## Intent and why

The owner's company holds a strict software-quality bar: a code inspection must report **zero
warnings**. Today the post-edit hook reports 5,501 findings that CI does not enforce (3,294 Ruff on
`backend/`, 2,207 Biome on `frontend/`), so the number does not fall and can grow. This work brings
every one of those rules to zero and makes CI and the hook refuse a new finding.

## Goals

- Zero findings for every rule listed under *Epics*, over the whole of `backend/`, of `mcp-server/`
  (Ruff rules; see *Constraints*) and of `frontend/src`, `frontend/e2e`, `frontend/scripts` and the
  `*.ts` configuration files at the root of `frontend/`.
- Each rule, once at zero, is enforced by CI and reported by the hook as an error, so it stays at zero.
- The backlog board (artifact "Board Backlog turbo-ea") shows the state: the item of a rule is closed
  by the PR that brings it to zero.

## Non-goals

- No change of product behaviour for its own sake. The one exception is a real bug a rule uncovers
  (E20, E21, E31 can): that PR fixes it as `CLAUDE.md` asks of any bug fix, with a regression test
  that fails before the fix, a patch bump of `/VERSION` and a `CHANGELOG.md` entry, and names the
  feature it touched in its description. Any other behaviour change stops and asks the owner.
- SonarQube itself: nothing in the repository configures it and no report is available. What it finds
  beyond these rules is a later piece of work.
- New lint rules beyond the ones the hook already reports.

## Anti-goals

- A rule switched on for everybody before its findings are at zero. Other development runs in
  parallel on other branches; it must never be blocked by a finding it did not create.
- Getting to zero by suppression: no blanket `noqa`, no `biome-ignore` without a reason, no lowered
  floor, no narrowed measurement or mutation scope (`.claude/rules/testing-ci.md`, Guard Ratchet).

## How it works today (verified 2026-12-11)

- **Hook.** `.claude/settings.json` (`PostToolUse`) runs `node scripts/quality/post-edit.cjs` directly;
  `.codex/hooks.json` runs the same script. It does not go through the Makefile.
- **`scripts/quality/python-check.cjs`** runs Ruff with `--config pyproject.toml`, plus the rules
  `B,S,C901,UP` hard-coded in the script (`--extend-select`) and `--target-version py311` (the project
  is `py312`). A finding of a rule that is in `pyproject.toml` is printed as `Error:`, any other as
  `Warning:`. So adding a rule to `pyproject.toml` turns it from warning to error in the hook with no
  script change.
- **`scripts/quality/frontend-check.cjs`** runs Biome with `frontend/biome.json`, where these rules
  are `error` (`noUnusedImports`, `noUnusedVariables`, `useExhaustiveDependencies`,
  `noExplicitAny`, the five a11y rules) and two are `warn` (`noExcessiveCognitiveComplexity` at 10,
  `noDangerouslySetInnerHtml`).
- **Makefile.** `make python-check` / `make frontend-check` call the same two scripts for manual use.
  `make lint-backend` and `make format` run `ruff` with `pyproject.toml`. `make lint-frontend` runs
  ESLint only, not Biome.
- **CI.** `ruff check backend/` and `ruff format --check backend/` read `backend/pyproject.toml`
  (`select = ["E","F","I","N","W","RET501","S110","S112","S107"]`). `npm run lint:biome`
  (`frontend/package.json`) runs Biome with five `--only=` a11y rules.
- **pre-commit** (`.pre-commit-config.yaml`) reads `pyproject.toml`.
- **The tests of the hook scripts** (`scripts/quality/*.test.cjs`) are not run by CI. They copy the
  real `backend/pyproject.toml` and `frontend/biome.json`, and need Ruff and the frontend
  `node_modules` (Biome, ESLint, typescript-eslint).
- **Ruff is not pinned.** CI installs `ruff>=0.8.0` (`ci.yml:280`), the dev extras of
  `backend/pyproject.toml` and `mcp-server/pyproject.toml` say the same, and pre-commit is pinned to
  `v0.8.6`, which does not know the newer rule codes. The counts here are of 0.17.6.
- **`mcp-server` mirrors `backend`.** `mcp-server/tests/test_vulture_gate.py:63-66` fails when the
  `select` of `mcp-server/pyproject.toml` differs from the backend's, and the `mcp` CI filter covers
  only `mcp-server/**`: a backend-only change of `select` passes and the next branch that touches
  `mcp-server/` goes red. `mcp-server/pyproject.toml` targets `py311`.
- **ESLint waivers.** The frontend holds about 150 `eslint-disable ... no-explicit-any` and about 90
  `eslint-disable ... react-hooks/exhaustive-deps`. The hook honours the first kind
  (`honorEslintWaivers` in `frontend-check.cjs`); `biome lint` in CI does not.
- **`lint:biome` lints `src` only**, not `e2e` or `scripts`.
- **The hook exempts S101 under `tests/**`** on its own command line
  (`--extend-per-file-ignores`, `python-check.cjs:48`); `pyproject.toml` does not. Closed by PR 7: the
  exemption moved to both `pyproject.toml` files and left the hook's command line.
- **Agents.** `.claude/agents/backend-dev.md` (lines 79-82) and `frontend-dev.md` (lines 72-75) tell
  the agent to "examine every warning"; `code-simplifier.md` (line 66) says to check with Ruff.

## Approaches

1. **One PR per rule (chosen by the owner).** Each PR brings one rule to zero everywhere and switches
   that one rule on in CI. Nobody else is blocked by a rule that is not clean yet.
2. One PR per kind of work (about ten PRs). Rejected: several rules land together, harder to track
   on the board. The owner later merged the twenty smallest rules into the first PRs of *Order of
   work*: one rule stays the unit of work and of the Board, a PR may carry several.
3. One PR per folder, all rules together. Rejected by the owner: it needs the hook and CI to know
   every rule at once with per-folder exemptions, which changes the hook for everybody while other
   development is running.

## What every rule PR contains

| Part | Ruff rule | Biome rule |
|---|---|---|
| Code | the rule at zero over `backend/` and `mcp-server/` | the rule at zero over `frontend/src`, `e2e`, `scripts` and the root `*.ts` files |
| Enforcement | the rule code added to `select` in `backend/pyproject.toml` **and** `mcp-server/pyproject.toml`, in the same PR | `--only=<group>/<rule>` added to `lint:biome` in `frontend/package.json` |
| Waivers | - | the `eslint-disable` comments of the matching ESLint rule are removed with the finding they covered |
| Hook | no change, except where *Order of work* says so (PR 1, PR 2, E24, E30, E33, E34) | same |
| Board | the rule's item moved to `DONE`, the note line updated | same |
| Proof | `ruff check` clean in `backend/` and `mcp-server/`; the count for that rule is 0 | `npm run lint:biome` and `npm run lint` clean; count 0 |

Each PR follows the repository's ordinary chain (tests of the touched files, `code-simplifier`,
`code-reviewer`, `security-reviewer`) and takes no `/VERSION` bump and no changelog entry, because it
changes nothing a user can see; the exception is the bug fix described under *Non-goals*.

## Epics

One epic is one rule (one Board item); *Order of work* below groups epics into PRs, and E33 and E34
take several PRs each. Counts are of 2026-12-11, Ruff 0.17.6 with `--target-version py312`, Biome
2.6.8. Recount at the start of each PR.

| # | Board | Rule | Findings | Kind of work |
|---|---|---|---|---|
| E01 | L21 | hook passes `py311`, project is `py312` | 2 | see *E01* below |
| E02 | L1 | Ruff B008 | 1,574 | config: `flake8-bugbear.extend-immutable-calls` for the FastAPI markers; fix what is left by hand. Never by moving a dependency into `Annotated[...]`: config alone clears the rule without rewriting 1,574 signatures |
| E03 | L3 | Ruff UP017 | 546 | safe autofix |
| E04 | L2 | Ruff UP007 | 513, all in migrations | configuration only: the migrations folder is exempt (decision 2) |
| E05 | L5 | Ruff UP035 | 92: 82 in migrations (exempt), 10 backend, 1 MCP | safe autofix of the 11 |
| E06 | L13 | Ruff UP037 | 9 | safe autofix |
| E07 | L16 | Ruff UP045 | 4, all in migrations | configuration only: the migrations folder is exempt (decision 2) |
| E08 | L33 | Ruff UP041 | 2 | safe autofix |
| E09 | L23 | Ruff B010 | 1 | safe autofix |
| E10 | L24 | Ruff UP018, UP034, UP031 | 3 | autofix and by hand |
| E11 | L31 | Biome noUnusedImports, noUnusedVariables | 5 | autofix; `lint:biome` lints `src e2e scripts` and the root `*.ts` files from here on; `make lint-frontend` also runs `npm run lint:biome`; the comment at `ci.yml:751-752` is corrected |
| E12 | L19 | Ruff UP042 | 2 | by hand (`turbolens.py`): `StrEnum` changes what `str()` and an f-string give, so every use is read first |
| E13 | L34 | Ruff UP046 | 1 | by hand |
| E14 | L32 | Ruff UP047 | 15 backend, 1 MCP (`api_client.py:36`, seen once MCP targets py312), 1 in migrations (exempt) | by hand; the PR adds UP047 to the migrations exemption |
| E15 | L18 | Ruff B018 | 3 backend, 1 MCP, all in `vulture_whitelist.py` | the bare names are how vulture works: `per-file-ignores` for those two files, with a comment; not a file-wide `noqa` |
| E16 | L15 | Ruff B007 | 5 | by hand |
| E17 | L25 | Ruff B017 | 1 | by hand |
| E18 | L26 | Ruff S108 | 1 | by hand |
| E19 | L22 | Ruff S324 | 1 | by hand |
| E20 | L20 | Ruff S314 | 2 | security: `archimate/archi_native_import.py:130` parses an admin upload with the standard library; switch to `defusedxml`, already a dependency (`DefusedXmlException` is a `ValueError`, which the caller catches). Read `.claude/rules/archimate.md` first; its XXE paragraph may need the owner's yes to change |
| E21 | L17 | Ruff B023 | 4 | each case read (`licensing_migration.py`, `document_collab.py`); a real bug is fixed as under *Non-goals* |
| E22 | L11 | Ruff B904 | 13 | by hand |
| E23 | L10 | Ruff B905 | 26 | each case read: `strict=True` where the lists must have the same length (a `ValueError` where it used to truncate is a behaviour change, so the case gets a test), `strict=False` where truncation is meant |
| E24 | L9 | Ruff S101 | 30 in `app/` | by hand, preferring a type narrowing to a new unreachable branch (diff coverage counts it). The PR also adds `S101` to the `tests/**` entry of both `pyproject.toml` files (`["S101", "S105", "S106", "S107", "S603", "S607"]` after PR 6), or CI reports the 42,000 asserts of the tests. `python-check.test.cjs` uses S101 as its example warning and changes here |
| E25 | L8 | Ruff S608 | 32 (12 in migrations, 18 in tests, 2 in `app/`) | security: each case read; ORM where input reaches the string. The 2 in `app/` are not SQL (a README in `ldif_exporter.py:507`, an AI prompt in `turbolens_architect.py:1415`): `noqa` with the reason. See decisions 1 and 2 |
| E26 | L7 | Ruff S105 | 62 | security: the 6 in `app/` and the 3 in `mcp-server/turbo_ea_mcp/oauth.py` (263, 266, 269) read one by one; the rest are tests (exempt, decision 3) |
| E27 | L6 | Ruff S106 | 63 | tests only |
| E28 | L12 | Ruff S603 | 19 | tests only: configuration only (decision 8) |
| E29 | L14 | Ruff S607 | 9 | tests only, on the same lines as S603: configuration only (decision 8), in the same PR as E28 |
| E30 | L30 | Biome noDangerouslySetInnerHtml | 27 | Biome flags the prop itself, and the sites are already sanitised or escaped (guards: `richHtml.sourceScan.test.ts`, `htmlInterpolation.test.ts`). Zero is reached only by a reasoned `biome-ignore` naming the sanitiser, or by removing the prop (`<Trans>` for i18n messages, which changes strings in ten locales). See decision 1. Never by writing `innerHTML` through a ref: it escapes both Biome and the guards. `biome.json` `warn` to `error`; `frontend-check.test.cjs` uses this rule as its example warning and changes here |
| E31 | L29 | Biome useExhaustiveDependencies | 362, plus about 90 ESLint waivers | by hand, with tests; a real refresh bug is fixed as under *Non-goals*. See decision 1 for the waived sites |
| E32 | L28 | Biome noExplicitAny | 580 (412 in tests), plus about 150 ESLint waivers (55 in `drawio-shapes.ts`) | by hand. See decision 1 for the waived sites |
| E33 | L4 | Ruff C901 (complexity over 15) | 121 outside migrations: 112 backend, 9 MCP (115 backend with the 3 in migrations; 262 over 10) | refactor to 10 or less each function it touches; several PRs by area; the last one sets `max-complexity = 15`, adds the rule to `select` and makes the hook warn over 10 |
| E34 | L27 | Biome noExcessiveCognitiveComplexity (over 15) | 683 (1,233 over 10) | refactor to 10 or less each function it touches; several PRs by area; the last one sets `maxAllowedComplexity: 15` at `error` in `biome.json`, adds it to CI and makes the hook warn over 10 |
| E35 | - | closing PR | - | see below |
| E36 | not on the Board yet | Ruff S104 | 4, all in `mcp-server/`: 3 in tests, 1 the `--host "0.0.0.0"` default (`server.py:10273`) | `noqa` with the reason: changing the default changes how the server starts without `--host` (the Dockerfile passes it). Found on 2026-12-11 |

### Order of work (owner, 2026-12-11)

Simplest and least impact first. The epic codes above stay as names; this table is the order of the
PRs. "Places to touch" is what is left after the owner's decisions (migrations exempt, S105/S106
exempt under `tests/**`, FastAPI markers declared immutable for B008), counted on 2026-12-11 with
Ruff 0.17.6; frontend counts do not subtract the ESLint-waived sites. The owner merged the first
twenty rules into four PRs. Regrouped by the owner on 2026-12-12 (decision 7): PRs 4-8 each hold at
most 50 places; an epic over 50 is a PR (or several) of its own. Twenty PRs become fourteen.

| PR | Epics | Rules | Backend | MCP | Frontend | Places to touch | Risk |
|---|---|---|---|---|---|---|---|
| 1 (#155) | E01 part 1, E04, E07, E27, E09, E13 | Ruff pinned, Python 3.12, hook without `py311`; UP007, UP045, S106, B010, UP046 | 2 | 0 | - | 2, plus configuration and `ci.yml:280` | low: the pin is what lets UP045/UP046 run everywhere |
| 2 (#157) | E01 part 2 | hook-script tests in CI | - | - | - | CI filters and their guard tests | medium: touches everyone's CI |
| 3 (#159) | E17, E18, E19, E08, E10 | B017, S108, S324, UP041, UP018/UP034/UP031 | 8 | 0 | - | 8 | minimal |
| 4 (#160) | E15, E36, E11, E16, E05, E06, E12 | B018, S104, Biome unused imports and variables, B007, UP035, UP037, UP042 | 29 | 6 | 5 | 40 | low; UP042 may change a printed text |
| 5 (#161) | E14, E23, E20, E21 | UP047, B905, S314, B023 | 47 | 1 | - | 48 | high: S314 changes the ArchiMate import, B023 a possible real bug, B905 can turn a truncation into an error |
| 6 (#163) | E22, E28, E29, E26 | B904, S105; S603 and S607 by configuration (decision 8) | 19 | 3 | - | 22 | medium |
| 7 | E24, E25 | S101, S608 | 50 | 0 | - | 50 | medium |
| 8 | E02, E30 | B008, Biome noDangerouslySetInnerHtml | 23 | 0 | 27 | 50 | medium |
| 9 | E33 | C901 over 15 | 112 | 9 | - | 121 functions, several PRs | high |
| 10 | E31 | Biome useExhaustiveDependencies | - | - | 362 | 362 | high |
| 11 | E03 | UP017 | 545 | 1 | - | 546 in 208 files | high for conflicts |
| 12 | E32 | Biome noExplicitAny | - | - | 580 | 580 | high |
| 13 | E34 | Biome complexity over 15 | - | - | 683 | 683 functions, several PRs | high |
| 14 | E35 | closing | - | - | - | configuration, scripts, documents | needs the owner's yes for `CLAUDE.md` / `AGENTS.md` |

The migrations exemption (decision 2) grows with the rules: PR 1 lists UP007 and UP045, PR 4 adds
UP035, PR 5 UP047, PR 9 C901, PR 11 UP017. PR 7 exempts from S608 only the seven migrations
whose 12 strings it read, by name, so a new migration stays checked (owner, 2026-12-14).

PR 4 lists the root files of `frontend/` in `lint:biome` by name, not as `*.ts`: npm does not expand
a glob on Windows.

### E01, the tooling work (PR 1 and PR 2)

Part 1, in PR 1, because PR 1's rules depend on it: UP045, UP046 (and UP047 in PR 5) do not exist in
Ruff 0.8.6, so pre-commit (`rev: v0.8.6`) stops with "Unknown rule selector" on every backend commit,
and Ruff 0.9-0.11 ignores them silently (preview only; stable from 0.12).

- **Pin Ruff to one exact version** (0.17.6 today) in `ci.yml:280`, in the dev extras of
  `backend/pyproject.toml` and `mcp-server/pyproject.toml` (a test wants them equal) and in
  `.pre-commit-config.yaml`. Check first that the ruff-pre-commit tag exists.
- **Python 3.12** (owner, 2026-12-11): `requires-python = ">=3.12"` in both `pyproject.toml`, and
  `target-version = "py312"` in `mcp-server/pyproject.toml`. The syntax UP046/UP047 write is invalid
  on 3.11; CI and every image already run 3.12.
- `scripts/quality/python-check.cjs`: drop `--target-version py311`; with it the hook never reports
  UP046/UP047, which CI enforces from PR 1.
- The B6 fix (`scripts/test.sh` first-run install under Git Bash, commit `e15ffb2a9`) rides along.

Part 2, PR 2, right after:

- **Run the hook-script tests in CI**: `node --test scripts/quality/*.test.cjs` in the tooling job,
  with Python, the pinned Ruff and `npm ci` in `frontend/`, behind a path filter of
  `scripts/quality/**`, `backend/pyproject.toml`, `frontend/biome.json`, `frontend/package.json`.
  The guards that pin CI's filters move with it (`backend/tests/services/test_ci_path_gates.py`,
  `tests/core/test_ci_verdicts.py`, `tests/services/test_ci_workflow_verdicts.py`). The tests have
  never run on Linux: expect a first red run. It lands before PR 7, which changes
  `python-check.test.cjs`.

### E35, the closing PR

- `backend/pyproject.toml`: the single rule codes collapse to the families `B`, `S`, `C901`, `UP`, so
  a rule of those families that has no finding today is enforced too.
- `backend/pyproject.toml` and `mcp-server/pyproject.toml` together, and the "Mirrors" comment of
  the second. The migrations exemption collapses to the same families.
- `scripts/quality/python-check.cjs`: the hard-coded `--extend-select B,S,C901,UP` and the
  `--extend-per-file-ignores` flag go. The `Warning:` branch stays for one thing only, complexity
  between 11 and 15 (owner's decision 4). `python-check.test.cjs` follows
  (lines 121-122 use B011 as a warning, which the family `B` turns into an error).
- `scripts/quality/frontend-check.cjs`: `honorEslintWaivers` goes, with its tests
  (`frontend-check.test.cjs:115-133`). The `Warning:` branch stays for complexity between 11 and 15
  only.
- `frontend/package.json`: `lint:biome` stops listing `--only=` and reads all of `biome.json`.
- `Makefile`: the description of `python-check` ("expanded Ruff rules").
- `.claude/agents/backend-dev.md` lines 79-82 and `frontend-dev.md` lines 72-75: "examine every
  warning" becomes "the hook reports errors, none may remain, and one warning: a function of
  complexity 11 to 15, which you bring to 10 or less when you are changing it".
- `SETUP.md` (the hook sections around lines 219-228, 346-351, 382): they describe warnings and the
  ESLint waivers.
- `CLAUDE.md`, `AGENTS.md`: the lines that list the Ruff rules of CI and the "five accessibility
  rules" of Biome. Edited only after the owner's yes, line by line, the same in both files.

### Files that do not change

`.claude/agents/code-simplifier.md`, `CONTRIBUTING.md`, `.claude/rules/testing-ci.md`. The lint
commands of `ci.yml` and pre-commit read the configuration and stay as they are; their only edits are
the pin (PR 1), the test step (PR 2) and the comment of E11 (PR 4). Every `ci.yml` edit re-runs all
CI jobs once. `.codex/hooks.json` is never edited from
this environment; it runs the same script and so follows it.

The Ruff list in `CLAUDE.md` / `AGENTS.md` (Backend Conventions) is updated by each PR, after the
owner's yes for each file. `SETUP.md` and the Makefile description name fewer rules than CI
enforces until E35; that is accepted: they are corrected once, at the end.

## Constraints

- A rule is added to CI only by the PR that brings it to zero. Another branch that adds a finding of
  that rule afterwards fails CI once it merges `main`, and fixes it there.
- **Upstream sync.** Code merged from `upstream/main` can bring findings of a rule already switched
  on; the sync PR fixes them. Autofix PRs (E03-E05) touch hundreds of lines and will conflict with
  later syncs; the owner accepted this.
- **CI gates on changed lines.** Diff coverage (80%) and the mutation gate judge every line a PR
  changes, also when the change is only of form. A survivor is answered with a test, never with a
  pragma to get green. If an autofix PR cannot pass for that reason, stop and tell the owner.
- **`mcp-server` moves with `backend`.** Because of the mirror test, every Ruff epic brings its rule
  to zero in `mcp-server/` too and edits both `select` lists in the same PR. Its findings are in
  the MCP column of *Order of work*, counted at `py312`.
- **Guard Ratchet.** No PR of this work may need the `guard-change-approved` label; a PR that would
  is redesigned. The ratchet does not watch Ruff's `select` or `per-file-ignores`, nor `noqa` /
  `biome-ignore`. It does watch the test count of guard files: a refactor (E33) never merges or
  removes tests in one.
- `CLAUDE.md`, `AGENTS.md` and `.claude/rules/*` are edited only after the owner's yes for each file.
- The board is edited by the session that opens the PR, after the PR is merged.

## Agent's calls (the owner can overturn any of them)

1. E01 also puts the hook-script tests in CI (PR 2): today a change to the hook is checked by nothing.
2. No `/VERSION` bump and no changelog entry for any PR of this work.
3. Rule codes are added one by one and collapsed to families only in E35.
4. E33 and E34 are sliced by area (backend: `app/api/v1`, `app/services`, the rest; frontend: one
   slice per `src/features/<name>`, then `components`, then a last slice that takes everything left:
   `lib`, `hooks`, `api`, `test`, `theme`, `layouts`, `i18n`, the files at the root of `src`, `e2e`,
   `scripts`, the root `*.ts` files); the rule is enforced by the last slice.
5. `mcp-server/` is in scope for the Ruff rules: the mirror test leaves no other way to change
   `select` without breaking someone else's branch.
6. Ruff is pinned to an exact version in PR 1, with Python 3.12 (decision 6).
7. A real bug found by a rule is fixed in that rule's PR, with test, patch bump and changelog.
8. ESLint's own warnings are not a separate target: its one `warn` rule is `no-explicit-any`, which
   E32 brings to zero.

## Decided by the owner (2026-12-11)

1. **A justified suppression is accepted** for a proven false positive: `# noqa: <rule>` or
   `biome-ignore <rule>: <reason>`, with the reason on the line, listed in the PR description. It
   covers E30 (the 27 sites already sanitised), the ESLint-waived sites of E31/E32, S608 on strings
   built from constants or that are not SQL, and the S104 server default. It is never used to skip a
   real finding.
2. **Migrations are exempt.** `backend/alembic/versions/**` is excluded in the configuration
   (`per-file-ignores`) from every rule that hits it; no historical migration is edited. E04 and E07,
   whose findings are all there, become configuration-only PRs; `alembic/script.py.mako` stays as it
   is. The exemption covers new migrations too, except S608: a new migration that builds SQL
   from values is a real finding (owner, 2026-12-14).
3. **Fake passwords in tests are exempt**: `tests/**` ignores S105 and S106 in both `pyproject.toml`
   files, as it does S107.
4. **Complexity: over 15 is an error, over 10 is a warning.** CI and the configuration files enforce
   15 (SonarQube's default). The post-edit hook also runs the rule at 10 and prints those findings as
   warnings, so new code tends to 10. A function over 15 that E33/E34 refactor is brought to 10 or
   less in the same pass, never left between 11 and 15. Warnings between 11 and 15 in code nobody
   touches stay; "zero warnings" means zero in CI and at SonarQube's threshold. If the company's
   SonarQube profile turns out to use another number, the owner says so.
5. **`scripts/*.py` is out of scope.**
6. **Python 3.12 is the minimum**, for `backend/` and `mcp-server/`, from PR 1.
7. **At most 50 places per PR** (2026-12-12), migrations and exempt test sites not counted. Epics are
   grouped up to 50; an epic over 50 goes alone. *Order of work* follows this rule.
8. **Subprocess calls in tests are exempt** (2026-12-13): `tests/**` ignores S603 and S607 in both
   `pyproject.toml` files; the rules stay on product code.

## Left to the builder

- The exact `extend-immutable-calls` list for B008.
- How the hook runs the second, lower complexity threshold (a second pass or an override on the
  command line), with its tests in `scripts/quality/*.test.cjs`. Trap: Ruff's C901 message carries
  the threshold ("(16 > 15)" against "(16 > 10)"), and `python-check.cjs:53-56` tells errors from
  warnings by the identical line, so a function over 15 would print twice; and once
  `max-complexity = 15` is in the configuration the hook reads 15 unless it overrides it.
- How each by-hand finding is fixed, and the slicing of E33 and E34 inside the areas named above.
- The wording of the board items when they close.

## Future Playwright type checks

Follow-up proposed during the MCP consent sync, outside the scope of E01–E35 and the sync.

- [ ] Add a dedicated TypeScript configuration for `frontend/playwright.config.ts` and all of `frontend/e2e/`, including `*.spec.ts`, `*.pw.ts`, shared fixtures and helpers. Keep the application build separate.
- [ ] Inventory and resolve existing diagnostics, including TS2345 at `frontend/e2e/fixtures.ts:151`. Verify all suites are included without suppressing errors.
- [ ] Once the full check passes locally, make it a required CI check and verify that a type error in a browser test fails the job.

## Feature map coverage

Most of this work changes no feature: it rewrites code in place and changes developer tooling. The
rows below are the relations of `.claude/rules/feature-map.md` §2a at the features an epic can
touch beyond form (E20: ArchiMate import; E21: Licensing, ADR & SoAW; E12: TurboLens).

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| 16 ArchiMate | 3 Metamodel admin (3→16, 16→3) | E20: the Archi native import parses with `defusedxml`; a hostile upload is refused instead of parsed. Mapping and viewpoint editor unchanged. |
| 16 ArchiMate | 18 Diagrams (16→18, 18→16) | Nothing: the diagram exchange import already uses `defusedxml`. |
| 16 ArchiMate | 17 Data Modeller (17→16) | Nothing: only reused UI components. |
| 16 ArchiMate | 21 Reports (21→16) | Nothing: shape mapping and viewpoint saving are not touched. |
| 11 Licensing | 10 Costs (11→10, 10→11), 42 Extensions (11→42), 2 Card page (2→11), 21 Reports (21→11), 28 Surveys (28→11) | E21 reads `licensing_migration.py:185-187`; nothing changes unless the closure is a real bug, and then only the migration of extension data, fixed with a regression test. |
| 23 ADR & SoAW | 2 Card page (2→23), 28 Todos, 29 Notifications, 18 Diagrams, 12 PPM (23→), 21 Reports (21→23), 25 TurboLens (25→23), 42 Extensions (42→23), 46 Demo data (46→23) | E21 reads `document_collab.py:183`; nothing changes unless it is a real bug, fixed with a regression test. |
| 25 TurboLens & Compliance | 23, 1, 4, 15, 3, 41, 29, 21 (25→), 2 (2→25), 24 (24→25), 46 (46→25) | E12: two enums in `turbolens.py` become `StrEnum` only if no caller depends on the old `str()` form; otherwise nothing. |
| 39 REST API, OpenAPI | (platform row, §2b) | Nothing: B008 is closed by configuration; a PR whose `scripts/dump_openapi.py` output differs has changed behaviour and stops. |
| 42 Extensions | (platform row, §2b; SDK frozen) | Nothing: no exported signature or SDK component type changes in E31, E32, E34. |
| 43 MCP server | (platform row, §2b) | Ruff rules reach `mcp-server/`; no tool, contract or guard-rail changes. |
| 44 Deploy | (platform row, §2b) | Nothing: no new dependency, image or environment variable. |
| 33 Users, roles, auth, SSO | 33→40, 33→8; 5→33, 32→33 | E22: nothing a caller sees. The SSO and password routes raise the same `HTTPException` status and detail, now with `__cause__` set. |
| 13 BPM | 13→4, 3, 28, 29, 21, 10; 2→13, 14→13, 32→13, 46→13 | E22 and review: a BPMN upload that is not UTF-8 is now a 400 instead of a 500 (regression test in `test_bpm.py`); the 400 also gains a cause. The parser is untouched. |
| 15 Reference catalogues | 15→1; 3→15, 25→15 | E22: nothing; the three catalogue fetch routes keep their 502. |
| 41 AI & ServiceNow | 41→10, 1, 12, 42; 25→41, 34→41, 40→41 | E26: nothing; the connection update compares with a named constant instead of a literal. |
