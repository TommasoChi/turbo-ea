---
title: Run PostgreSQL 16 under the postgres home for cloud tests without Docker
author: Tom
date: 2026-12-05
branch: doc/agent-model-references
id: l-33eecaa1
scope: repo
status: active
replaces: l-65b84911
src: agent
touches:
  - scripts/test.sh
  - backend/tests/conftest.py
---

## Decided
For database-backed backend tests in a cloud session without a Docker daemon, use a throwaway local PostgreSQL cluster.
- Run the Postgres 16 that is installed on the machine. Create its data directory under the postgres user's home, start it on port 5433, and create the `turboea` role and the `turboea_test` database by hand.

## Tried and ruled out
- `initdb` in the session scratchpad: the postgres user cannot traverse the scratchpad's parent directories, so it fails with "Permission denied".

## Watch out
- `pkill -f "<pattern>"` or `pgrep -f` in the same Bash call also matches the shell running it, and kills that call (exit 144). Find the PIDs with `ps -eo pid,args | grep "[u]vicorn"` and kill those.
- The demo seed creates users first, so a newly registered account is a `member`, not the first-user admin. On a throwaway database, promote it with SQL.

For frontend dependencies, follow the [npm 11 learning](2026-11-13-frontend-dependencies-install-only-with-npm-claude.md).

In the code:
- Database: `D=/var/lib/postgresql/turbo-test; mkdir -p $D && chown postgres $D; su postgres -c "/usr/lib/postgresql/16/bin/initdb -D $D/data -U postgres && /usr/lib/postgresql/16/bin/pg_ctl -D $D/data -o '-p 5433 -k /tmp' -l $D/log start"`.
- Role and database: `CREATE ROLE turboea LOGIN SUPERUSER PASSWORD 'turboea'; CREATE DATABASE turboea_test OWNER turboea;`.
- Run tests with `POSTGRES_HOST=localhost POSTGRES_PORT=5433 POSTGRES_USER=turboea POSTGRES_PASSWORD=turboea TEST_POSTGRES_DB=turboea_test TEST_DB_REQUIRED=1 python -m pytest …`.
- Backend dependencies: `cd backend && pip install -e ".[dev]"`.
