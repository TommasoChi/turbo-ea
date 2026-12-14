---
title: Knip loads the Playwright destination guard during lint
author: Tom
date: 2026-12-14
branch: fix/knip-disposable-target
id: l-89cbf2ac
scope: repo
status: active
src: agent
touches:
  - frontend/playwright.config.ts
  - frontend/scripts/disposable-target.ts
  - frontend/knip.jsonc
---

Knip loads playwright.config.ts during static analysis, so a local npm run knip can fail before it checks exports. Use the isolated branch stack settings for E2E_PROJECT, E2E_HOST_PORT, E2E_BASE_URL and E2E_PML_DISPOSABLE for this command. Keep requireDisposableTarget enabled so that Playwright still rejects unintended destinations.
