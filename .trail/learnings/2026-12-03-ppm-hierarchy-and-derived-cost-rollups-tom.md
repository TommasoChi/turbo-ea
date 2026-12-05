---
title: "PPM board nests the Initiative hierarchy per group, and parents derive costs and dates from the initiatives beneath, per side, computed on read and never stored"
author: Tom
date: 2026-12-03
branch: sync/upstream-2.229.0
cost: { minutes: 5, tokens: 5000 }
id: l-8d7fa7ce
scope: repo
status: active
replaces: l-ad85f6e9
src: agent
touches:
  - backend/app/services/ppm_rollup.py
  - backend/app/services/ppm_portfolio_service.py
  - backend/app/services/ppm_providers.py
  - backend/app/services/ppm_ancestors.py
  - backend/app/services/calculation_ppm.py
  - backend/app/api/v1/ppm.py
  - backend/app/schemas/ppm.py
  - backend/app/schemas/ppm_public.py
  - frontend/src/features/ppm/ppmPortfolioModel.ts
  - frontend/src/features/ppm/PpmPortfolioView.tsx
  - frontend/src/features/ppm/derivedFinancials.ts
  - frontend/src/features/ppm/DerivedValue.tsx
  - frontend/src/features/ppm/PpmProjectDetail.tsx
  - frontend/src/features/ppm/PpmOverviewTab.tsx
  - frontend/src/features/ppm/PpmCostTab.tsx
  - frontend/src/features/ppm/PpmCostSummary.tsx
  - frontend/src/features/ppm/ProviderCostCharts.tsx
  - frontend/src/features/ppm/PpmProjectReport.tsx
  - frontend/src/features/ppm/earnedValue.ts
  - frontend/src/features/ppm/costSummary.ts
---

## Decided
Hierarchy and sub-groups (#1254)
- The PPM board nests the Initiative hierarchy inside each group (group-by stays primary; a child whose parent is in another group, filtered out or hidden becomes a root) and is exclusive with the subtype sub-groups (a tree spans subtypes, so the subtype switch is disabled while the tree is on). Filters narrow first; hidden ancestors are not kept as context rows.
- It is frontend-only on the shared view: the gantt payload already carries `parent_id` and `subtype`; grouping, search and the subtype filter are pure functions in `ppmPortfolioModel.ts` (`treeRows`, `subtypeSubGroups` / `bucketBySubtype`, `groupLayout`, `groupRowsInOrder`), built on `lib/cardTree.buildChildIndex`, whose "absent parent = root" rule is exactly the per-group nesting rule.
- `build_gantt_items` emits `parent_id` only when the parent is itself a row of the response. That fixes an id leak (a hidden or archived parent's id was sent) and lets the public projection publish `PpmPublicItem.parent_id` without carrying an id the payload does not already hold.
- The Display depth menu is sized per group (max of `maxTreeDepth(group.items)`), never over the whole filtered board.

Derived costs and dates (this supersedes the earlier "roll-ups stay out of the portfolio" decision, which pointed users at a calculated-field recipe that never reached the PPM surfaces: the board, its KPI bar and the Overview sum `ppm_budget_lines` / `ppm_cost_lines`, never card attributes)
- Rule: own data if any, else the descendants', decided separately for dates and for each cost side. Budget and actuals derive independently, everywhere: the planned pair derives when the initiative has no budget line and some initiative beneath has one; the actual pair when it has no cost line and some beneath has one (a zero-amount line counts as data). Dates derive when the parent has neither `startDate` nor `endDate` (min start / max end beneath). A parent with lines of its own never adds its children's: a program's own lines usually already cover its projects.
- Computed on read, in memory, in the pure `services/ppm_rollup.py` over the rows `build_gantt_items` already loaded (`rollup_for_board`, `Rollup.planned` / `Rollup.actual`), so read scope, archived status and a portal's filters apply for free (a chain broken by a missing initiative stops there). It travels as a separate `rollup` field (`PpmRollup` / `PpmPublicRollup`, no ids; the public cost figures follow `show_costs`). The row's own `capex_*` / `start_date` stay as recorded. Nothing is ever stored: a stored roll-up goes stale on a child edit, re-parent, archive or restore.
- Presence per kind costs no extra query: `load_cost_rows` runs the grouped queries once and `cost_aggregates_from` / `cost_presence_from` read the same rows, so the portal's `TestQueryCount` is unchanged.
- `groupTotals` and the KPI bar keep summing own lines only (a parent's derived figures are its children's lines, which are board rows too). The frontend reads figures through `rowFigures(item)` (`derivedBudget` / `derivedActual`); derived shows as outlined cost bars, a dashed Gantt bar, italic labels and a tooltip, marked `data-derived` for tests. The export has **Costs from** / **Dates from** columns.
- The Overview's "Beneath this initiative" line comes from `GET /ppm/initiatives/{id}/rollup` (`build_initiative_rollup`: `collect_descendants`, one query narrowed to ACTIVE Initiatives in the module-mode read scope); it always sums the descendants alone, beside the parent's own figures. The initiative page reads that endpoint once in `PpmProjectDetail`'s load and passes `rollup` to both tabs, with a `.catch` so a `subtree_too_large` never blanks the page.
- The per-fiscal-year split reuses `build_ppm_map`'s `byYear` (the one fiscal-year definition) summed by `ppm_rollup.sum_by_year`, with additive keys `unscheduledCapexActual` / `unscheduledOpexActual`. In `derivedFinancials.ts` a side is derived iff the initiative has no own lines of that kind and `derivedYearGroups(rollup, side)` is non-empty, and a derived side's KPI is `sumRows` of those same rows, so the summary bar and table footer cannot disagree. Derived tables are read-only rows under a caption row (`data-derived-row`); the "+ add" buttons stay, because recording a line is how the user takes the figure back. The spend charts stay on own lines.
- A parent whose cost is derived also gets the children's invoices and cost by Provider: the rollup carries `total_invoiced` and `by_provider` (`provider_cost_breakdown`) rather than the page fetching every child's financials. Same scope as the rest of the rollup (visible ACTIVE descendants the caller has cost access to); hidden Providers fold into one "not visible" entry with no id or name. The printable report shows the same strip and charts as the Budget & Costs tab (one implementation, `print` / `readOnly` modes).
- Provider chart 3 stacks Cost and Invoiced by the effective Provider (the child's if set, else the budget line's). Duplicate Provider labels are numbered ("Name (2)") and the reserved labels (the budget line label, the outside-legend label) count as taken. Each chart keeps its own `legend.selected` map keyed by Provider key, because the EChart wrapper redraws with `notMerge`.
- Variance at completion is EAC minus Budget, the same sign as Variance (cost minus budget): positive means over budget (amber), negative under (green). This is the opposite of the textbook EV convention on purpose, so every variance on the page reads the same way.
- A PPM change re-runs the ACTIVE Initiative ancestors' calculations nearest-first (`services/ppm_ancestors.py`, from `_sync_initiative_costs` / `_refresh_initiative_derived`), and `run_calculations_for_type` sorts cards deepest-first by `attributes.hierarchyLevel`. The calculated-field recipe (`SUM(PLUCK(children, ...))`) stays documented for the Inventory, reports and card portals.

## Tried and ruled out
- Defaulted optional inputs on a pure model function (`input.layout ?? {kind:"flat"}`, `allItems ?? []`, a throwaway callback) on a critical module: every default is an equivalent-looking mutant no test can kill. Make the input required, and extract a helper instead of passing a callback whose result is discarded.
- A non-exported helper whose guard is masked by a downstream rule (`parentsWithin`'s orphan/cycle check, masked by `buildChildIndex` filing orphans as roots): its mutants survive. Export it and test it directly.
- Grouping by Organization for the hierarchy screenshot: the demo's programs and projects land in different groups and nothing nests; `101_ppm_portfolio_hierarchy` uses `/ppm?groupBy=Platform&hierarchy=1`.

## Watch out
- `ppmPortfolioModel.ts` is in `[modules]` of `scripts/mutation/floors.toml` with a 98% floor: the diff gate passing at 83% is not enough, every changed line in that file answers to 98%. The portfolio page reuses `earnedValue.ts`; change its exported signatures only together with that caller.
- Earned value is an estimate: Completion is not an accounting value, so EV/CPI/EAC/VAC use lifetime totals and never follow the fiscal year. EAC uses the unrounded CPI; the CPI tone is judged on the 2-decimal value shown.
- `rollup.total_planned` (raw-category `cost_aggregates_from`) and `by_year` (lower-cased `build_ppm_map`) can differ for a mixed-case category; the tabs use `by_year` for derived figures, the "Beneath this initiative" line still prints `total_*`. Pre-existing, left alone.
- ECharts hides every series whose `name` matches a deselected legend entry, even one not in `legend.data`: the budget markLine series therefore has no `name`, or a Provider called "Budget" would hide the budget line. The chart model must be memoised, or a new option object makes EChart `setOption(notMerge)` and the donut replays its entry animation.
- MUI `Tooltip` with a string title sets `aria-label` on its child: tests find derived bars with `getByLabelText`. Styles are emotion classes: read positions with `getComputedStyle(el).left`. Stryker's `ArrayDeclaration` mutant on `x ?? []` reads as `["Stryker was here"]` in the report; a mutation artifact can be downloaded with `gh api repos/<o>/<r>/actions/artifacts/<id>/zip` when the job summary truncates survivors.
- The demo's programs carry their own dates but no PPM lines, and screenshots `41_ppm_overview` / `43_ppm_budget_costs` open a leaf project with its own lines, so derived cost rendering shows only in `101_ppm_portfolio_hierarchy`.
