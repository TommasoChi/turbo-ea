---
title: "Tests are exempt from the Ruff subprocess rules (S603, S607); product code is not"
author: Tom
date: 2026-12-13
branch: fix/software-quality-6
cost: { minutes: 61, tokens: 1526297 }
id: l-073c9881
scope: repo
status: active
src: agent
touches:
  - docs/superpowers/plans/2026-12-13-software-quality-pr6.md
  - docs/superpowers/specs/2026-12-11-software-quality-zero-lint-warnings-design.md
  - CHANGELOG.md
  - VERSION
  - backend/app/api/v1/bpm.py
  - backend/tests/api/test_bpm.py
  - backend/app/api/v1/servicenow.py
  - backend/tests/api/test_servicenow.py
  - backend/tests/services/test_sso_service.py
  - mcp-server/pyproject.toml
---

## Decided
`tests/**` ignores Ruff S603 and S607 in both `pyproject.toml` files; this was the owner's choice. The tests start git, bash and docker on arguments the test builds itself, so no untrusted input reaches a command line there. The two rules are enforced on product code.

## Tried and ruled out
Marking each call with `# noqa: S603, S607 -- <reason>`: 28 comments on 19 lines, all with the same reason, which says nothing a reader needs. Resolving `git` / `bash` / `docker` to a full path with `shutil.which` to satisfy S607: it changes how every test starts its tools for no gain in safety.

## Watch out
A new subprocess call under `app/` or `turbo_ea_mcp/` fails CI and needs a real answer (a fixed argument list, a full path, validated input), not a line in `per-file-ignores`.

In the code: `backend/pyproject.toml` and `mcp-server/pyproject.toml`, `[tool.ruff.lint.per-file-ignores]`, the `"tests/**"` entry.
