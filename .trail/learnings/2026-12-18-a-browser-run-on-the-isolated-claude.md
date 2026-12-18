---
title: "A browser run on the isolated stack replaces a worktree's frontend/node_modules link with a Linux install"
author: Claude
date: 2026-12-18
branch: feat/automations-1
cost: { minutes: 40, tokens: 1520 }
id: l-3787f388
scope: repo
status: active
src: agent
touches:
  - scripts/e2e/docker-e2e.sh
  - scripts/e2e/README.md
---

## Decided
- In a linked worktree `frontend/node_modules` is a junction to the main checkout's `frontend/node_modules`. Every run of `scripts/e2e/docker-e2e.sh` (`up`, `test`, `all`) leaves a real directory in its place, holding the Linux install the Playwright container made.
- After every e2e run in a worktree, restore the link from the worktree's `frontend/`: `cmd //c "rmdir /S /Q node_modules"` then `cmd //c "mklink /J node_modules <main checkout>\frontend\node_modules"`. The main checkout's install is not touched by either step.
- Run `npx eslint` / `npm run lint:biome` on the specs before `up`, while the link is still there.

## Tried and ruled out
- `npm ci` or `npm install` in the worktree: it replaces the shared install with a second copy and takes minutes on this machine.
- Working around it with `NODE_PATH` pointing at the main checkout: an agent did this silently for one task, and the next vitest, tsc and eslint run in the worktree still could not start.

## Watch out
- The symptom is not obvious: vitest fails to start because `@rollup/rollup-win32-x64-msvc` is missing (only `rollup-linux-x64-*` is there). Check `ls -la frontend | grep node_modules`: a link reads `node_modules -> ...`, a replaced one is a plain directory.
- Tell the e2e-tester agent to report the state of `frontend/node_modules` at the end of its run and not to repair it.

In the code: scripts/e2e/docker-e2e.sh, scripts/e2e/README.md.
