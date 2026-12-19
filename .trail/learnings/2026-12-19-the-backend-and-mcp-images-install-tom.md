---
title: "The backend and MCP images install Python libraries from uv.lock; CI tests the newest versions the ranges allow"
author: Tom
date: 2026-12-19
branch: fix/sonarqube-false-positives
id: l-2c9f4a18
scope: repo
status: active
src: agent
touches:
  - Dockerfile
  - backend/uv.lock
  - mcp-server/uv.lock
  - .github/dependabot.yml
  - .github/workflows/ci.yml
  - scripts/lock-deps.sh
---

## Decided
- Both images install from `backend/uv.lock` and `mcp-server/uv.lock` (`uv export --locked`, `pip install --require-hashes`, `pip check`).
- A library moves only through Dependabot's weekly grouped `uv` PR or `uv lock --upgrade-package <name>`. A daily rebuild no longer clears a Python finding.

## Tried and ruled out
- `requirements.lock` files updated by hand: nothing would update them.
- `pip-compile`: it once broke on a new pip and silently emptied the Backend Security Scan.

## Watch out
- No pull-request job builds these images, so a stale lock shows only in Backend Security Scan (`--locked`) and MCP Server Tests (`uv lock --check`).
- CI installs from `pyproject.toml`, so the tested versions can be newer than the shipped ones.
- The uv version is pinned in the Dockerfile and twice in `ci.yml`; a guard test keeps them equal.

In the code: Dockerfile (stages `uv`, `backend-build`, `mcp-server`), .github/workflows/ci.yml (jobs `security-backend`, `mcp-test`), scripts/lock-deps.sh, backend/tests/services/test_publish_image_matrix.py (`TestImageInstallPath`), .github/SECURITY_PIPELINE.md.
