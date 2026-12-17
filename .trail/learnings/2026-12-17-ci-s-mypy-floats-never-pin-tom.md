---
title: "CI's mypy floats (`mypy>=1.11.0`): never pin a past version locally to start it"
author: Tom
date: 2026-12-17
branch: fix/mypy-2.5
id: l-5d2a9c71
scope: repo
status: active
replaces: l-3e0d9d15
src: agent
touches:
  - backend/pyproject.toml
  - backend/app/api/v1/eol.py
  - backend/app/services/calculation_ppm.py
  - backend/app/services/dashboard_query.py
  - backend/app/services/dashboard_service.py
  - backend/app/services/extensions/todos_bridge.py
  - backend/app/services/workspace_io/applier.py
  - backend/app/services/archimate/sync_preview.py
---

## Decided
- Run `python -m mypy app/` (from backend/) before pushing. CI's "Backend Type Check" job runs it separately; ruff, pytest and the guard tests never cover it.
- Backend Type Check installs the newest mypy on every run. On 2026-12-16 mypy 2.5.0 turned main red with 14 errors and no diff; the first PR to touch `backend/` afterwards showed it.
- A mypy release that breaks main is fixed in its own `fix/` branch with annotations only (`.tuples()` instead of `tuple(r)` conversions, typed inner functions, explicit container types), with no version bump and no changelog entry.
- A helper fed raw `card.attributes.get(...)` values should take `Iterable[object]` and filter with `isinstance`, not demand `str` from every caller.

## Tried and ruled out
- Pinning an old mypy locally (`mypy==2.4.1`, as the learning this replaces said): the local run then passes while CI fails on the newer release.

## Watch out
- If mypy cannot start in a fresh venv (`ModuleNotFoundError: pathspec.patterns.gitignore`), fix the broken dependency (`pip install -U "pathspec>=1.0.0"`) or take the exact versions from the latest Backend Type Check job log, never an old pin from a learning.
- A red Backend Type Check on a PR that does not touch the reported files usually means a new mypy release: compare the mypy version in the job log with the last green run before reading the code.

In the code: backend/pyproject.toml (`mypy>=1.11.0`, mypy config), .github/workflows/ci.yml job "Backend Type Check".
