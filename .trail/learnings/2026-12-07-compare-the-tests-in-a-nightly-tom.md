---
title: Compare the tests in a nightly Stryker artifact with the branch before adding coverage
author: Tom
date: 2026-12-07
branch: fix/nightly-mutation-dec07
id: l-f5c147b7
scope: repo
status: active
src: agent
touches:
  - backend/tests/api/test_dashboards.py
  - backend/tests/services/test_migration_apply_exact.py
  - scripts/mutation/stryker_scope.py
  - frontend/src/features/cards/sectionConfig.test.ts
---

## Decided

Compare the test file inside the nightly Stryker incremental artifact with the version in the commit being investigated before adding tests for reported survivors.

## Tried and ruled out

The December 7 report appeared to contradict existing section-order assertions. Its shard 7, chunk 6 artifact included 47 tests in the relevant file. The branch already contained 57. Recreating the ten tests would have duplicated coverage without producing a new measurement.

## Watch out

A nightly budget can end before a chunk runs again. Use the embedded test source to identify stale results, check the remaining survivors for missing assertions, and wait for a fresh measurement before claiming a higher score.

In the code: scripts/mutation/stryker_scope.py and frontend/src/features/cards/sectionConfig.test.ts.
