#!/usr/bin/env bash
# Back up PostgreSQL to a compressed plain SQL dump.
#
# Usage:
#   make backup                               # This checkout's development db
#   ./scripts/backup-db.sh --compose -o /path/to/dir
#   ./scripts/backup-db.sh                    # External PostgreSQL, host pg_dump and .env
#
# Restore into an empty database, for example:
#   gzip -dc backup.sql.gz | psql -X -v ON_ERROR_STOP=1 -h RECOVERY_HOST -U USER -d EMPTY_DB
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

OUTPUT_DIR="${PROJECT_ROOT}/backups"
compose=false

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --compose) compose=true; shift ;;
        -o|--output) OUTPUT_DIR="$2"; shift 2 ;;
        *) echo "Unknown option: $1"; exit 1 ;;
    esac
done

if "$compose"; then
    exec python "$PROJECT_ROOT/dev/compose.py" backup --output "$OUTPUT_DIR"
fi

dump_database() {
    if [[ -f "$PROJECT_ROOT/.env" ]]; then
        set -a
        # shellcheck source=/dev/null
        source "$PROJECT_ROOT/.env"
        set +a
    fi
    PGPASSWORD="${POSTGRES_PASSWORD:-turboea}" pg_dump --no-owner --no-acl \
        -h "${POSTGRES_HOST:-localhost}" -p "${POSTGRES_PORT:-5432}" \
        -U "${POSTGRES_USER:-turboea}" -d "${POSTGRES_DB:-turboea}"
}

umask 077
mkdir -p "$OUTPUT_DIR"
partial=$(mktemp "$OUTPUT_DIR/.turboea_$(date +%Y%m%d_%H%M%S)_XXXXXXXX")
trap 'rm -f -- "$partial"' EXIT
archive="$OUTPUT_DIR/${partial##*/.}.sql.gz"
dump_database | gzip -c > "$partial"
mv -- "$partial" "$archive"
echo "Backup complete: $archive"
