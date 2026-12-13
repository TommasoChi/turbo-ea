---
title: Share ECharts across core charts and load it lazily through loadECharts in extensions
author: Tom
date: 2026-12-13
branch: doc/frontend-review-guidelines
id: l-6d146370
scope: repo
status: active
replaces: l-48ffaf1e
src: agent
touches:
  - frontend/src/components/charts/EChart.tsx
  - frontend/src/components/charts/echartsTheme.ts
  - frontend/src/components/charts/chrome.ts
  - frontend/src/test/echartMock.tsx
  - frontend/src/lib/extensionHost.tsx
  - frontend/src/lib/extensionHost.test.tsx
  - ".claude/rules/extensions-ui.md"
  - ".claude/rules/frontend-patterns.md"
---

## Decided

- Use the shared Apache ECharts layer in frontend/src/components/charts/ for charts in the core application. Build report options in pure functions so tests can inspect the configuration without a canvas.
- Extensions obtain charts only through the UI SDK's loadECharts(). SDK 1.32 introduced this loader and deprecated loadRecharts and useChartTheme. SDK 1.33 removed both older entries. Keep the imports in extensionHost.tsx lazy so opening the application does not load ECharts before a chart is needed.
- The loader supplies EChart, EXPORT_DPR, ECHART_CLASS, useEChartsTheme, buildEChartsChrome and the chrome helpers. Derive light and dark colours from MUI and use the shared RTL flag and helpers for axes, labels, legends and tooltips. Hand-mirroring each chart previously duplicated that logic.
- Escape card and metamodel text with escapeHtml before inserting it in HTML tooltip formatters. A value that was safe as plain text can become markup in a formatter.
- Preserve the original legend behaviour. Use selectedMode: false when the legend only explains colours. For interactive legends, keep the selected series in React state across redraws. See the shared ECharts guidance in [.claude/rules/frontend-patterns.md](../../.claude/rules/frontend-patterns.md).

## Watch out

- Exportable report canvases need a minimum backing scale of EXPORT_DPR = 2. A 2x PNG capture would otherwise enlarge a low-resolution canvas on a 1x screen and blur the image in slides. Denser displays retain their higher scale. The separate useThumbnailCapture hook uses pixelRatio: 1 for previews.
- In jsdom, mock the wrapper with frontend/src/test/echartMock.tsx, assert on the captured option and exercise clicks through echartState.click(...). A mock cannot reveal an unregistered ECharts component. Verify new option types in a browser too.
- frontend/src/lib/extensionHost.test.tsx checks the lazy import, the loader's exports and the absence of the removed SDK entries.
