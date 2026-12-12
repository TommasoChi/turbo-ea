---
title: Renaming an unused loop variable to an underscore name can shadow a function
author: Tom
date: 2026-12-12
branch: fix/software-quality-4
cost: { minutes: 59, tokens: 207188 }
id: l-eebd4c87
scope: repo
status: active
src: agent
touches:
  - "backend/app/services/workspace_io/entities.py#_kind"
---

Fixing B007 in workspace_io/entities.py, the loop variable _kind_ was renamed to _kind. The same function calls the module function _kind() further down, so Python treated _kind as a local for the whole function and the workspace export broke with UnboundLocalError (28 tests red). Ruff did not report it; only the tests did. Before renaming, search the new name in the function, or pick a name that does not exist yet (here _asset_kind).
