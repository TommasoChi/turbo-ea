---
title: Playwright --repeat-each does not repeat the setup project
author: Claude
date: 2026-11-28
branch: chore/e2e-tester-agent
---

## Found
- On the e2e stack, `viewer-access.spec.ts` with `--repeat-each=3` ran 11 tests: 3 × 3 specs plus the 2 setup tests. `auth.setup.ts` runs once. So the anti-flake gate costs only the setup's two API logins (admin and viewer) against the `10/minute` limit on `/auth/login`, not two per repeat.

In the code: `frontend/e2e/auth.setup.ts`, `frontend/playwright.config.ts` (setup project), `backend/app/api/v1/auth.py` (login rate limit).
