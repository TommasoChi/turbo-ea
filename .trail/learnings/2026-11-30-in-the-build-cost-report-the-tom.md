---
title: "In the Build cost report the cost line's ERP replaces invoices, and Radar 2 shares radial axes and measure with Radar 1"
author: Tom
date: 2026-11-30
branch: feat/build-cost-erp
cost: { minutes: 1029, tokens: 2708196 }
id: l-289b8ddc
scope: repo
status: active
src: agent
touches:
  - CHANGELOG.md
  - VERSION
  - frontend/src/features/cards/CardDetailContent.test.tsx
  - frontend/src/i18n/locales/ar/ppm.json
  - frontend/src/i18n/locales/da/ppm.json
  - frontend/src/i18n/locales/de/ppm.json
  - frontend/src/i18n/locales/es/ppm.json
  - frontend/src/i18n/locales/fr/ppm.json
  - frontend/src/i18n/locales/it/ppm.json
  - frontend/src/i18n/locales/pt/ppm.json
---

## Decided
The owner replaced invoices with the cost line's ERP amount in the Build cost report: each cost line's ERP gives an ERP row placed like its cost line, tiles and the radar measure say ERP. Invoices stay only in the PML Budget & Costs tab. The owner also removed Group by and the two invoice charts, and made Radar 2 share Radial axes and Measure with Radar 1 in both directions, with its own Series (chosen among the spoke fields) and Scale.

## Tried and ruled out
- Radar 2 drawing Cost or ERP against Budget reference polygons when a series is picked: the owner wants Radar 2 to work exactly like Radar 1.

## Watch out
- Do not bring back Group by or the invoice charts in Build cost: removed on purpose, API included.

In the code: backend/app/services/ppm_build_cost.py (erp rows), frontend/src/features/ppm/BuildCostReport.tsx, radarModel.ts, radarState.ts.
