---
title: Lock the account before finding cards to rescore
author: Tom
date: 2026-11-29
branch: feat/steakholder-required
id: l-7f4d9e8d
scope: repo
status: active
src: agent
touches:
  - backend/app/api/v1/ops.py
  - backend/app/api/v1/stakeholders.py
  - backend/app/api/v1/surveys.py
  - backend/app/api/v1/users.py
  - backend/app/main.py
  - backend/app/services/data_quality.py
  - backend/app/services/extensions/data_service.py
  - backend/app/services/stakeholder_service.py
  - backend/app/services/survey_apply.py
  - backend/tests/services/test_data_quality.py
---

## Decided
Lock target User rows before the Card rows when creating a stakeholder assignment. The assignment takes FOR SHARE. An account eligibility change takes FOR NO KEY UPDATE before finding the cards to rescore.

## Tried and ruled out
Card locks alone protect assignments already visible to the account writer. A first membership can still be uncommitted when that writer looks for its cards. The foreign key's KEY SHARE does not conflict with a status-only User update. A committed test left the saved score at 100 when the current roles gave 80.

## Watch out
Use independent committed sessions and pause the first writer after scoring. Inspect the actual PostgreSQL wait before releasing it. Maintenance must keep its expiry predicate under the User lock so a renewal committed while it waits remains effective.

In the code: backend/app/services/stakeholder_service.py, backend/app/services/data_quality.py, backend/app/main.py, backend/tests/services/test_data_quality.py and backend/tests/services/test_main_loops.py.
