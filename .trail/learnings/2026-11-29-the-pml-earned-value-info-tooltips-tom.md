---
title: "The PML earned-value info tooltips round every number to one decimal, the CPI included, even though the tile shows the CPI with two"
author: Tom
date: 2026-11-29
branch: feat/initiative-page-layout
cost: { minutes: 593, tokens: 859217 }
id: l-c51e5ac0
scope: repo
status: active
src: agent
touches:
  - CHANGELOG.md
  - VERSION
  - frontend/src/features/cards/CardDetailContent.tsx
  - frontend/src/features/cards/sections/AttributeSection.test.tsx
  - frontend/src/features/cards/sections/AttributeSection.tsx
  - frontend/src/features/cards/sections/LatestComments.test.tsx
  - frontend/src/features/cards/sections/LatestComments.tsx
  - frontend/src/features/cards/sections/groupHeaderStyle.ts
  - frontend/src/features/ppm/InitiativeHealthAndRisk.test.tsx
  - frontend/src/features/ppm/PpmCostSummary.currency.test.tsx
---

## Decided
The owner asked for the (i) tooltip examples on the Budget & Costs strip to be rounded to the first decimal. Asked explicitly whether the CPI should stay at two decimals like its tile, the owner chose one decimal for every number in the tooltip, CPI included. Amounts (earned value, budget, EAC, VAC) go through the strip's own financial formatter with the input rounded to one decimal, so the currency glyph override (SAR, KZT) and the tile's locale still apply.

## Tried and ruled out
- CPI at two decimals, like the tile: rejected by the owner. The tooltip is a readable example, not a second copy of the tile.
- A separate `Intl.NumberFormat` for the tooltip amounts: it loses the currency symbol override and can use a different locale from the tiles, so the tooltip and the tiles disagree.

## Watch out
With one decimal the worked example no longer checks out exactly: the tile can show CPI 0.76 while the tooltip says 0.8, so Budget ÷ 0.8 differs from the EAC printed; a CPI of 0.96 reads "1" next to an amber tile. This is accepted, not a bug: do not move it back to two decimals without asking the owner.

In the code: `frontend/src/features/ppm/PpmCostSummary.tsx` (the example values: `rounded = (n) => exact(Math.round(n * 10) / 10)` with `exact = usePpmFinancialAmount()`, CPI through a one-decimal formatter); tests in `PpmCostSummary.test.tsx`, `PpmCostSummary.currency.test.tsx` and the tooltip e2e in `frontend/e2e/pml-financials.spec.ts`.
