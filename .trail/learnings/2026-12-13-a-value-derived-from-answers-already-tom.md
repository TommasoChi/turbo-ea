---
title: A value derived from answers already loaded must use the parameters those answers were loaded with
author: Tom
date: 2026-12-13
branch: doc/frontend-review-guidelines
id: l-65378b46
scope: repo
status: active
replaces: l-0d24dd9b
src: agent
touches:
  - docs/superpowers/specs/2026-12-09-cost-report-fewer-requests-design.md
  - frontend/src/features/reports/CostTrendChart.tsx
  - frontend/src/features/reports/CostTrendChart.test.tsx
  - frontend/src/features/reports/costTrendRows.ts
  - backend/tests/cost_item_helpers.py
  - backend/tests/api/test_reports_cost_provider_group.py
  - backend/tests/api/test_reports_cost_trend_parity.py
---

## Decided
The running costs history chart stores, next to the answers it loaded, the grouping they were requested with, and derives its rows from that stored grouping, not from the current prop.
The shared backend test helper that adds cost rows to a card also adds any missing item to the cost item catalogue. It gained an optional `providers` argument. The provider-grouping test file keeps its own local helper.
The backlog entry asked for "one request and everything computed in the browser". The owner chose the small way (2026-12-09): the history chart reads one Sankey answer per year, the page's request cache survives a change of cost item and of fiscal year, and a Refresh button reloads. No new route.

## Tried and ruled out
Reading the current grouping from the props when deriving the rows: after a switch to "Group by Provider" the answers still on screen carry no provider shares on their links, so every bar dropped to zero until the six new answers arrived.
Using the shared helper in the provider-grouping tests too: one of them needs a cost item that is not in the catalogue (`misc`), and the shared helper puts it there, which changes the expected result (`costs == {"misc": 7}`).
- A new route returning every year in one answer: one request instead of six, but OpenAPI regeneration and a VAPT run for a small gain on about 180 cards.
- Everything in the browser: it would duplicate in the frontend rules the server owns (fallback to the current year, "does this cost count in that year", groups per year, provider shares, per-card cost access), with the risk that the figures drift apart.

## Watch out
This holds for any chart that keeps the old data on screen during a reload: the derivation must use the parameters of the data it is reading, not the ones of the request in flight.

In the code: `frontend/src/features/reports/CostTrendChart.tsx` (`fetched = { byProvider, years }`), `costTrendRows.ts`; test "keeps the rows of the previous grouping until the answers of the new one land" in `CostTrendChart.test.tsx`.
A test that needs an uncatalogued cost item must insert its rows itself.

In the code: `backend/tests/cost_item_helpers.py::add_costs`, `backend/tests/api/test_reports_cost_provider_group.py::_costs`.
Two claims of the backlog entry were false: the Sankey is already one request, and its values after a scope filter are exact. The real waste was the history chart: six years times the number of cost items, each a full treemap request.

A card whose cost items cancel to a TCO of exactly 0 no longer appears in the history chart. Accepted: the API refuses negative amounts, only a workspace import can carry them.

In the code: `frontend/src/features/reports/CostTrendChart.tsx`, `costTrendRows.ts`, `CostReport.tsx` (`useCostReportCache` context); parity pinned by `backend/tests/api/test_reports_cost_trend_parity.py`. Shipped in TommasoChi/turbo-ea#143.
