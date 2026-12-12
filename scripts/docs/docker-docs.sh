#!/usr/bin/env bash
#
# Check and rebuild the user manual inside Linux containers.
#
# Usage (from anywhere inside the repository, in Git Bash / bash):
#   scripts/docs/docker-docs.sh check              mkdocs build --strict (the CI build is not strict)
#   scripts/docs/docker-docs.sh images             manual <-> scripts/screenshots/pages.ts contract
#   scripts/docs/docker-docs.sh capture [ARGS...]  build this tree, start an isolated stack with the demo
#                                                  data, retake screenshots (ARGS go to capture.ts,
#                                                  e.g. --only 26,27 for affected IDs in all ten locales), then check
#   scripts/docs/docker-docs.sh all                check + images
#   scripts/docs/docker-docs.sh down               remove the capture stack, its volumes and its
#                                                  images (capture already does it when it ends)
#
# The capture stack is its own compose project (tea-docs) on its own ports, with a throwaway
# database seeded with the demo data (SEED_DEMO=true): it never touches your own instance, and no
# real data is ever in a screenshot. Screenshots are written into docs/assets/img/.
# Nothing is left in Docker when a run ends: no named volume is used (the pip, npm and browser
# downloads live in the containers and go with them), and capture removes its stack and images.
#
# Anonymising an instance that holds real data is deliberately not done here: capture only the demo
# stack. If a shot ever has to come from a real instance, rewrite names in the page with
# page.evaluate before the screenshot, never in the database.
set -euo pipefail

export MSYS_NO_PATHCONV=1
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
HOST_REPO="$(cd "$REPO" && (pwd -W 2>/dev/null || pwd))"

PY_IMAGE="${DOCS_PY_IMAGE:-python:3.12}"
NODE_IMAGE="${DOCS_NODE_IMAGE:-node:22-bookworm}"
PROJECT="tea-docs"
HOST_PORT_DOCS="${DOCS_HOST_PORT:-18920}"
TLS_PORT_DOCS="${DOCS_TLS_PORT:-18443}"

# Ports first: nothing below may reach a docker daemon or a port before they are accepted. The list
# mirrors FORBIDDEN_PORTS in scripts/e2e/docker-e2e.sh, minus this stack's own defaults and plus
# the e2e stacks': their per-branch range (19000 to 19999, refused below) and the fixed pair they
# used before it (18930, 18444), which a branch not yet rebased still binds.
FORBIDDEN_PORTS=" 8920 8930 5433 9443 9444 18930 18444 8000 8001 4173 5173 "
# Rewrites the variable $1 (reported as $2) to the port in decimal ("08920" is 8920, which docker would publish).
check_port() {
    local var="$1" name="$2" value="${!1}"
    if ! [[ "$value" =~ ^[0-9]{1,5}$ ]] || [ "$((10#$value))" -lt 1024 ] || [ "$((10#$value))" -gt 65535 ]; then
        echo "$name=$value: must be a number between 1024 and 65535" >&2; exit 1
    fi
    value=$((10#$value))
    if [ "$value" -ge 19000 ] && [ "$value" -le 19999 ]; then
        echo "$name=$value: refused, 19000 to 19999 belong to the per-branch e2e stacks" >&2; exit 1
    fi
    case "$FORBIDDEN_PORTS" in
        *" $value "*) echo "$name=$value: refused, that port belongs to another instance or the dev servers" >&2; exit 1 ;;
    esac
    printf -v "$var" '%s' "$value"
}
check_port HOST_PORT_DOCS DOCS_HOST_PORT
check_port TLS_PORT_DOCS DOCS_TLS_PORT

usage() { sed -n '3,/^set -euo/{/^set -euo/!p}' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-1}"; }
[ $# -ge 1 ] || usage
MODE="$1"
shift

# capture logs in and writes preferences: it runs against its own stack only, never a chosen URL.
if [ "$MODE" = "capture" ]; then
    for arg in "$@"; do
        case "$arg" in
            --base-url | --base-url=*)
                echo "capture refuses --base-url: it only runs against its own isolated stack" >&2
                exit 2
                ;;
        esac
    done
fi

command -v docker >/dev/null || { echo "docker not found"; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker is not running"; exit 1; }

stack() {
    # Ports bound to loopback only: the demo admin password is public. The values come from
    # docs.env, never from the repository .env.
    HOST_PORT="127.0.0.1:$HOST_PORT_DOCS" TLS_HOST_PORT="127.0.0.1:$TLS_PORT_DOCS"         docker compose -p "$PROJECT" --env-file "$HOST_REPO/scripts/docs/docs.env"         -f "$HOST_REPO/docker-compose.yml" -f "$HOST_REPO/scripts/docs/docker-compose.docs.yml" "$@"
}

run_check() {
    echo "==> mkdocs build --strict ($PY_IMAGE)"
    docker run --rm -v "$HOST_REPO:/src:ro" "$PY_IMAGE" bash -c '
        set -e
        pip install --quiet -r /src/requirements-docs.txt
        cd /src && mkdocs build --strict -d /tmp/site'
}

run_images() {
    echo "==> manual <-> pages.ts contract"
    docker run --rm -v "$HOST_REPO:/src:ro" "$PY_IMAGE" python /src/scripts/docs/check_doc_images.py
}

run_down() {
    local svc
    stack down -v
    for svc in db backend frontend nginx mcp-server; do
        docker image rm "turboea-docs-$svc:local" >/dev/null 2>&1 || true
    done
}

run_capture() {
    trap 'run_down >/dev/null 2>&1 || true' EXIT
    for svc in db backend frontend nginx mcp-server; do
        echo "==> docker build --target $svc"
        docker build -q --target "$svc" -t "turboea-docs-$svc:local" "$HOST_REPO"
    done
    echo "==> Starting the isolated stack on 127.0.0.1:$HOST_PORT_DOCS (demo data)"
    stack up -d
    echo "==> Waiting for the backend"
    for _ in $(seq 1 120); do
        curl -fsS "http://localhost:$HOST_PORT_DOCS/api/health" >/dev/null 2>&1 && break
        sleep 5
    done
    curl -fsS "http://localhost:$HOST_PORT_DOCS/api/health" >/dev/null || { echo "stack did not become healthy"; stack logs --tail 50 backend; exit 1; }
    echo "==> Capturing"
    docker run --rm -v "$HOST_REPO:/work" \
        -v /work/scripts/screenshots/node_modules \
        -e BASE_URL="http://host.docker.internal:$HOST_PORT_DOCS" \
        -e TURBOEA_DOCS_FIXTURE_ORIGIN="http://host.docker.internal:$HOST_PORT_DOCS" \
        --add-host=host.docker.internal:host-gateway \
        "$NODE_IMAGE" bash -c '
            set -e
            cd /work/scripts/screenshots
            npm ci --silent
            npx playwright install --with-deps chromium
            npx tsx capture.ts "$@"' _ "$@"
}

case "$MODE" in
    check) run_check ;;
    images) run_images ;;
    all | capture)
        # Run both checks even when the first fails, so one run reports everything.
        [ "$MODE" = "capture" ] && run_capture "$@"
        rc=0
        run_check || rc=1
        run_images || rc=1
        exit "$rc"
        ;;
    down) run_down ;;
    *) usage ;;
esac
