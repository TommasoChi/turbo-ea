# Test Compose

This folder contains Docker assets used only by automated or local test runs.

## Files

- `docker-compose.test.yml` — ephemeral PostgreSQL harness for backend tests

## Usage

Run the wrapper from the repository root. It sets the port required by the test Compose file.

```bash
./scripts/test.sh
```

That script starts the test database, exports the expected environment
variables, runs pytest, and tears the database back down automatically.

## Checkout isolation

For tests that need PostgreSQL, `scripts/test.sh` derives the Compose project
(`turboea-test-<id>`) and the default host port (5440–5539) from the checkout
path. Separate checkouts can run tests in parallel. Run database tests one
at a time within a checkout because they share the same project and cleanup.

Set `TEST_DB_PORT` to a preferred port within 5440–5539. The wrapper rejects
values outside that range. If the preferred port is busy, the wrapper tries
the next ports, wrapping from 5539 to 5440. It stops if none is free.

Before running Pytest, the wrapper checks that the running container belongs
to this checkout's Compose project and the `test-db` service, and that PostgreSQL
is published on `127.0.0.1` at the selected port. A mismatch stops the run.
The `--unit` option skips the database and port selection entirely.
