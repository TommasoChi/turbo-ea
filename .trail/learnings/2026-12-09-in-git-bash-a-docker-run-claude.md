---
title: In Git Bash a docker run with a Linux path fails unless path conversion is off, and the tests then run with no database
author: Claude
date: 2026-12-09
branch: chore/test-db-per-checkout
id: l-e67d27fd
scope: repo
status: active
src: agent
touches:
  - scripts/e2e/docker-e2e.sh
  - scripts/docs/docker-docs.sh
  - scripts/mutation/docker-mutate.sh
---

## Watch out

- Git Bash rewrites an argument that looks like a Unix path into a Windows one before Docker sees it. `docker run --tmpfs /var/lib/postgresql/data ...` reached Docker as a `C:/...` path and failed with `invalid mount path: 'C' mount path must be absolute`. No container started.
- The command after it ran anyway: pytest reported every database test as an error (connection refused), and a `tail` on the output hid the cause. The first reading was "the tests have errors", not "there is no database".
- Prefix such a command with `MSYS_NO_PATHCONV=1`. `docker compose` with a compose file is not affected, which is why `scripts/test.sh` works: prefer it to a hand-written `docker run`.
- When a throwaway database is started by hand, check it is up (`docker ps`) before trusting a test result, and run pytest with `TEST_DB_REQUIRED=1` so a missing database is a failure, not a skip.

In the code: `export MSYS_NO_PATHCONV=1` in `scripts/e2e/docker-e2e.sh`, `scripts/docs/docker-docs.sh` and `scripts/mutation/docker-mutate.sh`; `test/docker-compose.test.yml` (the `tmpfs` mount); `backend/tests/conftest.py` (`TEST_DB_REQUIRED`, which `scripts/test.sh` now sets).
