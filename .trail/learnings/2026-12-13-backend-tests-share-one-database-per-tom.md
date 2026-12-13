---
title: Backend tests share one database per checkout and automatically select a free loopback port
author: Tom
date: 2026-12-13
branch: doc/frontend-review-guidelines
id: l-48d48110
scope: repo
status: active
replaces: l-ccb4ad66
src: agent
touches:
  - scripts/test.sh
  - test/docker-compose.test.yml
---

## Decided

Run backend database tests concurrently in separate checkouts. Run only one database suite at a time in each checkout. On 9 December, three sessions shared one Postgres project and each cleanup removed the database under the other runs. Retrying the same tests wasted more than an hour.

## Why the checkout path matters

scripts/test.sh derives turboea-test-<id> from the checkout path. A branch name can change and two checkouts can point at the same commit. Keep cleanup scoped to that project and leave other checkouts running.

## Watch out

TEST_DB_PORT is a preferred starting port in 5440-5539. By default the script starts at 5440 + CHECKOUT_ID % 100. It checks loopback ports in order, wrapping around until it finds a free one. A busy first choice needs no manual intervention. An invalid preference or an exhausted range stops the run. Docker can still lose a race after the probe. The script verifies the published binding before running tests.

Use scripts/test.sh to supply the selected port. test/docker-compose.test.yml requires TEST_DB_PORT and has no fallback to 5433.
