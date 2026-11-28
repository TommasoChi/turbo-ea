---
title: Keep authorization flags safe from stale settings writes
author: Tom
date: 2026-11-28
branch: feat/visibility-cones-phase-3
id: l-1cf6aba8
scope: repo
status: active
src: agent
touches:
  - CHANGELOG.md
  - VERSION
  - backend/app/api/v1/bpm.py
  - backend/app/api/v1/bpm_workflow.py
  - backend/app/api/v1/cards.py
  - backend/app/api/v1/eol.py
  - backend/app/api/v1/settings.py
  - backend/app/api/v1/todos.py
  - backend/app/models/app_settings.py
  - backend/app/schemas/card.py
---

## Decided
Store a workspace authorization switch in a dedicated boolean column. Read it in the same SQL statement that resolves the inherited grant.

## Tried and ruled out
An early implementation stored the switch in general_settings. A legacy writer replaced the whole JSON document from a stale copy and restored a previously enabled switch after an Admin disabled it. A separate preliminary flag read also let an inherited grant query use a different database snapshot.

## Watch out
Keep the reader transaction open and commit the writer separately. Cover both a stale JSON overwrite and a disable committed immediately before the inherited grant statement.
