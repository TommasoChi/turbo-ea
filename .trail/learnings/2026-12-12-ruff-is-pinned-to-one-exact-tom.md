---
title: "Ruff is pinned to one exact version in five places, checked from two suites"
author: Tom
date: 2026-12-12
branch: fix/software-quality-2
cost: { minutes: 162, tokens: 1108873 }
id: l-426ff377
scope: repo
status: active
replaces: l-9f8bfd19
src: agent
touches:
  - ".github/workflows/ci.yml"
  - backend/pyproject.toml
  - mcp-server/pyproject.toml
  - ".pre-commit-config.yaml"
  - backend/tests/services/test_ci_path_gates.py
  - mcp-server/tests/test_vulture_gate.py
---

Ruff 0.17.6 is pinned in five places that must agree: the backend and mcp-server dev extras, .pre-commit-config.yaml (rev), and two pip install "ruff==..." lines in ci.yml (Backend Lint, and the post-edit hook step in Project Tooling Tests). Two tests check every ruff== in ci.yml against the pin: backend/tests/services/test_ci_path_gates.py::test_ci_installs_the_backend_ruff_pin, because a bump in backend/pyproject.toml alone runs Backend Unit Tests but not MCP Server Tests, and mcp-server/tests/test_vulture_gate.py. A bump changes all five places in one PR.
