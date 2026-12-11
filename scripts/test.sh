#!/usr/bin/env bash
#
# Run the backend test suite with an auto-provisioned PostgreSQL container.
# Automatically creates a venv and installs dependencies on first run.
#
# Usage:
#   ./scripts/test.sh              # run all tests in parallel (needs Docker)
#   ./scripts/test.sh -k security  # only tests matching "security"
#   ./scripts/test.sh --unit       # only unit tests (no database needed)
#   ./scripts/test.sh --cov        # with coverage report (runs serial)
#   ./scripts/test.sh --serial     # force sequential execution
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
BACKEND_DIR="$PROJECT_ROOT/backend"
VENV_DIR="$BACKEND_DIR/venv"
COMPOSE_FILE="$PROJECT_ROOT/test/docker-compose.test.yml"
# One database per checkout: its own Compose project and host port, both derived
# from the checkout's path, so sessions in other checkouts or worktrees never
# stop this one's database. TEST_DB_PORT overrides the port.
CHECKOUT_ID="$(printf '%s' "$PROJECT_ROOT" | cksum | cut -d' ' -f1)"
COMPOSE_PROJECT="turboea-test-$CHECKOUT_ID"
export TEST_DB_PORT="${TEST_DB_PORT:-$((5440 + CHECKOUT_ID % 100))}"
case "$TEST_DB_PORT" in
    '' | *[!0-9]*) echo "TEST_DB_PORT must be a port number, got '$TEST_DB_PORT'" >&2; exit 1 ;;
esac

# Parse our custom flags; pass everything else to pytest
UNIT_ONLY=false
WITH_COV=false
SERIAL=false
PYTEST_ARGS=()

for arg in "$@"; do
    case "$arg" in
        --unit)
            UNIT_ONLY=true
            ;;
        --cov)
            WITH_COV=true
            ;;
        --serial)
            SERIAL=true
            ;;
        *)
            PYTEST_ARGS+=("$arg")
            ;;
    esac
done

if $WITH_COV; then
    PYTEST_ARGS+=("--cov=app" "--cov-report=term-missing")
    SERIAL=true  # coverage measurement requires serial execution
fi

# ── Ensure venv exists and is activated ──────────────────────────────
if [ ! -d "$VENV_DIR" ]; then
    echo "==> Creating virtual environment at backend/venv..."
    python3 -m venv "$VENV_DIR"
fi

# Linux/macOS venvs have bin/, Windows venvs (Git Bash) have Scripts/.
# shellcheck source=/dev/null
if [ -f "$VENV_DIR/bin/activate" ]; then
    source "$VENV_DIR/bin/activate"
else
    source "$VENV_DIR/Scripts/activate"
fi

if ! python -c "import pytest" 2>/dev/null; then
    echo "==> Installing dev dependencies (first run, may take a moment)..."
    # Git Bash leaves a POSIX path unconverted when "[dev]" is appended; native Windows pip needs C:/...
    pkg_dir="$BACKEND_DIR"
    if command -v cygpath >/dev/null 2>&1; then pkg_dir="$(cygpath -m "$BACKEND_DIR")"; fi
    pip install -e "${pkg_dir}[dev]" --quiet --quiet 2>&1 | tail -5
fi

# Windows Python defaults to the ANSI code page; the repo's text files are UTF-8.
export PYTHONUTF8=1

# Enable parallel execution unless --serial or --cov (check after venv activation)
if ! $SERIAL && ! $UNIT_ONLY; then
    if python -c "import xdist" 2>/dev/null; then
        PYTEST_ARGS+=("-n" "auto" "--dist" "loadscope")
    fi
fi

# ── Unit-only mode: skip Docker entirely ──────────────────────────────
if $UNIT_ONLY; then
    echo "==> Running unit tests only (no database)"
    cd "$BACKEND_DIR"
    python -m pytest tests/core/ tests/services/test_calculation_engine.py \
        tests/services/test_bpmn_parser.py "${PYTEST_ARGS[@]}"
    exit $?
fi

# ── Full mode: check Docker is available ─────────────────────────────
if ! docker info >/dev/null 2>&1; then
    echo "ERROR: Docker is not running."
    echo ""
    echo "  Full tests need Docker for an ephemeral PostgreSQL."
    echo "  Either start Docker, or run unit tests only:"
    echo ""
    echo "    ./scripts/test.sh --unit"
    echo ""
    exit 1
fi

# ── Start test database ─────────────────────────────────────────────
cleanup() {
    echo "==> Stopping test database..."
    docker compose -p "$COMPOSE_PROJECT" -f "$COMPOSE_FILE" down -v 2>/dev/null || true
}
trap cleanup EXIT

echo "==> Starting test database ($COMPOSE_PROJECT, port $TEST_DB_PORT)..."
docker compose -p "$COMPOSE_PROJECT" -f "$COMPOSE_FILE" up -d --wait

echo "==> Running tests..."
cd "$BACKEND_DIR"

export POSTGRES_HOST=127.0.0.1
export POSTGRES_PORT="$TEST_DB_PORT"
export POSTGRES_USER=turboea
export POSTGRES_PASSWORD=turboea
export TEST_POSTGRES_DB=turboea_test
# This path always starts a database: without one the tests must fail, not skip.
export TEST_DB_REQUIRED=1

python -m pytest "${PYTEST_ARGS[@]}"
