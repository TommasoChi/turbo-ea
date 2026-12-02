---
title: "The Licensing report page dropped the Card picker and hides cards without license pairs, but the API still offers both"
author: Tom
date: 2026-12-02
branch: feat/licensing-report-tweaks
cost: { minutes: 272, tokens: 425654 }
id: l-637884cc
scope: repo
status: active
src: agent
touches:
  - frontend/e2e/licensing-report.spec.ts
  - frontend/e2e/ppm-build-cost.spec.ts
  - frontend/src/features/ppm/PpmHome.board.test.tsx
  - frontend/src/features/ppm/PpmHome.test.tsx
  - frontend/src/features/ppm/PpmHome.tsx
  - frontend/src/features/reports/CardNameCell.test.tsx
  - frontend/src/features/reports/CardNameCell.tsx
  - frontend/src/features/reports/CostReport.tsx
  - frontend/src/features/reports/LicensingCardRow.test.tsx
  - frontend/src/features/reports/LicensingCardRow.tsx
---

## Decided
At the owner's request (2026-12-02) the Licensing report page has no Card picker any more, so the Platform aggregate view is gone from the UI. Under All metrics the page lists only cards with at least one license pair; the filter is in the frontend, in the one place the rows are built, so list, table and status tiles all follow it.
The owner's choice (2026-12-02): when `/translate` reports a manual sibling as blocking only because the English page changed and the sibling did not, and the sibling already reads right (here the "Build cost" -> "Building cost" rename, where de, fr, it, ru and da already used a building/realisation term), the sibling stays untouched and the PR's Test Plan says why.

## Tried and ruled out
Filtering pair-less cards on the server, or removing `card_id` / `aggregate` from the report API: the response rows are a documented contract (pair-less cards come back as `no_actual_data`) and API callers still use `card_id`, so the backend was left unchanged.
Touching each sibling with a no-op edit just to clear the checker: it adds noise to the diff and hides the fact that nothing needed translating.

## Watch out
Bringing the Card picker back means rebuilding the page's handling of `aggregate` (rows without status, no tiles, scope bypass) and the restore of a saved `pickedCardId`; an old saved report carrying `pickedCardId` is now ignored.

In the code: frontend/src/features/reports/LicensingReport.tsx (`viewRows` filter `by_metric.length > 0`), backend/app/services/license_report.py (unchanged `card_id` path), .claude/rules/licensing-items.md.
The checker raises `docs.untouched_sibling` whenever an English page changes and its sibling does not, even when the translation needs nothing, so `/translate` will not report clean in that case; say so in the PR instead of claiming a clean run.

In the code: scripts/i18n/check_locales.py (`docs.untouched_sibling`), docs/guide/ppm.*.md and docs/admin/settings.*.md for de, fr, it, ru, da.
