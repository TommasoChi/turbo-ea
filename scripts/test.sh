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

# The checkout names its own project and picks a preferred port in 5440-5539.
CHECKOUT_ID="$(printf '%s' "$PROJECT_ROOT" | cksum | cut -d' ' -f1)"
COMPOSE_PROJECT="turboea-test-$CHECKOUT_ID"
preferred="${TEST_DB_PORT-$((5440 + CHECKOUT_ID % 100))}"
if ! [[ "$preferred" =~ ^[1-9][0-9]{3}$ ]] || (( preferred < 5440 || preferred > 5539 )); then
    echo "TEST_DB_PORT must be a port between 5440 and 5539" >&2
    exit 1
fi

# Probe by binding on loopback, without contacting the service using a busy port.
# Docker still has the final say if the port is taken between this check and startup.
TEST_DB_PORT=$(python - "$preferred" <<'PY'
import socket
import sys

start = int(sys.argv[1])
for offset in range(100):
    port = 5440 + (start - 5440 + offset) % 100
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            continue
        sys.stdout.write(str(port))
        break
else:
    sys.exit("No free test database port in 5440-5539")
PY
)
export TEST_DB_PORT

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
stack() {
    docker compose -p "$COMPOSE_PROJECT" -f "$COMPOSE_FILE" "$@"
}

cleanup() {
    echo "==> Stopping test database..."
    stack down -v 2>/dev/null || true
}

echo "==> Starting test database ($COMPOSE_PROJECT, port $TEST_DB_PORT)..."
trap cleanup EXIT
stack up -d --wait
db_id=$(stack ps -q test-db)
if ! [[ "$db_id" =~ ^[0-9a-f]{12,64}$ ]]; then
    echo "Expected exactly one running test database for $COMPOSE_PROJECT" >&2
    exit 1
fi
labels='{{ index .Config.Labels "com.docker.compose.project" }}:{{ index .Config.Labels "com.docker.compose.service" }}'
if [ "$(docker inspect --format "$labels" "$db_id")" != "$COMPOSE_PROJECT:test-db" ]; then
    echo "Refusing an unverified test database for $COMPOSE_PROJECT" >&2
    exit 1
fi
if [ "$(stack port test-db 5432)" != "127.0.0.1:$TEST_DB_PORT" ]; then
    echo "Unexpected port binding for $COMPOSE_PROJECT" >&2
    exit 1
fi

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
