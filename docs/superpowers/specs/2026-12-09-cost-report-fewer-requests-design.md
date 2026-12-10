**Shipped:** [TommasoChi/turbo-ea#143](https://github.com/TommasoChi/turbo-ea/pull/143)

# Running costs report: fewer requests and a Refresh button — design

Short design (small change). Status: draft until the owner approves it. Builder check done by a
fresh `spec-plan-reviewer` on 2026-12-09; its answers are folded in below.

## Intent

The backlog entry "Cost report: load once, compute in the browser, with a Refresh button" asked for
one request per card type and every other change computed in the browser. Reading the code on
2026-12-09 showed where the requests really go:

- On **Forecast** the history chart (`CostTrendChart.tsx`) sends one `GET /reports/cost-treemap`
  per year **per cost item**: 6 years × N catalogue items, each answer carrying every card's full
  `attributes`. With the total selected, N is the whole catalogue.
- The page's request cache (`useCostReportCache.ts`) is thrown away whenever the cost item or the
  fiscal year changes, so those 6 × N requests are sent again on each change.
- There is no way to reload the data short of reloading the page.

Two claims of the backlog entry do not hold today: the Sankey is a single request, and its values
after a scope filter are exact, not estimated.

The owner chose the small way (2026-12-09): remove that waste in the page, no new route. The owner's
instance has 178 Application and IT Component cards; a full "compute everything in the browser"
rewrite solves a thousands-of-cards problem it does not have, and would move server-only rules
(current-year fallback, "does it count in that year", per-year relation groups, provider shares,
per-card cost access) into the browser, where the numbers could drift.

## Goals

1. The history chart sends **one request per year** (6), whatever the number of cost items.
2. Changing the **cost item** sends no request for the history chart, and changing the cost item
   or the **fiscal year** back to a value already shown sends no request at all.
3. A **Refresh** button reloads the report's data.
4. Every number on the page stays what it is today.

## Non-goals

- No new route, no change to any backend route, service or response.
- No change to how grouping, filters, provider shares, scope or drill are computed.
- No single "all years" request (approach B below); it can be added later on top of this.
- `GET /reports/cost-treemap` is not removed or changed (the MCP tool `get_cost_treemap` uses it).

## Anti-goal

A history chart whose bars differ, even by a cent beyond float noise, from what the page shows
today for the same selection.

## Approaches considered

- **A — page only (chosen).** The history chart reads per-card per-item amounts from the request
  that already carries them, `GET /reports/cost-sankey?cost_field=costTotalAnnual`, one per year;
  the cache survives a change of cost item or fiscal year; a Refresh button. Small, no new route.
- **B — one new route returning all years at once.** 1 request instead of 6 and a snappier year
  change, but a new route (OpenAPI, VAPT) for little gain at this size. Can follow A.
- **C — the backlog entry as written: everything in the browser.** A rewrite of the page and of
  the 100+ tests that pin it, and the server's rules duplicated in TypeScript. Rejected for now.

## Design

### 1. History chart: one request per year

The page offers Application and IT Component only (`typeOptions`, `cost-fiscal-year.md`), so every
selected type is a cost-item type. The unreachable other branch is **removed**: the per-component
treemap requests, `TrendResponse` and the fallback of `trendComponents` on the treemap's
`components`. The chart's series are the whole catalogue for TCO and `[costField]` for a single
item, as today.

For each year in `years`, `CostTrendChart` requests

`/reports/cost-sankey?type=<types>&cost_field=costTotalAnnual[&fiscal_year=<y>][&group_by=<g>][&card_filters=<f>]`

through the page's `getReport`. `fiscal_year` is **omitted for the current fiscal year**, exactly
as `useCostBreakdown` and the main request do, so the three share one cached answer. The route
resolves an omitted year to the current one (`reports.py`, `target_fy = fiscal_year if … else fy`).

From each answer the chart derives, per component `c`, the year's value:

- **Not grouped by provider:** the sum over card nodes (every node whose `type` is neither
  `CostItem` nor `Group`) of `node.costs[c] ?? 0`.
- **Grouped by provider:** the sum over group → card links of `link.costs[c] ?? 0` (a provider
  link carries its share's exact amounts).
- **Scope** (`scopeIds`): a card outside the set contributes nothing.
- **Selection, card:** only that card's node (or its links) contributes.
- **Selection, group:** only cards linked from a group node whose raw key is in `selection.keys`
  contribute; with provider grouping, only those links.

The raw key of a group node is read the way `CostReport.tsx` reads it today (`rawGroup`); move
that helper next to the Sankey helpers if the chart needs it, do not write a second one.

The derivation is a pure function in its own module (`costTrendRows.ts`), tested on its own.

The effect's dependencies lose `costField` and `components`: the fetch no longer depends on
either. Rows are recomputed from the fetched answers when `components`, `selection` or `scopeIds`
change.

**Why the numbers stay the same.** Today a bar segment is the `total` (or the filtered item sum)
of `cost-treemap?cost_field=<c>&fiscal_year=<y>`, which lists the cards whose amount for item `c`
in year `y` is not 0, with that amount. The Sankey answer for the same year carries the same
per-card per-item amounts in `costs`, restricted to the catalogue's keys, which are exactly the
chart's components. Both routes go through `_item_cards` and `item_costs_by_card`
(`cost_report.py`), so the lifecycle gate, the earlier-row fallback, archived items, cost access,
read scope and `card_filters` are the same. A backend parity test fixes this (see Tests).

**Known difference, accepted.** A card whose items cancel out to a TCO of exactly 0 (say +100 and
-100) is listed by the per-item treemap and dropped by the Sankey. `upsert_item` refuses negative
amounts; only a workspace import can carry them. Such a card disappears from the history chart.
Sums run in node order instead of database order: float noise only.

### 2. Cache: survive a change of cost item and of fiscal year

`useCostReportCache`'s context key in `CostReport.tsx` drops `costField` and `fiscalYearParam`.
Both are part of each request's URL, which is the cache key inside a context, so answers for
different items or years never mix. The context keeps `cardTypeKey`, `effectiveGroupBy`,
`cardFiltersParam`, `refreshVersion` and `user`: a change of any of them still discards
everything.

Result: on Forecast, the first change to a cost item sends the view's own requests for that item
and nothing for the history chart: one request in the Sankey view; two in the treemap view (main
plus the current-year baseline, `CostReport.tsx` ~716-739); two in the table view (main plus the
previous year, ~757-799). Going back to an item or year already seen sends nothing.

### 3. Refresh button

An icon button with a tooltip in the report's toolbar, next to Import, labelled **Refresh**
(`reports` namespace, key `cost.refresh`). It bumps `refreshVersion`, which already discards the
cache and re-runs every request of the page (it is what the cost import does when it applies).
The page has no "reloading" state today (the spinner shows only before the first data), so one is
added: a flag that follows the **main request** only. While it is set, a thin `LinearProgress`
sits above the report, the previous data stays on screen and the button is disabled (the pattern
Building cost uses, learning l-563af116). `useCostBreakdown` today clears its map at each run
(`setBreakdown(null)`), which would blank the table's per-item columns and a drilled card's tiles:
it keeps the previous map while a Refresh reloads, and still clears it when the type, fiscal year,
grouping or filters change (another year's figures must not stay on screen).

Refresh reloads the report's data (every request that goes through `getReport`, and the
breakdown). It does not reload the item catalogue (`/metamodel/cost-item-types`), the All-cards
scope list or the filter options: those change with admin work, not with cost edits.

### 4. Reload when the card side panel closes

The report opens a card in `CardDetailSidePanel`, whose Costs section (`CostsSection`) can be
edited there. With the longer-lived cache an edit would stay invisible on items and years already
seen. The owner chose (2026-12-09) an automatic reload: closing the side panel bumps
`refreshVersion`, exactly as Refresh does (old data stays on screen, progress bar). It reloads on
every close, edit or not: the Costs section reloads its own edits and does not call the panel's
`onSaved`, so "only when something was saved" is not known to the page.

### 5. Manual

`docs/guide/reports.md`, section *Running costs*: one sentence on the Refresh button. No
screenshot change is required by the text; if the toolbar screenshot of the report shows the
toolbar, retake it (`docs-keeper`).

## Tests

- **Backend, no product change:** a parity test built on the fixtures of
  `tests/api/test_cost_report_items_api.py` (Application / IT Component with `cost_item_types` and
  `card_costs`; the `Workload` fixture of `test_reports_cost_sankey_parity.py` does not sum items):
  at least two cost items, a past year, the current year (with a card that only has an earlier row,
  so the fallback applies) and Forecast; no grouping, a `field:` grouping, a `rel:` grouping and
  provider grouping. With `pytest.approx`: the sum of the Sankey's per-card (or per-link)
  `costs[c]` equals the `total` of `cost-treemap?cost_field=c`, and, per group, the Sankey sum
  under each raw group key equals the sum of the treemap `items` with that `group`.
- **`costTrendRows.test.ts`:** each rule of §1 (ungrouped, provider links, scope, card selection,
  group selection, a component absent from a card).
- **`useCostBreakdown.test.ts`:** the previous map stays while a `refreshVersion` reload is in
  flight; it is cleared when the type, fiscal year, grouping or filters change.
- **`CostTrendChart.test.tsx`:** request count is one per year whatever the number of components;
  the current year's URL has no `fiscal_year`; a change of `components` or `costField` sends no
  request; `refreshVersion` re-requests. The tests that pin 2 years × 2 components = 4 treemap
  requests are rewritten to the new contract, not deleted.
- **`CostReport` tests:** changing the cost item on Forecast sends the requests §2 lists for each
  view and no history request; returning to an item already shown sends none; Refresh re-requests,
  shows the progress bar, keeps the old data (table per-item columns included) on screen and
  disables the button meanwhile; a reload that fails ends the progress bar and re-enables the
  button. The tests that need the real history chart live in a file that does not stub it. The
  post-import tests pin main, baseline, prior-year and breakdown URLs and stay as they are.
- **`CostReport` tests, side panel:** closing the card side panel re-requests the report's data
  and keeps the old data on screen meanwhile.
- **`useCostReportCache.test.tsx`:** unchanged (the hook does not change, only the key the page
  passes).

## Left to the builder

- Where exactly the button sits in the toolbar and which Material Symbol it uses (`refresh`).
- Whether `rawGroup` moves to a shared module or is imported from where it is.

## Agent's calls

- The non-cost-item branch of the history chart is removed: the page cannot reach it.
- The reloading flag follows the main request only, not the history chart or the breakdown.
- Refresh does not reload the item catalogue, the scope list or the filter options.
- The zero-TCO card with cancelling items is accepted as a difference (§1).
- After the build, `.claude/rules/cost-fiscal-year.md` ("its fetches are keyed only on type, cost
  field, components, years…") goes stale: proposed to the owner at the rules step, not edited here.
- The cache keeps answers for every item and year visited until the type, grouping, filters or
  user change or Refresh is pressed: a few dozen responses at most.
- Version: minor bump (a visible button); changelog under *Added* (Refresh) and *Changed* (fewer
  requests).

## Feature map coverage

The change is in feature 10 (Costs: the Running cost report page); it also adds one sentence to
the manual (*Running costs* in `docs/guide/reports.md`) and one English key, `cost.refresh`, both
translated by `/translate`. Features 40 and 45 themselves do not change. No route, service, schema, permission or stored data changes.

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| 1 Cards & inventory | 10 Costs | Nothing: card writes and cost recompute are untouched. |
| 2 Card page | 10 Costs | The report embeds the card page in its side panel, where costs can be edited: closing the panel reloads the report (§4). The card's Costs section itself is untouched. |
| 3 Metamodel admin | 10 Costs | Nothing: no cost field key is read differently. |
| 4 Relations | 10 Costs | Nothing: relation cost attributes are not involved. |
| 10 Costs | 32 Web portals | Nothing: card filters stay a server-side request parameter, sent as today. |
| 10 Costs | 11 Licensing | Nothing: import limits and shared yearly-row helpers are backend and untouched. |
| 10 Costs | 36 Workspace transfer | Nothing: the cost import is untouched; it still bumps `refreshVersion` when applied. |
| 10 Costs | 4 Relations | Nothing: provider candidates are untouched; provider shares are read from the Sankey answer as the Sankey view already does. |
| 11 Licensing | 10 Costs | Nothing: the Licensing report uses the backend grouping, not the page's cache or history chart. |
| 12 PPM / Initiatives | 10 Costs | Nothing: Build cost imports only `costCardFiltersParam`, which does not change. |
| 13 BPM | 10 Costs | Nothing: cost value helpers are untouched. |
| 22 Dashboards | 10 Costs | Nothing: dashboard widgets do not use the report's requests. |
| 27 Calculations | 10 Costs | Nothing: no cost key changes. |
| 28 Surveys & Todos | 10 Costs | Nothing: the cost field filter is untouched. |
| 32 Web portals | 10 Costs | Nothing: portal cost stripping is untouched. |
| 34 Settings | 10 Costs | Nothing: the fiscal-year start is still read from each answer (`current_fiscal_year`). |
| 37 Platform migration | 10 Costs | Nothing: recompute contract untouched. |
| 41 AI & ServiceNow | 10 Costs | Nothing: cost services untouched. |
| 43 MCP server | 10 Costs | Nothing: `get_cost_treemap` and its route are untouched. |
