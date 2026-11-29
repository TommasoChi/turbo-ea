---
title: The Build cost report keeps the previous data while it reloads
author: Claude
date: 2026-11-29
branch: feat/build-cost-report
id: l-563af116
scope: repo
status: active
src: agent
touches:
  - frontend/src/features/ppm/useBuildCostData.ts
  - frontend/src/lib/loadAllPages.ts
---

## Decided

- `useBuildCostData` keeps the last loaded report while a new one loads (fiscal year, filters, group by), so the charts stay mounted and a legend selection survives a year change. The report shows a progress bar above the old figures, not a spinner instead of them.
- Figures and the print header are labelled with the year and group by the server answered with (`data.fiscal_year`, `servedGroupBy`), never the ones just selected: after a failed reload the old data must not carry the new label.
- Every full read of a paged list goes through `frontend/src/lib/loadAllPages.ts`, which returns null when superseded and refuses an inconsistent read (total moves, repeated id, empty page before the total).

## Tried and ruled out

- Clearing the data on every reload: the charts unmounted and the legend selection was lost on each fiscal-year change.

In the code: `frontend/src/features/ppm/useBuildCostData.ts`, `frontend/src/lib/loadAllPages.ts`.
