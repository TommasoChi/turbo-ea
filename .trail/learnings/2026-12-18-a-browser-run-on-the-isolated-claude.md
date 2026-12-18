---
title: "Browser specs on the isolated stack: the node_modules link a run replaces, the Dashboard rewriting the address, clicks on a menu still opening"
author: Claude
date: 2026-12-18
branch: feat/automations-1
cost: { minutes: 135, tokens: 57921 }
id: l-3787f388
scope: repo
status: active
src: agent
touches:
  - scripts/e2e/docker-e2e.sh
  - scripts/e2e/README.md
  - frontend/src/features/dashboard/Dashboard.tsx
  - frontend/e2e/automations-rules.spec.ts
  - frontend/e2e/menu-support.ts
  - frontend/e2e/automations-run.spec.ts
---

## Decided
- In a linked worktree `frontend/node_modules` is a junction to the main checkout's `frontend/node_modules`. Every run of `scripts/e2e/docker-e2e.sh` (`up`, `test`, `all`) leaves a real directory in its place, holding the Linux install the Playwright container made.
- After every e2e run in a worktree, restore the link from the worktree's `frontend/`: `cmd //c "rmdir /S /Q node_modules"` then `cmd //c "mklink /J node_modules <main checkout>\frontend\node_modules"`. The main checkout's install is not touched by either step.
- Run `npx eslint` / `npm run lint:biome` on the specs before `up`, while the link is still there.
- `Dashboard.tsx` writes the resolved tab back into the address when `GET /dashboards` answers (`setSearchParams(next, { replace: true })` in the effect guarded by `rawTab === null && activeTab`). A navigation started before that answer is overridden: the browser ends on `/?tab=overview` instead of the page that was clicked.
- A Playwright spec that opens `/` and then uses the app bar or the account menu first waits for the Dashboard to settle: `await expect(page).toHaveURL(/[?&]tab=/)`. `automations-rules.spec.ts` does this before it opens the account menu.
- The race is in the product and is on main; it was not fixed with the Automations work, only waited out in the spec. A person meets it only by clicking a menu in the first moments of a cold load.
- A MUI menu opens with a Grow transition that starts at `scale(0.75, 0.5625)`. A Playwright click on an item sent in that first frame goes down on the right item and comes up, once the menu has grown, on another one: no click fires and the menu stays open. `clickMenuItem(page, name)` in `frontend/e2e/menu-support.ts` waits for `transform: none` on the menu's paper (the parent of `[role="menu"]`) before it clicks; the Automations specs use it for every menu item.
- The rollback dialog of the Audit Log batch drawer closes as soon as the rollback commits (`AuditLogBatchDrawer.tsx`, `onCompleted`), so its "Rollback committed" text exists only during the fade-out: a spec asserts the outcome (dialog hidden, the data gone), never that text.

## Tried and ruled out
- `npm ci` or `npm install` in the worktree: it replaces the shared install with a second copy and takes minutes on this machine.
- Working around it with `NODE_PATH` pointing at the main checkout: an agent did this silently for one task, and the next vitest, tsc and eslint run in the worktree still could not start.
- Calling the first red run a cold-load flake and re-running: the same test went red in three of seven runs, always with the address `/?tab=overview` after the menu click, which a slow load alone does not explain.
- Reading the failure as load: the red runs did sit beside a heavy docker build, but the trace showed a precise cause (click point 75 px above the item's final place, the neighbouring item hovered in the failure screenshot).
- `force: true`, a sleep or a retry: each hides the race without removing it.

## Watch out
- The symptom is not obvious: vitest fails to start because `@rollup/rollup-win32-x64-msvc` is missing (only `rollup-linux-x64-*` is there). Check `ls -la frontend | grep node_modules`: a link reads `node_modules -> ...`, a replaced one is a plain directory.
- Tell the e2e-tester agent to report the state of `frontend/node_modules` at the end of its run and not to repair it.
- The symptom differs with timing: either `toHaveURL` fails with `/?tab=overview`, or the address matches for a moment and the heading of the target page never shows, because the write-back lands after the navigation.
- A fix in the product belongs in `Dashboard.tsx` (do not write the tab back once the location is no longer `/`), with a Vitest test in `Dashboard.test.tsx`; the spec's wait can then go.
- It only shows when frames are slow, so it reads as a flaky test. The proof is in `trace.zip`: compare the click's `point` in the trace with where the item sits in the failure screenshot.
- Copy a failed test's folder out of `frontend/test-results/` before the next run: Playwright empties it on every run.

In the code: scripts/e2e/docker-e2e.sh, scripts/e2e/README.md, frontend/src/features/dashboard/Dashboard.tsx (the effect after `activeTab`), frontend/e2e/automations-rules.spec.ts (the nav test), frontend/e2e/menu-support.ts (`clickMenuItem`), frontend/e2e/automations-run.spec.ts (the Rollback step).
