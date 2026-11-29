---
title: "An Initiative's Budget & Costs totals, invoices and Provider charts follow four owner decisions"
author: Tom
date: 2026-11-29
branch: feat/initiative-pages-b
cost: { minutes: 476, tokens: 973522 }
id: l-ad85f6e9
scope: repo
status: active
src: agent
touches:
  - frontend/src/features/ppm/PpmCostSummary.test.tsx
  - frontend/src/features/ppm/PpmCostSummary.tsx
  - frontend/src/features/ppm/PpmCostTab.test.tsx
  - frontend/src/features/ppm/PpmCostTab.tsx
  - frontend/src/features/ppm/PpmOverviewTab.tsx
  - frontend/src/features/ppm/PpmProjectReport.test.tsx
  - frontend/src/features/ppm/PpmProjectReport.tsx
  - frontend/src/features/ppm/ProviderCostCharts.test.tsx
  - frontend/src/features/ppm/ProviderCostCharts.tsx
  - frontend/src/features/ppm/costSummary.test.ts
---

## Decided
- A parent Initiative whose cost is derived from its children also gets the children's invoices and cost by Provider: the rollup endpoint carries `total_invoiced` and `by_provider` rather than the page fetching every child's financials. Same scope as the rest of the rollup: visible ACTIVE descendants the caller has cost access to; hidden Providers fold into one "not visible" entry with no id or name.
- The printable report shows the same strip and charts as the Budget & Costs tab (one implementation, `print`/`readOnly` modes), not a cut-down version.
- Chart 3 stacks Cost and Invoiced by the effective Provider (the child's Provider if set, else the budget line's).
- Variance at completion is EAC − Budget, the same sign as Variance (cost − budget): positive means over budget (amber), negative under (green). This is the opposite of the textbook EV convention on purpose, so every variance on the page reads the same way.
- The EChart wrapper redraws with `notMerge`, so a legend click would be lost on the next render: each chart keeps its own `legend.selected` map keyed by Provider key (not label) and feeds it back into the option.
- Duplicate Provider labels are numbered ("Name (2)") and the reserved labels (the budget line label, the outside-legend label) count as taken, so a Provider called "Budget" becomes "Budget (2)".

## Watch out
- Earned value is an estimate: Completion is not an accounting value, so EV/CPI/EAC/VAC use lifetime totals and never follow the fiscal year. EAC uses the unrounded CPI; the CPI tone is judged on the 2-decimal value shown.
- The portfolio page reuses `earnedValue.ts`; change its exported signatures only together with that caller.

In the code: backend/app/services/ppm_providers.py provider_cost_breakdown; frontend/src/features/ppm/{earnedValue.ts,costSummary.ts,PpmCostSummary.tsx,ProviderCostCharts.tsx}; spec docs/superpowers/specs/2026-11-26-initiative-pages-design.md "Owner's decisions 2026-11-29".
- ECharts hides every series whose `name` matches a deselected legend entry, even a series that is not in `legend.data`. The budget markLine series therefore has no `name` (its label comes from the markLine formatter); otherwise hiding a Provider named "Budget" also hid the budget line.
- The chart model must be memoised: a new option object makes EChart call `setOption(notMerge)` and the donut replays its entry animation on unrelated re-renders.

In the code: frontend/src/features/ppm/ProviderCostCharts.tsx (distinctLabels, OUTSIDE_LEGEND, budget series), PpmCostTab.tsx useMemo.
