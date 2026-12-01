# Cost and licensing charts, Forecast and nightly recovery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Project ownership and the single test slot below override parallel execution suggestions.

**Goal:** Align the selected cost year, stack used and available licenses, offer planned-only Forecast in the Licensing report, and recover the requested backend mutation nightly without losing valid results.

**Architecture:** Retain the existing chart builders, report route/service, nullable DTOs and mutation wrapper. The frontend consumes the served response's year; the backend masks Forecast actuals in a read projection. The nightly repairs empty generated files and applies its existing memory limit only during opted-in pytest sessions.

**Tech Stack:** React, TypeScript, MUI 6, ECharts 6.1, Vitest/Testing Library, FastAPI, SQLAlchemy, pytest, pinned mutmut 3.8.1 and GitHub Actions.

**Spec:** [Approved design](../specs/2026-12-01-cost-license-charts-design.md), approved 2026-12-01 including Forecast and nightly scope.

**Status:** Independently reviewed and approved by the user on 2026-12-01 ("Confermo, procedi con il piano"). The recovery test gap was corrected before approval. Execution progress is tracked in the plan's ignored SDD ledger.

**Delivery scope, 2026-12-01:** The user stopped nightly work and further fix cycles and requested the PR at the current verified state. Tasks 1–4 are implemented and task-reviewed; Task 5 is excluded from this PR and preserved on local branch `codex/wip-nightly-recovery-20261201`. UI translations are complete; manual translations, refreshed screenshots, browser verification and the final branch review chain remain pending and must be stated in the PR.

## Global Constraints

- Primary checkout `C:/Users/tommaso.chiarella/chatgpt-work/software/turbo-ea`, branch `codex/fix-cost-license-charts`; no worktrees. `origin/main` rechecked at `f80c642bf3a975f31fe3b39a8854ead6ec214463` before planning.
- No schema/migration/data repair, new dependencies, automatic confirmations or permission changes. Preserve every existing API field, current-year-only carry-forward and Platform aggregation.
- Window `current-4 … current+1`; valid-schema integers above the window retain 400 `forecast_not_selectable`, below retain 400 `fiscal_year_out_of_range`; schema violations retain 422.
- Licensed 100 / actual 80 draws 80 used + 20 available. Actual null is unknown; overuse is not clipped. History keeps past/current actuals even when opened from Forecast.
- English UI/manual authored by implementers; nine locale siblings owned by `/translate`. No edits to protected instructions/rules without explicit per-file approval.
- Root owns Git and the test queue. Workers never stage/commit/push or touch GitHub. All tests/builds run one selection at a time; before using a shared stack, verify it is not already owned by another run. `scripts/test.sh` shares `turboea-test` across sessions.
- No local mutmut/Stryker/mutation commands, whole local suites, VAPT or tests on the owner's instance. Docs use `tea-docs`; browser tests use only `tea-e2e` on 18930.
- First reproduce each bug with a failing regression, then make the smallest fix. TDD selections precede new translation keys where possible; `/translate` and docs verification precede the final verification pass.
- Before every root commit: backend `ruff format .` and `ruff check .`, `trail check`, and `git diff --check`. Resolve failures rather than lowering guards or adding skips.

## Review Focus

1. Requests that resolve late or fail while the last response remains visible must not change its year semantics: Task 4 tests both directions.
2. A calendar change can reclassify saved actuals as Forecast without authorizing data loss: Task 3 reads current → Forecast → current and rechecks storage.
3. Missing actual, explicit zero, overuse and an absent historical cell are different states: Task 2 asserts values, labels and totals for each.
4. An empty generated module outside today's shard can break imports while its metadata holds valid verdicts: Task 5 repairs the file and preserves matching cached results.
5. Repeated pytest sessions can share mutmut's orchestrator, and PR runs do not opt into the nightly cap: Task 5 verifies cleanup, scope and opt-in independently.

## Execution and ownership

Execute Tasks 1–5 in order using `frontend-dev` for Tasks 1, 2 and 4 and `backend-dev` for Tasks 3 and 5. Each owner writes its tests and requests the root's exclusive test slot before running the named selection. A subsequent owner accommodates existing changes rather than reverting them. Root handles English manual integration/version/OpenAPI; `translator`, `docs-keeper` and `e2e-tester` own their project workflows in Task 6. Fresh reviewers only read code they did not write.

All backend selections below run from the repo root via `./scripts/test.sh --serial <paths>` in the Codex environment's Git Bash; paths are backend-relative. All frontend selections run from `frontend/` via `npm run test:run -- <paths>`. Record failing assertion and later passing summary under `.cache/cost-license/` without committing cache artifacts. A nonzero setup/import failure does not count as reproducing the intended regression.

### Task 1: Align the selected cost band and warning — frontend-dev

**Files:** Modify `frontend/src/features/cards/sections/costsYearBarsOption.ts`, `CostsSection.tsx` and their colocated `.test.ts` / `.test.tsx`; English `frontend/src/i18n/locales/en/cards.json`.

**Interfaces:** Preserve `buildCostsYearBarsOption(bars: CostYearBar[], selectedFy: number, o: CostsYearBarsOptions): EChartsCoreOption` and the section's public props. No changes to fiscal-year selection or cost DTOs.

- [x] Add a real ECharts SVG/SSR regression using test-local geometry extraction. With rows FY27 … FY22, FY26's band must contain the rendered FY26 label center and exclude FY25/FY27 centers; repeat for first/last rows, zero totals and RTL. Assert visual descending order and deep equality of the input before/after building options. Existing diagnostic scripts in `.cache/` may inform the test but are not dependencies.
- [x] Add section assertions for an unconfirmed selected year with `fallback_from=null` (no blank source phrase) and with an actual earlier source year (both selected/source years named).
- [x] Run only `src/features/cards/sections/costsYearBarsOption.test.ts src/features/cards/sections/CostsSection.test.tsx`; verify geometry/warning failures on the old code.
- [x] Reverse a copy inside the builder and set the category axis non-inverted, preserving external order, catalogue series, opacity, total labels and tooltips. Add a separate English translation key for the no-source warning; retain confirmation permissions/actions.
- [x] Rerun the same selection; root reviews the diff and commits the self-contained change after required commit checks.

### Task 2: Stack used and available licenses — frontend-dev

**Files:** `frontend/src/components/licensing/{pairBarsOption,pairHistoryOption,PairBars,PairHistory,licensePairs}` and their existing colocated tests; English `frontend/src/i18n/locales/en/cards.json`.

**Interfaces:** Retain `pairBarsOption(groups: PairGroup[], o: PairBarsOptions): EChartsCoreOption`, `pairHistoryOption(rows: PairHistoryRow[], o: PairHistoryOptions): EChartsCoreOption`, `pairHistoryRows(years: YearLicenses[], metric: string, key: string): PairHistoryRow[]` and `buildPairGroups(metrics, o): PairGroup[]`. Add translated `availableLabel` to both option objects and provide it at every caller; keep existing optional formatted-value overrides working. `PairHistoryRow` remains `{year, licensed: number|null, actual: number|null, forecast: boolean}`.

- [x] Add table-driven builder assertions: `(100,80) → (80,20)`, `(100,100) → (100,0)`, `(100,120) → (120,0)`, `(0,3) → (3,0)`, `(100,0) → (0,100)`. The segments share one stack and sum to `max(licensed,actual)`.
- [x] Assert null actual renders allocation as unknown rather than full availability; an absent historical cell remains absent, a stored zero remains present, and a Forecast cell ignores any supplied actual. Assert tooltip/end-label/legend terms and escaped catalogue labels remain coherent.
- [x] Add wrapper interaction assertions: clicking either segment and keyboard pair buttons call `onPick` with the same pair key. Keep history orientation, pair hues, independent metric scales, RTL and unconfined tooltips.
- [x] Run only `src/components/licensing/pairBarsOption.test.ts src/components/licensing/pairHistoryOption.test.ts src/components/licensing/PairBars.test.tsx src/components/licensing/PairHistory.test.tsx src/components/licensing/licensePairs.test.ts`; confirm meaningful failures before changing builders.
- [x] Replace overlay series with the two additive segments and neutral planned/unknown allocation where appropriate; update wrappers with translated labels and remove assumptions that tooltip series indices always mean a licensed/actual overlay.
- [x] Rerun that selection; root checks/commits. No additional cost-chart mode is required: runtime consumers of `PairBars` are only the Licensing section and Licensing report rows.

### Task 3: Permit read-only Forecast reporting — backend-dev

**Files:** `backend/app/services/license_report.py`, `backend/app/api/v1/reports.py`, `backend/tests/services/test_license_report.py`, `backend/tests/api/test_reports_licensing.py`; root regenerates `docs/api/openapi.json` with `backend/venv/Scripts/python.exe scripts/dump_openapi.py` from the repo root.

**Interfaces:** Preserve `async build_report(db, read_scope, *, user, card_types, metric, license_type, fy, group_by, card_id, hidden_attribute_keys=None) -> dict` and `_by_metric(results: list[MetricResult]) -> list[dict]`. Reuse `card_licenses.licensed_only(items: dict, years: int) -> dict` for a copied projection, without changing that helper or the card endpoint. Existing response schemas already permit null row `status` and `worst_pct`.

- [x] Add service regressions using existing `env`, `_card`, `_row`, `_report` helpers: own future row `(licensed=10, actual=15)` produces licensed 10 but actual/pct null, row status/worst_pct null, metric status `no_actual_data`, type status `no_data`, `worst_no_licence=False`; all response keys remain. Confirm the stored actual is still 15 using a fresh ORM read.
- [x] Add current → Forecast → current calendar reclassification; original actual/pct must reappear. A card with only a current row is absent in Forecast; a stored empty future row is included and confirmed. Preserve current carry-forward, past-only and Platform regressions.
- [x] Run only `tests/services/test_license_report.py` and observe the Forecast projection failures. Project items before `metric_results` for `fy == current+1`; set only row status/worst_pct null; preserve technical DTO fields and row inclusion logic. Rerun the same selection.
- [x] In API tests replace Forecast refusal with successful `current+1`; keep `current+2` and `current-5` 400 codes, precedence before card-type validation, 422 invalid/absolute-bound years, 403 without `licenses.view`, hidden-card omission/404, non-January FY and Platform stored-row-only behavior. Run only `tests/api/test_reports_licensing.py` to see old-route failures.
- [x] Extend the existing controller's upper window by one year and update its docstring; keep permission/scope gates. Rerun that API file. Root regenerates OpenAPI, checks no schema/migration/model diff and commits after required checks.

### Task 4: Display Forecast consistently in the report — frontend-dev

**Files:** `frontend/src/features/reports/{LicensingReport,LicensingCardRow,LicensingTable}.tsx` and their tests; relevant existing Licensing section integration tests; English `reports.json` only if an existing key cannot be reused.

**Interfaces:** Add explicit `forecast: boolean` to the existing row/table props and forward it through `RowBars`, `buildPairGroups` and `PairBars`. Make existing `LicensingTableRow.status` nullable to match `LicenseReportRow.status`; do not manufacture `"compliant"` for null. No DTO widening or new endpoint.

- [x] Add regressions for selectable/restored Forecast and planned-only expanded row/table. Status tiles, badges, actual, percentages and actual totals are absent. Licensed totals remain per metric; retain Platform aggregation and the existing full-history request.
- [x] Add delayed and rejected request cases in both directions. While old data stays visible, assert its served year/mode and requested-versus-served indication remain truthful. On receipt of Forecast, clear status filtering and invalidate only unavailable sort keys: `status`, `act:*`, `pct:*`, `tact:*`, and missing `lic:*`/`tlic:*`; retain a visible licensed-column sort. Fallback is `name` + `asc`.
- [x] Open history from Forecast and assert past/current actuals remain, only the future column is planned-only. Confirm both Application and IT Component use the shared stacks.
- [x] Run only `src/features/reports/LicensingReport.test.tsx src/features/reports/LicensingCardRow.test.tsx src/features/reports/LicensingTable.test.tsx src/features/cards/sections/LicensingSection.test.tsx src/features/cards/sections/LicensingSection.catalogue.test.tsx`; observe intended old-code failures.
- [x] Offer the complete shared year window, derive displayed `forecast` from `data.fiscal_year` and `data.current_fiscal_year`, propagate it to row/table and apply filter/sort changes when that payload becomes displayed. Derive sortable keys from actual `tablePairs/tableMetrics`; extra field columns are not currently sortable. Keep history independent of the report mode.
- [x] Rerun the selection, then affected-file ESLint and `npx tsc --noEmit --pretty false -p .`. Root checks/commits.

### Task 5: Recover nightly generation and scope its memory cap — backend-dev

**Files:** `scripts/mutation/mutmut_scope.py`, `scripts/mutation/harness.py`, `.github/workflows/mutation-nightly.yml`, `backend/tests/mutation_plugin.py`, `backend/tests/core/test_mutation_scripts.py`, `backend/tests/core/test_conftest_mutation.py`, `backend/tests/services/test_ci_workflow_mutation.py`, `scripts/mutation/README.md`.

**Interfaces:** Add `repair_empty_generated_modules(directory: Path) -> list[str]` in the wrapper, returning suite-relative paths repaired across the full backend generated source tree. Call before generation and after an error for backend, never mutate original source or valid `.meta`. Add `pytest_configure(config: pytest.Config) -> None` in the existing mutation plugin to manage the opted-in session limit with `config.add_cleanup`. Extend internal `harness.entry(..., files=(), *, phase: str|None=None) -> dict` compatibly, and `report_harness_failure(..., *, phase: str="clean") -> list[dict]`; old artifact entries without phase remain readable. Phase labels distinguish `generation`, `collection`, `stats`, `clean` and `unknown` based on actual captured output, not merely which wrapper call failed.

- [ ] Add mocked process/temporary-tree regressions: zero-byte generated module outside the shard, nonempty original, valid `.meta`/`.spans`, another valid module with verdicts. Resume regenerates the first, preserves matching-hash verdicts and the other module; legitimately empty originals stay. Add the same interrupted-module fixture with truncated/invalid `.py.meta`: invalidate only that damaged metadata, regenerate its results as pending and preserve the healthy module's verdicts byte-for-byte. Check post-error repair too. Treat a damaged module as pending until regeneration, not as newly measured or excluded from scope.
- [ ] Add diagnostic fixtures for generation `MemoryError`, pytest collection/stats errors from the preparation command, expected sentinel completion and an unknown failure. Real failures remain nonzero and appear in the correct harness phase; sentinel alone succeeds. Rendering must not call a generation failure a flaky-test race; preserve older/frontend/MCP entries.
- [ ] Run only `tests/core/test_mutation_scripts.py` (mocked tools, never mutmut). Then implement the targeted recovery and generation-error reporting; use the pinned wheel's observed mtime/copy2 mechanism and hash-preserving `.meta` merge. Rerun that file.
- [ ] Add plugin tests with mocked `resource`: both nightly `MUTMUT_VMEM_KB=3145728` and present `MUTANT_UNDER_TEST` are required; cover collection, stats, `""` clean, active mutant, no opt-in, ordinary pytest, invalid/non-positive value, unlimited and stricter inherited limits. Assert temporary soft limit `3*1024**3`, unchanged hard limit, restoration after success/error and two sessions in the same process. No test may lower the real runner's limits.
- [ ] Run only `tests/core/test_conftest_mutation.py`. Implement conditional resource import, limit parsing, save/restore via pytest cleanup, and preserve source-scan deselection. Rerun that file.
- [ ] Update the workflow guard to require both backend halves omit shell `ulimit` while retaining the opt-in; its MCP assertion still requires the existing shell limit. Run only `tests/services/test_ci_workflow_mutation.py`, change only the backend workflow shell cap, then rerun the file. Update mutation README to describe recovery and session-scoped limits. Root checks/commits; actual mutation validation waits for GitHub when publication is requested.

### Task 6: Documentation, final verification and independent review — project agents/root

**Files:** English `docs/guide/card-details.md`, `docs/guide/reports.md`; existing screenshot entries `103_report_licensing` and `104_card_licensing` in `scripts/screenshots/pages.ts` and affected cost-section captures; corresponding images/localized siblings via project agents. New browser spec `frontend/e2e/cost-license-charts.spec.ts`; existing shared e2e fixtures/support only if needed. Root owns `VERSION`, `CHANGELOG.md` and this plan's checkboxes.

- [ ] Update English manuals: one used/available bar, unknown actual/overuse, Forecast planning-only and stored-row-only report behavior. Reuse existing screenshots/contracts where they show the affected states; any new capture entry must have a matching manual image reference. Describe no database change. Bump once to minor `2.228.0` from current `2.227.0` for Forecast availability, with dated Added/Fixed changelog entries; reconcile only if main advances before publication.
- [ ] Root commits completed English/code inputs, then runs `/translate` with the project translator. Translator handles nine locales/manual siblings and parity report without Git. Root checks/commits translation output before the docs-keeper clean-tree checks.
- [ ] `docs-keeper` captures affected states on `tea-docs` and runs `scripts/docs/docker-docs.sh all`; strict MkDocs and image-entry contract must pass. Root commits reviewed docs/captures. Do not start e2e concurrently with this stack.
- [ ] Run final selections from Tasks 1–5 one at a time, affected i18n/guard tests, `npm run lint:biome` and affected-file ESLint/TypeScript. Refresh the checkout backend venv with `pip install -e ".[dev]" --upgrade --upgrade-strategy eager`, then `python -m mypy app/` from backend. Run no whole local suites. Record exact summaries; rerun only files affected by later fixes.
- [ ] `e2e-tester` writes the one proposed focused spec and runs `scripts/e2e/docker-e2e.sh all e2e/cost-license-charts.spec.ts`: Application/IT Component cost selection and warning; both card license stacks; report Forecast/table/list/history, then current year. Require disposable stack before writes, use fixture login, assertion waits and cleanup. Inspect real chart alignment/segments in browser, not only mocked options; capture evidence. Any product bug goes back to its named implementation owner and targeted tests. Tear down only the stack started by this task.
- [ ] Fresh `code-simplifier`, targeted reruns for its changes, fresh `code-reviewer` (`ponytail-review` once on the complete code/test diff), then fresh `security-reviewer` in order under the current project rules. Fix/retest all findings. Never run VAPT. Prior security waivers belonged to earlier work; obtain an explicit waiver before omitting the current static review.
- [ ] A fresh read-only rule-check agent compares touched paths with `.claude/rules/*`. Show concrete proposed factual updates one protected file at a time (cost axis, licensing stacks/Forecast, testing cap if affected); edit only after the user's explicit approval for that file. Ask about any actual new learning with its title/text before saving; do not save setup/status notes.
- [ ] Root presents the implemented diff and verification evidence. Do not push/create a PR, merge or deploy without the user's request. If publication is requested, update from main, rerun checks affected by changes, fill the repository PR template and use CI's mutation results/survivors; never run local mutations or post GitHub comments.

## Self-review

Every approved spec section maps to Tasks 1–5; delivery maps to Task 6. Each task has a failing regression, exact affected test selection and a passing rerun. No cross-task interface requires new DTO fields or a new dependency. Review Focus items are covered by explicit tests, and the nightly resource test uses a mock rather than changing the agent's own process limit. The only approval before execution is review of this concrete plan under the planning skill; protected-rule edits and publication remain later, separate user decisions.
