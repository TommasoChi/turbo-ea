#!/usr/bin/env bash
# Restore a real make backup archive on a disposable Compose project.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
fixture=$(mktemp -d)
cd "$fixture"
cleanup() {
    "${compose[@]}" down -v >&2
    cd "$root"
    rm -rf -- "$fixture"
}
mkdir dev bin
# A Compose backup must work without a PostgreSQL client on the host.
printf '#!/usr/bin/env bash\necho "Unexpected host pg_dump" >&2\nexit 1\n' > bin/pg_dump
chmod +x bin/pg_dump
export PATH="$PWD/bin:$PATH"
cp "$root/Makefile" .
cp "$root/dev/compose.py" dev/
touch .env
printf 'services: {}\n' > dev/docker-compose.dev.yml
cat > docker-compose.yml <<'YAML'
services:
  db:
    image: ${BACKUP_TEST_IMAGE:-postgres:18-alpine}
    environment:
      POSTGRES_USER: backup_owner
      POSTGRES_DB: backup_source
      POSTGRES_PASSWORD: fixture-only
      POSTGRES_INITDB_ARGS: --auth-local=scram-sha-256
    healthcheck:
      test: ["CMD", "pg_isready", "-U", "backup_owner", "-d", "backup_source"]
      interval: 1s
      timeout: 2s
      retries: 45
YAML
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_ENV_FILES COMPOSE_PROFILES
project=$(python dev/compose.py project)
[[ "$project" =~ ^turboea-dev-[0-9a-f]{12}$ ]]
compose=(docker compose -p "$project" -f docker-compose.yml -f dev/docker-compose.dev.yml)
trap cleanup EXIT
"${compose[@]}" up -d --wait db
db_client=("${compose[@]}" exec -T -e PGPASSWORD=fixture-only db)
"${db_client[@]}" psql -X -v ON_ERROR_STOP=1 -U backup_owner -d backup_source \
    -c "CREATE TABLE backup_probe (value text); INSERT INTO backup_probe VALUES ('restore verified')"
make backup
archives=(backups/*.sql.gz)
[[ ${#archives[@]} == 1 && -s "${archives[0]}" ]]
"${db_client[@]}" createdb -U backup_owner restore_check
gzip -dc "${archives[0]}" | "${db_client[@]}" psql -X -v ON_ERROR_STOP=1 -U backup_owner -d restore_check >/dev/null
restored=$("${db_client[@]}" psql -XAt -U backup_owner -d restore_check -c 'SELECT value FROM backup_probe')
[[ "$restored" == 'restore verified' ]]

"${compose[@]}" stop db
if make backup; then echo 'Backup unexpectedly succeeded with PostgreSQL stopped' >&2; exit 1; fi
shopt -s dotglob
remaining=(backups/*)
[[ ${#remaining[@]} == 1 && "${remaining[0]}" == "${archives[0]}" ]]
echo 'Compose backup and restore checks passed'
