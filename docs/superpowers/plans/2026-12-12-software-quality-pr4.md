# Software quality PR 4 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ruff rules B018, S104, B007, UP035, UP037, UP042 and Biome `noUnusedImports` / `noUnusedVariables` are at zero and enforced by CI; `lint:biome` also lints `e2e`, `scripts` and the root `*.ts` files.

**Architecture:** 40 places. Most are a safe autofix (UP035, UP037, Biome unused) or a rename (B007). Three need a decision: B018 in the vulture whitelists and S104 are false positives, answered by `per-file-ignores` and `noqa` with a reason; UP042 changes what `str()` gives for two TurboLens enums, pinned by a new test. Then the codes join `select` in both `pyproject.toml`, and the two Biome rules join `lint:biome`.

**Tech Stack:** Ruff 0.17.6, Biome 2.6.8, pytest, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-11-software-quality-zero-lint-warnings-design.md` (PR 4: E15, E36, E11, E16, E05, E06, E12).

## Global Constraints

- Recounted on 2026-12-12, Ruff 0.17.6 `--target-version py312`, Biome 2.6.8: backend 29 (UP035 10, UP037 9, B007 5, B018 3, UP042 2), MCP 6 (S104 4, UP035 1, B018 1), frontend 5 (all in `src` tests). Migrations: 82 UP035, exempt.
- Each Ruff code goes into `select` in `backend/pyproject.toml` **and** `mcp-server/pyproject.toml`, same order (the mirror test).
- A suppression carries its reason on the line and is listed in the PR description (owner's decision 1).
- `lint:biome` lists the root files of `frontend/` by name, not as `*.ts` (npm does not expand a glob on Windows).
- SDK versions are frozen (`SDK_VERSION` 1.5, `UI_SDK_VERSION` 1.19): no exported signature of `app/services/extensions/` changes.
- Proof: `ruff check` clean in `backend/` and `mcp-server/`; `npm run lint:biome` and `npm run lint` clean.
- No `/VERSION` bump, no `CHANGELOG.md` entry: no behaviour a user can see changes.
- A mutation survivor is answered with a test, never with a pragma.
- Board after the merge: L18, L31, L15, L5, L13, L19 move to `DONE`; E36 (S104) has no Board item.

## Review Focus

1. UP042: `str(AnalysisType.COMPLIANCE)` goes from `"AnalysisType.COMPLIANCE"` to `"compliance"`, and so does an f-string without `.value`. Today the one formatted use is `f"{analysis_type.value} …"` (`turbolens.py:137`); the DB columns get the value either way.
2. B007 in `decision_standing.py:418`: `r` is unused, but `rows` must still be iterated in the same order (`for rid in rows`), or the standings come out in another order.
3. UP035 autofix moves names from `typing` to `collections.abc`; the `I` rule must re-sort the imports in the same pass, or CI's lint fails.
4. A wider `lint:biome` that finds an a11y error in `e2e` or `scripts` would block every frontend PR: checked clean today (41 files).
5. `noqa: S104` on the `--host` default must not change the default: the Dockerfile passes `--host`, a bare run still binds `0.0.0.0`, and `test_server_entrypoints.py:489` pins it.

---

### Task 1: the false positives (B018, S104)

**Files:**
- `backend/pyproject.toml`, `mcp-server/pyproject.toml` (`[tool.ruff.lint.per-file-ignores]`)
- `mcp-server/turbo_ea_mcp/server.py:10273`, `mcp-server/tests/test_logo_fetch_rules.py:156`, `mcp-server/tests/test_server_entrypoints.py:451,489`

- [ ] **Step 1:** In both `per-file-ignores`: `"vulture_whitelist.py" = ["B018"]` with the comment `# vulture counts a bare name as a use; that is the file's purpose`.
- [ ] **Step 2:** `server.py:10273`: `# noqa: S104 -- the container needs all interfaces; the Dockerfile passes --host`. The three test lines: `# noqa: S104 -- test data, nothing binds`.
- [ ] **Step 3:** `ruff check --select B018,S104 .` in `backend/` and `mcp-server/` → no findings; `cd mcp-server && venv/Scripts/python -m pytest tests/test_server_entrypoints.py tests/test_logo_fetch_rules.py -q` → PASS.
- [ ] **Step 4:** Commit "Mark the vulture whitelists and the MCP bind host as intended".

### Task 2: the autofixes (UP035, UP037)

**Files:** UP035 in `app/api/v1/turbolens.py`, `app/services/event_bus.py`, `app/services/extensions/{bridges,content_pack,events}.py`, `app/services/ppm_portfolio_service.py`, `app/services/ppm_providers.py`, `app/services/process_map_service.py`, `app/services/stakeholder_service.py`, `tests/seams.py`, `mcp-server/turbo_ea_mcp/mcp_extensions.py`. UP037 in `app/services/extensions/sdk.py` (3, dataclass fields nobody introspects), `ppm_portfolio_service.py` (2), `process_map_service.py` (2), `tests/services/test_capability_catalogue_service.py` (2); all four start with `from __future__ import annotations`, so nothing changes at runtime.

- [ ] **Step 0:** `backend/pyproject.toml:121`: add `"UP035"` to the migrations entry **before** the fix, so the autofix leaves the 82 migrations alone (decision 2).
- [ ] **Step 1:** In `backend/` and `mcp-server/`: `ruff check --select UP035,UP037,I --fix .` then `ruff format .`; `git diff --stat` shows no file under `alembic/versions/`, and only import lines and quotes move.
- [ ] **Step 2:** `./scripts/test.sh tests/services/test_event_bus.py tests/services/test_event_bus_extended.py tests/services/test_ppm_portfolio_grouping.py tests/services/test_ppm_card_filter_payload.py tests/services/test_ppm_providers.py tests/services/test_process_map_service.py tests/services/test_stakeholder_service.py tests/services/test_capability_catalogue_service.py tests/services/test_extension_sdk.py tests/services/test_extension_sdk_bridges.py tests/services/test_extension_content_pack.py tests/services/test_extension_events.py tests/api/test_turbolens_routes.py` → PASS. `cd mcp-server && venv/Scripts/python -m pytest -q` → PASS.
- [ ] **Step 3:** Commit "Import from collections.abc and drop needless quotes".

### Task 3: B007 by hand

- `app/services/decision_standing.py:418`: `for rid in rows:` (drop `.items()` and `r`).
- `app/services/license_import.py:275`: `for _r, card, year, metric, key in resolved:`.
- `app/services/seed_demo_extras.py:1199`: `for card_name, content, _days, reply_idx in COMMENT_DEFS:`.
- `app/services/workspace_io/entities.py:294`: `_kind_` → `_kind` (Ruff's dummy pattern does not accept a trailing underscore).
- `tests/api/test_stakeholder_roles_mutants.py:69`: `for _ in range(n):`.

- [ ] **Step 1:** Apply; `ruff format . && ruff check .` in `backend/` → clean, no B007.
- [ ] **Step 2:** `./scripts/test.sh tests/services/test_decision_standing.py tests/services/test_license_import.py tests/api/test_license_import_api.py tests/services/test_seed_demo.py tests/services/test_seed_demo_workspace.py tests/services/test_workspace_io_id_bearing_columns.py tests/services/test_workspace_io_roundtrip.py tests/api/test_stakeholder_roles_mutants.py` → PASS.
- [ ] **Step 3:** Commit "Name the unused loop variables".

### Task 4: UP042, the TurboLens enums

**Files:** `backend/app/api/v1/turbolens.py:72,85`; new test `backend/tests/services/test_turbolens_enums.py` (pure, no database).

- [ ] **Step 1:** Write `test_analysis_enums_format_as_their_value`: `str(AnalysisType.COMPLIANCE) == "compliance"`, `f"{AnalysisStatus.RUNNING}" == "running"`, `AnalysisType.COMPLIANCE == "compliance"`.
- [ ] **Step 2:** Run it → FAIL on the first assert (`"AnalysisType.COMPLIANCE"`).
- [ ] **Step 3:** `class AnalysisType(enum.StrEnum)` and `class AnalysisStatus(enum.StrEnum)`; `ruff format . && ruff check .` → clean.
- [ ] **Step 4:** `./scripts/test.sh tests/services/test_turbolens_enums.py tests/api/test_compliance_regulations.py tests/api/test_turbolens_routes.py` → PASS.
- [ ] **Step 5:** Commit "Make the TurboLens analysis enums StrEnum".

### Task 5: Biome unused imports and variables (E11)

**Files:**
- `frontend/src/features/cards/sections/historyChanges.test.ts:2`, `ea-delivery/RichTextEditor.test.tsx:342`, `reports/CostReport.branches.test.tsx:24,103`, `reports/CostReport.mutation.test.tsx:24`
- `frontend/package.json` (`lint:biome`), `Makefile:32-33`, `.github/workflows/ci.yml:751-752`, the spec E11 row (`ci.yml:736-737` → `751-752`)

- [ ] **Step 1:** Delete by hand (Biome's fixes are unsafe and would rename to `_x`, leaving dead code): the three unused imports; `const user = userEvent.setup();` at `RichTextEditor.test.tsx:342` (`userEvent` stays used elsewhere); `CELL_SIZES` and its comment at `CostReport.branches.test.tsx:102-103`. Then `npx biome lint --only=correctness/noUnusedImports --only=correctness/noUnusedVariables src` → no findings.
- [ ] **Step 2:** `lint:biome`: add `--only=correctness/noUnusedImports --only=correctness/noUnusedVariables`, and the paths `src e2e scripts playwright.config.ts vite.config.ts vitest.config.ts vitest.race-sweep.config.ts vitest.race.config.ts vitest.stryker.config.ts`. `biome.json` `files.includes` takes `.ts`/`.tsx` only, so the seven `.mjs` files in `scripts/` stay unlinted: "zero on `scripts`" means its `.ts` files.
- [ ] **Step 3:** `Makefile` `lint-frontend`: `cd frontend && npm run lint && npm run lint:biome`, description "Lint frontend (eslint + biome)".
- [ ] **Step 4:** `ci.yml:751-752` comment: "Biome enforces only the rules the code already meets: the five accessibility rules and the unused imports and variables (frontend/biome.json has them as errors); a rule joins when it is at zero."
- [ ] **Step 5:** `npm run lint:biome` and `npm run lint` → clean; `npm run test:run -- <the four test files>` → PASS.
- [ ] **Step 6:** Commit "Remove unused test imports and lint e2e and scripts with Biome".

### Task 6: enforce

- [ ] **Step 1:** Add `"B018", "S104", "B007", "UP035", "UP037", "UP042",` to both `select` lists.
- [ ] **Step 2:** `ruff format --check . && ruff check .` in `backend/` and `mcp-server/` → clean; `cd mcp-server && venv/Scripts/python -m pytest tests/test_vulture_gate.py -q` → PASS.
- [ ] **Step 3:** From `backend/`: `pip install -e ".[dev]" --upgrade --upgrade-strategy eager` then `python -m mypy app/` → no new error (StrEnum, moved imports).
- [ ] **Step 4:** Commit "Enforce B018, S104, B007, UP035, UP037 and UP042".

### Task 7: CLAUDE.md and AGENTS.md (only with the owner's yes)

Line 82 lists CI's Ruff rules and the Biome line says "five accessibility rules" on `frontend/src`. With the owner's yes, both files: line 82 gains the six codes; the Biome line becomes "seven rules (five accessibility, unused imports and variables) on `src`, `e2e`, `scripts` and the root config files". Without a yes, nothing (the spec leaves it to E35). `diff CLAUDE.md AGENTS.md` → empty; `test_agent_instructions_budget.py` → PASS. `SETUP.md:226` also says "five accessibility rules"; it waits for E35 like the rest.

The spec's E11 row cites `ci.yml:736-737`; the lines are now 751-752: corrected in the spec in Task 5's commit.

## Feature map coverage

One row per touched feature; the Related column names every §2a relation that starts or ends there (on 2026-12-12).

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 25 TurboLens & Compliance | →23, →1, →4, →15, →3, →41, →29, →21; 2→, 24→, 46→ | `str()` of two enums gives the value; no caller formats them without `.value`, the DB columns and API payloads carry the same strings; pinned by a test | 4 |
| 23 ADR & SoAW | →28, →29, →18, →12; 2→, 21→, 25→, 42→, 46→ | `decision_standing.py` loop renamed; same rows in the same order, same standings | 3 |
| 11 Licensing | →10, →42; 2→, 10→, 21→, 28→ | `license_import.py` loop variable renamed; import rules and duplicate count unchanged | 3 |
| 36 Workspace transfer | 10→, 42→ | `entities.py` loop variable renamed; export columns unchanged | 3 |
| 46 Demo data | →25, →23, →13 | `seed_demo_extras.py` loop variable renamed; same demo comments | 3 |
| 42 Extensions | →1, →36, →23, →24, →28, →18, →43; 1→, 2→, 3→, 11→, 29→, 31→, 34→, 41→ | Import lines (`bridges.py`, `content_pack.py`, `events.py`) and annotation quotes (`sdk.py`, dataclass fields) only; no exported signature, SDK frozen | 2 |
| 12 PPM / Initiatives | →10, →32, →27, →4, →1, →28, →29, →2, →24, →21, →34; 1→, 2→, 3→, 23→, 27→, 32→, 37→, 41→ | Import lines and quotes in `ppm_portfolio_service.py`, `ppm_providers.py`; nothing at runtime | 2 |
| 13 BPM | →4, →3, →28, →29, →21, →10; 2→, 14→, 32→, 46→ | Import lines and quotes in `process_map_service.py`; nothing at runtime | 2 |
| 5 Stakeholders & roles | →8, →6, →33; 2→, 3→, 8→, 28→, 32→ | Import line in `stakeholder_service.py`; nothing at runtime | 2 |
| 30 Live updates, 29 Notifications, 35 Audit & history | 30: →1, →17, →43, →44; 2→, 29→. 29: →42, →30 and its callers. 35: 1→, 26→, 27→ | Import line in `event_bus.py`, which feeds all three; nothing at runtime | 2 |
| 43 MCP server | 30→, 42→ | `noqa` on the bind host, one import line in `mcp_extensions.py`; no tool, contract or guard-rail changes | 1, 2 |
| 44 Deploy | 30→ | Nothing: the `--host` default stays `0.0.0.0`, no image or variable changes | 1 |
| 39 REST API, OpenAPI | (platform row) | Nothing: no route or schema changes | - |
| 16, 11 (E21), 23 (E21), 42 (E31/E32/E34) | (spec rows) | Not in this PR | - |

Rule files read before the change (§3): `turbolens-grc.md`, `ai-and-integrations.md` (25); `db-sessions-events-audit.md`, `uploads.md`, `extensions-backend.md` (23); `licensing-items.md`, `cost-fiscal-year.md` (11, 12); `workspace-transfer.md` (36); `settings-and-seed.md`, `docs.md`, `bpm.md`, `ppm.md` (46, 13, 12); `extensions-backend.md`, `extensions-sdk-bridges.md`, `extensions-ui.md` (42); `card-read-scope.md` (5); `mcp-server.md` (43); `deploy.md`, `release-audit.md` (44); `testing-ci.md`.

## Agent's calls

- B018 is answered by `per-file-ignores` on the two whitelist files, not by rewriting them: a bare name is how vulture counts a use (spec E15).
- S104 is `noqa` on four lines, not a `per-file-ignores` on `tests/**`, so a real bind in a test would still be reported.
- UP042 is applied, not suppressed: no caller depends on the old `str()` form (read on 2026-12-12).
- `make lint-frontend` runs both linters, so a local run matches CI.
