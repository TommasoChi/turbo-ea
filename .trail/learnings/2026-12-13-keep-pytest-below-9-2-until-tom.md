---
title: Keep pytest below 9.2 until fresh mutation statistics work in both Python suites
author: Tom
date: 2026-12-13
branch: doc/frontend-review-guidelines
id: l-e9ae3f61
scope: repo
status: active
replaces: l-8c350551
src: agent
touches:
  - backend/pyproject.toml
  - mcp-server/pyproject.toml
---

## Decided

Backend and MCP both pin mutmut==3.8.1 and keep pytest below 9.2. The backend requires pytest>=8.0.0,<9.2 and MCP requires pytest>=8.0,<9.2. Keep the cap until the collector uses the public nodeid attribute and both PR mutation jobs have verified fresh stats collection with the proposed versions.

## Why the cap was introduced

In the original incident, mutmut 3.8.0 read item._nodeid in StatsCollector.pytest_runtest_teardown. pytest 9.2.0 removed that private attribute. The MCP job failed while collecting statistics for a new test, before producing a mutation score. CI can pick up a new pytest release within the allowed range even when the repository has not changed.

## Watch out

The log reported "failed to collect stats. runner returned 1" and "AttributeError: 'Coroutine' object has no attribute '_nodeid'". The Coroutine name made the new async tests look responsible. The collector depended on a private attribute shared by test items. The nightly reused cached statistics, so its green result missed the failing collection step. A version bump alone does not establish compatibility.
