---
title: "An assert that only tells mypy a value is set becomes not_none, never an if-raise at the call site"
author: Tom
date: 2026-12-14
branch: fix/software-quality-7
cost: { minutes: 64, tokens: 960202 }
id: l-c4404ebc
scope: repo
status: active
src: agent
touches:
  - docs/superpowers/plans/2026-12-13-software-quality-pr7.md
  - backend/app/services/workspace_io/entities.py
  - SETUP.md
  - backend/pyproject.toml
  - docs/superpowers/specs/2026-12-11-software-quality-zero-lint-warnings-design.md
  - mcp-server/pyproject.toml
  - scripts/quality/python-check.cjs
  - scripts/quality/python-check.test.cjs
  - backend/app/services/migration/sources/leanix/ldif_exporter.py
  - backend/app/services/turbolens_architect.py
---

## Decided
Ruff S101 is enforced on product code. Every `assert x is not None` that existed only to narrow a type for mypy goes through one helper, `not_none(value)`, which returns the value and raises `RuntimeError` on `None`. It keeps the runtime check the assert gave (the app never runs with `-O`) and adds a single branch, covered once by its own test. Where a dry-run savepoint was asserted, the `if body.dry_run:` test became `if dry_run_savepoint is not None:`, the form other routes already used.

## Tried and ruled out
- `if x is None: raise ...` at each call site: one new branch per site that no test reaches, which diff coverage and the mutation gate count against the PR.
- `cast(...)`: removes the check altogether.
- `if check_ids and read_scope is not None:` in the relation write path: leaves an equivalent `and`→`or` mutant, because an unrestricted scope returns the ids unchanged.

## Watch out
- Replace the assert in place, on its own line. Narrowing "at the first use" moves the check after a `continue` or a short-circuit and changes when it fires.
- A `# noqa` for a triple-quoted f-string goes after the closing `"""`. On the opening line it sits inside the string: it becomes part of the text and suppresses nothing.
- `not_none(r)` on an `Any` value still returns `Any`; under `warn_return_any` keep the existing `cast` around it.

In the code: `backend/app/core/narrow.py`, `backend/tests/core/test_narrow.py`; `backend/pyproject.toml` `select` and `tests/**` (S101); `scripts/quality/python-check.cjs` no longer exempts S101 on its own command line.
