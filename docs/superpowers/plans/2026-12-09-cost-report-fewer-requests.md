# Running costs report: fewer requests and a Refresh button — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Running costs page sends 6 history requests instead of 6 × N, keeps its answers across a change of cost item or fiscal year, and gets a Refresh button and an automatic reload when the card side panel closes.

**Architecture:** Frontend only. The history chart reads `/reports/cost-sankey?cost_field=costTotalAnnual` once per year and derives each component's value in a pure function; the page's cache context loses `costField` and `fiscalYearParam`; `refreshVersion` (already there) is bumped by a new button and by the side panel's close. One backend test pins that the Sankey amounts equal the per-item treemap totals.

**Tech Stack:** React 19, MUI 6, Vitest + Testing Library; pytest for the parity test.

**Spec:** `docs/superpowers/specs/2026-12-09-cost-report-fewer-requests-design.md`

## Global Constraints

- No new route, no change to any backend route, service or response. `GET /reports/cost-treemap` stays.
- Every number on the page stays what it is today (accepted exception: a card whose items cancel to a TCO of exactly 0 drops out of the history chart).
- `fiscal_year` is **omitted** from the history request for the current fiscal year.
- English only in this session: key `cost.refresh` = `"Refresh"` in `frontend/src/i18n/locales/en/reports.json`; the nine locales and the manual siblings come from `/translate`.
- Requests go through `useAbortableEffect`; every `setState` is guarded by `isCurrent()`, and a loading flag is cleared only when `isCurrent()` (`.claude/rules/frontend-patterns.md`).
- No raw hex, MUI only, icons through `MaterialSymbol`.
- No lowered floor, no new skip or `no cover`, no local mutation run, never the whole suite; one test run at a time (the test Postgres is shared).
- Who works: `backend-dev` Task 1; `frontend-dev` Tasks 2–5; `e2e-tester` Task 6; subagents never commit, the session commits after each task.
- Rule files to read before starting: `.claude/rules/cost-fiscal-year.md`, `cost-items.md`, `frontend-patterns.md`, `testing-ci.md`, `docs.md`, `i18n-locales.md`.

## Review Focus

1. **One of the six year requests fails** → the chart keeps its previous rows and the page does not crash (test in Task 3).
2. **Refresh pressed while a reload runs, or the side panel closed during one** → one reload wins, the progress bar ends, old data never blanks (tests in Task 5).
3. **Group selection with several keys (the folded "Others")** → the history chart sums every listed group (test in Task 2).
4. **A catalogue item no card carries in a year** → its value is 0, not `undefined`/`NaN` (test in Task 2).
5. **A card under two providers, selected as a card** → both shares count; selected as one provider group → only that share (test in Task 2).

---

### Task 1: Backend parity test (no product change)

**Files:**
- Create: `backend/tests/api/test_reports_cost_trend_parity.py`
- Read for fixtures: `backend/tests/api/test_cost_report_items_api.py`, `backend/tests/api/test_reports_cost_provider_group.py`

- [ ] **Step 1: Write the test.** Fixture (reuse the helpers of `test_cost_report_items_api.py`): two active cost item types plus one archived; three Application cards and one IT Component with `card_costs` rows for a past year, the current year and the forecast year; one card with only a past-year row (current-year fallback); one card linked to two Providers on different items; a single-select field and a `1:n` relation usable as `group_by`. Parametrize over `fiscal_year ∈ {current-1, None (current), current+1}` × `group_by ∈ {None, "field:<key>", "rel:<key>", "provider"}`. For each catalogue key `c`:

```python
sankey = GET /reports/cost-sankey?type=Application,ITComponent&cost_field=costTotalAnnual[&fiscal_year][&group_by]
treemap = GET /reports/cost-treemap?type=Application,ITComponent&cost_field=c[&fiscal_year][&group_by]
# whole total
assert sankey_sum(c) == pytest.approx(treemap["total"])
# per raw group key (when grouped)
assert sankey_sum(c, group=g) == pytest.approx(sum(i["cost"] for i in treemap["items"] if i.get("group") == g))
```

`sankey_sum`: not by provider, the sum of `costs.get(c, 0)` over nodes whose `type` is neither `CostItem` nor `Group` (restricted, for a group, to targets of links whose source node id is `group:<g>`); by provider, the sum of `link["costs"].get(c, 0)` over links whose source is a `Group` node.

- [ ] **Step 2: Run.** `./scripts/test.sh tests/api/test_reports_cost_trend_parity.py --serial` → all pass. A failure here means the spec's parity claim is wrong: **stop and report**, do not change product code.
- [ ] **Step 3:** `cd backend && ruff format . && ruff check .` clean. Commit `test: pin cost Sankey amounts to the per-item treemap totals`.

### Task 2: `costTrendRows.ts`, the pure derivation

**Files:**
- Create: `frontend/src/features/reports/costTrendRows.ts`, `costTrendRows.test.ts`
- Modify: `frontend/src/features/reports/CostReport.tsx:97-98` (import `rawGroup` instead of defining it)

**Interfaces — Produces:**

```ts
export type TrendSelection = { kind: "card"; id: string } | { kind: "group"; keys: string[] };
export interface TrendSankey {
  nodes: { id: string; type: string; costs?: Record<string, number> }[];
  links: { source: number; target: number; costs?: Record<string, number> }[];
}
/** A Sankey group node's id is `group:<raw group value>`. */
export const rawGroup: (n: { id: string }) => string;
/** Each component's value for one year's Sankey answer. Every component has a number (0 when absent). */
export function costTrendValues(
  r: TrendSankey,
  components: string[],
  opts: { byProvider: boolean; selection?: TrendSelection; scopeIds?: Set<string> | null },
): Record<string, number>;
```

Rules (spec §1): a card node is one whose `type` is neither `CostItem` nor `Group`. Not by provider: sum `node.costs[c] ?? 0` over card nodes. By provider: sum `link.costs[c] ?? 0` over links whose source is a `Group` node. Scope: skip a card whose id is not in `scopeIds`. Card selection: only that card (node, or links targeting it). Group selection: only cards that are targets of a link from a `Group` node whose `rawGroup` is in `keys`; by provider, only those links.

- [ ] **Step 1: Failing tests** in `costTrendRows.test.ts`, one per rule, on a fixture with items `a`, `b`, `c` (no card carries `c`), cards `k1` (`a:100,b:50`), `k2` (`a:10`), groups `g1`→k1, `g2`→k2, and a provider variant where `k1` hangs under `p1` (`a:60`) and `p2` (`a:40,b:50`):
  - ungrouped → `{a:110,b:50,c:0}`
  - provider → `{a:110,b:50,c:0}` read from links
  - scope `{k2}` → `{a:10,b:0,c:0}`
  - card selection `k1` → `{a:100,b:50,c:0}`; by provider the same (both shares)
  - group selection `["g1"]` → `{a:100,b:50,c:0}`; `["g1","g2"]` → `{a:110,b:50,c:0}`
  - provider group selection `["p1"]` → `{a:60,b:0,c:0}`
  - group selection ∩ scope `{k2}` with keys `["g1"]` → all 0
- [ ] **Step 2:** `cd frontend && npm run test:run -- src/features/reports/costTrendRows.test.ts` → FAIL (module missing).
- [ ] **Step 3:** Implement; move `rawGroup` here and import it in `CostReport.tsx`.
- [ ] **Step 4:** Same command → PASS; `npm run test:run -- src/features/reports/CostReport.test.tsx` still passes.
- [ ] **Step 5:** Commit `feat(cost-report): derive history values from one Sankey answer per year`.

### Task 3: `CostTrendChart` reads one Sankey answer per year

**Files:**
- Modify: `frontend/src/features/reports/CostTrendChart.tsx`, `CostTrendChart.test.tsx`

**Interfaces:**
- Consumes: `costTrendValues`, `TrendSankey`, `TrendSelection` (Task 2).
- Produces: `CostTrendChart` props **without `costField`**; every other prop unchanged. `TrendSelection` is re-exported from here (`export type { TrendSelection } from "./costTrendRows"`) so existing imports keep working.

- [ ] **Step 1: Rewrite the request tests** in `CostTrendChart.test.tsx` (rewrite, do not delete) to the new contract:
  - years `[2025, 2026]`, `currentFiscalYear={2026}`, 3 components → exactly 2 `getReport` calls: `/reports/cost-sankey?type=Application&cost_field=costTotalAnnual&fiscal_year=2025` and `/reports/cost-sankey?type=Application&cost_field=costTotalAnnual` (no `fiscal_year`);
  - `groupBy="provider"` and `cardFilters` appear as `&group_by=provider&card_filters=<encoded>`;
  - rerender with other `components` → no new call, the option's series follow the new components;
  - rerender with another `selection` or `scopeIds` → no new call, rows recomputed;
  - bump `refreshVersion` → 2 new calls;
  - one year's request rejects → no crash, the chart keeps the rows it had (Review Focus 1).
  Query order must match `useCostBreakdown`'s (`type`, `cost_field`, `fiscal_year`, `card_filters`, `group_by` via `URLSearchParams`) so the current-year answer is shared in the cache; assert on parsed params, not on a literal string, except for the cache-sharing test in Task 4.
- [ ] **Step 2:** `npm run test:run -- src/features/reports/CostTrendChart.test.tsx` → FAIL.
- [ ] **Step 3: Implement.** State `fetched: { fiscalYear: number; sankey: TrendSankey }[]`. Build the URL exactly as `useCostBreakdown` does (`new URLSearchParams({ type: typeParam, cost_field: "costTotalAnnual" })`, then `fiscal_year` only when `year !== currentFiscalYear`, then `card_filters`, then `group_by`). Effect deps: `[typeParam, years, currentFiscalYear, groupBy, cardFilters, refreshVersion, getReport]`. `rows` memo: `{ fiscalYear, ...costTrendValues(sankey, components, { byProvider: groupBy === "provider", selection, scopeIds }) }`, deps `[fetched, components, groupBy, selection, scopeIds]`. Remove `TrendResponse`, `rowValue` and the `costField` prop.
- [ ] **Step 4:** Same command → PASS.
- [ ] **Step 5:** Commit `feat(cost-report): history chart sends one request per year`.

### Task 4: Page wiring — cache key and the removed branch

**Files:**
- Modify: `frontend/src/features/reports/CostReport.tsx` (~657-659 cache key, ~944-952 `trendComponents`, ~1022-1036 chart props), `CostReport.test.tsx` (and `CostReport.branches.test.tsx` / `CostReport.mutation.test.tsx` / `CostReport.fixes.test.tsx` where they pin trend or post-import URLs)

- [ ] **Step 1: Failing tests** in `CostReport.test.tsx`:
  - on Forecast, changing the cost item sends, the first time, **Sankey view: 1** request; **treemap view: 2** (main + current-year baseline); **table view: 2** (main + previous year); in all three **no** request whose `cost_field` is `costTotalAnnual` beyond those already sent for the history chart;
  - going back to an item already shown → 0 requests; going to a year already shown and back → 0 requests;
  - the table view's breakdown request for the current year and the history chart's current-year request are one call (same URL, cached);
  - changing card type, group-by or a filter still re-requests;
  - the two tests that pin the post-import URLs expect the Sankey history URLs.
- [ ] **Step 2:** `npm run test:run -- src/features/reports/CostReport.test.tsx` → the new tests FAIL.
- [ ] **Step 3: Implement.** Cache context: `JSON.stringify([cardTypeKey, effectiveGroupBy, cardFiltersParam, refreshVersion, user])`. `trendComponents`: `costField === "costTotalAnnual" ? (sortedCatalogue?.map((c) => c.key) ?? []) : [costField]`, no `components` fallback; `colorOf={itemColorOf}`. Drop the `costField` prop on `<CostTrendChart>`. Remove `componentsFor` state and whatever only fed the removed fallback, if nothing else reads it (check `trendLabelOf` and the treemap legend first; keep it if they do).
- [ ] **Step 4:** `npm run test:run -- src/features/reports/CostReport.test.tsx src/features/reports/CostReport.branches.test.tsx src/features/reports/CostReport.mutation.test.tsx src/features/reports/CostReport.fixes.test.tsx src/features/reports/useCostReportCache.test.tsx` → PASS (`useCostReportCache.test.tsx` unchanged).
- [ ] **Step 5:** Commit `feat(cost-report): keep loaded answers across cost item and fiscal year changes`.

### Task 5: Refresh button, reloading state, reload on side-panel close

**Files:**
- Modify: `frontend/src/features/reports/CostReport.tsx` (state ~360, main effect ~661-710, toolbar ~1505, side panel ~1842-1847), `useCostBreakdown.ts`, `useCostBreakdown.test.ts`, `CostReport.test.tsx`, `frontend/src/i18n/locales/en/reports.json`, `docs/guide/reports.md`

- [ ] **Step 1: Failing tests.**
  `useCostBreakdown.test.ts`: after a first answer, a rerender that changes only `refreshVersion` keeps `breakdown` equal to the previous map until the new answer lands, then replaces it; a change of `typeParam`, `fiscalYear`, `cardFilters`, `groupBy` or `enabled` still sets `null` first.
  `CostReport.test.tsx`:
  - a button named "Refresh" (`cost.refresh`) is in the toolbar; clicking it re-sends the main request (and, on Forecast, the 6 history requests);
  - while that reload is pending: a `progressbar` is shown, the previous tiles/rows (table per-item columns included) are still in the document, the button is disabled; when it resolves the progressbar is gone and the button enabled;
  - closing the card side panel re-sends the main request with the old data still on screen;
  - a second reload started while the first is pending (close the panel during a Refresh) ends with the progressbar gone and the last answer shown (Review Focus 2).
- [ ] **Step 2:** `npm run test:run -- src/features/reports/useCostBreakdown.test.ts src/features/reports/CostReport.test.tsx` → FAIL.
- [ ] **Step 3: Implement.**
  - `useCostBreakdown`: clear the map at the start of a run only when something other than `refreshVersion` changed (keep the previous dependency key in a ref).
  - `CostReport`: `const [reloading, setReloading] = useState(false)`; `const reload = useCallback(() => setRefreshVersion((v) => v + 1), [])`. The main effect sets `reloading` true when it starts with data already on screen and false when it settles **and** `isCurrent()`; it must not clear `rawItems` / `sankeyData` at the start of a run. Render `<LinearProgress />` above the report while `reloading`.
  - Toolbar, next to Import: `<IconButton>` in a `<Tooltip title={t("cost.refresh")}>`, `aria-label={t("cost.refresh")}`, `<MaterialSymbol icon="refresh" />`, `disabled={reloading}`, `onClick={reload}`; hidden in print like its neighbours.
  - Side panel: `onClose={() => { setSidePanelCardId(null); reload(); }}`. Import dialog: `onApplied={reload}`.
  - `en/reports.json`: `"cost.refresh": "Refresh"`, next to the other `cost.*` keys.
  - `docs/guide/reports.md`, *Running costs*, after the **Fullscreen** paragraph: `**Refresh** — The refresh button in the toolbar reloads the report's figures; the report also reloads by itself when you close a card's side panel. The figures on screen stay visible while the new ones load.`
- [ ] **Step 4:** Same command → PASS; `npx vitest related src/features/reports/CostReport.tsx src/features/reports/useCostBreakdown.ts --run` → PASS; `npm run lint:biome` clean on the touched files.
- [ ] **Step 5:** Commit `feat(cost-report): Refresh button and reload when the card side panel closes`.

### Task 6: Translations, manual, browser check, review chain, version

- [ ] **Step 1:** `/translate` (key `cost.refresh`, the manual sentence in nine siblings). Commit.
- [ ] **Step 2:** `docs-keeper`: `scripts/docs/docker-docs.sh all`; retake `34_report_cost` (the toolbar now shows the button) with `docker-docs.sh capture`. Commit.
- [ ] **Step 3:** Tests of the diff once more (the files of Tasks 2–5, the i18n parity tests, `src/i18n/unusedKeys.sourceScan.test.ts`).
- [ ] **Step 4:** `e2e-tester`: one spec `frontend/e2e/cost-report-refresh.spec.ts` on the `tea-e2e` stack — open `/reports/cost`, pick Forecast, assert exactly 6 `cost-sankey` history requests and no `cost-treemap` request per item, change the cost item and assert no new history request, press Refresh and assert the requests are re-sent and the chart never disappears. Run `scripts/e2e/docker-e2e.sh all cost-report-refresh.spec.ts`. Commit.
- [ ] **Step 5:** Review chain, each by a fresh agent: `code-simplifier` → tests of touched files → `code-reviewer` → fixes + tests → `security-reviewer` (snapshot / record) → fixes + tests. No `vapt`: no route, table, permission or auth change.
- [ ] **Step 6:** Rules follow the code: draft the change to `.claude/rules/cost-fiscal-year.md` (the sentence "its fetches are keyed only on type, cost field, components, years, `group_by` and `card_filters`" and "Per-card, per-item amounts come only from `/reports/cost-sankey` … never from N treemap calls") and any `feature-map.md` row; show each file to the owner, edit only on his yes.
- [ ] **Step 7:** Propose learnings one by one; write with `trail note` only on a yes.
- [ ] **Step 8:** Merge `origin/main`; `/VERSION` minor bump from the then-current value (2.238.2 → 2.239.0 today) with `## [x.y.z] - <date>` in `CHANGELOG.md`: *Added* "Running costs: a Refresh button reloads the report; the report also reloads when a card's side panel closes." *Changed* "Running costs: the history chart loads with one request per year, and changing the cost item or the fiscal year no longer reloads data already shown." Commit.
- [ ] **Step 9:** Stop. Push and PR only on the owner's go-ahead.

## Feature map coverage

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 1 Cards & inventory | 10 Costs | Nothing: card writes and cost recompute are untouched. | — |
| 2 Card page | 10 Costs | The report embeds the card page in its side panel; closing the panel reloads the report. The Costs section itself is untouched. | 5 |
| 3 Metamodel admin | 10 Costs | Nothing: no cost field key is read differently. | — |
| 4 Relations | 10 Costs | Nothing: relation cost attributes are not involved. | — |
| 10 Costs | 32 Web portals | Nothing: card filters stay a server-side request parameter, sent as today. | 3 (param forwarded, tested) |
| 10 Costs | 11 Licensing | Nothing: import limits and shared yearly-row helpers are backend and untouched. | — |
| 10 Costs | 36 Workspace transfer | Nothing: the cost import is untouched; it still bumps `refreshVersion` when applied. | 5 (`onApplied={reload}`) |
| 10 Costs | 4 Relations | Nothing: provider shares are read from the Sankey answer as the Sankey view already does. | 1, 2 |
| 11 Licensing | 10 Costs | Nothing: the Licensing report uses the backend grouping, not the page's cache or history chart. | — |
| 12 PPM / Initiatives | 10 Costs | Nothing: Build cost imports only `costCardFiltersParam`, which does not change. | — |
| 13 BPM | 10 Costs | Nothing: cost value helpers are untouched. | — |
| 22 Dashboards | 10 Costs | Nothing: dashboard widgets do not use the report's requests. | — |
| 27 Calculations | 10 Costs | Nothing: no cost key changes. | — |
| 28 Surveys & Todos | 10 Costs | Nothing: the cost field filter is untouched. | — |
| 32 Web portals | 10 Costs | Nothing: portal cost stripping is untouched. | — |
| 34 Settings | 10 Costs | Nothing: the fiscal-year start is still read from each answer (`current_fiscal_year`). | — |
| 37 Platform migration | 10 Costs | Nothing: recompute contract untouched. | — |
| 41 AI & ServiceNow | 10 Costs | Nothing: cost services untouched. | — |
| 43 MCP server | 10 Costs | Nothing: `get_cost_treemap` and its route are untouched. | — |
