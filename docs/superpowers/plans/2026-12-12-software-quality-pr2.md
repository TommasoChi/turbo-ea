# Software quality PR 2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** CI runs the post-edit hook's own tests (`scripts/quality/*.test.cjs`), and the redundant `replace("_", "")` that PR 1's mutation gate showed as an equivalent survivor is removed.

**Architecture:** A new `quality_hooks` path filter in the `changes` job of `ci.yml`, and one new step in the existing `tooling-tests` job ("Project Tooling Tests", already a required check), the same shape as the screenshot step. The guard `backend/tests/services/test_ci_path_gates.py` learns the new filter and step first (red), then the workflow follows (green). The Ruff pin test learns that every `ruff==` in `ci.yml` must equal the pin.

**Tech Stack:** GitHub Actions, `node --test` (Node 24 in CI), Ruff 0.17.6, Biome (`frontend/node_modules`), pytest.

**Spec:** `docs/superpowers/specs/2026-12-11-software-quality-zero-lint-warnings-design.md` (E01 part 2). Owner decision of 2026-12-12, recorded here and not in the spec: the PR 1 survivor is fixed in this PR.

## Global Constraints

- Ruff installed in CI is exactly the pin of `backend/pyproject.toml` (`ruff==0.17.6`), in every place `ci.yml` installs it.
- Filter paths (spec): `scripts/quality/**`, `backend/pyproject.toml`, `frontend/biome.json`, `frontend/package.json`; plus `frontend/package-lock.json` (agent's call, below).
- The new change output also turns on when `ci` changes (`test_ci_workflow_change_enables_each_tooling_step`).
- The step runs inside `tooling-tests`, never as a new job: no new required check, no change to branch protection or `CONTRIBUTING.md`.
- The test command is the spec's: `node --test scripts/quality/*.test.cjs`.
- No `/VERSION` bump, no `CHANGELOG.md` entry: the only product line removed changes no behaviour.
- `.codex/*` is never edited.

## Review Focus

1. The hook tests have never run on Linux (spec): path separators, `ruff` from PATH (the fixtures have no venv, so `ruffExecutable` falls back to PATH), Biome from `frontend/node_modules` (the lockfile has `@biomejs/cli-linux-x64`). Expect a first red run; the fix goes in the test or the script, never a skip.
2. A Ruff bump that moves `pyproject.toml` and the backend lint job but forgets the new step: Task 2 makes the pin test check every `ruff==` in `ci.yml`.
3. `frontend/package.json` and `backend/pyproject.toml` are already in other filters; adding them to `quality_hooks` must not change what the other jobs run.
4. The verdict cache parses every pattern in `filters:`; only `dir/**` and exact paths are understood (`test_every_pattern_in_ci_yml_is_a_form_the_matcher_supports`).
5. `Decimal` accepts `_` between digits, exponent included, so removing `replace("_", "")` keeps `1_000.5` → `Decimal("1000.5")` and `1_0e1_0` → `Decimal("1.0E+11")`.

---

### Task 1: Remove the redundant underscore strip

**Files:**
- Modify: `backend/app/services/ppm_fields.py:411`
- Test: `backend/tests/services/test_ppm_fields_formula_forms.py::test_underscore_decimal_literal_keeps_its_source_digits`

- [ ] **Step 1:** Parametrize the existing test over `("1_000.5", Decimal("1000.5"))` and `("1_0e1_0", Decimal("1.0E+11"))`; keep the `isinstance(value, Decimal)` assertion. Run it: PASS on both (the change is equivalent, so no red step).
- [ ] **Step 2:** `node.decimal_value = Decimal(literal)  # type: ignore[attr-defined]`; keep the comment above it.
- [ ] **Step 3:** `./scripts/test.sh tests/services/test_ppm_fields.py tests/services/test_ppm_fields_formula_forms.py` → PASS; from `backend/`: `ruff format . && ruff check .` → clean.
- [ ] **Step 4:** Commit "Drop the redundant underscore strip in PPM formula literals".

### Task 2: Guards first, then the CI step

**Files:**
- Modify: `backend/tests/services/test_ci_path_gates.py` (`TOOLING_INPUTS`, the output list of `test_ci_workflow_change_enables_each_tooling_step`, the command list of `test_tooling_suite_runs_only_for_its_inputs`)
- Modify: `mcp-server/tests/test_vulture_gate.py::test_ci_and_pre_commit_install_the_pinned_ruff`
- Modify: `.github/workflows/ci.yml` (`changes` outputs and `filters:`, `tooling-tests` `if:` and steps)

- [ ] **Step 1: Failing guards.**
  - `TOOLING_INPUTS` += `("scripts/quality/python-check.cjs", "quality_hooks")`, `("scripts/quality/frontend-check.test.cjs", "quality_hooks")`, `("backend/pyproject.toml", "quality_hooks")`, `("frontend/biome.json", "quality_hooks")`, `("frontend/package.json", "quality_hooks")`, `("frontend/package-lock.json", "quality_hooks")`.
  - Output list += `"quality_hooks"`.
  - Command list += `("npm ci --prefix frontend", "quality_hooks")`, `("node --test scripts/quality/*.test.cjs", "quality_hooks")`, and the Ruff install as `('pip install "ruff==', "quality_hooks")` (the version is checked by the pin test, not here).
  - Pin test: every `ruff==X` found in `ci.yml` (`re.findall(r'"ruff==([^"]+)"', ...)`) equals the backend pin, and there are at least two (backend lint and the new step).
- [ ] **Step 2:** `./scripts/test.sh tests/services/test_ci_path_gates.py` → FAIL on the new rows only; `cd mcp-server && venv/Scripts/python -m pytest tests/test_vulture_gate.py -q` → FAIL on the count.
- [ ] **Step 3: Workflow.** In `changes`: output `quality_hooks: ${{ steps.filter.outputs.quality_hooks == 'true' || steps.filter.outputs.ci == 'true' }}` and filter `quality_hooks:` with the five paths. In `tooling-tests`: add `needs.changes.outputs.quality_hooks == 'true'` to the job `if:`, to `setup-python` and to `setup-node`; add a step "Test the post-edit lint hooks" with `if: needs.changes.outputs.quality_hooks == 'true'` that runs, in order, `pip install "ruff==0.17.6"`, `npm ci --prefix frontend`, `node --test scripts/quality/*.test.cjs`.
- [ ] **Step 4:** Re-run both guards → PASS. Also `./scripts/test.sh tests/services/test_ci_workflow_verdicts.py tests/core/test_ci_verdicts.py tests/services/test_ci_workflow_sharding.py` → PASS.
- [ ] **Step 5:** Locally `node --test scripts/quality/*.test.cjs` → PASS (Windows only; Linux is proved by CI).
- [ ] **Step 6:** Commit "Run the post-edit hook tests in CI".

### Task 3: First Linux run

- [ ] Push and read `Project Tooling Tests`. A red run: fix the cause in `scripts/quality/` or its tests (Review Focus 1), re-run locally, commit. No skip, no `continue-on-error`.

## Feature map coverage

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 12 PPM / Initiatives | 27 Calculations | The PPM legacy evaluator stores the same `Decimal` for a numeric literal; behaviour unchanged | 1 |
| 12 PPM / Initiatives | 10, 32, 4, 1, 28, 29, 2, 24, 21, 34 (outgoing) | Nothing: only the literal-to-Decimal line changes, no call to these features moves | 1 |
| 1, 2, 3, 23, 27, 32, 37, 41 (incoming) | 12 PPM / Initiatives | Nothing: every caller of a PPM formula gets the same `Decimal` as before | 1 |
| CI (not a feature of the map) | - | The new step runs tests of repo tooling; no feature changes | - (nothing to deliver) |

Rule files read: `ppm.md`, `cost-fiscal-year.md`, `calculations.md`, `testing-ci.md`.

## Agent's calls

- `frontend/package-lock.json` added to the filter (spec lists four paths): `npm ci` installs from it, so a Biome bump by Dependabot runs the hook tests. Cost: one uncached `npm ci` on such PRs.
- The spec says the verdict-cache guards "move with it". They do not need edits: `tooling-tests` is in no `GROUPS` entry of `scripts/ci/verdicts.py`, and the new patterns are forms `compile_pattern` supports. Task 2 only re-runs them.
- One step with three commands rather than three steps: the guard checks each command inside its step, the diff stays small.
- The Ruff version in the new step is checked by the pin test (every `ruff==` in `ci.yml`), not hard-coded in the path guard.
