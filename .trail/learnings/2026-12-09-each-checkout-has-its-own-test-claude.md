---
title: Each checkout has its own test database, so sessions in different checkouts can run backend tests at the same time
author: Claude
date: 2026-12-09
branch: chore/test-db-per-checkout
id: l-ccb4ad66
scope: repo
status: active
replaces: l-ec020702
src: agent
touches:
  - scripts/test.sh
  - test/docker-compose.test.yml
---

## Decided

- On 9 Dec 2026 three sessions (two Claude worktrees and the Codex checkout) ran backend tests together. Every run that ended tore down the one shared database, and an agent re-ran the same seven files for over an hour without one clean run. The owner asked for a database per session.
- The Compose project and the host port now come from the checkout's path, not from the branch name: a path is stable, its checksum has no slash, and every worktree already has its own.
- This replaces the 29 Nov learning *The test Postgres of scripts/test.sh is shared by every session on this machine* (l-ec020702): do not wait for another checkout's `turboea-test-<id>` to stop.

## Tried and ruled out

- Waiting and re-running on the shared database: with three sessions it never converged.
- Naming the project after the branch: a branch name has slashes, and two checkouts of the same commit would still collide.

## Watch out

- Two sessions in the SAME checkout still share one database: one run at a time there.
- Two checkouts can land on the same port (about 1% for each pair of checkouts, so more with many worktrees). The second one then fails to start, loudly; set `TEST_DB_PORT`.
- Still shared by every session on this machine, one run at a time: the docs stack (`tea-docs`, 18920), the VAPT stack (`turboea-vapt`, 8930) and the owner's instance (`turbo-ea-conf`, 8920, never touched). The browser e2e stack is one per checkout and branch.
- A branch cut before this change still uses the shared project on 5433 until it merges `main`.

In the code: `scripts/test.sh` (`CHECKOUT_ID` from `cksum` of the checkout path, `turboea-test-<id>`, port `5440 + id % 100`, override `TEST_DB_PORT`; bound to 127.0.0.1), `test/docker-compose.test.yml` (`${TEST_DB_PORT:-5433}`).
