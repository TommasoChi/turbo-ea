---
title: Internal IDs can differ between environments
author: Tom
date: 2026-12-11
branch: fix/workspace-transfer-local-data
id: l-d1e78150
scope: repo
status: active
src: agent
touches:
  - ".claude/rules/workspace-transfer.md"
  - backend/app/services/workspace_io/remap.py
  - "backend/app/services/workspace_io/applier.py#_apply_users"
  - "backend/app/services/workspace_io/entities.py#_content_owners"
---

## Decided

Resolve each record using the stable keys or references defined by that entity because independently provisioned environments can assign different internal IDs to the same record. Record the source-to-destination ID mapping and use it to rewrite links, including IDs nested in stored values. For users, the stable lookup is a unique case-normalized email.

## Tried and ruled out

Requiring matching user UUIDs would discard valid matches because the same person can be provisioned independently in two environments. The same assumption can misidentify or disconnect other transferred records.

## Watch out

Preserve an ID only where the transfer contract explicitly makes it portable. Surface missing or ambiguous matches using the section's conflict or unresolved-reference handling. A unique email string establishes a correspondence candidate. Mailbox ownership is a separate control where self-registration accepts unverified addresses.

In the code: the Workspace Transfer rule in .claude/rules/workspace-transfer.md, IdMap in backend/app/services/workspace_io/remap.py, _apply_users in applier.py and _content_owners in entities.py.
