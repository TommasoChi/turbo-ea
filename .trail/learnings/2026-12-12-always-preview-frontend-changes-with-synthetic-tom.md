---
title: Always preview frontend changes with synthetic data on an isolated stack
author: Tom
date: 2026-12-12
branch: doc/frontend-review-guidelines
id: l-b613b044
scope: repo
status: active
replaces: l-a49a6a02
src: agent
touches:
  - frontend/vite.config.ts
  - scripts/e2e/docker-e2e.sh
  - frontend/src/features/ppm/PpmPortfolioView.tsx
---

Use only synthetic fixtures or seeded demo data for every preview, including manual, read-only and automated checks. Never connect to the owner instance, proxy its API through Vite, reuse a live browser session or copy real records into a test database. Even a read-only preview can expose private data to unmerged code. For browser tests use the isolated stack and URL provided by scripts/e2e/docker-e2e.sh. For manual layout checks use a separate browser profile on an isolated demo stack. Reproduce date formats and long values with synthetic examples and compare scrollWidth with clientWidth in the browser because jsdom does not measure layout.
