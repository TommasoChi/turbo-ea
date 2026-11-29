---
title: The test Postgres of scripts/test.sh is shared by every session on this machine
author: Claude
date: 2026-11-29
branch: feat/build-cost-report
id: l-ec020702
scope: repo
status: active
src: agent
touches:
  - scripts/test.sh
---

## Watch out

- `scripts/test.sh` starts and stops one container, `turboea-test`, on a fixed port. Two sessions (or two agents) running backend tests at the same time share it: one run drops tables under the other, and the failures look like deadlocks or missing relations, not like a real bug.
- Before every backend run, check `docker ps` for a running `turboea-test`; if one is up, wait for it to stop. The same holds for the other shared stacks: `tea-e2e` (18930), `tea-docs`, `turboea-vapt` (8930) and the owner's `turbo-ea-conf` (8920).
- One run at a time, and tell the other session when you start and finish a long one.

In the code: `scripts/test.sh`.
