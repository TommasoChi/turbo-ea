# Initiative pages, PR B: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Budget & Costs tab of an Initiative (and the printable report, which follows it) shows the totals strip with invoicing and an estimated earned value, and three Provider charts in place of "Spend over time"; a parent that derives its costs from its children gets the same, through an extended rollup.

**Architecture:** One backend change: `GET /ppm/initiatives/{id}/rollup` gains the descendants' invoiced total and a per-Provider cost breakdown. Frontend: three pure modules (`earnedValue.ts`, `providerCostModel.ts`, `costSummary.ts`) under `features/ppm/`, two shared components (`PpmCostSummary` for the strip and the Capex / Opex table, `ProviderCostCharts` for the three charts), mounted by `PpmCostTab` and by `PpmProjectReport` (print mode). `EChart.tsx` is not touched.

**Tech Stack:** FastAPI + Pydantic + SQLAlchemy async, React 19 + MUI 6, ECharts through `components/charts/EChart.tsx`, Vitest + Testing Library, pytest, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-26-initiative-pages-design.md` — read "What exists today for PR B", R8, R9, R17, R20 and the PR B blocks of "Agent's calls" (owner's decisions Q1-Q4 and builder check 2). R1-R7 and R10 are built (PR A).

## Global Constraints

- Branch `feat/initiative-pages-b` (from `main` b8c28be2a); never commit to `main`. Author **English only**; the nine locales come from `/translate`, called with the changed key `ppm:totalActual` named explicitly (old "Total Actual", new "Total Cost").
- Tests for every change; mock the API client with `vi.mock("@/api/client")`; ECharts is mocked in jsdom (mock `@/components/charts/EChart` to capture `option` and `onLegendSelectChanged`). One test run at a time, never the whole suite, **never mutation testing locally**. Backend paths without `backend/` prefix: `./scripts/test.sh tests/api/<file> -k <name>` from the repo root.
- Before every backend commit `cd backend && ruff format . && ruff check .`; when the branch touches `backend/`, `python -m mypy app/` from `backend/` before the PR. Before every frontend commit `cd frontend && npx tsc --noEmit -p . && npm run lint:biome`.
- No raw hex outside `theme/tokens.ts`; chart colours through `useEChartsTheme().categorical`, `CHART_OTHER`, `COST_UNSPECIFIED` and the new `CHART_HIDDEN` token; all text through `useTranslation("ppm")`; MUI 6 only; `EChart.tsx` is **not** modified.
- Amounts only with cost view: the tab is already hidden without it, the report already drops its cost section without it, the rollup withholds amounts when the root is outside `card_ids_with_cost_access`.
- Definitions (spec): Cost = `actual` of cost lines. Variance = Total Cost − Total Budget, % of budget (none when budget ≤ 0), `success` below 0, `warning` above, default at 0. Invoiced % and Remaining % are of Total Cost (none when cost ≤ 0). EV = completion/100 × Budget; CPI = EV ÷ Cost; EAC = Budget ÷ CPI (unrounded CPI); Variance at completion = **EAC − Budget**.
- One minor bump of `/VERSION` (2.218.0 → 2.219.0, re-bumped on rebase if PR C merged first) and one `CHANGELOG.md` heading; OpenAPI regenerated (the rollup schema changes).

## Review Focus

- A **parent with derived costs** (no cost line of its own, children with Providers and invoices): strip, donut and bars read the rollup and sum to the derived Total Cost; a child without cost access or hidden does not count (Tasks 1, 3, 7).
- A **Provider the reader cannot see** (parent or child): one unnamed "Provider not visible" entry, the totals still add up, no name in the payload or the UI (Tasks 1, 3, 6).
- **Degenerate numbers**: no work packages, Completion 0%, Cost 0, Budget 0, a credit note making a group negative: n/a or excluded-and-listed, never `NaN`, `Infinity` or a blank chart (Tasks 2, 3, 4, 6).
- **Legend click then redraw** in each chart: totals follow, the selection survives a re-render, hiding everything shows 0, the budget line never disappears (Task 6).
- **No Provider source configured** (and the demo data, which has no Providers nor invoices): charts 1-2 replaced by one line, chart 3 and the strip still correct (Tasks 6, 7).

## Agent's calls made for the owner (2026-11-29, owner asleep, authorised to decide)

- Screenshot: `43_ppm_budget_costs` is retaken as is (it shows the Plan Budget table); no new screenshot entry, because the demo seed has no Providers or invoices and the charts would show only the "No Provider source" line. The manual describes the strip and charts in text.
- e2e set: `ppm-overview.spec.ts`, `ppm-plan-budget.spec.ts`, `pml-financials.spec.ts`, `report-print.spec.ts`, `initiative-card-page.spec.ts` (the PPM set of `.claude/rules/ppm.md` plus the report), new scenarios in `pml-financials.spec.ts` (it already configures a Provider source and writes invoices through the API, with `E2E_PML_DISPOSABLE` set).
- The `variance` label stays "Variance" (the mockup's "(cost − budget)" goes in the tile subtitle of the tab only).
- Owner's authorisation, 2026-11-29, written by the owner in this session: "Scegli per me fai tutto quello che è necessario per pubblicare la PR e fare il merge ... comprese le regole ed il claude.md i learning". It covers the rule edit of Task 10 step 6, the learnings of step 7, push, PR and merge (merge only with every required check green; never the `guard-change-approved` label).

## Corrections from the plan review (binding: they override the task text below)

1. **Task 1**: `backend/tests/api/test_ppm_amounts_withheld.py:148` pins `PpmRollupOut.model_fields − ROLLUP_AMOUNTS`; add `total_invoiced` and `by_provider` to `ROLLUP_AMOUNTS` and run that file in Step 4. `total_invoiced` = the sum of the `invoiced` of the **same counted rows** (capex/opex cost lines), so it agrees with the derived Total Cost (test: an invoiced "other" line does not count). Hidden Providers group by the projected id (None when UNAVAILABLE): two different hidden Providers are **one** `{"status": "UNAVAILABLE"}` entry (test). The per-card cost-access profiles are in `test_ppm_amounts_withheld.py` (`_user`, `COST_CONTROLLER_CARD_PERMISSIONS`), not in `test_ppm_rollup_endpoint.py`.
2. **Task 9**: spec paths are relative to `frontend/` (the script mounts it as `/work`): `e2e/...`, as in Step 3 now.
3. **Task 5, tiles on `MetricCard`** (`label` and `subtitle` are strings, `subtitle` is always `text.secondary`, `color` is a CSS colour for the left border): the tile `value` holds the amount and the percentage, both in the tone colour, plus the (i) `IconButton` next to the number; `subtitle` carries only `varianceSubtitle` (tab) or nothing; the tone maps to `theme.palette[tone].main` (no colour for `default`) passed to `color` / `iconColor`, as the report does. Tile amounts use the KPI compact format of the Overview and the report (`compactAmount`); the Capex / Opex table uses exact amounts (`usePpmFinancialAmount`). In the report the (i) is not rendered on screen either (print mode): a choice, stated in the manual.
4. **Task 6, chart 3 axis**: ECharts scales the axis on series data only (`cumulativeChartOption.ts:82-99`): set `yAxis.max = niceMax(budget)` (reuse the existing helper) when the budget exceeds the tallest column; test `yAxis.max >= budget`. In RTL place the markLine label as `cumulativeChartOption.ts` does.
5. **Task 8**: the key `pdfOfBudget` loses its only use (`PpmProjectReport.tsx:798`); `i18n/unusedKeys.sourceScan.test.ts` allows no unused key and `/translate` does not delete keys: remove `pdfOfBudget` line by line from the ten `ppm.json` files in Task 8's commit. Any other key Task 7-8 leave unused (check `npx vitest run src/i18n`) goes the same way.
6. **Task 7**: `PpmManageDialog.test.tsx` mocks `./PpmCostTab`; the dialog test goes in a new `PpmManageDialog.cost.test.tsx` without that mock (mock `@/api/client` and `EChart`), asserting the strip and `ProviderCostCharts` render. The `./usePpmFinancials` mock in `PpmCostTab.test.tsx` must also export `usePpmCompletion`.
7. **Tasks 5, 6, 8, print and PPTX deck**: in `print`, each strip row is `className="ppm-report-tiles" data-export-row` with the `MetricCard`s as direct children (`print.css` keeps those whole); the Capex / Opex table is `data-export-row`; each chart is `data-export-keep` with its title `data-export-heading`; `readOnly` charts pass `devicePixelRatio: EXPORT_DPR` (as `PpmCostCharts` does). `report-print.spec.ts` covers them.
8. **Task 8, report with `financialsError`**: `CostsSection` mounts with `financials` undefined; then Total Invoiced and Remaining show "—" (`PpmCostSummary` prop `invoiced: number | null`) and the charts are not drawn (the Alert is already there). Test it.
9. **Tasks 3 and 6, exclusions**: segments of bars in `excludedBars` are dropped; segments whose parent is in `excludedParents` keep the raw parent key and are drawn in charts 2 and 3 as a series outside `legend.data`, colour `CHART_HIDDEN`. Test the sum on an input without exclusions, plus one test with an exclusion.
10. **Task 6, legend keys**: state is `Record<key, boolean>`; the option maps key → displayed label for `legend.selected`, the handler maps label → key. The `(2)` disambiguation also applies against the special labels (a Provider named "Other", "Unspecified" or "Provider not visible"). Extra tests: a click in chart 1 hides nothing in charts 2 and 3; toggles and totals in charts 2 and 3.
11. **Task 4 tones**: `varianceTone(value: number | null)` (null → `default`); `cpiTone` decides on the CPI rounded to two decimals.
12. **Global constraints**: before every frontend commit also `npm run lint` (ESLint) and `npm run knip` (both in CI's Frontend Lint). Before starting a Docker stack also check `docker ps --format '{{.Names}}'` for `tea-e2e-`, `turboea-vapt`, `tea-docs` containers (the other session's) and wait; always `down` at the end.
13. **Task 7**: in `PpmManageDialog` mount `PpmCostTab` only when the rollup request has settled (data or error), so a derived parent never flashes the empty state.
14. **Task 8 tests**: also assert the "Total Cost" label and the default colour at variance 0, on the Overview and the report.
15. **Task 10 step 1**: the manual also says the card page's Manage popup shows the strip and the charts. **Agent's call fix**: without a Provider source chart 3 still draws one "Unspecified" stack; screenshot 43 stays valid because it scrolls to the table.

---

### Task 1: Rollup carries the descendants' invoiced total and per-Provider cost (backend)

**Files:**
- Modify: `backend/app/schemas/ppm.py` (`PpmRollupOut`, new `PpmRollupProvider`)
- Modify: `backend/app/services/ppm_providers.py` (new `provider_cost_breakdown`)
- Modify: `backend/app/services/ppm_portfolio_service.py` (`build_initiative_rollup`)
- Modify: `docs/api/openapi.json` (regenerated)
- Test: `backend/tests/api/test_ppm_rollup_providers.py` (new)

**Interfaces:**
- Produces in `schemas/ppm.py`: `class PpmRollupProvider(BaseModel): parent: dict[str, Any] | None = None; provider: dict[str, Any] | None = None; actual: float = 0; invoiced: float = 0` (each dict is `{"id", "name", "status"}` or `{"status": "UNAVAILABLE"}`). `PpmRollupOut` gains `total_invoiced: float | None = None` and `by_provider: list[PpmRollupProvider] | None = None`, set only when the amounts are not withheld (then `0.0` / `[]` with no descendant), absent otherwise (the route already uses `response_model_exclude_unset`).
- Produces in `ppm_providers.py`: `async def provider_cost_breakdown(db: AsyncSession, user: User, initiative_ids: Sequence[uuid.UUID]) -> tuple[float, list[dict[str, Any]]]` — loads the budget lines, the cost lines with `lower(category) in ("capex", "opex")` (the bucket filter `by_year` uses) and the invoice sums per cost line of those initiatives; loads the `cost_item` section config with a local `from app.api.v1.ppm_field_settings import load_section`; calls `project_providers(db, user, config, budgets, costs, budget_projection=...)` **once**; groups each cost line by (its budget line's projected `provider` from `budget_projection`, else `None`; its own projected `provider`) and sums `actual` and the invoices of the counted cost lines; `invoiced_total` is the sum of **every** invoice of those initiatives (as the own side's `actual_invoiced`). Returns `(invoiced_total, entries)` with entries sorted by `actual` descending.
- Consumed by Task 3 (`PpmRollupOut` TS type) and Task 7.

- [ ] **Step 1: Write the failing tests** in `test_ppm_rollup_providers.py`, with a fixture modelled on `provider_setup` (`tests/api/test_ppm_cost_providers.py`): Provider type with hierarchy, parent Provider "Contoso Development" and child "Development Licensing", another Provider; financial-fields settings PUT with `provider_source = {"budget_field_key": "origin", "allow_child_selection": True}`; a root Initiative with **no** cost line and a child Initiative (`parent_id=root.id`) with a budget line (`origin` = parent Provider), two cost lines (one with `provider_child_id` = child) and invoices created through `POST /ppm/initiatives/{child}/invoices`. Tests:
  - `test_rollup_sums_the_children_invoices` — `total_invoiced` equals the sum of the child's invoices.
  - `test_rollup_breaks_cost_down_by_parent_and_effective_provider` — two entries; `parent["name"] == "Contoso Development"` for both; one `provider["name"] == "Development Licensing"`; `sum(actual) == total_actual`.
  - `test_a_provider_the_reader_cannot_see_is_unavailable_without_a_name` — a reader whose read scope hides the Provider card gets `{"status": "UNAVAILABLE"}` and no `name` key anywhere in `by_provider`.
  - `test_a_child_without_cost_access_or_hidden_is_left_out` — reuse the hidden / no-cost-access setup of `test_ppm_rollup_endpoint.py`; its cost and invoices are absent from both fields.
  - `test_without_cost_access_on_the_root_both_fields_are_absent`.
  - `test_no_descendants_gives_zero_and_empty`.
  - `test_a_cost_line_outside_capex_and_opex_is_not_counted` — a cost line with category `"other"` stays out, so `sum(actual)` still equals `total_actual`.
- [ ] **Step 2: Run** `./scripts/test.sh tests/api/test_ppm_rollup_providers.py`; expect FAIL.
- [ ] **Step 3: Implement** `PpmRollupProvider`, the two fields, `provider_cost_breakdown`, and in `build_initiative_rollup` call it with `cost_ids` after `cost_ids` is computed and pass `total_invoiced=` and `by_provider=` to `PpmRollupOut` in the not-withheld branch only.
- [ ] **Step 4: Run** the new file plus `tests/api/test_ppm_rollup_endpoint.py`, `tests/api/test_ppm_ancestor_rollup.py`, `tests/services/test_ppm_rollup.py`, `tests/api/test_ppm_cost_providers.py`; expect PASS.
- [ ] **Step 5: Regenerate OpenAPI** from the repo root with the backend venv: `python scripts/dump_openapi.py`; the diff must contain only the two new fields and the new schema (delete any Decimal `"pattern"` lines a local pydantic adds).
- [ ] **Step 6: Commit** `feat(ppm): the rollup carries the invoiced total and cost per Provider of the initiatives beneath`.

### Task 2: Earned value module (frontend, shared with PR C)

**Files:**
- Create: `frontend/src/features/ppm/earnedValue.ts`, `frontend/src/features/ppm/earnedValue.test.ts`

**Interfaces:**
- Produces (exact; PR C imports it):
```ts
/** completion: percentage 0-100 from GET /completion, null when the initiative has no work packages. */
export interface EarnedValueInput { completion: number | null; budget: number; cost: number }
/** null = n/a. */
export interface EarnedValue { ev: number | null; cpi: number | null; eac: number | null; vac: number | null }
export function earnedValue(input: EarnedValueInput): EarnedValue
export interface CombinedEarnedValue { cpi: number | null; eac: number | null; vac: number | null; included: number; excluded: number }
export function combineEarnedValue(inputs: readonly EarnedValueInput[]): CombinedEarnedValue
```
- Rules: `completion == null || !(budget > 0) || !(cost > 0)` → all null. Else `ev = completion / 100 * budget`, `cpi = ev / cost`; `cpi === 0` → `eac = vac = null`; else `eac = budget / cpi`, `vac = eac - budget`. Combined: included = inputs passing the first test (completion 0 included); none → all null with `included: 0`; `cpi = ΣEV / ΣCost`; `cpi === 0` → `eac = vac = null`; else `eac = ΣBudget / cpi`, `vac = eac - ΣBudget` (sums over included only). Never `NaN` or `Infinity`.

- [ ] **Step 1: Write failing tests**: `the mockup example` (`{completion: 62, budget: 1_200_000, cost: 980_000}` → `ev` 744000, `cpi` ≈ 0.759184 (`toBeCloseTo(0.759184, 6)`), `eac` ≈ 1580645.16 (`toBeCloseTo(1580645.16, 2)`), `vac` ≈ 380645.16, positive = overrun); `no work packages is n/a`; `budget 0 or negative is n/a`; `cost 0 or negative is n/a`; `completion 0 gives cpi 0 and no eac`; `combine sums EV over cost and budget of the included only` (two included, one with completion null → `excluded: 1`); `combine with nothing included is all n/a`; `combine with every completion 0 gives cpi 0 and no eac`.
- [ ] **Step 2: Run** `npx vitest run src/features/ppm/earnedValue.test.ts`; expect FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** it and `tsc`; expect PASS.
- [ ] **Step 5: Commit** `feat(ppm): earned value estimate for one initiative or many`. Then send the exact `Interfaces` block above to the PR C session (`SendMessage` to `local_f39039ae-7126-4f7a-985e-4271bfae8e3a`).

### Task 3: Provider cost model, rollup types, hidden-Provider colour (frontend)

**Files:**
- Create: `frontend/src/features/ppm/providerCostModel.ts`, `providerCostModel.test.ts`
- Modify: `frontend/src/types/index.ts` (`PpmRollupOut`: `total_invoiced?: number; by_provider?: PpmRollupProvider[]`; new `export interface PpmRollupProvider { parent: PmlReferenceDisplay | null; provider: PmlReferenceDisplay | null; actual: number; invoiced: number }`)
- Modify: `frontend/src/theme/tokens.ts` (`export const CHART_HIDDEN = { light, dark } as const`, a neutral distinct from `CHART_OTHER` and `COST_UNSPECIFIED`, with a one-line doc comment)

**Interfaces:**
- Produces:
```ts
export interface ProviderCostRow { parent: PmlReferenceDisplay | null; provider: PmlReferenceDisplay | null; actual: number; invoiced: number }
export type SliceKind = "provider" | "unspecified" | "hidden" | "other";
export interface ProviderLegendEntry { key: string; kind: SliceKind; name?: string; actual: number }   // chart 1 slices = legend of charts 1-3
export interface ProviderBar { key: string; kind: SliceKind; name?: string; actual: number; invoiced: number }  // charts 2-3
export interface ProviderSegment { barKey: string; parentKey: string; actual: number; invoiced: number }
export interface ProviderCostModel {
  parents: ProviderLegendEntry[]; bars: ProviderBar[]; segments: ProviderSegment[];
  excludedParents: { kind: SliceKind; name?: string; actual: number }[];
  excludedBars: { kind: SliceKind; name?: string; actual: number; invoiced: number }[];
  total: number;
}
export const PARENT_SLICE_CAP = 6; export const BAR_CAP = 10;
export function providerRowsFromFinancials(data: PpmFinancials): ProviderCostRow[]   // one row per cost item: parent = its budget line's `provider` (null when no budget line), provider = `cost.provider ?? null`, actual = Number(cost.actual ?? 0), invoiced = Number(cost.total_invoiced ?? 0)
export function providerRowsFromRollup(rollup: PpmRollupOut): ProviderCostRow[]      // `by_provider ?? []`
export function buildProviderCostModel(rows: readonly ProviderCostRow[]): ProviderCostModel
```
- Keys: a readable Provider → its `id`; `status === "UNAVAILABLE"` (or no `id`) → `"__hidden"`; `null` → `"__unspecified"`; folded → `"__other"`. Chart 1: group rows by parent key; net ≤ 0 → `excludedParents`; the `PARENT_SLICE_CAP` largest `provider` groups keep their key, the rest fold into one `other` entry; unspecified and hidden never fold and never count in the cap; order: providers by `actual` desc, then other, unspecified, hidden. Bars: group by effective key with the same rules and `BAR_CAP`; net ≤ 0 → `excludedBars` (with invoiced). Segments: one per (bar key after folding, parent key after folding) with sums; a segment whose parent is in `excludedParents` keeps its raw parent key (no legend entry: always visible). `total` = Σ `actual` of all rows.

- [ ] **Step 1: Write failing tests**: `rows from financials take the budget line's provider as parent`, `a cost item without budget line has no parent`, `rows from the rollup`, `seven parents fold the smallest into Other and keep Unspecified and hidden apart`, `eleven effective providers give ten bars and Other`, `a hidden child under a visible parent is a hidden bar whose segment keeps the visible parent`, `a group with net cost ≤ 0 is excluded and listed`, `segments sum to the bars and the parents`, `total is the sum of every row`, `an empty list gives an empty model with total 0`.
- [ ] **Step 2: Run** `npx vitest run src/features/ppm/providerCostModel.test.ts`; expect FAIL.
- [ ] **Step 3: Implement** the module, the two types and the token.
- [ ] **Step 4: Run** it, `src/theme` guard tests (`npx vitest run src/theme`) and `tsc`; expect PASS.
- [ ] **Step 5: Commit** `feat(ppm): cost by Provider model for the Budget & Costs charts`.

### Task 4: Strip figures (frontend, pure)

**Files:**
- Create: `frontend/src/features/ppm/costSummary.ts`, `costSummary.test.ts`

**Interfaces:**
- Consumes: `FinancialTotals`, `SideTotals` from `derivedFinancials.ts`.
- Produces:
```ts
export type Tone = "success" | "warning" | "default";
export function varianceTone(costMinusBudget: number): Tone          // < 0 success, > 0 warning, 0 default
export function cpiTone(cpi: number | null): Tone                     // < 1 warning, > 1 success, 1 or null default
export function percentOf(part: number, whole: number): number | null // null when whole ≤ 0
export interface VarianceFigure { budget: number; cost: number; variance: number; pct: number | null }
export interface CostSummary {
  budget: SideTotals; cost: SideTotals; total: VarianceFigure; capex: VarianceFigure; opex: VarianceFigure;
  invoiced: number; remaining: number; invoicedPct: number | null; remainingPct: number | null;
}
export function costSummary(totals: FinancialTotals, invoiced: number): CostSummary
export function invoicedTotal(financials: PpmFinancials | null | undefined, rollup: PpmRollupOut | null, costDerived: boolean): number  // derived: rollup.total_invoiced ?? 0; else Number(financials?.actual_invoiced ?? 0)
```
- `variance = cost − budget`; `pct = percentOf(variance, budget)`; `remaining = cost.total − invoiced`; percentages one decimal is a display concern (the component rounds).

- [ ] **Step 1: Write failing tests**: `variance is cost minus budget with a percentage of the budget` (budget 1_200_000, cost 980_000 → −220_000, ≈ −18.33), `no percentage when the budget is 0`, `tones`, `invoiced and remaining are percentages of cost`, `remaining can be negative`, `invoicedTotal reads the rollup on a derived side and the own invoices otherwise`, `capex and opex figures`.
- [ ] **Step 2: Run** `npx vitest run src/features/ppm/costSummary.test.ts`; expect FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** it and `tsc`; expect PASS.
- [ ] **Step 5: Commit** `feat(ppm): Budget & Costs strip figures`.

### Task 5: `PpmCostSummary` strip component (frontend)

**Files:**
- Create: `frontend/src/features/ppm/PpmCostSummary.tsx`, `PpmCostSummary.test.tsx`
- Modify: `frontend/src/i18n/locales/en/ppm.json` (`totalActual` → `"Total Cost"`; new keys below)

**Interfaces:**
- Consumes: Tasks 2 and 4; `MetricCard` (`features/reports/MetricCard`, unchanged), `DerivedValue`, `usePpmFinancialAmount`.
- Produces: `export default function PpmCostSummary(props: { totals: FinancialTotals; invoiced: number; completion: { completion: number; wbs_count: number } | null | undefined; descendantCount: number; print?: boolean })` and `export function CapexOpexTable({ summary }: { summary: CostSummary })`. Row 1: Total Budget (screen: wrapped in `ButtonBase` with `aria-haspopup="dialog"`, opens a `Popover` with `CapexOpexTable`), Total Cost (derived tooltips as today: `derivedBudgetTooltip` / `derivedActualTooltip`), Variance (amount, % subtitle, tone colour), Total Invoiced (% of cost subtitle), Remaining to Invoice (% subtitle). Row 2 (heading "Earned value (estimate)"): CPI (two decimals, `cpiTone`), EAC, Variance at completion (`varianceTone(vac)`), each "n/a" when null, each with an (i) `IconButton` (`aria-label` = the tile's name) opening a `Popover` with the explanation, the formula, the worked example from the live figures and "does not follow the fiscal year" (EAC − Budget noted as the reversed EVM sign). `print`: no buttons or popovers; `CapexOpexTable` rendered under the strip; (i) not rendered. Tone → colour: `success.main`, `warning.main`, `text.primary`.
- New `ppm` keys: `totalInvoiced`, `remainingToInvoice`, `ofTotalCost` ("{{pct}} of Total Cost"), `ofBudget` ("{{pct}} of budget"), `varianceSubtitle` ("cost − budget"), `capexOpexTitle`, `earnedValueTitle` ("Earned value (estimate)"), `cpi`, `eac`, `vac`, `notAvailable` ("n/a"), `cpiHelp`, `eacHelp`, `vacHelp` (explanation + formula + `{{example}}`), `evNotFiscalYear` ("Estimate: Completion is not an accounting value; lifetime totals, does not follow the fiscal year.").

- [ ] **Step 1: Write failing tests**: `shows the five totals with percentages`, `variance is amber above budget and green below`, `clicking Total Budget opens the Capex / Opex table` (keyboard: `Enter` on the button), `earned value tiles from completion, budget and cost`, `n/a without work packages and while completion is loading`, `the (i) explains the formula with the live example`, `print renders the Capex / Opex table and no buttons`, `derived tooltips on a derived side`.
- [ ] **Step 2: Run** `npx vitest run src/features/ppm/PpmCostSummary.test.tsx`; expect FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** it, `tsc`, `npm run lint:biome`; expect PASS.
- [ ] **Step 5: Commit** `feat(ppm): Budget & Costs totals strip with invoicing and earned value`.

### Task 6: `ProviderCostCharts` component (frontend)

**Files:**
- Create: `frontend/src/features/ppm/ProviderCostCharts.tsx`, `ProviderCostCharts.test.tsx`
- Modify: `frontend/src/i18n/locales/en/ppm.json` (chart titles from mockup 2: `chartCostByParentProvider` "Where does the cost go, by parent Provider", `chartCostByProvider` "Which Providers receive the money", `chartCostVsInvoiced` "Are we invoiced as we spend?"; `providerOther`, `providerUnspecified`, `providerHidden` "Provider not visible", `noProviderSource`, `noCostYet`, `excludedGroups` ("Not drawn (net cost 0 or less): {{list}}"), `seriesCost`, `seriesInvoiced`, `budgetLine`)

**Interfaces:**
- Consumes: Task 3 model; `EChart` (`onLegendSelectChanged`), `useEChartsTheme`, `CHART_OTHER`, `COST_UNSPECIFIED`, `CHART_HIDDEN`.
- Produces: `export default function ProviderCostCharts(props: { model: ProviderCostModel; budget: number; providerSourceConfigured: boolean; readOnly?: boolean })`.
  - Colour per legend entry: `provider` entries take `categorical[i]` in `parents` order; other/unspecified/hidden their tokens (mode from the theme).
  - Legend display names: the entry `name`, or the translated label for special kinds; duplicate names get a ` (2)`, ` (3)` suffix so ECharts' name-based legend keeps them apart.
  - Chart 1: pie with `radius: ["55%", "80%"]`, data = `parents`, centre title = sum of visible slices (state `selected1`).
  - Chart 2: horizontal bars, `yAxis` categories = `bars` (labels), one stacked series per legend entry (data = that parent's segment per bar, 0 otherwise), `legend.selected` = `selected2`.
  - Chart 3: `xAxis` categories `[seriesCost, seriesInvoiced]`, one stacked series per segment named after its parent's legend label (series sharing a name hide together), coloured like the parent, tooltip naming the bar's Provider; the budget line is a `markLine` on a dedicated empty series that is not in `legend.data`; `legend.selected` = `selected3`.
  - Each chart's option carries its own `legend.selected` from state (`EChart` redraws with `notMerge: true`); `readOnly` → `legend.selectedMode: false` and no state.
  - `model.total <= 0` or no segments → one line `noCostYet` instead of the three charts; `!providerSourceConfigured` → charts 1-2 replaced by `noProviderSource`, chart 3 drawn; `excludedParents` / `excludedBars` listed under their chart with `excludedGroups`.
- Chart heights: 260 (sm+), 200 (xs), as `PpmCostCharts` does.

- [ ] **Step 1: Write failing tests** (mock `EChart`): `the donut has one slice per parent and the visible total in the centre`, `a legend click removes the slice from the centre total and survives a re-render`, `hiding every slice shows 0`, `bars carry one stacked series per parent with the parent colour`, `chart 3 stacks cost and invoiced by provider and keeps the budget line out of the legend`, `two Providers with the same name get distinct legend labels`, `no Provider source replaces charts 1 and 2 with a line`, `no cost shows the empty line`, `excluded groups are listed`, `readOnly disables legend selection`.
- [ ] **Step 2: Run** `npx vitest run src/features/ppm/ProviderCostCharts.test.tsx`; expect FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** it, `tsc`, `lint:biome`; expect PASS.
- [ ] **Step 5: Commit** `feat(ppm): cost by Provider charts`.

### Task 7: Budget & Costs tab wiring (R8, R9, R20)

**Files:**
- Modify: `frontend/src/features/ppm/PpmCostTab.tsx`
- Test: `PpmCostTab.test.tsx`, `PpmManageDialog.test.tsx`

**Interfaces:**
- Consumes: Tasks 3-6, `usePpmCompletion(initiativeId)`.
- Produces: `PpmCostTab` (props unchanged) renders, under the error/loading states, `PpmCostSummary` (`totals = financialTotals(...)` as today, `invoiced = invoicedTotal(data, rollup, totals.actual.derived)`, `completion = usePpmCompletion(initiativeId).data`, `descendantCount = rollup?.descendant_count ?? 0`), then `ProviderCostCharts` (`model = buildProviderCostModel(totals.actual.derived && rollup ? providerRowsFromRollup(rollup) : providerRowsFromFinancials(data))`, `budget = totals.budget.total`, `providerSourceConfigured = !!data.field_definitions.budget?.provider_field_key`), then `PpmFinanceTree` as today. `PpmCostCharts` is no longer imported here. The strip's Total Budget uses `totals.budget.total` (today the tab used `budget_totals.amount` when not derived: the same number, one source now).

- [ ] **Step 1: Write failing tests** in `PpmCostTab.test.tsx`: `the strip shows Total Cost, invoicing and earned value`, `Spend over time is gone`, `a derived cost side reads invoices and Providers from the rollup`, `charts get the budget line provider as parent`; in `PpmManageDialog.test.tsx`: `the cost tab shows the strip and the charts`.
- [ ] **Step 2: Run** the two files; expect FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the two files, `PpmProjectDetail.permissions.test.tsx`, `PpmCostCharts.test.tsx` (still green: the component stays) and `tsc`; expect PASS.
- [ ] **Step 5: Commit** `feat(ppm): Budget & Costs tab shows the totals strip and the Provider charts`.

### Task 8: Overview and printable report follow (R8, Q2)

**Files:**
- Modify: `frontend/src/features/ppm/PpmOverviewTab.tsx`, `frontend/src/features/ppm/PpmProjectReport.tsx`
- Test: `PpmOverviewTab.test.tsx`, `PpmProjectReport.test.tsx`

**Interfaces:**
- Consumes: Tasks 3-6.
- Produces: Overview variance = `totals.actual.total − totals.budget.total`, colour from `varianceTone` (no percentage). Report: `useMoney().variance` = cost − budget and `useVarianceColor` maps `varianceTone` (default = `text.primary`); the summary strip keeps its tiles (label now "Total Cost"); `CostsSection` replaces its five `MetricCard`s with `<PpmCostSummary print totals={...} invoiced={invoicedTotal(financials, rollup, totals.actual.derived)} completion={data.completion} descendantCount={...} />` and `PpmCostCharts` with `<ProviderCostCharts readOnly ... />` fed like the tab (the report already waits for `financials` before rendering the cost section); `PpmCostCharts` is mounted nowhere after this task.

- [ ] **Step 1: Write failing tests**: Overview `variance is cost minus budget, amber above budget`; report `the cost section shows the strip, the Capex / Opex table and the Provider charts`, `no Spend over time`, `the summary variance has the new sign and colour`, `a derived side reads the rollup`.
- [ ] **Step 2: Run** the two files; expect FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the two files, `PpmMobileLayout.test.tsx`, `PpmProjectDetail.test.tsx` and `tsc`; expect PASS.
- [ ] **Step 5: Commit** `feat(ppm): Overview and printable report show Total Cost and the new Variance; the report follows the tab`.

### Task 9: Browser e2e (e2e-tester)

**Files:**
- Modify: `frontend/e2e/pml-financials.spec.ts` (new scenarios), `frontend/e2e/ppm-overview.spec.ts` (label "Total Cost"), `frontend/e2e/report-print.spec.ts` if it asserts "Spend over time"

- [ ] **Step 1:** Before starting the stack, ask the PR C session (`SendMessage` to `local_f39039ae-7126-4f7a-985e-4271bfae8e3a`) whether `tea-e2e` is in use; wait until free.
- [ ] **Step 2:** `e2e-tester` adds to `pml-financials.spec.ts` (Provider source and invoices set up through the API, with `E2E_PML_DISPOSABLE` set): strip shows Total Invoiced and its percentage; the donut and the bars draw (canvas present, legend entries named after the Providers); a legend click toggles; a parent initiative with a child shows the child's invoiced total; the printable report shows the strip and the three charts. `ppm-overview.spec.ts:280` reads `t("ppm:totalActual")` and follows the label on its own.
- [ ] **Step 3: Run** `scripts/e2e/docker-e2e.sh all e2e/initiative-card-page.spec.ts e2e/ppm-overview.spec.ts e2e/ppm-plan-budget.spec.ts e2e/pml-financials.spec.ts e2e/report-print.spec.ts` (never a bare `all`); expect all green; a product bug goes back to `frontend-dev`.
- [ ] **Step 4: Commit** `test(e2e): Budget & Costs strip, Provider charts and report`.

### Task 10: Manual, translations, changelog, version, review chain, PR

**Files:**
- Modify: `docs/guide/ppm.md` (the "Spend Over Time" passages and "Total Actual": the strip, the Capex / Opex popup, the earned value estimate with its formulas and the EAC − Budget sign, the three charts, the derived parent, the report), `CHANGELOG.md`, `VERSION`, `.claude/rules/ppm.md` (Task step 6)

- [ ] **Step 1:** English manual; `43_ppm_budget_costs` stays referenced.
- [ ] **Step 2:** `/translate` with args naming `ppm:totalActual` (old "Total Actual" → "Total Cost") and the edited passages of `docs/guide/ppm.md`; then `docs-keeper` runs `scripts/docs/docker-docs.sh all` (exit 0) and `capture` for `43` (coordinate with the PR C session first: the docs stack is separate from `tea-e2e` but ask anyway).
- [ ] **Step 3:** Tests of the diff: Tasks 1-8 files, `mypy app/`, one run at a time.
- [ ] **Step 4:** Review chain: `code-simplifier` → re-run touched tests → `code-reviewer` (fix every finding, Minor included, with tests) → `security-reviewer` (both checklists; record commit, scope and findings) → fixes and tests. VAPT not required (no route, no table, no auth change).
- [ ] **Step 5:** `VERSION` minor bump and `## [x.y.z] - 2026-11-29` in `CHANGELOG.md`: Added (invoicing and earned value tiles, Capex / Opex detail, cost by Provider charts, a parent shows its children's invoices and Providers), Changed ("Total Actual" is "Total Cost"; Variance is cost − budget, green below and amber above; the printable report follows the tab; "Spend over time" no longer shown).
- [ ] **Step 6:** Rules follow the code: a fresh agent drafts changes to `.claude/rules/ppm.md` (the strip, the charts, the rollup fields, `earnedValue.ts`); owner pre-authorised the edit (2026-11-29).
- [ ] **Step 7:** Learnings with `trail note` (owner pre-authorised): only what the diff cannot tell (the Q1-Q4 decisions and why; the aggregated-bar legend rule).
- [ ] **Step 8:** Merge updated `main`, resolve conflicts (re-bump `VERSION` if PR C merged first; regenerate OpenAPI), push, open the PR with `.github/pull_request_template.md` (Test Plan with the CI mutation scores and survivors, the agent's calls made for the owner), read CI, fix failures caused by the branch, merge when every required check is green.
