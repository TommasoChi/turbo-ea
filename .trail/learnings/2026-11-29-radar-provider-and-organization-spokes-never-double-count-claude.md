---
title: Build cost radar spokes never count an amount twice: Provider by line, Organization by the Group by's first relation
author: Claude
date: 2026-11-29
branch: feat/build-cost-radar
id: l-5e7a91c4
scope: repo
status: active
src: agent
touches:
  - backend/app/services/ppm_build_cost_radar.py
  - backend/app/services/ppm_build_cost.py
  - frontend/src/features/ppm/radarModel.ts
---

## Decided

- Both Initiative relations to Provider and Organization are n:m, so "spokes from a relation" could count an initiative's money on every linked card. Decided on the owner's delegation (PR D): a Provider spoke uses each line's Provider (a budget line its own Provider, a cost line and its invoices the effective Provider), the rule of the Charts view and the Provider filter; an Organization spoke puts each initiative under one Organization, the first by `build_group_map` order, as the PML Group by does. The spokes always sum to the measure, so the scale "Total" holds.
- A Full / Split toggle (as in the Capability Map, #1362) is a later development if asked.

## Tried and ruled out

- One spoke option per relation type (verb + card type): `build_group_map` keys by card type, and per-relation options would still double count an initiative linked twice.

## Watch out

- `build_group_map` skips a hidden Organization and takes the next readable one; "Unspecified" only when none is readable.
- Row `fields` leave out keys that do not apply (a budget row has no `cost_item:*`): the client reads a missing key as Unspecified.

In the code: `backend/app/services/ppm_build_cost_radar.py`, `backend/app/services/ppm_build_cost.py`, `frontend/src/features/ppm/radarModel.ts`.
