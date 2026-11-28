# Build cost report, PML home and Reports menu

Part 3 of 3 of the initiatives improvements. Part 1: `2026-11-26-cost-controller-permissions-design.md` (ships first: this report lists only initiatives whose costs the user may see, R22 there). Part 2: `2026-11-26-initiative-pages-design.md`. Mockup: `2026-11-26-initiatives-improvements-mockups/3-build-cost.html`.

**Updated 2026-11-28 against the code at `b8c28be2a` (2.218.0)**, after part 1 (PR E, TommasoChi/turbo-ea#94), part 2 PR A (#96) and the organization visibility cones (#95, #97, #99) merged. "What exists today", R11, R12, R14, R16, R20, the endpoint section and "Agent's calls" were rewritten against that code. Part 2 PR B is built in parallel; it owns the shared earned-value helper (see R20).

## Why

Nobody can see the cost of the whole initiative portfolio in one place: the Cost Report covers Applications and IT Components only, and the PML home (`/ppm`) carries an EA Delivery tab that is unrelated to costs. This part adds a portfolio report, **Build cost**, with the cost-control KPIs a PMO uses, and aligns the navigation.

## Goals

1. A portfolio report, **Build cost**, with KPI tiles, charts and two radar charts; each chart says which KPI it answers.
2. The Provider is the main axis: how much cost goes to which Providers.
3. Navigation matches the new structure.

## Non-goals

- Changing how budget lines, cost items, invoices and Providers are stored (no new tables, no migration).
- Earned-value figures as accounting data: estimates built from Completion (R20).
- A chart for Capex vs Opex.
- Moving the EA Delivery workspace itself (see Backlog).
- Changing the link (`/reports/cost`) or the permission of the Cost Report.

## What exists today (facts the requirements rely on)

- **PML home** (`/ppm`, `features/ppm/PpmHome.tsx`): tabs Portfolio (`portfolio`, the default when `?tab=` is absent) and EA Delivery (`ea-delivery`, offered only with `soaw.view` or `adr.view`). The tab is derived from the URL only: `handleChange` deletes `tab` for Portfolio and sets it for the others, because the Portfolio board writes its own params into the link on mount. EA Delivery (SoAW and decisions workspace) also lives at `/reports/ea-delivery` (no `ModuleGate`) and, with the PPM on, as the **EA Governance** sub-tab of IT Governance (`features/grc/GovernanceTab.tsx`).
- **Links that rely on Portfolio being the default**: bare `/ppm` and `/ppm?tab=portfolio` in the project page's back arrows (`PpmProjectDetail`), `frontend/e2e/ppm-overview.spec.ts` (expects `/ppm?tab=portfolio`), the screenshots `40_ppm_portfolio` (`/ppm`) and `101_ppm_portfolio_hierarchy` (`/ppm?groupBy=…`) in `scripts/screenshots/pages.ts`, and `PpmHome*.test.tsx`.
- **Navigation**: the Reports menu is `layouts/navItems.ts` (Cost entry `reports.cost` → `/reports/cost`, label in `nav.json`); page titles in `lib/pageTitle.ts` (`ROUTE_TITLES`); route permissions in `lib/routePermissions.ts`. `/reports/cost` is gated by **`costs.view`** (since part 1), not by the PPM. PPM routes in `App.tsx` sit in `<ModuleGate module="ppm">` with `ppm.view`. `AppLayout.tsx` hides only the top-level PPM item when the PPM is off; a Reports child needs its own filter. `AppLayout.part1.mutation.test.tsx` pins the Reports entries and their order.
- **Saved reports**: `VALID_REPORT_TYPES` in `backend/app/api/v1/saved_reports.py`; frontend styles and labels in `features/reports/savedReportStyles.ts` (`reports:saved.type*`).
- **No endpoint returns per-initiative budget, cost and invoiced across the portfolio.** `/reports/ppm/gantt` returns capex/opex budget and cost per initiative with no fiscal-year filter, no invoices, and parents rolled up with their descendants. Invoiced exists only per initiative in `ppm_financials.load_financials`.
- **PPM reports backend** (`api/v1/ppm_reports.py`, prefix `/reports/ppm`): every handler calls `require_permission(…, "ppm.view")` then `CardReadScope.load(db, user, include_subtype_denials=True)`; initiatives come from `ppm_portfolio_service.load_initiatives` (type `Initiative`, status `ACTIVE`, `read_scope.where(Card, mode="module")`); per-card cost access is `PermissionService.card_ids_with_cost_access` (the dashboard pattern). The cones (#97, #99) live inside `CardReadScope`; its usage is unchanged.
- **Data**: `PpmBudgetLine` (`fiscal_year`, `category`, `amount`, `field_values`), `PpmCostLine` (`budget_line_id` nullable, `provider_child_id` nullable, `category`, `planned`, `actual`, `date` nullable, `field_values`), `PpmInvoice` (`cost_item_id`, `invoice_date` not null, `amount` Decimal, `field_values`). Fiscal years: `services/fiscal_year.py` (`fiscal_year_for(date, start_month)`, `get_fiscal_year_start`).
- **Provider**: `ppm_providers.resolve_effective_provider(budget, cost, config)` = the cost's `provider_child_id`, else the budget line's Provider (the **parent** Provider). The config is the `pml.financial_fields.<section>` setting (`ppm_field_settings.load_section`); with no Provider source configured every cost has no Provider. `project_providers` marks a Provider the user cannot read as `UNAVAILABLE`.
- **Completion** is not a card field: `calculation_ppm.root_wbs_completion_map` returns the mean of the root work packages' completion, 0-100, and leaves out an initiative with no work packages.
- **Filters**: the server-side evaluator is `cost_filters.parse_card_filters` + `filter_conditions` (used by the Cost Report; it drops tag filters). The PML board matches its filters on the client. Initiative filter options come from `/reports/ppm/filter-data`; `/reports/cost-filter-options` serves Applications and IT Components only.
- **Reusable frontend blocks**: `FiscalYearTimeTravel`, `CardFilterSection` + `useCardFilterOptions`, `MetricCard` (no (i) prop: the caller composes it), `ReportShell` (the Cost Report's view switch), `components/charts/EChart.tsx` + `useEChartsTheme` (Bar, Line, Pie, Gauge, Heatmap, Treemap, Sankey, Scatter and Title registered; **`onLegendSelectChanged` is forwarded** since part 2 PR A; **Radar is not registered**), `useApiQuery`. The **All cards** scope control is `CardScopeFilter`, whose source `/reports/cost-scope` accepts Applications and IT Components only. The **Full / Split equally** toggle exists in the Capability Map (`features/reports/costAttribution.ts`, keys `reports:cost.attribution*`), not in the Cost Report.

## Requirements

### PML home and navigation

- **R11. PML tabs.** `/ppm` has two tabs: **Build cost** (first, the default) and **Portfolio** (second). The EA Delivery tab and the `ea-delivery` tab key are removed. A link with `?tab=ea-delivery`, an unknown tab, or no tab opens Build cost. Build cost is the first tab for every `ppm.view` user. The URL rule flips with the default: choosing Build cost deletes `tab`, choosing Portfolio writes `tab=portfolio`. Every link that meant "the portfolio" (the project page's back arrows, `ppm-overview.spec.ts`, screenshots `40_ppm_portfolio` and `101_ppm_portfolio_hierarchy`, the manual) now carries `?tab=portfolio`.
- **R12. Reports menu.** The **Cost** entry is renamed **Running costs** (label only; link `/reports/cost`, its `costs.view` permission and saved-report key unchanged, in every locale). A new **Build cost** entry opens the same report as PML tab 1, at `/reports/build-cost`: a `<Route>` under the PPM `ModuleGate`, `ppm.view` in `ROUTE_PERMISSIONS`, a `ROUTE_TITLES` row, hidden from the Reports menu when the PPM is off. The saved-report type allow-list (`VALID_REPORT_TYPES`) and `savedReportStyles.ts` gain `build-cost`. The Reports menu order: Running costs, then Build cost right after it.
- **R13. EA Delivery** stays where it is for IT Governance (sub-tab **EA Governance**) and at `/reports/ea-delivery`; only the PML tab goes away. `PpmHome` tests that pin `tab=ea-delivery` are updated.

### The Build cost report

Available to users with `ppm.view`; **`costs.view` is not required and must not be checked** (a user may hold cost access on single initiatives through a stakeholder role). The report lists **only the initiatives whose costs the user may see** (`card_ids_with_cost_access`, part 1), so every total is the sum of what the user can see; a user with none sees the empty state (R19), with no mention of access. Two views, switched through `ReportShell` like the Cost Report's views (this PR ships the Charts view; Radar is PR D). The endpoint returns cards, so it uses `CardReadScope` in `module` mode.

**Fiscal year.** The year of a budget line is its `fiscal_year`; the year of a cost line is its `date`, of an invoice its `invoice_date`. An initiative counts in the chosen year when it has any line in that year (a budget line of that year, or a cost line or invoice dated in it). Undated cost lines go to an "Undated" bucket outside the year, shown in a note. In the forecast year (no cost lines yet) Cost shows zero and a note says so. Budget and Cost are never mixed across years in one figure. Only ACTIVE initiatives count; a parent initiative counts its own lines only (never the `/reports/ppm/gantt` roll-up figures), and the page says so.

- **R14. Toolbar.** First row: **All cards** (`CardScopeFilter` over Initiatives; it needs an Initiative scope source, because `/reports/cost-scope` serves Applications and IT Components only) and **Group by** (the groupings of the per-initiative charts only; grouping by a relation such as Organization double counts an initiative linked to two: the same **Full / Split equally** toggle as the Capability Map, `costAttribution.ts`, shown only for a relation grouping). Second row: **Time Travel** on the fiscal year (current FY selected, `FiscalYearTimeTravel`). Under them, **filters in the PPM style** (`CardFilterSection` for the Initiative type: its fields and relations, Provider among them, with *Include sub-cards*; options from `/reports/ppm/filter-data`; **no tag filters**, since the server evaluator drops them), applied on the server through `cost_filters.parse_card_filters` / `filter_conditions` for type `Initiative`.
- **R15. KPI tiles** (each with a one-line meaning): **Initiatives** (count), **Budget allocated**, **Total cost allocated**, **Total invoiced**; and derived: **Budget used** (cost ÷ budget, %), **Remaining budget**, **Remaining to invoice**, **Initiatives over budget** (cost > budget, with the threshold shown). Cost = `actual` of the cost lines.
- **R16. View "Charts" (circles and lines).** Each chart has a subtitle naming the KPI it answers:
  - **Where does the cost go, by parent Provider** (donut) and **by Provider** (sorted bars). *Provider KPIs are the priority: how much cost goes to which Providers.* The parent Provider is the budget line's Provider; "by Provider" uses the effective Provider (`resolve_effective_provider`). A cost with no Provider (no Provider source configured, a cost item with no budget line for the parent donut, or no value), or a Provider the user cannot read (`UNAVAILABLE`), goes to "Unspecified"; the totals still add up. An invoice uses its cost item's effective Provider.
  - **Budget vs Cost vs Invoiced per initiative** (top 10 by cost, bars with the budget as a reference line).
  - **Cost vs invoiced** (donut: invoiced and still to invoice).
  - **Cost and invoicing over the fiscal year** (lines with circle markers, cumulative by month).
- **R17. Legends.** In every chart the legend is clickable: clicking an entry hides or shows its series, and the totals and the Min/Max indicator follow the visible series.
- **R18. View "Radar"** with the two radars one above the other. Terms: *radial axes* = the spokes; *measure* = the value drawn on each spoke; *series* = the polygons being compared; *scale* = the value at the outer ring.
  - **Radar 1, where does the money go.**
    - Radial axes: a selector over the single-select fields of the **Initiative information** section; Provider and Organization (relations) are offered too, grouped by the linked card. Each value of the chosen field is a spoke.
    - Measure: a selector: **number of initiatives / Budget / Cost / Invoiced**.
    - Series: a selector over every **single-select field of budget lines and cost items**, calculated text fields included (for example Category, or a custom field); each value of the chosen field is a coloured polygon with a **selectable legend**.
    - Scale: a selector: **Total** (the total of the measure over all spokes, e.g. all initiatives when the measure is the number of initiatives) or **Subtotal** (the largest spoke).
  - **Radar 2, how it is distributed.**
    - Radial axes: the same selector as Radar 1.
    - Measure: **Cost / Invoiced** (numbers only; single-select fields of budget and cost lines are never a measure).
    - Series (fixed, legend **not** selectable, coloured): **Budget** when the measure is Cost; **Budget** and **Cost** when it is Invoiced.
    - Scale: same selector as Radar 1.
  - **Min / Max indicator** under each radar: the lowest and the highest spoke with their value and a spread figure (max ÷ min), updated by the selectors and the legend.
  - With fewer than 3 spokes a message and plain bars replace the radar, with an "Unspecified" spoke for initiatives with no value.
- **R19. States.** An empty portfolio (which also covers a user with cost access to no initiative: no message about access, as on the Application and IT Component pages) and a failed request each show a message instead of an empty chart; a spoke with no value is drawn at zero and listed.
- **R20 (portfolio). Earned value (estimated).** **CPI**, **EAC** and **Variance at completion** are shown as a second row of tiles over the whole portfolio. Each tile has an **(i)** that explains the figure and shows the formula, with a worked example:
  - **EV** (earned value) = Completion × Budget, where Completion is the initiative's root work-package completion (`root_wbs_completion_map`, 0-100, divided by 100); an initiative with no work packages has no Completion. The formulas come from the shared earned-value helper that part 2 PR B adds; this PR builds the portfolio tiles on it once PR B has merged, and the rest of the report does not wait for it.
  - **CPI** = EV ÷ Cost. Below 1 the spending exceeds the work done; above 1 it is lower.
  - **EAC** (estimate at completion) = Budget ÷ CPI.
  - **Variance at completion** = Budget − EAC; negative means an expected overrun.
  Marked "estimate"; always on the lifetime totals ("does not follow the fiscal year"). Portfolio CPI = sum of EV ÷ sum of Cost over the initiatives that have a Completion, Cost and Budget; the others show "n/a" and their count is shown in the (i).

## The aggregate endpoint

One request returns one row per budget line, cost line and invoice (with its initiative id, the initiative field values the selectors need, the parent and the effective Provider, capex/opex, the line's single-select fields and its date), for the chosen fiscal year and filters, with a documented cap and paging (the `cost-scope` precedent: `page`, `page_size`, `total`) or a `truncated` flag (the matrix precedent); the radars and charts aggregate client-side from it. It lives in `api/v1/ppm_reports.py`, requires `ppm.view` only, loads `CardReadScope` with `mode="module"`, keeps only initiatives in `card_ids_with_cost_access`, and its response schema goes in `schemas/ppm.py` (`Ppm…Out`). Fiscal-year handling as above, with the fiscal-year service. Completion per initiative (for R20) comes with the rows or as a separate map.

## Delivery

Two pull requests, after part 1's PR **E** (merged): **C** (the endpoint, the Initiative scope source, Charts view, PML tab and menu: R11-R17, R19, R20 portfolio) and **D** (Radar view, R18; registers the radar chart and component in `EChart.tsx`; needs C). C is built in parallel with part 2 PR B: C owns changes to `EChart.tsx`, PR B owns the earned-value helper; whichever merges second rebases and takes the next version. VAPT runs on C (new routes); OpenAPI regenerated; one version bump and changelog entry per PR.

## Agent's calls (check them)

- Build cost is visible to `ppm.view` and limited to the cards the user can see costs of (part 1).
- **Initiatives over budget** = cost > budget. **Build cost and the Cost Report differ on purpose**: the report groups items, Build cost groups per initiative.
- **Radar scale "Subtotal"** is the largest spoke. **Colours** come from the categorical chart theme (`useEChartsTheme`); the same Provider has the same colour in every chart.
- **Chart wrapper**: `EChart.tsx` already forwards `legendselectchanged` (`onLegendSelectChanged`); PR D registers the radar chart and component.
- **Initiative scope source** for **All cards**: a new paged search under `/reports/ppm` (`ppm.view`, module read scope, cost-access filter), not a widening of `/reports/cost-scope`, which stays `costs.view`-gated for Applications and IT Components.
- **Filter evaluator**: the server one (`cost_filters`), not the board's client-side matcher, so a figure and the list it sums always agree.

## Backlog (not in this work)

- EA Delivery with GRC off and PPM on: the PML tab is gone and EA Delivery is no longer reachable from the menu in that case. **Accepted by the owner for now**; a menu entry returning for that case is a later development.

## Left to the builder

The endpoint name and response shape, the exact list of fields offered by the selectors, and component names.

## Acceptance

- Each requirement R11-R19 and R20 (portfolio) is visible on the pages named.
- Build cost's totals equal the sum of the initiatives it lists, and the Provider donut and bars sum to the total cost.
- A user without cost access never sees an amount in any chart, tile or radar.
- Every legend toggles its series; the Min/Max indicator follows.
- Tests: backend (aggregate endpoint: success, permission denial, filters, fiscal year, hidden initiatives), frontend (each new or changed component); user manual and nine locales via `/translate`; changelog and version bump.
