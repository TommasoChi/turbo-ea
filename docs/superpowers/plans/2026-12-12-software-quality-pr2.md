# Software quality PR 2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** CI runs the post-edit hook's own tests (`scripts/quality/*.test.cjs`), and the redundant `replace("_", "")` that PR 1's mutation gate showed as an equivalent survivor is removed.

**Architecture:** A new `quality_hooks` path filter in the `changes` job of `ci.yml`, and one new step in the existing `tooling-tests` job ("Project Tooling Tests", already a required check), the same shape as the screenshot step. The guard `backend/tests/services/test_ci_path_gates.py` learns the new filter and step first (red), then the workflow follows (green).

**Tech Stack:** GitHub Actions, `node --test`, Ruff 0.17.6, Biome (`frontend/node_modules`), pytest.

**Spec:** `docs/superpowers/specs/2026-12-11-software-quality-zero-lint-warnings-design.md` (E01 part 2; owner decision on 2026-12-12: the PR 1 survivor is fixed here).

## Global Constraints

- Ruff installed in CI is exactly `ruff==0.17.6` (the PR 1 pin; `test_ci_and_pre_commit_install_the_pinned_ruff` reads `ci.yml`).
- Filter paths (spec): `scripts/quality/**`, `backend/pyproject.toml`, `frontend/biome.json`, `frontend/package.json`; plus `frontend/package-lock.json`, because `npm ci` installs from it (agent's call).
- The new change output also turns on when `ci` changes (`test_ci_workflow_change_enables_each_tooling_step`).
- The step runs inside `tooling-tests`, never as a new job: no new required check, no change to branch protection or `CONTRIBUTING.md`.
- No `/VERSION` bump, no `CHANGELOG.md` entry: no runtime effect except the dead-code removal, which changes no behaviour.
- `.codex/*` is never edited.

## Review Focus

1. The hook tests have never run on Linux (spec): path separators, `spawnSync` of `ruff` from PATH (no `backend/venv`), Biome resolved from `frontend/node_modules`. Expect a first red run; the fix goes in the test or the script, never a skip.
2. The `ruffExecutable` fallback to `ruff` on PATH: CI must have the pinned Ruff on PATH before the step.
3. `frontend/package.json` and `backend/pyproject.toml` are already in other filters; adding them to `quality_hooks` must not change what the other jobs run.
4. The verdict cache parses every pattern in `filters:`; only `dir/**` and exact paths are understood (`test_every_pattern_in_ci_yml_is_a_form_the_matcher_supports`).
5. `Decimal` accepts `_` in a numeric string, so removing `replace("_", "")` keeps `1_000.5` → `Decimal("1000.5")` (the PR 1 test already pins it).

---

### Task 1: Remove the redundant underscore strip

**Files:**
- Modify: `backend/app/services/ppm_fields.py:411`
- Test: `backend/tests/services/test_ppm_fields_formula_forms.py::test_underscore_decimal_literal_keeps_its_source_digits` (exists, unchanged)

- [ ] **Step 1:** Run the existing test: PASS.
- [ ] **Step 2:** `node.decimal_value = Decimal(literal)  # type: ignore[attr-defined]`; keep the comment above it.
- [ ] **Step 3:** Run `./scripts/test.sh tests/services/test_ppm_fields.py tests/services/test_ppm_fields_formula_forms.py` → PASS; `ruff format . && ruff check .` from `backend/` → clean.
- [ ] **Step 4:** Commit "Drop the redundant underscore strip in PPM formula literals".

### Task 2: Guard first, then the CI step

**Files:**
- Modify: `backend/tests/services/test_ci_path_gates.py` (`TOOLING_INPUTS`, the output list of `test_ci_workflow_change_enables_each_tooling_step`, the command list of `test_tooling_suite_runs_only_for_its_inputs`)
- Modify: `.github/workflows/ci.yml` (`changes` outputs and `filters:`, `tooling-tests` `if:` and steps)

- [ ] **Step 1: Failing guard.** Add to `TOOLING_INPUTS`: `("scripts/quality/python-check.cjs", "quality_hooks")`, `("scripts/quality/frontend-check.test.cjs", "quality_hooks")`, `("backend/pyproject.toml", "quality_hooks")`, `("frontend/biome.json", "quality_hooks")`, `("frontend/package.json", "quality_hooks")`, `("frontend/package-lock.json", "quality_hooks")`. Add `"quality_hooks"` to the output list. Add the commands `('pip install "ruff==0.17.6"', "quality_hooks")`, `("npm ci --prefix frontend", "quality_hooks")`, `("node --test scripts/quality/", "quality_hooks")`.
- [ ] **Step 2:** `./scripts/test.sh tests/services/test_ci_path_gates.py` → FAIL on the new rows only.
- [ ] **Step 3: Workflow.** In `changes`: output `quality_hooks: ${{ steps.filter.outputs.quality_hooks == 'true' || steps.filter.outputs.ci == 'true' }}` and filter `quality_hooks:` with the five paths. In `tooling-tests`: add `needs.changes.outputs.quality_hooks == 'true'` to the job `if:`, to `setup-python` and to `setup-node`; add a step "Test the post-edit lint hooks" with `if: needs.changes.outputs.quality_hooks == 'true'` that runs, in order, `pip install "ruff==0.17.6"`, `npm ci --prefix frontend`, `node --test scripts/quality/`.
- [ ] **Step 4:** Re-run the guard → PASS. Also run `tests/services/test_ci_workflow_verdicts.py tests/core/test_ci_verdicts.py tests/services/test_ci_workflow_sharding.py` → PASS, and `mcp-server/tests/test_vulture_gate.py` (it reads `ci.yml`) → PASS.
- [ ] **Step 5:** Locally `node --test scripts/quality/` → PASS (Windows only; Linux is proved by CI).
- [ ] **Step 6:** Commit "Run the post-edit hook tests in CI".

### Task 3: First Linux run

- [ ] Push and read `Project Tooling Tests`. A red run: fix the cause in `scripts/quality/` or its tests (Review Focus 1-2), re-run locally, commit. No skip, no `continue-on-error`.

## Feature map coverage

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 12 PPM / Initiatives | 27 Calculations | The PPM legacy evaluator stores the same `Decimal` for a numeric literal; behaviour unchanged | 1 |
| 12 PPM / Initiatives | 10, 32, 4, 1, 28, 29, 2, 24, 21, 34 | Not touched: only the literal-to-Decimal line changes | 1 |
| 39 REST / OpenAPI / OData | - | No route changes | - |
| 44 Deploy | - | No image, compose or Helm change; CI job only | 2 |

Rule files read: `ppm.md`, `calculations.md`, `testing-ci.md`.

## Agent's calls

- `frontend/package-lock.json` added to the filter (spec lists four paths): `npm ci` reads it.
- One step with three commands rather than three steps: keeps the guard's per-command check, smaller diff.
