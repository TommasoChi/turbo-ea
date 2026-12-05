---
title: "A column whose migration sets a server_default needs the same server_default on the model, or older migrations' raw inserts fail in tests"
author: Tom
date: 2026-12-03
branch: sync/upstream-2.229.0
cost: { minutes: 5, tokens: 5000 }
id: l-91d32fc9
scope: repo
status: active
src: agent
touches:
  - backend/app/models/calculation.py
  - backend/tests/services/test_alembic_220_calculation_recalculate_daily.py
---

## Decided
Upstream added `calculations.recalculate_daily` as NOT NULL with a `server_default` only in its migration; the model had `default=False` alone. The test database is built from the models (`Base.metadata.create_all`), not by running the migrations, so it had no server default, and the raw `INSERT`s of older migrations (168, 210) that do not name the column failed with NotNullViolation. The fix is `server_default=false()` on the model too (`app/models/calculation.py`), pinned by `test_the_model_declares_the_server_default_so_a_raw_insert_still_works`. Fork commit b30fb6fd1 fixed the same trap for `only_when_empty`.

## Watch out
After every upstream sync, check each new NOT NULL column: if its migration has a `server_default`, the model needs it as well. A green production upgrade proves nothing here, because there the migrations do create the default.
