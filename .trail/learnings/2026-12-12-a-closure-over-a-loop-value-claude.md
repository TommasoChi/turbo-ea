---
title: A closure over a loop value is bound with a small typed inner function, not a lambda default or partial
author: Claude
date: 2026-12-12
branch: fix/software-quality-5
id: l-7c3e1a94
scope: repo
status: active
src: agent
touches:
  - backend/app/services/document_collab.py
  - backend/app/services/licensing_migration.py
---

## Decided
To fix Ruff B023 (a function defined in a loop reads a loop variable), bind the value through a small inner `def` with typed parameters and the value as a default, for example `def settle(text: str, keep: Callable[[str], bool] = allowed.__contains__) -> str`. Where the closure only builds a value, a module-level helper that takes the values as arguments works as well (`_problem` in the licensing migration).

## Tried and ruled out
- `lambda text, allowed=allowed: ...`: mypy stops with "Cannot infer type of lambda", and CI's Backend Type Check fails.
- `functools.partial(settle_markup, doc_kind=..., keep=...)`: it passes the arguments by name, so a test stub that names its parameter differently breaks. In `test_document_collab.py` the stub calls it `kind`.

## Watch out
- Run `python -m mypy app/` after a B023 fix. Ruff and pytest pass on the lambda form, so only mypy shows the problem.
