#!/usr/bin/env bash
# Regenerate the two uv.lock files the backend and mcp-server images install from.
#
# Usage:
#   ./scripts/lock-deps.sh            # Relock after a change to a pyproject.toml
#   ./scripts/lock-deps.sh --upgrade  # Move every dependency to its newest allowed version
#
# Commit both files. The image build fails when a uv.lock no longer matches
# its pyproject.toml.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

if ! command -v uv &>/dev/null; then
    echo "uv not found. Install it: https://docs.astral.sh/uv/getting-started/installation/"
    exit 1
fi

for dir in backend mcp-server; do
    uv lock --project "$PROJECT_ROOT/$dir" "$@"
done

echo "Lockfiles written to backend/uv.lock and mcp-server/uv.lock"
