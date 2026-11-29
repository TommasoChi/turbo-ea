---
title: Let the translated seed insert new roles after schema migration
author: Tom
date: 2026-11-29
branch: feat/steakholder-required
id: l-1d6d33a6
scope: repo
status: active
src: agent
touches:
  - CHANGELOG.md
  - VERSION
  - backend/alembic/versions/206_required_stakeholder_roles.py
  - backend/app/api/v1/cards.py
  - backend/app/api/v1/ops.py
  - backend/app/api/v1/stakeholder_roles.py
  - backend/app/api/v1/stakeholders.py
  - backend/app/api/v1/surveys.py
  - backend/app/api/v1/users.py
  - backend/app/core/permissions.py
---

## Decided
A schema revision updates the flags of existing role definitions through migration-local table expressions. Startup inserts the missing definitions with the translated seed labels and descriptions.

## Tried and ruled out
A migration-local ORM Session joined a savepoint during the upgrade test. Closing the Session rolled back the role edits while the schema change remained visible. Inserting the new roles in the revision would also preempt the insert-only seed and leave upgrades with English labels.

## Watch out
Assert the exact existing-role flags immediately after the upgrade. Run the seed and assert the complete default matrix and grants. Replay the migration with its own table shape after later changes to the app models.

In the code: backend/alembic/versions/206_required_stakeholder_roles.py, backend/app/services/seed.py, backend/tests/services/test_alembic_206_required_stakeholder_roles.py.
