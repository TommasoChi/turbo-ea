#!/usr/bin/env bash
#
# Run the browser e2e suite (frontend/e2e, Playwright) against an isolated Turbo EA stack.
#
# Usage (from anywhere inside the repository, in Git Bash / bash):
#   scripts/e2e/docker-e2e.sh up              build this tree's images and start the stack (demo data)
#   scripts/e2e/docker-e2e.sh test [ARGS...]  run Playwright in a container; no ARGS = the PPM and password email specs
#                                             (initiative-card-page, ppm-overview, ppm-plan-budget,
#                                             pml-financials, ppm-build-cost, password-mailpit); ARGS replace it, e.g. `test e2e/login.spec.ts`
#   scripts/e2e/docker-e2e.sh down            remove everything this branch's stack created: its
#                                             containers, volumes and images
#   scripts/e2e/docker-e2e.sh all [ARGS...]   up + test + down (down runs even when the tests fail)
#   E2E_CONSENT_MODE=read scripts/e2e/docker-e2e.sh all e2e/mcp-consent.pw.ts  # or write
#   scripts/e2e/docker-e2e.sh info            print the project and preferred ports (no docker)
#   scripts/e2e/docker-e2e.sh list            list every branch's e2e projects, images and volumes
#   scripts/e2e/docker-e2e.sh prune PROJECT.. the same removal for the named tea-e2e-<slug> projects of
#                                             other branches (refused while one is running)
#
# One stack per checkout and branch, so two branches, or two clones on the same branch, can run at
# the same time. The script reads the branch of the working tree it lives in (a linked worktree
# included; "detached-<short commit>" on a detached HEAD) and makes a slug of it: lower case,
# [a-z0-9-], at most 32 characters, plus 8 hex digits of the checksum of the checkout's path and
# the branch name, so two branches, and two checkouts of one branch, never share a slug. The
# slug names the compose project (tea-e2e-<slug>), the images (turboea-e2e-<slug>-<svc>:local, built
# from the working tree) and the node_modules volume (tea-e2e-<slug>-nm).
# What it isolates: that project, a throwaway database seeded with the demo data (SEED_DEMO=true),
# and values from e2e.env: the repository .env is never read. It touches no container of your own
# instance (8920), the VAPT stack (8930), the test databases (5433, and 5440 to
# 5539, one per checkout), the docs
# stack (tea-docs, 18920) or another branch's e2e stack.
# Ports, bound to loopback only (the demo admin password is public), follow the same checksum:
# HTTP starts at 19000 + checksum % 500, TLS at 19500 + checksum % 500. E2E_HOST_PORT
# and E2E_TLS_PORT can change those preferences within their respective ranges.
# On first startup, try the next free port in each range. On reuse, read the actual ports
# from this project's nginx and verify both before making a health request.
# Compose prefers an exported shell variable to --env-file, so stack() runs compose under `env -u`
# for every variable the compose files interpolate (derived by grep, so a new one is covered) and
# for COMPOSE_*: an exported SMTP_*, AI_PROVIDER_URL, NVD_API_KEY, proxy-auth secret or TURBO_EA_TAG
# never reaches the "isolated" stack. Only e2e.env and the values set below are passed.
# The tests run in the official Playwright image pinned by digest (v1.63.0-noble, the
# @playwright/test version of package-lock.json; the script refuses a lockfile that moved on), with
# npm pinned to the exact version that image resolves. frontend/ is mounted; node_modules lives in
# the per-branch named volume. E2E_PW_IMAGE overrides the image (with a warning).
# The runner uses this project's nginx alias on its private Compose network. Only a
# matching project URL, port and disposable flag let local Playwright start.
# Reports land in frontend/playwright-report and frontend/test-results (git-ignored).
# Cleanup: `down` (the script's `all` mode does it itself) leaves nothing of this branch behind:
# containers, network, volumes (the npm cache one included) and the five images go. Docker's build
# cache stays, so the next `up` rebuilds from cache. `prune tea-e2e-<slug>` does the same for a
# branch whose run died before its `down`.
set -euo pipefail

export MSYS_NO_PATHCONV=1
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
HOST_REPO="$(cd "$REPO" && (pwd -W 2>/dev/null || pwd))"

# The branch of this working tree names the stack; the checksum of checkout path and branch keeps
# two clones on one branch apart and picks the default ports.
BRANCH="$(git -C "$HOST_REPO" branch --show-current 2>/dev/null || true)"
[ -n "$BRANCH" ] || BRANCH="detached-$(git -C "$HOST_REPO" rev-parse --short HEAD 2>/dev/null || echo nogit)"
BRANCH_SUM="$(printf '%s' "$HOST_REPO:$BRANCH" | cksum | cut -d' ' -f1)"
SLUG="$(printf '%s' "$BRANCH" | LC_ALL=C tr 'A-Z' 'a-z' | LC_ALL=C tr -cs 'a-z0-9' '-')"
SLUG="${SLUG#-}"
SLUG="${SLUG:0:32}"
SLUG="${SLUG%-}"
SLUG="${SLUG:-branch}-$(printf '%08x' "$BRANCH_SUM")"
PROJECT="tea-e2e-$SLUG"
ORIGIN="http://$PROJECT:8080"
IMAGE_PREFIX="turboea-e2e-$SLUG"
NM_VOLUME="$PROJECT-nm"
HOST_PORT_E2E="${E2E_HOST_PORT:-$((19000 + BRANCH_SUM % 500))}"
TLS_PORT_E2E="${E2E_TLS_PORT:-$((19500 + BRANCH_SUM % 500))}"
PW_VERSION="$(grep -A1 '"node_modules/@playwright/test"' "$REPO/frontend/package-lock.json" | sed -n 's/.*"version": "\([^"]*\)".*/\1/p')"
# mcr.microsoft.com/playwright:v1.63.0-noble. To bump: docker pull <tag>, then
# docker image inspect --format '{{index .RepoDigests 0}}' <tag>, and the npm that image resolves
# (docker run --entrypoint bash <tag> -c 'npx -y npm@11 --version').
PW_PINNED_VERSION="1.63.0"
PW_PINNED_IMAGE="mcr.microsoft.com/playwright@sha256:eff16c30e6f3f4af0a03fa4b706120d5e9b0891c344a27d64559aff5900a4a27"
NPM_PINNED="11.19.0"
PW_IMAGE="${E2E_PW_IMAGE:-$PW_PINNED_IMAGE}"
DEFAULT_SPECS=(e2e/initiative-card-page.spec.ts e2e/ppm-overview.spec.ts e2e/ppm-plan-budget.spec.ts e2e/pml-financials.spec.ts e2e/ppm-build-cost.spec.ts e2e/password-mailpit.spec.ts)

usage() { sed -n '3,/^set -euo/{/^set -euo/!p}' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-1}"; }

# Ports first: nothing below may reach a docker daemon or a port before they are accepted.
check_port() {
    local var="$1" name="$2" low="$3" value="${!1}"
    if ! [[ "$value" =~ ^1[0-9]{4}$ ]] || (( value < low || value >= low + 500 )); then
        echo "$name=$value: expected a port in $low-$((low + 499))"
        exit 1
    fi
}
check_port HOST_PORT_E2E E2E_HOST_PORT 19000
check_port TLS_PORT_E2E E2E_TLS_PORT 19500

[ $# -ge 1 ] || usage
MODE="$1"
shift

# Only an explicit, dedicated run may start the synthetic identity provider.
profile=()
runner_env=()
writes=false
if [[ -n ${E2E_CONSENT_MODE+x} ]]; then
    if [[ $MODE != all || ($# != 1 && ! ($# == 2 && ${2:-} == --repeat-each=3)) || ${1:-} != e2e/mcp-consent.pw.ts ]]; then
        echo "E2E_CONSENT_MODE requires all e2e/mcp-consent.pw.ts" >&2
        exit 2
    fi
    case "$E2E_CONSENT_MODE" in
        read) ;;
        write) writes=true ;;
        *) echo "E2E_CONSENT_MODE must be read or write" >&2; exit 2 ;;
    esac
    profile=(-f "$HOST_REPO/scripts/e2e/docker-compose.consent.yml" --profile mcp)
    runner_env=(-e E2E_CONSENT_MODE="$E2E_CONSENT_MODE"
        -v "$HOST_REPO/mcp-server/turbo_ea_mcp/consent_locales:/work/consent_locales:ro")
else
    for arg in "$@"; do
        if [[ $arg == *mcp-consent.pw.ts* ]]; then
            echo "Set E2E_CONSENT_MODE=read or write for the consent spec" >&2
            exit 2
        fi
    done
fi

show_ports() {
    echo "==> e2e stack $PROJECT (branch $BRANCH): http://localhost:$HOST_PORT_E2E, TLS port $TLS_PORT_E2E"
}
if [ "$MODE" = info ]; then show_ports; exit 0; fi

command -v docker >/dev/null || { echo "docker not found"; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker is not running"; exit 1; }
[ -n "$PW_VERSION" ] || { echo "could not read the @playwright/test version from package-lock.json"; exit 1; }
if [ -n "${E2E_PW_IMAGE:-}" ]; then
    echo "WARNING: E2E_PW_IMAGE=$E2E_PW_IMAGE overrides the digest-pinned Playwright image"
elif [ "$PW_VERSION" != "$PW_PINNED_VERSION" ]; then
    echo "package-lock.json has @playwright/test $PW_VERSION but the image is pinned for $PW_PINNED_VERSION: update PW_PINNED_VERSION, PW_PINNED_IMAGE and NPM_PINNED"
    exit 1
fi

UNSET_VARS=(COMPOSE_FILE COMPOSE_PROFILES COMPOSE_PROJECT_NAME COMPOSE_ENV_FILES)
while read -r v; do UNSET_VARS+=("$v"); done < <(
    grep -ohE '\$\{[A-Z_0-9]+' "$REPO/docker-compose.yml" "$REPO/scripts/e2e/docker-compose.e2e.yml" | tr -d '${' | sort -u)

stack() {
    local unset_args=() v
    for v in "${UNSET_VARS[@]}"; do unset_args+=(-u "$v"); done
    env "${unset_args[@]}" \
        E2E_IMAGE_PREFIX="$IMAGE_PREFIX" E2E_PROJECT="$PROJECT" \
        HOST_PORT="127.0.0.1:$HOST_PORT_E2E" TLS_HOST_PORT="127.0.0.1:$TLS_PORT_E2E" \
        ALLOWED_ORIGINS="$ORIGIN,http://localhost:$HOST_PORT_E2E" \
        TURBO_EA_PUBLIC_URL="$ORIGIN" \
        MCP_PUBLIC_URL="$ORIGIN/mcp" MCP_WRITES_ENABLED="$writes" \
        docker compose -p "$PROJECT" --env-file "$HOST_REPO/scripts/e2e/e2e.env" \
        -f "$HOST_REPO/docker-compose.yml" -f "$HOST_REPO/scripts/e2e/docker-compose.e2e.yml" "${profile[@]}" "$@"
}

# Bind without connecting to anyone else's service. Docker remains the final arbiter
# if another process takes a port between selection and publication.
free_port() {
    local py=python
    if ! command -v python >/dev/null; then py=python3; fi
    "$py" - "$1" "$2" <<'PY'
import socket
import sys

start, low = map(int, sys.argv[1:])
for offset in range(500):
    port = low + (start - low + offset) % 500
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            continue
        sys.stdout.write(str(port))
        break
else:
    sys.exit(f"No free port in {low}-{low + 499}")
PY
}

# Read only this project's mappings. A successful health response alone proves nothing.
read_bindings() {
    local http tls
    http=$(stack port nginx 8080)
    tls=$(stack port nginx 8443)
    if [[ "$http" != 127.0.0.1:* || "$tls" != 127.0.0.1:* ]]; then
        echo "Expected loopback ports for $PROJECT nginx" >&2
        exit 1
    fi
    HOST_PORT_E2E=${http#127.0.0.1:}
    TLS_PORT_E2E=${tls#127.0.0.1:}
    check_port HOST_PORT_E2E HTTP 19000
    check_port TLS_PORT_E2E TLS 19500
}

run_up() {
    local existing
    existing=$(stack ps -q nginx)
    if [ -n "$existing" ]; then read_bindings; fi
    for svc in db backend frontend nginx mcp-server; do
        echo "==> docker build --target $svc"
        docker build -q --target "$svc" -t "$IMAGE_PREFIX-$svc:local" "$HOST_REPO"
    done
    if [ -z "$existing" ]; then
        HOST_PORT_E2E=$(free_port "$HOST_PORT_E2E" 19000)
        TLS_PORT_E2E=$(free_port "$TLS_PORT_E2E" 19500)
    fi
    show_ports
    echo "==> Starting the isolated stack on 127.0.0.1:$HOST_PORT_E2E (demo data)"
    stack up -d
    local expected="$HOST_PORT_E2E:$TLS_PORT_E2E"
    read_bindings
    if [ "$expected" != "$HOST_PORT_E2E:$TLS_PORT_E2E" ]; then
        echo "Unexpected port mapping for $PROJECT" >&2
        exit 1
    fi
    echo "==> Waiting for the backend"
    for _ in $(seq 1 120); do
        curl --noproxy '*' -fsS "http://127.0.0.1:$HOST_PORT_E2E/api/health" >/dev/null 2>&1 && break
        sleep 5
    done
    curl --noproxy '*' -fsS "http://127.0.0.1:$HOST_PORT_E2E/api/health" >/dev/null || {
        echo "stack did not become healthy"; stack logs --tail 50 backend; exit 1; }
}

run_test() {
    if [ -z "$(stack ps -q nginx)" ]; then
        echo "the $PROJECT stack is not running: run scripts/e2e/docker-e2e.sh up first"
        exit 1
    fi
    read_bindings
    show_ports
    curl --noproxy '*' -fsS "http://127.0.0.1:$HOST_PORT_E2E/api/health" >/dev/null 2>&1 || {
        echo "the stack is not healthy: run scripts/e2e/docker-e2e.sh up first"; exit 1; }
    if (( ${#profile[@]} )); then
        stack exec -T nginx grep -qF 'location /mcp/ { access_log off;' /etc/nginx/conf.d/default.conf
    fi
    [ $# -ge 1 ] || set -- "${DEFAULT_SPECS[@]}"
    echo "==> playwright test $* ($PW_IMAGE, npm $NPM_PINNED)"
    if [ "${E2E_COVERAGE:-}" = 1 ]; then
        # Use the exact bundles and source maps the browser loads, at the same depth as dist/.
        mkdir -p "$REPO/frontend/.e2e-coverage"
        stack cp frontend:/usr/share/nginx/html/assets "$HOST_REPO/frontend/.e2e-coverage/"
    fi
    docker run --rm --ipc=host --network "${PROJECT}_default" \
        -v "$HOST_REPO/frontend:/work" \
        -v "$NM_VOLUME:/work/node_modules" \
        -e CI=1 "${runner_env[@]}" \
        -e NPM_PINNED="$NPM_PINNED" \
        -e E2E_BASE_URL="$ORIGIN" \
        -e E2E_HOST_PORT="$HOST_PORT_E2E" \
        -e E2E_PML_DISPOSABLE=1 \
        -e E2E_PROJECT="$PROJECT" \
        -e E2E_COVERAGE="${E2E_COVERAGE:-0}" \
        "$PW_IMAGE" bash -c '
            set -e
            cd /work
            # The lockfile is written by npm 11; npm ci only when it changed since the last run.
            stamp=$(md5sum package-lock.json | cut -d" " -f1)
            if [ "$(cat node_modules/.e2e-lock 2>/dev/null)" != "$stamp" ]; then
                npx -y "npm@$NPM_PINNED" ci --silent --no-audit --no-fund
                echo "$stamp" > node_modules/.e2e-lock
            fi
            if [ -n "${E2E_CONSENT_MODE:-}" ]; then
                curl --retry 20 --retry-delay 2 --retry-all-errors --max-time 5 -fsS "$E2E_BASE_URL/mcp/health" >/dev/null
            fi
            npx playwright test "$@"' _ "$@"
}

# Removes the npm cache volume and the five images of project $1.
rm_volume_and_images() {
    local svc
    docker volume rm "$1-nm" >/dev/null 2>&1 || true
    for svc in db backend frontend nginx mcp-server; do
        docker image rm "turboea-e2e-${1#tea-e2e-}-$svc:local" >/dev/null 2>&1 || true
    done
}

run_down() {
    stack down -v
    rm_volume_and_images "$PROJECT"
}

run_list() {
    echo "== compose projects (this branch: $PROJECT)"
    docker compose ls -a --filter name=tea-e2e
    echo "== images"
    docker image ls --filter 'reference=turboea-e2e-*'
    echo "== volumes (tea-e2e-<slug>-nm is the npm cache of project tea-e2e-<slug>)"
    docker volume ls --filter name=tea-e2e
}

# Removes what the named projects left, found by compose label and by this script's names; never
# through compose, which would read whatever compose file the current directory holds.
run_prune() {
    [ $# -ge 1 ] || { echo "prune needs the project names to remove (see list); this branch is $PROJECT"; exit 1; }
    local p ids label
    for p in "$@"; do
        [[ "$p" =~ ^tea-e2e-[a-z0-9-]+$ ]] || { echo "$p: not a tea-e2e-<slug> project"; exit 1; }
        if [ -n "$(docker ps -q --filter "label=com.docker.compose.project=$p")" ]; then
            echo "$p is running: run 'down' from its branch first"; exit 1
        fi
    done
    for p in "$@"; do
        label="label=com.docker.compose.project=$p"
        echo "==> removing $p"
        ids="$(docker ps -aq --filter "$label")"
        # shellcheck disable=SC2086
        [ -z "$ids" ] || docker rm -f $ids >/dev/null
        ids="$(docker network ls -q --filter "$label")"
        # shellcheck disable=SC2086
        [ -z "$ids" ] || docker network rm $ids >/dev/null
        ids="$(docker volume ls -q --filter "$label")"
        # shellcheck disable=SC2086
        [ -z "$ids" ] || docker volume rm $ids >/dev/null
        rm_volume_and_images "$p"
    done
}

case "$MODE" in
    up) run_up ;;
    test) run_test "$@" ;;
    down) run_down ;;
    list) run_list ;;
    prune) run_prune "$@" ;;
    all)
        trap 'run_down >/dev/null 2>&1 || true' EXIT
        run_up
        run_test "$@"
        if (( ${#profile[@]} )); then
            # Never print the log lines, even on failure.
            logs=$(stack logs --no-color nginx)
            if [[ "$logs" == *"code="* ]]; then
                echo "Consent code found in isolated proxy logs" >&2
                exit 1
            fi
        fi
        ;;
    *) usage ;;
esac
