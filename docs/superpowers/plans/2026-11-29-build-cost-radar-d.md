# Build cost Radar view (PR D) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the Radar view (R18) to the Build cost report: two radars with their selectors, legend, Min / Max indicator and bars fallback.

**Architecture:** The build-cost endpoint gains, on page 1, a field catalogue for the selectors, and on every row and initiative the values the radars group by (line select / calculated-text values with inheritance, initiative single-select values, the Organization from `build_group_map`). The client aggregates in a pure `radarModel.ts`, and `BuildCostRadar.tsx` draws it; `ReportShell` gains a Chart + extra views switch without a Table button.

**Tech Stack:** FastAPI, SQLAlchemy async, Pydantic v2; React 19, MUI 6, ECharts via `components/charts/EChart.tsx`, Vitest; Playwright on `tea-e2e`.

**Spec:** `docs/superpowers/specs/2026-11-26-build-cost-report-design.md` — R18 and its "R18 build decisions for PR D" (binding), plus R17 / R19 and the "Agent's calls" lines that name PR D.

## Global Constraints

- Endpoint access unchanged: `ppm.view` only, never `costs.view`; `CardReadScope` mode `"module"`; rows only for `card_ids_with_cost_access` initiatives.
- A card the caller cannot read does not exist: no id, no name in any new field; its initiative goes to "Unspecified" (`null`).
- A protected calculation (`UNAVAILABLE` from `ppm_field_values`) never leaves the server; it reads `null`.
- Radar 1 stacks series per spoke; Radar 2 draws measure + references as independent polygons (Cost → Cost, Budget; Invoiced → Invoiced, Cost, Budget).
- Provider spokes: budget line → its own (parent) Provider; cost line and its invoices → effective Provider. Organization spokes: `build_group_map(db, ids, "Organization", read_scope=...)`.
- Spoke fields: Initiative `single_select` fields of non-hidden sections, plus Provider and Organization. Series fields: PML `select` and `calculated` with `result_type == "text"` of the `budget` and `cost_item` sections, plus Category (default). Measure Budget offers budget-section fields and Category only.
- Inheritance: cost line ← its budget line's budget-section values; invoice ← its cost line's and that budget line's values.
- Spokes = active options + inactive options with data + "Unspecified" when some value is missing; at most 12 + "Other". Series at most 6 + "Other".
- Min / Max over spokes > 0; spokes ≤ 0 listed; spread (max ÷ min) "n/a" when no spoke > 0.
- Scale: Radar 1 Total = measure over visible series and all spokes, Subtotal = largest visible stacked spoke; Radar 2 Total = largest drawn polygon total, Subtotal = highest drawn point.
- Fewer than 3 spokes → grouped bars, same legend, Min / Max kept. Radar ignores Group by. Legend selection resets on series-field or measure change, kept on year / filter change; not saved.
- Saved report keeps the view and the six selectors; an unknown field falls back to the default.
- Amounts summed in cents (`toCents`); colours from `useEChartsTheme`; no hex; MUI 6; every string a key in `en/ppm.json` (`buildCost.radar.*`).
- No new route, no migration. OpenAPI regenerated (response schema changes).

## Review Focus

1. An initiative related to two Organizations — counted once, under the first by `build_group_map` order, never on both spokes (Task 1 test).
2. A select option deleted or deactivated in admin while lines still carry its id — the spoke/series shows under the option's label marked inactive, or "Unspecified" when the id is unknown, never a raw id (Task 1 catalogue test + Task 3 model test).
3. Every spoke at zero (forecast year, measure Cost) — no division by zero in scale or spread; R19 message (Task 3 + Task 4 tests).
4. A legend entry hidden then the series field changed — the selection resets, Min / Max follows the visible series (Task 4 test).
5. A saved report whose spoke field was deleted — falls back to the default spoke field without error (Task 4 test).

---

### Task 1: Radar data on the build-cost response (backend-dev)

**Files:**
- Create: `backend/app/services/ppm_financial_context.py` (move `_financial_standard` and `_budget_standard` from `api/v1/ppm.py` here as `financial_standard(row) -> dict` and `budget_standard(budget, initiative, provider) -> dict`; `api/v1/ppm.py` imports them; behaviour identical)
- Create: `backend/app/services/ppm_build_cost_radar.py`
- Modify: `backend/app/schemas/ppm.py` (`PpmBuildCostRow`, `PpmBuildCostInitiative`, `PpmBuildCostOut`, new `PpmRadarOption`, `PpmRadarField`, `PpmRadarCatalogue`)
- Modify: `backend/app/services/ppm_build_cost.py` (fill the new fields), `backend/app/api/v1/ppm_reports.py` (only if the handler must pass new inputs)
- Test: `backend/tests/services/test_ppm_build_cost_radar.py`, `backend/tests/api/test_ppm_build_cost.py`; regenerate `docs/api/openapi.json`

**Interfaces:**
- Produces (schemas):
  - `PpmRadarOption(id: str, label: str, active: bool)`
  - `PpmRadarField(key: str, label: str, source: Literal["initiative", "provider", "organization", "budget", "cost_item", "category"], kind: Literal["select", "text"], options: list[PpmRadarOption])` — for `provider` / `organization` / `text`, `options` is empty (values are names / free text).
  - `PpmRadarCatalogue(spoke_fields: list[PpmRadarField], series_fields: list[PpmRadarField])`
  - `PpmBuildCostRow.fields: dict[str, str | None] = {}` — key = series field key (`budget:<key>` / `cost_item:<key>`), value = option id (select) or text (calculated), `None` = Unspecified; inheritance applied.
  - `PpmBuildCostInitiative.fields: dict[str, str | None] = {}` (Initiative single-select option ids, `None` when empty or hidden by the subtype) and `organization_id: str | None`, `organization_name: str | None`.
  - `PpmBuildCostOut.radar: PpmRadarCatalogue | None = None` (page 1 only, like `initiatives`).
- Field keys are namespaced: `initiative:<key>`, `provider`, `organization`, `budget:<key>`, `cost_item:<key>`, `category`.

- [ ] **Step 1: Write failing tests**
  - services: `test_catalogue_offers_initiative_single_selects_of_visible_sections` (multiple_select, boolean and fields of a hidden section absent; `provider`, `organization` present), `test_catalogue_series_select_and_text_calculated_only` (number-calculated, card_reference, inactive fields absent; `category` first), `test_catalogue_keeps_inactive_options_flagged` (`active: False`).
  - services: `test_cost_inherits_budget_values_and_invoice_inherits_both`, `test_unavailable_calculation_reads_none`.
  - api: `test_radar_catalogue_on_page_one_only`, `test_initiative_fields_and_hidden_subtype_field_is_none`, `test_organization_first_by_group_map_order_counted_once` (initiative related to two Organizations → one `organization_id`), `test_hidden_organization_is_none_no_id_or_name` (assert the hidden card's id and name nowhere in the response text), `test_row_fields_for_budget_cost_invoice`, `test_viewer_without_cost_access_gets_no_radar_values` (empty rows / initiatives).
- [ ] **Step 2: Run** `./scripts/test.sh tests/services/test_ppm_build_cost_radar.py tests/api/test_ppm_build_cost.py` (check `docker ps` for `turboea-test` first); expect FAIL.
- [ ] **Step 3: Implement.** Initiative fields from the Initiative `CardType.fields_schema` sections not hidden in `section_config`, field `type == "single_select"`; subtype hidden fields from the type's subtype config. Line values: load `load_section(db, "budget")` / `"cost_item"`, select fields read `field_values[key]`, calculated text through `ppm_field_values.project_many` with `financial_standard` / `budget_standard` and the provider contexts from `project_providers`; map `UNAVAILABLE` to `None`. Organization via `build_group_map`.
- [ ] **Step 4: Run** the tests above, `ruff format . && ruff check .`, `python -m mypy app/`; regenerate OpenAPI (`python scripts/dump_openapi.py` from `backend/`).
- [ ] **Step 5: Commit (session)** `feat(ppm): radar values and field catalogue on the build-cost response`.

### Task 2: Radar registration and a shell view switch without Table (frontend-dev)

**Files:**
- Modify: `frontend/src/components/charts/EChart.tsx` (register `RadarChart`, `RadarComponent`), `EChart.test.tsx` (registration list)
- Modify: `frontend/src/features/reports/ReportShell.tsx` (new prop `tableView?: boolean`, default `true`), `ReportShell.test.tsx`
- Modify: `frontend/src/types/index.ts` (the Task 1 schema fields: `BuildCostRow.fields`, `BuildCostInitiative.fields`, `organization_id`, `organization_name`, `BuildCostResponse.radar`, `RadarField`, `RadarOption`, `RadarCatalogue`)

**Interfaces:**
- Produces: `ReportShell` with `tableView={false}` shows the view toggle when `onViewChange` and `extraViews` are set, with Chart + extra views and no Table button; the export menu behaves as with `hasTableToggle={false}`.
- [ ] **Step 1: Failing tests**: `registers the radar chart and component`; `with tableView false shows Chart and extra views, no Table button`; `tableView false keeps the export menu of a chart-only report`; existing shell tests unchanged.
- [ ] **Step 2: Run** `npx vitest run src/components/charts/EChart.test.tsx src/features/reports/ReportShell.test.tsx`; FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** them, `npx vitest related src/features/reports/ReportShell.tsx --run`, `tsc`, `npm run lint:biome`.
- [ ] **Step 5: Commit (session)** `feat(reports): radar chart registered; report shell views without Table`.

### Task 3: Radar model (frontend-dev)

**Files:**
- Create: `frontend/src/features/ppm/radarModel.ts`, `radarModel.test.ts`

**Interfaces:**
- Consumes: Task 2 types; `toCents` from `buildCostModel.ts`.
- Produces:
  ```ts
  export type RadarMeasure = "initiatives" | "budget" | "cost" | "invoiced";
  export type Radar2Measure = "cost" | "invoiced";
  export type RadarScale = "total" | "subtotal";
  export interface RadarSpoke { key: string; label: string; inactive: boolean } // key "__unspecified__" | "__other__" for those
  export interface RadarSeries { key: string; label: string; values: number[] } // one value per spoke, same order
  export interface RadarData { spokes: RadarSpoke[]; series: RadarSeries[]; max: number; minMax: MinMax; fallback: boolean; zeroSpokes: RadarSpoke[] }
  export interface MinMax { min: { spoke: RadarSpoke; value: number } | null; max: { spoke: RadarSpoke; value: number } | null; spread: number | null }
  export function spokesFor(field: RadarField, rows: BuildCostRow[], initiatives: BuildCostInitiative[]): RadarSpoke[]
  export function radar1(data: BuildCostResponse, spokeField: string, measure: RadarMeasure, seriesField: string, scale: RadarScale, visible: ReadonlySet<string> | null): RadarData
  export function radar2(data: BuildCostResponse, spokeField: string, measure: Radar2Measure, scale: RadarScale): RadarData
  export function minMax(spokes: RadarSpoke[], totals: number[]): MinMax
  export function seriesFieldsFor(measure: RadarMeasure, catalogue: RadarCatalogue): RadarField[]
  ```
- [ ] **Step 1: Failing tests** (fixed small fixtures, values in the assertions):
  - `spokes are active options, inactive with data, Unspecified when missing`; `more than 12 spokes fold into Other`; `more than 6 series fold into Other`.
  - `provider spoke uses the budget line's own provider and the cost line's effective provider` (spokes sum to the measure total).
  - `organization spoke uses the initiative's organization`; `number of initiatives counts an initiative once per spoke and in each series where it has a line`.
  - `stacked spoke totals and scale total vs subtotal follow the visible series`.
  - `radar2 cost draws Cost and Budget; invoiced draws Invoiced, Cost and Budget; scale total is the largest polygon total`.
  - `minMax reads spokes above zero, lists zero and negative spokes, spread is max ÷ min`; `spread is null when no spoke is above zero` (every spoke 0, no NaN / Infinity anywhere).
  - `fallback is true with fewer than 3 spokes, counting Unspecified only when it has a value`.
  - `measure budget offers budget fields and category only`; `amounts sum in cents` (0.1 + 0.2 → 0.3).
- [ ] **Step 2: Run** `npx vitest run src/features/ppm/radarModel.test.ts`; FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** it and `tsc`.
- [ ] **Step 5: Commit (session)** `feat(ppm): radar model for the Build cost report`.

### Task 4: Radar view (frontend-dev)

**Files:**
- Create: `frontend/src/features/ppm/BuildCostRadar.tsx`, `BuildCostRadar.test.tsx`
- Modify: `frontend/src/features/ppm/BuildCostReport.tsx` (view switch via `ReportShell` `tableView={false}` + `extraViews` Radar; `getConfig` saves `view` and the six selectors; restore falls back on unknown fields), `BuildCostReport.test.tsx`, `frontend/src/i18n/locales/en/ppm.json` (`buildCost.radar.*`)

**Interfaces:**
- Consumes: Task 3 functions; Task 2 shell prop; `EChart` with `onLegendSelectChanged`.
- Produces: `BuildCostRadar` props `{ data: BuildCostResponse; scoped: <inScope result>; state: RadarState; onStateChange(next: RadarState) }`, where `RadarState = { spokeField: string; measure1: RadarMeasure; seriesField: string; scale1: RadarScale; measure2: Radar2Measure; scale2: RadarScale }`. Default: first initiative spoke field (else `organization`), `initiatives`, `category`, `total`, `cost`, `total`.
- [ ] **Step 1: Failing tests**: `renders two radars with their selectors`; `changing the series field or measure resets the legend selection, a fiscal-year change keeps it`; `hidden legend entry updates Min / Max and the scale`; `fewer than 3 spokes shows the message and grouped bars`; `all spokes zero shows the R19 message, no spread`; `radar 2 legend is not selectable`; report-level: `the Radar view is offered and the toggle has no Table button`, `saved report restores the view and selectors`, `a saved spoke field that no longer exists falls back to the default`; the (i) explains "an initiative with lines in two series counts in both".
- [ ] **Step 2: Run** `npx vitest run src/features/ppm/BuildCostRadar.test.tsx src/features/ppm/BuildCostReport.test.tsx`; FAIL.
- [ ] **Step 3: Implement.** Options via `useEChartsTheme`; legend `selected` as React state (`frontend-patterns.md`); amounts with `useCurrency`; Unspecified / Other labels from keys.
- [ ] **Step 4: Run** them, `npx vitest related` on the changed files, `tsc`, `npm run lint:biome`, `src/i18n` tests.
- [ ] **Step 5: Commit (session)** `feat(ppm): Radar view on the Build cost report`.

### Task 5: Browser specs (e2e-tester)

**Files:** Modify `frontend/e2e/ppm-build-cost.spec.ts` (2-3 new specs: Radar view opens and both radars draw a canvas; changing the spoke field changes the spokes; fewer than 3 spokes shows the bars fallback if the data allows).
- [ ] Run only `scripts/e2e/docker-e2e.sh all e2e/ppm-build-cost.spec.ts` on `tea-e2e`; all green.
- [ ] **Commit (session)** `test(e2e): Build cost Radar view`.

### Task 6: Manual and screenshot (docs-keeper)

**Files:** `docs/guide/ppm.md` (Radar view subsection after Charts: the two radars, selectors, Min / Max, fallback, the counting rules for Provider, Organization and number of initiatives); `scripts/screenshots/pages.ts` entry `108_ppm_build_cost_radar` (route `/ppm`, switch to the Radar view; `filenames` for the 8 named locales via i18n labels, never hard-coded strings); capture 108 in 10 locales; `scripts/docs/docker-docs.sh all` exit 0.
- [ ] **Commit (session)** `docs: Build cost Radar view`.

### Task 7: Closing chain (session)

`/translate` → docs check → diff tests → `code-simplifier` → `code-reviewer` (ponytail-review) → fixes → `security-reviewer` (snapshot, both passes, receipt) → rule `ppm.md` Build cost bullet gains the Radar view (owner-delegated) → learnings (owner-delegated) → VERSION next minor + CHANGELOG (Added: Radar view) → push → PR with the template → CI → mutation survivors answered → Test Plan → merge → deploy on `turbo-ea-conf` (backup, `prev-<label>` tags) → memo. VAPT is not required (no route, table, permission or auth code) unless the reviews say otherwise.
