---
title: "The mutation nightly caps memory only in each mutant's own process, relative to its size at fork"
author: Tom
date: 2026-12-03
branch: sync/upstream-2.229.0
cost: { minutes: 5, tokens: 5000 }
id: l-131180ba
scope: repo
status: active
src: agent
touches:
  - backend/tests/mutation_plugin.py
  - .github/workflows/mutation-nightly.yml
  - scripts/mutation/README.md
---

## Decided
`ulimit -v 3GiB` on the nightly's backend mutmut steps also capped mutmut's generation pool, which needs more than that on ~119k mutants. Every backend shard died with MemoryError from late November. The cap moved into `backend/tests/mutation_plugin.py` `pytest_sessionstart`. It sets `RLIMIT_AS` only when `MUTANT_UNDER_TEST` contains `__mutmut_`, so only in the forked process that runs one mutant, never in generation or the clean run. The value is that process's current VmSize (`/proc/self/status`) plus `MUTMUT_VMEM_KB`, falling back to the budget alone if `/proc` is unreadable. `mutation-nightly.yml` no longer runs `ulimit -v` for the backend; the MCP steps keep it.

## Tried and ruled out
An absolute cap inside the child: mutmut forks from a parent that may already be large, so the child would hit MemoryError on its first allocation, and the README counts that as killed, which would inflate the score.

## Watch out
Only the next nightly proves it. The module floors breached in the same run (smtp, survey_apply, migration/apply, sectionConfig, ppmPortfolioModel) got new tests, but the backend side may have been reporting stale stats.
