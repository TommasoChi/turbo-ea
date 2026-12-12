# Test Compose

This folder contains Docker assets used only by automated or local test runs.

## Files

- `docker-compose.test.yml` — ephemeral PostgreSQL harness for backend tests

## Usage

Most developers should use the wrapper script instead of invoking this compose
file directly:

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

If two checkouts select the same port or another service uses it, set
`TEST_DB_PORT` to an unused host port for one run. This changes only the port.
The `--unit` option skips the database entirely.
