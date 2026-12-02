---
title: "In ECharts a bar's value text takes its segment's opacity, so the value sits on a zero-width transparent series"
author: Tom
date: 2026-12-02
branch: feat/licensing-bars-cost-style
cost: { minutes: 46, tokens: 125093 }
id: l-f23ec5bf
scope: repo
status: active
src: agent
touches:
  - docs/guide/card-details.ar.md
  - docs/guide/card-details.da.md
  - docs/guide/card-details.de.md
  - docs/guide/card-details.es.md
  - docs/guide/card-details.fr.md
  - docs/guide/card-details.it.md
  - docs/guide/card-details.pt.md
  - docs/guide/card-details.ru.md
  - docs/guide/card-details.zh.md
  - CHANGELOG.md
---

## Decided
The value at the end of a bar (license bars, like the cost bars) is drawn by a last series in the group with value 0, a transparent item style and the tooltip off, but not silent. The text is always at full strength, and a click on it still reaches the chart's click handler, which picks the pair and opens its history.

## Tried and ruled out
- Putting the label on the "available" or "allocation" segment and only changing its colour: ECharts applies the segment's opacity (0.35 / 0.2 / 0.12) to its label, so the number came out faded, which is what the owner reported.
- `silent: true` on the text series, copied from the cost chart: it also removes the click, so clicking the number no longer picked the pair. The cost chart has no click handler, so there it made no difference.

## Watch out
The unit tests mock ECharts, so no test sees the opacity or the click routing on the canvas. Check it in a browser.

In the code:
- frontend/src/components/licensing/pairBarsOption.ts: the fourth series per group (tooltip mapping is seriesIndex / 4).
- frontend/src/features/cards/sections/costsYearBarsOption.ts: the cost chart's `totalSeries`, the same idea.
- frontend/src/components/charts/chrome.ts: `barRadius`, `valueLabel`.
