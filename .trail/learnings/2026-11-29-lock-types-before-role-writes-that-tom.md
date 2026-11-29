---
title: Lock types before role writes that change card quality
author: Tom
date: 2026-11-29
branch: feat/steakholder-required
id: l-56856a65
scope: repo
status: active
src: agent
touches:
  - backend/app/api/v1/roles.py
  - backend/app/api/v1/stakeholder_roles.py
  - backend/app/services/stakeholder_service.py
  - backend/app/services/workspace_io/applier.py
  - backend/tests/api/test_roles.py
  - backend/tests/api/test_stakeholders.py
  - backend/tests/services/test_workspace_io_roundtrip.py
---

## Decided
Take card type locks before writing role definitions that affect card quality. Use the same lock order in workspace imports and metamodel edits. In imports with other type configuration, acquire the affected type rows together in key order.

## Tried and ruled out
Locking only selective imports let full and mixed imports skip a newly created card that had not committed yet. Its stored score stayed at 100 when the current breakdown gave 80. Moving the import lock alone then reproduced a PostgreSQL deadlock with the metamodel editor, which had flushed the role before trying to lock the type.

## Watch out
An ORM SELECT can flush pending role writes before it gets a lock. Application role creation now acquires the Organization type lock before changing defaults or adding a role. Verify the order with independent committed sessions and an observed blocker. Both role changes should finish, and a final read should show the same stored score and live breakdown.

In the code: backend/app/services/workspace_io/applier.py, backend/app/api/v1/stakeholder_roles.py, backend/app/api/v1/roles.py, backend/tests/services/test_workspace_io_roundtrip.py, and backend/tests/api/test_roles.py.
