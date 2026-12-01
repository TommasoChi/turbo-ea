---
title: "To preview a frontend branch with real data, point the Vite dev server at the running Docker stack through a throwaway config, look only"
author: Tom
date: 2026-12-01
branch: feat/portfolio-plan-actual-column
cost: { minutes: 1113, tokens: 4580557 }
id: l-a49a6a02
scope: repo
status: active
replaces: l-5a109aa5
src: agent
touches:
  - frontend/src/print.css
  - frontend/src/features/ppm/PpmPortfolioView.test.tsx
  - frontend/src/features/ppm/PpmPortfolioView.tsx
  - frontend/src/features/ppm/ppmPortfolioFormat.test.ts
  - frontend/src/features/ppm/ppmPortfolioFormat.ts
  - frontend/src/features/ppm/ppmPortfolioModel.test.ts
  - frontend/src/features/ppm/ppmPortfolioModel.ts
  - frontend/e2e/ppm-portfolio-dates.spec.ts
  - CHANGELOG.md
  - VERSION
---

## Decided
To look at a frontend change against a real data set (the compose stack on :8920), run the Vite dev server with a temporary config that only changes the `/api` proxy target to `http://localhost:8920`. The session cookie is set for `localhost` without a port, so a user already signed in on :8920 is signed in on :5173 too. Delete the config and its launch entry afterwards; never commit them.

## Tried and ruled out
- The plain `frontend` dev server: `vite.config.ts` proxies `/api` to `localhost:8000`, where nothing listens when the app runs in Docker, so the page stays empty.
- Rebuilding the `:local` images to see a branch: it replaces what the owner's instance runs and is slow.

## Watch out
- This preview runs unmerged code with the owner's live session (usually admin) on real data: look only, write nothing, and never let an agent or Playwright drive it. Automated checks use the isolated `tea-e2e` stack on 127.0.0.1:18930.
- Width and clipping checks need the real date format and data; jsdom has no layout, so a Vitest width assertion does not prove a cell fits.

In the code:
- `frontend/vite.local-preview.config.mjs` (temporary): `mergeConfig(base, { server: { proxy: { "/api": { target: "http://localhost:8920", changeOrigin: true } } } })` with `base` imported from `./vite.config.ts`.
- Launch entry: `npm --prefix frontend run dev -- --config vite.local-preview.config.mjs`, port 5173.
- Clip check in the page (read-only): compare `scrollWidth` with `clientWidth` on each line element.
