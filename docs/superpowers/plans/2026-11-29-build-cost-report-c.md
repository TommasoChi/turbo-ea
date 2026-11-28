# Build cost report, PR C: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A portfolio report, **Build cost**, opens as the first tab of `/ppm` and at `/reports/build-cost`: KPI tiles, five charts with clickable legends, Provider narrowing, fiscal-year Time Travel and server-side filters, plus the earned-value tiles once part 2 PR B has merged; the Cost entry of the Reports menu becomes **Running costs**.

**Architecture:** Two new `ppm.view` routes in `backend/app/api/v1/ppm_reports.py`: `GET /reports/ppm/build-cost` (one row per budget line, cost line and invoice of the chosen fiscal year, plus a per-initiative map, paged) and `GET /reports/ppm/initiative-scope` (the **All cards** source). The logic lives in `backend/app/services/ppm_build_cost.py` (pure helpers + one loader) and `backend/app/services/card_scope.py` (the `cost-scope` query, extracted so both scope routes share it). The frontend loads every page, filters by the All cards closure and aggregates on the client (`features/ppm/buildCostModel.ts`), and draws through the existing `EChart` (no change to `EChart.tsx`). PR D adds the Radar view: the payload, the `view` config key and `ReportShell`'s `hasTableToggle` are where it plugs in.

**Tech Stack:** FastAPI + Pydantic + SQLAlchemy async, pytest; React 19 + MUI 6, ECharts through `components/charts/EChart.tsx`, Vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-26-build-cost-report-design.md` (read it first: R11-R17 without the Min/Max indicator, R19, R20 portfolio, "The aggregate endpoint", "Owner's decision" items and "Agent's calls" are binding; R18 is PR D).

## Global Constraints

- Branch `feat/build-cost-report`; never commit to `main`. Agents (`backend-dev`, `frontend-dev`, `e2e-tester`, `docs-keeper`, the review agents) never commit, push or touch GitHub: the session owns git and makes each task's commit. No new table, no migration.
- **`ppm.view` only, never `costs.view`**, on both new routes. `CardReadScope.load(db, user, include_subtype_denials=True)`, always `mode="module"`. Only initiatives in `PermissionService.card_ids_with_cost_access` reach the build-cost payload; the others are absent, with no message about access. Only `Card.status == "ACTIVE"` initiatives. A parent initiative counts its own lines only.
- Fiscal year of a budget line = `fiscal_year`; of a cost line = `fiscal_year_for(date, start_month)`; of an invoice = `fiscal_year_for(invoice_date, start_month)` (`services/fiscal_year.py`). Undated cost lines: the per-initiative `undated_cost`, never a row. Forecast year = current + 1. Window = `fiscal_year_window(start_month)` = current − 5 … current + 1.
- Cost = `PpmCostLine.actual`. Budget used = cost ÷ budget, "n/a" when budget is 0; an initiative with budget 0 and cost > 0 is over budget. Still to invoice is clamped at 0.
- "by Provider" shows at most 6 Providers plus "Other"; no Provider, no Provider source, or an unreadable Provider (`UNAVAILABLE`, `project_providers`) is "Unspecified". The same Provider has the same colour in every chart (`useEChartsTheme().categorical`; Other = `CHART_OTHER[mode]`, Unspecified = `COST_UNSPECIFIED[mode]`, from `theme/tokens.ts`).
- Group by is the PML board's (`/reports/ppm/group-options`, `ppm_portfolio_service.build_group_map`): each initiative in at most one group, no Full / Split toggle. Filters: `CardFilterSection` for `Initiative`, **no tag filters**, evaluated on the server by `cost_filters.parse_card_filters` + `filter_conditions`.
- Paging: `page` (≥ 1), `page_size` (1-10000), `total`; the client loads every page and fails on a total that changes or a duplicate row id (the `useCostReportScope.ts` checks). No `truncated` flag.
- Author **English only** (`en/*.json`, `docs/**/*.md` without suffix, the `en` screenshot names); the nine locales come from `/translate`. Keys: page strings in `ppm` (`buildCost.*`, `tabs.buildCost`), menu and titles in `nav` (`reports.buildCost`), the saved-report label in `reports` (`saved.typeBuildCost`). Three English values change to **"Running costs"**: `nav:reports.cost`, `reports:cost.title`, `reports:saved.typeCost` (keys, link `/reports/cost`, `costs.view` and saved type `cost` unchanged). `ppm:tabs.eaDelivery` is deleted.
- Do not modify `frontend/src/components/charts/EChart.tsx` (Bar, Line, Pie, Scatter, Title, Legend, MarkLine are already registered; PR D registers the radar). No raw hex; MUI 6 only; filter-driven GETs through `useApiQuery` / `useAbortableEffect` with `isCurrent()` on every `setState`; all interfaces in `src/types/index.ts`.
- Tests: TDD, failing test first. Backend: `./scripts/test.sh <paths without backend/>` from the repo root, one run at a time, never the whole suite; before every backend commit `cd backend && ruff format . && ruff check .` and `python -m mypy app/` (venv refreshed with `pip install -e ".[dev]" --upgrade --upgrade-strategy eager`). Frontend: `cd frontend && npx vitest run <paths>`, then `npx tsc --noEmit -p . && npm run lint:biome`. **Never run mutation testing locally.** Mock ECharts in jsdom (`vi.mock("@/components/charts/EChart")` capturing `option` and `onLegendSelectChanged`).
- Route changes regenerate the spec: `python scripts/dump_openapi.py` from the repo root (writes `docs/api/openapi.json`); delete any `"pattern"` lines a local pydantic adds to Decimal fields.
- One version bump (`/VERSION` 2.218.0 → next minor; if PR B merged first and took 2.219.0, take 2.220.0) and one `CHANGELOG.md` heading for it.

## Review Focus

- **A Provider that is deleted, unreadable, a readable child of an unreadable parent, or no Provider source at all**: the line falls to "Unspecified", and the parent donut and the by-Provider bars each still sum to the total cost (Tasks 3, 5).
- **An invoice dated in the chosen year whose cost line is undated or dated in another year**: it counts in Total invoiced for the year by its own date; still to invoice never goes below 0 and the over-invoiced note gives the excess (Tasks 3, 5, 6).
- **A saved Build cost report whose Group by type, relation filter key or attribute key no longer exists**: it loads ungrouped / unfiltered for that key, never a 400 and never a blank page (Tasks 3, 7).
- **Every legend entry of a donut hidden, then the data refetched (fiscal-year change)**: the centre reads 0, never `NaN`, and the hidden entries stay hidden while their names still exist (Task 6).
- **The rows change between two page requests** (someone adds a cost line while the client pages): the page shows the error state with Retry, never partial totals (Task 5).

## Agent's calls (plan; the spec leaves them to the builder)

- **All cards is applied on the client** to the loaded rows, as the Cost Report applies its closure; the endpoint takes no scope parameter (a closure of hundreds of ids does not fit a URL). So `undated_cost` is per initiative, and `years` is not narrowed by All cards.
- **Response shape**: rows carry `initiative_id`; name, group and the lifetime figures sit once in `initiatives`, which lists every cost-visible initiative with a kept line in any year (for the undated total); "the report's initiatives" are those with a row in the chosen year.
- **Years offered** always include the current and the forecast year; a `fiscal_year` outside `fiscal_year_window` is 422. **The forecast year returns budget rows only** (Cost and Invoiced read zero, with the note).
- **Provider narrowing** works on the visible provider ids (a line shown as Unspecified never counts as X's); a pick is a parent when its card has no parent; "no Provider" picks and *Include sub-cards* do not change which lines count; the lifetime figures of R20 are narrowed the same way.
- **Unknown filter keys** (a non-facet attribute, a deleted relation type) and an unknown `group_by` are ignored, not refused, so an old saved report still opens.
- **Donut centres** show the sum of the visible slices (both donuts); "Cost vs invoiced" gives its percentage as a caption. The parent donut follows the bars' 6 + Other rule. The by-Provider bars are one series per Provider so their legend can hide one.
- **Remaining to invoice** (tile) is clamped at 0 like the donut, the excess going to the over-invoiced note.
- **Initiative scope** reuses `CostScopeResponse` (identical shape) and the `cost-scope` query, moved to `services/card_scope.py` rather than copied.
- Two bare `/ppm` links the spec does not list also meant the portfolio: `frontend/e2e/pml-financials.spec.ts:242` and the marketing screenshot `ppm-portfolio-dashboard` (Tasks 10, 11).

---

### Task 1: Shared scope query, Initiative scope route, saved-report type (backend-dev)

**Files:**
- Create: `backend/app/services/card_scope.py`
- Modify: `backend/app/api/v1/reports.py` (`cost_scope` calls the service), `backend/app/api/v1/ppm_reports.py` (new route), `backend/app/api/v1/saved_reports.py` (`VALID_REPORT_TYPES` gains `"build-cost"`), `docs/api/openapi.json`
- Test: `backend/tests/api/test_reports_cost_scope.py` (unchanged, must stay green), `backend/tests/api/test_ppm_build_cost.py` (new, class `TestInitiativeScope`), `backend/tests/api/test_saved_reports.py`

**Interfaces:**
- Produces: `async def scope_page(db: AsyncSession, read_scope: CardReadScope, types: set[str], *, page: int, page_size: int, search: str | None) -> CostScopeResponse` in `card_scope.py`: the body of today's `cost_scope` after the permission and type checks, moved unchanged (ACTIVE, `Card.type.in_(types)`, module read scope, search filter + rank, `lower(name), name, id` order, `parent_id` nulled when the parent is not in the same visible set).
- Produces: `GET /reports/ppm/initiative-scope` → `CostScopeResponse` (reused from `schemas/cost_report.py`: same shape), query `type: str = Query("Initiative", pattern="^Initiative$")`, `page: int = Query(1, ge=1)`, `page_size: int = Query(1000, ge=1, le=10000)`, `search: str | None = Query(None, max_length=200)`; `require_permission(db, user, "ppm.view")`, then `scope_page(..., {"Initiative"}, ...)`. **No cost-access filter** here (Agent's call: the hierarchy stays whole). Consumed by Task 4 (`url: "/reports/ppm/initiative-scope"`, `type: "Initiative"`).

- [ ] **Step 1: Write the failing tests** in `test_ppm_build_cost.py` (fixture `env`: roles `admin` and `viewer` = `VIEWER_PERMISSIONS`, a role `noppm` = `VIEWER_PERMISSIONS` with `"ppm.view": False`, card types Initiative / Provider / Organization, as `ppm_env` in `test_ppm_reports.py`): `test_scope_requires_ppm_view` (noppm → 403), `test_scope_lists_initiatives_without_cost_access` (viewer, no `costs.view`, no stakeholder: both initiatives' names in `items`, `total == 2`), `test_scope_omits_hidden_and_archived` (a Initiative hidden by the role's type View deny — the pattern of `test_child_hidden_by_the_read_scope_adds_nothing` — and an ARCHIVED one: neither id nor name in `resp.text`; a child of the hidden one has `parent_id is None`), `test_scope_rejects_another_type` (`?type=Application` → 422), `test_scope_pages_and_searches` (`page_size=1` gives one item and `total == 2`; `search=Alp` returns only "Alpha"). In `test_saved_reports.py`: `test_build_cost_report_type_accepted` (POST with `report_type: "build-cost"` → 200/201 as the existing accepted-type test asserts).
- [ ] **Step 2: Run** `./scripts/test.sh tests/api/test_ppm_build_cost.py tests/api/test_saved_reports.py`; expect FAIL (404 route, 400/422 type).
- [ ] **Step 3: Implement** `scope_page`, make `cost_scope` call it (behaviour unchanged), add the route and the type.
- [ ] **Step 4: Run** the two files plus `tests/api/test_reports_cost_scope.py`, `tests/api/test_read_scope_sentinel_sweep.py`, `tests/services/test_card_read_scope_guard.py`, `tests/services/test_route_auth_guard.py`; expect PASS.
- [ ] **Step 5: Regenerate OpenAPI** (`python scripts/dump_openapi.py`); the diff adds only the new path.
- [ ] **Step 6: Commit (session)** `feat(ppm): Initiative scope source for the Build cost report`.

### Task 2: Build cost schemas and pure helpers (backend-dev)

**Files:**
- Modify: `backend/app/schemas/ppm.py` (new section `# --- Build cost report ---` after `PpmGroupOption`)
- Create: `backend/app/services/ppm_build_cost.py` (pure part)
- Modify: `backend/tests/conftest.py` (helpers)
- Test: `backend/tests/services/test_ppm_build_cost.py`

**Interfaces:**
- Produces in `schemas/ppm.py`:
  - `PpmBuildCostRow`: `id: str`, `kind: Literal["budget", "cost", "invoice"]`, `initiative_id: str`, `category: str` (capex / opex; an invoice takes its cost line's), `amount: float` (budget `amount`, cost `actual`, invoice `amount`), `fiscal_year: int | None` (budget rows), `date: date_type | None` (cost `date`, invoice `invoice_date`), `parent_provider_id: str | None`, `parent_provider_name: str | None`, `provider_id: str | None`, `provider_name: str | None` (None = Unspecified; a budget row's provider equals its parent provider; an invoice takes its cost line's two providers).
  - `PpmBuildCostInitiative`: `id: str`, `name: str`, `group_id: str | None`, `group_name: str | None`, `lifetime_budget: float`, `lifetime_cost: float`, `undated_cost: float`, `completion: float | None` (0-100).
  - `PpmBuildCostOut`: `fiscal_year: int`, `current_fiscal_year: int`, `fiscal_year_start: int`, `years: list[int]` (ascending), `narrowed_by_child_provider: bool`, `initiatives: list[PpmBuildCostInitiative]`, `rows: list[PpmBuildCostRow]`, `total: int`, `page: int`, `page_size: int`. PR D adds the attribute and single-select fields to these models; nothing here may assume they are final.
- Produces in `ppm_build_cost.py` (pure, no I/O):
  - `def offered_attribute_filters(filters: dict[str, dict], type_schema: CardType | None) -> dict[str, dict]`: drops every `attrFilters` key of `filters["Initiative"]` that is not a facet field of the Initiative type (the mirror of `isFacetField` in `frontend/src/lib/fieldFacets.ts`: `boolean`, or `single_select` / `multiple_select` with options); drops the type entry when nothing active is left (`portal_card_filters.has_active_card_filters`). A dropped key is silent, like an unknown relation key.
  - `def row_fiscal_year(kind: str, *, fiscal_year: int | None, when: date | None, start_month: int) -> int | None`.
  - `def offered_years(line_years: Iterable[int], current: int, start_month: int) -> list[int]`: `{current, current + 1}` ∪ the line years inside `fiscal_year_window(start_month)`, ascending (Agent's call: the current and the forecast year are always offered, so Time Travel has two steps and the forecast year can be picked).
  - `def line_kept(kind: str, parent_provider: str | None, effective_provider: str | None, parent_picks: set[str], picks: set[str]) -> bool` — the Provider narrowing (owner's decision), on the **visible** provider ids (never an `UNAVAILABLE` one):

    ```python
    if not picks:
        return True                        # no Provider picked: every line counts
    if kind == "budget":
        return parent_provider in parent_picks   # budget is held by the parent Provider
    # cost lines; an invoice is judged on its cost line's two providers
    return parent_provider in parent_picks or effective_provider in picks
    ```
    `picks` = parent picks ∪ child picks; a pick is a parent when its card has no `parent_id`.
- Produces in `conftest.py`: `create_budget_line(..., field_values=None)`, `create_cost_line(..., budget_line_id=None, provider_child_id=None)` (new keyword arguments, defaults keep every caller), and `async def create_invoice(db, *, initiative_id, cost_item_id, invoice_date, amount, invoice_id="INV-1")` returning the flushed `PpmInvoice`.

- [ ] **Step 1: Write the failing tests** in `tests/services/test_ppm_build_cost.py`: `test_line_kept_without_picks_keeps_everything`; `test_parent_pick_keeps_its_budget_and_every_cost_beneath_it` (budget parent X → True; cost parent X effective child C → True; cost parent Y effective Y → False); `test_child_pick_keeps_only_its_cost_lines` (picks `{C}`, parent picks empty: budget parent X → False, cost effective C → True, cost effective X → False); `test_unavailable_provider_never_matches` (parent `None`, effective `None` with picks `{X}` → False); `test_row_fiscal_year_follows_the_start_month` (start 10: cost dated 2025-10-01 → 2026, 2025-09-30 → 2025; undated → None; budget → its `fiscal_year`); `test_offered_years_adds_current_and_forecast_and_clips_to_window` (current 2026, start 1, lines 2019, 2024 → `[2024, 2026, 2027]`); `test_offered_attribute_filters_drops_non_facet_keys` (a `date` field and a `text` field dropped, a `single_select` with options kept, an entry left empty removed).
- [ ] **Step 2: Run** `./scripts/test.sh tests/services/test_ppm_build_cost.py`; expect FAIL (module missing).
- [ ] **Step 3: Implement** the schemas, the four helpers and the conftest helpers.
- [ ] **Step 4: Run** the file plus `tests/api/test_ppm_reports.py` (conftest callers); expect PASS.
- [ ] **Step 5: Commit (session)** `feat(ppm): Build cost schemas, Provider narrowing and fiscal-year helpers`.

### Task 3: The Build cost endpoint (backend-dev)

**Files:**
- Modify: `backend/app/services/ppm_build_cost.py` (loader), `backend/app/services/ppm_portfolio_service.py` (`load_initiatives` gains `extra`), `backend/app/api/v1/ppm_reports.py`, `docs/api/openapi.json`
- Test: `backend/tests/api/test_ppm_build_cost.py`

**Interfaces:**
- Consumes: Task 2's schemas and helpers; `load_section(db, "cost_item")` from `api/v1/ppm_field_settings.py` (called **in the handler**, passed to the service: a service never imports an API module); `project_providers(db, user, config, budgets, costs, budget_projection=...)`; `build_group_map(db, ids, group_by, read_scope=)`; `calculation_ppm.root_wbs_completion_map(db, ids)` (keys are `str(id)`); `card_ids_with_cost_access`.
- Produces: `load_initiatives(db, scope, *, read_scope=None, extra: Sequence[ColumnElement[bool]] = ())` — `extra` appended to the where-clause; every existing caller unchanged.
- Produces: `async def build_cost_report(db: AsyncSession, user: User, read_scope: CardReadScope, *, config: PmlSectionConfig, start_month: int, fiscal_year: int, group_by: str | None, filters: dict[str, dict], conditions: list[ColumnElement[bool]], page: int, page_size: int) -> PpmBuildCostOut`:
  1. initiatives = `load_initiatives(..., extra=conditions)`, then only those in `card_ids_with_cost_access`;
  2. all their budget lines, cost lines and invoices (no year filter in SQL), providers through `project_providers` (budget display from `budget_projection`, cost `provider` display and `budget_provider_context`; `UNAVAILABLE` → None);
  3. Provider picks: the readable `Provider` cards (module mode) named under every `relationFilters` key of `filters["Initiative"]` that is `"Provider"` or a relation side key whose type joins Initiative and Provider (`portal_card_filters.parse_side_key`); `pcf.EMPTY_KEY` and *Include sub-cards* do not change which lines count (Agent's call: a parent's lines already include its children's); `narrowed_by_child_provider` = any child pick;
  4. keep each line through `line_kept`; per kept line: its fiscal year (`row_fiscal_year`); a row when it equals `fiscal_year` (cost and invoice rows only when `fiscal_year != current + 1`: the forecast year shows budget only); undated cost → `undated_cost`; every kept line feeds `lifetime_budget` / `lifetime_cost`;
  5. `initiatives` in the response = the cost-visible initiatives with at least one kept line (any year or undated), each with its group (`build_group_map` when `group_by`; an unknown key or a hidden group card → no group) and `completion` (None without work packages);
  6. `years` = `offered_years` over the kept lines; rows sorted `(kind, initiative name, id)`, then sliced by `page` / `page_size`; `total` = all rows.
- Produces: `GET /reports/ppm/build-cost` → `PpmBuildCostOut`, query `fiscal_year: int | None = Query(None, ge=MIN_FISCAL_YEAR, le=MAX_FISCAL_YEAR)`, `group_by: str | None = Query(None, max_length=200)`, `card_filters: str | None = Query(None)`, `page: int = Query(1, ge=1)`, `page_size: int = Query(2000, ge=1, le=10000)`. Handler: `require_permission(…, "ppm.view")` → read scope → `get_fiscal_year_start` → `fiscal_year` defaults to `current_fiscal_year(start)`, 422 when outside `fiscal_year_window(start)` → `parse_card_filters(card_filters, ["Initiative"])` (`ValueError` → 400) → `offered_attribute_filters` → `filter_conditions(db, read_scope, filters)` → `load_section(db, "cost_item")` → `build_cost_report(...)`. A hidden initiative is absent from the list (no single-card path here, so no 404).

- [ ] **Step 1: Write the failing tests** in `test_ppm_build_cost.py` (class `TestBuildCost`; Provider configuration as the `provider_setup` fixture of `test_ppm_cost_providers.py` does; lines through the Task 2 helpers): `test_requires_ppm_view` (noppm → 403); `test_does_not_require_costs_view` (viewer with a stakeholder role `card.view_costs` on Alpha only: 200, rows and `initiatives` name Alpha only, Beta's id and name absent from `resp.text`); `test_without_cost_access_the_payload_is_empty` (viewer, no stakeholder: 200, `rows == []`, `initiatives == []`); `test_hidden_and_archived_initiatives_are_absent`; `test_rows_follow_the_fiscal_year` (FY start month 10 in settings; budget FY2026 row, cost 2025-10-01 row, cost 2025-09-30 absent, invoice 2026-09-30 row with its cost line's category); `test_invoice_counts_in_its_own_year_whatever_its_cost_line` (cost dated FY2025, invoice dated FY2026 → only the invoice row for 2026); `test_undated_cost_is_a_total_not_a_row`; `test_years_and_forecast` (current and current + 1 listed, a line seven years back not listed; `fiscal_year=current+1` returns budget rows only); `test_fiscal_year_outside_the_window_is_422`; `test_parent_counts_its_own_lines_only` (parent without lines absent, child with lines present); `test_lifetime_map` (lines in three years sum into `lifetime_budget` / `lifetime_cost`; `completion` from root work packages, None without); `test_field_filter_selects_initiatives` (a `single_select` facet); `test_non_facet_attribute_filter_is_ignored` (a filter on a `date` field returns the unfiltered rows); `test_malformed_card_filters_is_400`; `test_unknown_relation_key_and_group_by_are_ignored` (a deleted relation type key and `group_by=NoSuchType` → 200, unfiltered, every `group_id` None); `test_parent_provider_narrows_the_lines` (X parent with child C, Y other; Alpha linked to X and Y: X's budget, the cost lines under X (one with C) and their invoices kept, Y's lines gone; Gamma linked only to Y absent); `test_child_provider_keeps_only_its_cost_lines` (pick C: cost lines with effective C and their invoices, no budget row, `narrowed_by_child_provider` true); `test_unreadable_provider_is_unspecified` (X hidden from the role: its rows have `provider_id` and `parent_provider_id` None and `resp.text` holds neither X's id nor name; a readable child C of the hidden X is None too, as `project_providers` decides); `test_no_provider_source_means_unspecified`; `test_group_by_and_hidden_group_card` (one group per initiative; an initiative whose only group card is hidden has `group_id` None); `test_pages_are_disjoint_and_total_is_stable` (`page_size=2`: union of pages = the full list, `total` equal on every page); `test_page_size_over_10000_is_422`.
- [ ] **Step 2: Run** `./scripts/test.sh tests/api/test_ppm_build_cost.py`; expect the new class to FAIL (404).
- [ ] **Step 3: Implement** `extra`, `build_cost_report` and the route.
- [ ] **Step 4: Run** the file, `tests/services/test_ppm_build_cost.py`, `tests/api/test_ppm_reports.py`, `tests/api/test_ppm_portfolio_filters_scope.py`, `tests/api/test_read_scope_sentinel_sweep.py`, `tests/services/test_card_read_scope_guard.py`; then `python -m mypy app/`; expect PASS.
- [ ] **Step 5: Regenerate OpenAPI**; the diff adds the path and the three schemas only.
- [ ] **Step 6: Commit (session)** `feat(ppm): Build cost endpoint with Provider narrowing and fiscal years`.

### Task 4: Parameterised scope hook and the payload types (frontend-dev)

**Files:**
- Modify: `frontend/src/features/reports/useCostReportScope.ts`, `frontend/src/types/index.ts`
- Test: `frontend/src/features/reports/useCostReportScope.test.ts`

**Interfaces:**
- Produces: `export interface ScopeSource { url: string; type: string }`, `export const COST_SCOPE_SOURCE: ScopeSource = { url: "/reports/cost-scope", type: "Application,ITComponent" }`, `export const INITIATIVE_SCOPE_SOURCE: ScopeSource = { url: "/reports/ppm/initiative-scope", type: "Initiative" }`, `export function scopeSearchSource(url: string): CardSearchSource`, `costScopeSource = scopeSearchSource(COST_SCOPE_SOURCE.url)`, `initiativeScopeSource = scopeSearchSource(INITIATIVE_SCOPE_SOURCE.url)`; `useCostReportScope(activeTypes: string[], source: ScopeSource = COST_SCOPE_SOURCE)` — the page loop uses `source.url` and `source.type`, the effect deps add both strings; same return value. `CostReport` keeps calling it with one argument.
- Produces in `types/index.ts`: `BuildCostRow`, `BuildCostInitiative`, `BuildCostResponse`, field for field Task 2's schemas (dates as `string`), and `BuildCostTotals` (the shape Task 5's `buildCostTotals` returns).

- [ ] **Step 1: Write the failing test** `loads the initiative source with its own url and type` (asserts `api.get` called with `/reports/ppm/initiative-scope?type=Initiative&page=1&page_size=1000`); the existing tests stay unchanged.
- [ ] **Step 2: Run** `npx vitest run src/features/reports/useCostReportScope.test.ts`; expect FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** it, `CostReport.test.tsx`, `CostReport.branches.test.tsx` and `tsc`; expect PASS.
- [ ] **Step 5: Commit (session)** `refactor(reports): the report scope hook takes its source`.

### Task 5: Aggregation model and the page loader (frontend-dev)

**Files:**
- Create: `frontend/src/features/ppm/buildCostModel.ts`, `frontend/src/features/ppm/useBuildCostData.ts`
- Test: `buildCostModel.test.ts`, `useBuildCostData.test.ts` (same folder)

**Interfaces:**
- Produces in `buildCostModel.ts` (pure; `scope: Set<string> | null` is the All cards closure, null = all):
  - `inScope(data: BuildCostResponse, scope): { rows: BuildCostRow[]; initiatives: BuildCostInitiative[] }` — rows of in-scope initiatives; `initiatives` = in-scope ones **with at least one row** (the report's initiatives).
  - `buildCostTotals(rows, initiatives): BuildCostTotals` = `{ initiatives: number; budget: number; cost: number; invoiced: number; budgetUsed: number | null; remainingBudget: number; remainingToInvoice: number; overInvoiced: number; overBudget: number }` — `budgetUsed` null when budget is 0; `remainingBudget = budget − cost` (may be negative); `remainingToInvoice = max(0, cost − invoiced)`; `overInvoiced = max(0, invoiced − cost)`; `overBudget` counts initiatives whose in-year cost > in-year budget.
  - `undatedTotal(initiatives: BuildCostInitiative[]): number` (over the in-scope map entries, with or without rows).
  - `PROVIDER_LIMIT = 6`, `UNSPECIFIED = "__unspecified__"`, `OTHER = "__other__"`; `providerShares(rows, by: "parent" | "effective"): { key: string; name: string | null; value: number }[]` — cost rows only, the 6 largest named Providers, then `OTHER` (sum of the rest, only when non-empty), then `UNSPECIFIED`; the values sum to the total cost.
  - `providerColors(rows, palette: { categorical: readonly string[]; other: string; unspecified: string }): Record<string, string>` — one colour per Provider id over parent ∪ effective, ranked by its effective cost then id, so a Provider keeps its colour in both charts.
  - `perInitiative(rows, initiatives, grouped: boolean): { key: string; name: string | null; budget: number; cost: number; invoiced: number }[]` — top 10 by cost; with `grouped`, one entry per group (`group_id`, null group = ungrouped, `name` null).
  - `cumulativeByMonth(rows, startMonth: number): { cost: number[]; invoiced: number[] }` — 12 cumulative values, index `(month − startMonth + 12) % 12` of the row's date.
- Produces in `useBuildCostData.ts`: `useBuildCostData(params: { fiscalYear: number | null; groupBy: string | null; cardFilters: string | undefined }): { data: BuildCostResponse | null; loading: boolean; error: boolean; retry: () => void }` — `useAbortableEffect` over `/reports/ppm/build-cost?page=N&page_size=2000[&fiscal_year][&group_by][&card_filters]`, every page until `rows.length === total`, the meta of page 1 plus all rows; throws (→ `error`) when `total` changes between pages, a row id repeats, or a page is empty before the total is reached.

- [ ] **Step 1: Write failing tests**: `totals add budget, cost and invoiced of the in-scope rows`, `budget used is null with a zero budget and that initiative counts as over budget`, `still to invoice is clamped at 0 and over-invoiced carries the excess`, `an invoice dated in the year counts though its cost line has no row`, `provider shares keep 6 Providers then Other then Unspecified and sum to the cost`, `parent shares put a cost with no budget Provider under Unspecified`, `a Provider has the same colour by parent and by effective`, `per initiative keeps the top 10 by cost; grouped, one entry per group`, `cumulative months start at the fiscal start month` (start 10: a cost dated 10 Oct is index 0, 15 Sep index 11), `the scope drops the rows and initiatives outside the closure`, `undated total sums the in-scope map`; `useBuildCostData loads every page`, `fails when the total changes between pages`, `fails on a repeated row id`, `ignores the answer of a superseded fiscal year`.
- [ ] **Step 2: Run** the two files; expect FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** them and `tsc`; expect PASS.
- [ ] **Step 5: Commit (session)** `feat(ppm): Build cost aggregation and paged loader`.

### Task 6: KPI tiles and the five charts (frontend-dev)

**Files:**
- Create: `frontend/src/features/ppm/BuildCostTiles.tsx`, `frontend/src/features/ppm/BuildCostCharts.tsx` (each with a test file beside it)
- Modify: `frontend/src/i18n/locales/en/ppm.json` (`buildCost.tiles.*`, `buildCost.charts.*`)

**Interfaces:**
- Consumes: Task 5's model; `MetricCard`; `EChart` (`option`, `onLegendSelectChanged`); `useEChartsTheme`; `useCurrency().fmtShort`.
- Produces: `BuildCostTiles({ totals }: { totals: BuildCostTotals })` — eight `MetricCard`s in this order, each label with a one-line `subtitle` meaning: Initiatives; Budget allocated; Total cost allocated; Total invoiced; Budget used (`"n/a"` when null, subtitle "cost ÷ budget"); Remaining budget; Remaining to invoice; Initiatives over budget (subtitle "cost > budget"). PR C's Task 9 adds a second row.
- Produces: `BuildCostCharts({ rows, initiatives, grouped, startMonth }: {...})` — five charts, each under its title and a subtitle naming its KPI: (1) **Where does the cost go, by parent Provider** — donut of `providerShares(rows, "parent")`, centre = sum of the visible slices; (2) **Which Providers receive the money** — `providerShares(rows, "effective")`, sorted bars, **one series per Provider** (value at its own category, `stack` shared) so the legend toggles a Provider, caption "Total shown" = sum of the visible series; (3) **Budget vs Cost vs Invoiced per initiative** (per group when `grouped`) — Cost and Invoiced bars, Budget a `scatter` series with a flat `rect` symbol as the reference mark, top 10; (4) **Cost vs invoiced** — donut Invoiced / Still to invoice, centre = sum of the visible slices, caption "{{percent}} invoiced" and the over-invoiced note when `overInvoiced > 0`; (5) **Cost and invoicing over the fiscal year** — two cumulative `line` series with `symbol: "circle"`, months labelled with `Intl` short month names from `startMonth`. Each chart keeps its `legend.selected` in component state, keyed by series / slice name, so a selection survives a redraw; every Provider colour from `providerColors` (Agent's call: both donuts show centre totals of visible slices; the parent donut uses the same 6 + Other rule as the bars).

- [ ] **Step 1: Write failing tests**: tiles — `shows the eight tiles with their meaning lines`, `budget used reads n/a without budget`; charts (EChart mocked) — `each chart has its KPI subtitle`, `the parent donut centre is the total cost and drops a hidden slice`, `hiding every slice shows 0 and the selection survives new rows`, `the Provider bars have one legend entry per Provider and Other and Unspecified`, `the per-initiative chart shows groups when grouped`, `the over-invoiced note shows the excess`, `a Provider has the same colour in the donut and the bars`.
- [ ] **Step 2: Run** the two test files; expect FAIL.
- [ ] **Step 3: Implement**, English keys only.
- [ ] **Step 4: Run** them, `tsc`, `npm run lint:biome`; expect PASS.
- [ ] **Step 5: Commit (session)** `feat(ppm): Build cost tiles and charts with clickable legends`.

### Task 7: The Build cost report page (frontend-dev)

**Files:**
- Create: `frontend/src/features/ppm/BuildCostReport.tsx`, `BuildCostReport.test.tsx`
- Modify: `frontend/src/i18n/locales/en/ppm.json` (`buildCost.title`, toolbar, notes, states)

**Interfaces:**
- Consumes: Tasks 4-6; `ReportShell` (`hasTableToggle={false}`: no view toggle while Charts is the only view), `CardScopeFilter` (`types="Initiative"`, `searchSource={initiativeScopeSource}`, value/onChange from `useCostReportScope(["Initiative"], INITIATIVE_SCOPE_SOURCE)`), `useApiQuery<PpmGroupOption[]>("/reports/ppm/group-options")` with labels through `useTypeLabel`, `FiscalYearTimeTravel` (`years`, `currentFy` and `servedYear` from the response), `CardFilterSection` with `useCardFilterOptions({ cardTypeKey: "Initiative", ... })` fed by `useApiQuery("/reports/ppm/filter-data")` requested on first unfold (the `PpmPortfolio` pattern) and `tagGroups={[]}`, `costCardFiltersParam({ Initiative: value }, ["Initiative"])`, `useSavedReport("build-cost")`, `SaveReportDialog` as `CostReport` wires it.
- Produces: `export default function BuildCostReport()` — used by both `/ppm` (tab) and `/reports/build-cost`. Config through `consumeConfig` / `persistConfig` only, no URL params of its own: `{ view: "chart", scopeIds: string[], groupBy: string | null, fiscalYear: number | null, cardFilters: CardFilterValue, filtersCollapsed: boolean }` (`view` is where PR D adds `"radar"`). Toolbar row 1: All cards, Group by (None + options); row 2: Time Travel; then the filters. Body: error → `Alert` with Retry; loading → progress; no initiative in the report → the empty message (no word about access) instead of tiles and charts; otherwise tiles, notes, charts. Notes: always "Parent initiatives count their own lines only"; `undatedTotal > 0` → "Undated cost items: {{amount}}, outside every fiscal year"; forecast year → "Forecast year: cost and invoices show zero"; `narrowed_by_child_provider` → "A child Provider holds no budget: budget lines belong to its parent Provider". Reset clears the config (`resetAll`) and the scope.

- [ ] **Step 1: Write failing tests** (mock `@/api/client`, the charts and tiles modules): `requests the current year first and shows tiles and charts`, `a fiscal-year step refetches with fiscal_year`, `group by sends group_by`, `filters send card_filters for Initiative and show no tag section`, `All cards narrows the totals on the client without a new request`, `shows the empty message without mentioning access`, `shows the error with Retry, and Retry refetches`, `shows the forecast, undated and child-Provider notes when they apply`, `restores a saved config and persists a change`, `a saved Group by that is no longer offered falls back to None` (the value is dropped once the options load, so the Select never holds an unknown value and the request carries no `group_by`), `offers no view toggle`.
- [ ] **Step 2: Run** `npx vitest run src/features/ppm/BuildCostReport.test.tsx`; expect FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** it, `tsc`, `npm run lint:biome`; expect PASS.
- [ ] **Step 5: Commit (session)** `feat(ppm): the Build cost report page`.

### Task 8: PML tabs, route, Reports menu, Running costs (frontend-dev)

**Files:**
- Modify: `frontend/src/features/ppm/PpmHome.tsx`, `PpmHome.test.tsx`, `PpmHome.board.test.tsx`, `PpmHome.mutation.test.tsx`, `frontend/src/features/ppm/ppmBoardPrefs.ts` (docstring: the remembered state opens on `/ppm?tab=portfolio`), `frontend/src/App.tsx`, `frontend/src/lib/routePermissions.ts`, `frontend/src/lib/pageTitle.ts`, `frontend/src/layouts/navItems.ts` (and its stale EA Delivery comment), `frontend/src/layouts/AppLayout.tsx`, `AppLayout.part1.mutation.test.tsx`, `AppLayout.part2.mutation.test.tsx`, `frontend/src/features/reports/savedReportStyles.ts`, `en/nav.json`, `en/reports.json`, `en/ppm.json`
- Test: the test files above, `routePermissions.test.ts`, `pageTitle.test.ts`, `lazyRoutes.sourceScan.test.tsx`, `src/i18n/unusedKeys.sourceScan.test.ts`

**Interfaces:**
- Produces: `PpmHome` with `TAB_KEYS = ["build-cost", "portfolio"]`; no `tab`, `tab=ea-delivery` or an unknown tab → `build-cost`; choosing Build cost deletes `tab`, choosing Portfolio sets `tab=portfolio`, every other param kept; icons `request_quote` / `view_timeline`; labels `ppm:tabs.buildCost` "Build cost" and `ppm:tabs.portfolio`; `EaDeliveryReport` and `canAccessPath` leave the file; `ppm:tabs.eaDelivery` is deleted from `en/ppm.json` (`/translate` removes it from the nine locales).
- Produces: `<Route path="/reports/build-cost" element={<ModuleGate module="ppm"><BuildCostReport /></ModuleGate>} />` with a `lazy()` import; `{ path: "/reports/build-cost", permission: "ppm.view" }` in `ROUTE_PERMISSIONS`; `{ path: "/reports/build-cost", titleKey: "reports.buildCost" }` in `ROUTE_TITLES`; nav child `{ labelKey: "reports.buildCost", icon: "request_quote", path: "/reports/build-cost" }` right after `reports.cost`; `AppLayout` drops that child when `!ppmEnabled`; `REPORT_TYPE_STYLE["build-cost"] = { icon: "request_quote", color: CATEGORICAL_COLORS[2], path: "/reports/build-cost" }` and label `reports:saved.typeBuildCost` "Build cost"; `nav:reports.buildCost` "Build cost"; "Running costs" for `nav:reports.cost`, `reports:cost.title`, `reports:saved.typeCost`.

- [ ] **Step 1: Update and write failing tests**: `PpmHome` — `opens Build cost with no tab, with tab=ea-delivery and with an unknown tab`, `Build cost is the first tab for every ppm.view user` (no soaw/adr permission needed, no EA Delivery tab ever), `choosing Portfolio writes tab=portfolio and keeps the board params`, `choosing Build cost deletes tab`; rewrite the `tab=ea-delivery` cases of `PpmHome.board.test.tsx` and `PpmHome.mutation.test.tsx` onto Build cost / Portfolio (the board must still mount only once the link shows `tab=portfolio`); `AppLayout.part1` — `CORE_REPORTS` gains `/reports/build-cost` right after `/reports/cost`, new `PPM off: the Reports menu has no Build cost`; `AppLayout.part2` — the drawer highlight at `/reports/cost` reads "Running costs"; `routePermissions` — `/reports/build-cost` needs `ppm.view` and is reachable without `costs.view`.
- [ ] **Step 2: Run** the files; expect FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the files plus `PpmProjectDetail.permissions.test.tsx`, `SavedReportsPage` and `MySavedReportsSection.test.tsx`, `tsc`, `npm run lint:biome`; expect PASS.
- [ ] **Step 5: Commit (session)** `feat(ppm): Build cost is the first PML tab and a Reports entry; Cost becomes Running costs`.

### Task 9: Earned-value tiles (R20 portfolio) (frontend-dev) — last implementation task

**Starts only after part 2 PR B has merged and this branch has been rebased on `main`** (the session rebases, resolves conflicts, reruns the tests of Tasks 4-8). Tasks 10 and 11 may run before it while PR B is open; the closing chain (Task 12) waits for it.

**Files:**
- Modify: `frontend/src/features/ppm/BuildCostTiles.tsx` (second row), `BuildCostReport.tsx` (passes the lifetime data), `en/ppm.json` (`buildCost.ev.*`)
- Test: `BuildCostTiles.test.tsx`

**Interfaces:**
- Consumes: PR B's `frontend/src/features/ppm/earnedValue.ts`. Read its merged exports first and use its **portfolio combine function** with the contract the spec fixes (re-read R20): input per initiative `{ budget, cost, completion }` with completion 0-100 (the helper divides by 100); included = initiatives with a Completion (0 % included, EV 0), cost > 0 and budget > 0; EV = completion × budget; **CPI = ΣEV ÷ ΣCost** over the included, unrounded; **EAC = ΣBudget ÷ CPI** over the same; **Variance at completion = EAC − ΣBudget** (positive = expected overrun); the helper returns the included and excluded counts. Feed it `lifetime_budget`, `lifetime_cost`, `completion` of the report's in-scope initiatives (`inScope(...).initiatives`). **If the merged helper has no portfolio function, or its contract differs from the above, stop and report to the session**: the helper is PR B's, this task does not write a second one. If PR B also exports an (i) info component or a "6 + Other" helper, use them and delete the local equivalents.
- Produces: a second tile row **CPI (estimate)**, **EAC (estimate)**, **Variance at completion (estimate)**, each with an (i) (PR B's component, or `MetricCard` composed with an `IconButton` opening a `Popover`) explaining the figure, its formula and a worked example (fixed figures in the key: Budget 100 000, Cost 60 000, Completion 50 % → EV 50 000, CPI 0.83, EAC 120 000, Variance 20 000), the excluded count, and "the portfolio counts own lines only, so a programme's CPI here can differ from its page"; under the row "Earned value uses lifetime totals; it does not follow the fiscal year". No included initiative → the three values read "n/a".

- [ ] **Step 1: Write failing tests**: `shows CPI, EAC and Variance from the lifetime map` (two included initiatives: assert CPI = ΣEV ÷ ΣCost unrounded, EAC = ΣBudget ÷ CPI, Variance = EAC − ΣBudget with its sign), `an initiative with 0 % completion is included with EV 0`, `initiatives without Completion, cost or budget are excluded and counted in the (i)`, `the row ignores the fiscal year` (same figures for two years' rows), `n/a with nothing included`.
- [ ] **Step 2: Run** `npx vitest run src/features/ppm/BuildCostTiles.test.tsx`; expect FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** it, `BuildCostReport.test.tsx`, `tsc`; expect PASS.
- [ ] **Step 5: Commit (session)** `feat(ppm): earned-value tiles on the Build cost report`.

### Task 10: Browser specs (e2e-tester)

**Files:**
- Create: `frontend/e2e/ppm-build-cost.spec.ts`
- Modify: `frontend/e2e/pml-financials.spec.ts` (line 242: `gotoApp(page, "/ppm")` expects the board → `/ppm?tab=portfolio`)

- [ ] **Step 1: Write about 8 specs** (owner's decision; `requireDisposableStack()` before any write; data through `Scratch` in `ppm-support.ts`, deleted in `afterAll`): (1) `/ppm` and `/ppm?tab=ea-delivery` open Build cost, clicking Portfolio writes `tab=portfolio` and shows the board; (2) the Reports menu lists Running costs then Build cost, which opens `/reports/build-cost`; (3) the tiles of a scratch initiative scoped through All cards match its lines (budget, cost, invoiced, budget used); (4) a field filter narrows the tiles; (5) a fiscal-year step changes the figures; (6) a legend click on the parent-Provider donut changes its centre total; (7) a scope with no line in the year shows the empty message; (8) the `viewer` account (no cost access) sees the empty message and no amount.
- [ ] **Step 2: Run** only these specs on the isolated stack: `scripts/e2e/docker-e2e.sh all e2e/ppm-build-cost.spec.ts e2e/pml-financials.spec.ts e2e/ppm-overview.spec.ts`; expect all green. A product bug goes back to `frontend-dev`.
- [ ] **Step 3: Commit (session)** `test(e2e): Build cost report`.

### Task 11: User manual and screenshots (docs-keeper)

**Files:**
- Modify: `docs/guide/ppm.md`, `docs/guide/reports.md`, `scripts/screenshots/pages.ts`

- [ ] **Step 1: Write the English manual**: in `ppm.md` a **Build cost** section before **Portfolio Dashboard** (the first tab; toolbar, Provider narrowing with the parent / child rule, fiscal years, undated and forecast notes, the tiles and their meaning, the charts, legends, own lines only, cost access; the earned-value row once Task 9 is in), the Portfolio tab now reached at `?tab=portfolio`, the EA Delivery tab gone (EA Governance under IT Governance and `/reports/ea-delivery` stay); fix the stale "The Cost Report lists only initiatives whose costs you can see" in Permissions; in `reports.md` rename the section to `## Running costs {: #cost-report }` (keeps the anchor) and every menu mention, and add a pointer to Build cost.
- [ ] **Step 2: Screenshots**: retarget `40_ppm_portfolio` to `/ppm?tab=portfolio`, `101_ppm_portfolio_hierarchy` to `/ppm?tab=portfolio&groupBy=Platform&hierarchy=1`, the marketing entry `ppm-portfolio-dashboard` to `/ppm?tab=portfolio`; add a `DOC_PAGES` entry for Build cost at `/ppm` with the next free id (107 at 2.218.0; take the next one if PR B used it) and `filenames` for `en, de, fr, es, it, pt, zh, ru`, referenced in `ppm.md`.
- [ ] **Step 3: Commit (session)** `docs: Build cost report and Running costs`.

### Task 12: Before the PR (session, in CLAUDE.md order)

- [ ] **Step 1: `/translate`**: fills the nine locales for every new key, re-translates the three "Running costs" values (`check_locales.py` lists changed English values) and removes `ppm:tabs.eaDelivery` from the nine locales; it also writes the doc siblings and the screenshot filenames. Expect a clean report.
- [ ] **Step 2: `docs-keeper`** runs `scripts/docs/docker-docs.sh all` (and `capture` for 40, 101 and the new entry); expect exit 0.
- [ ] **Step 3: Tests of the diff**: backend files of Tasks 1-3 with the guards named there and `python -m mypy app/`; frontend files of Tasks 4-9 (`npx vitest related <changed files>`), one run at a time.
- [ ] **Step 4: Browser**: rerun Task 10's command if Tasks 9 or 11 changed anything it covers.
- [ ] **Step 5: Review chain**, each a fresh agent: `code-simplifier` → rerun the tests of the files it touched → `code-reviewer` (`ponytail-review`) → its fixes, all grades, each with a test → `security-reviewer` (both static checklists) → its fixes. Record each reviewer's commit, scope and findings in the chat.
- [ ] **Step 6: Rules follow the code**: a fresh agent drafts changes for the rules whose `paths:` the diff touches (at least `ppm.md`: `PpmHome` tabs, Build cost; `cost-fiscal-year.md`: the scope hook source; `card-read-scope.md` if it lists scope routes); edit a rule only after the owner's yes for that file.
- [ ] **Step 7: Learnings**: propose them one at a time; `trail note` only after a yes.
- [ ] **Step 8: VAPT** (two new routes): the `vapt` agent on the isolated `turboea-vapt` stack, report first; fixes only after the owner has read it, each with a regression test.
- [ ] **Step 9: Version and changelog**: `/VERSION` minor bump; `## [x.y.z] - <date>` in `CHANGELOG.md` — Added (Build cost report on the PML home and in Reports, with Provider narrowing, fiscal-year Time Travel, KPI tiles, charts with clickable legends and estimated earned value), Changed (the PML home opens on Build cost, Portfolio at `?tab=portfolio`; the EA Delivery tab left the PML home; the Cost report is named Running costs).
- [ ] **Step 10: The PR**: merge the updated `main` locally, resolve conflicts, open the PR with `.github/pull_request_template.md`; the Test Plan carries the mutation scores and survivors read from the CI jobs (never run locally) and the answer to each Guard Ratchet finding.
