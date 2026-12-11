---
title: "Ruff is pinned to one exact version everywhere, because an older pre-commit Ruff rejects new rule codes"
author: Tom
date: 2026-12-11
branch: fix/software-quality-1
cost: { minutes: 98, tokens: 745712 }
id: l-9f8bfd19
scope: repo
status: active
src: agent
touches:
  - AGENTS.md
  - CLAUDE.md
  - backend/tests/core/test_unit_runner.py
  - backend/app/services/ppm_fields.py
  - backend/app/services/process_lane_orgs.py
  - backend/pyproject.toml
  - backend/tests/services/test_ppm_fields_formula_forms.py
  - mcp-server/pyproject.toml
  - scripts/quality/python-check.cjs
  - scripts/quality/python-check.test.cjs
---

## Decided
Ruff is pinned to one exact version (0.17.6) in four places that move together: the dev extras of backend/ and mcp-server/, the Ruff install in ci.yml and the ruff-pre-commit rev. A floor (ruff>=0.8.0) let each place run a different Ruff.

## Watch out
pre-commit sat at Ruff v0.8.6, which does not know UP045/UP046/UP047 and stops with "Unknown rule selector" as soon as select lists one. Those rules are preview-only in 0.9-0.11 and stable from 0.12. Bump the four places in one change.

In the code: backend/pyproject.toml and mcp-server/pyproject.toml dev extras, .github/workflows/ci.yml (pip install "ruff==..."), .pre-commit-config.yaml (rev: v...). mcp-server/tests/test_vulture_gate.py::test_ci_and_pre_commit_install_the_pinned_ruff checks they agree.
