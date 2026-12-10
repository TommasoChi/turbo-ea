# Browser e2e in an isolated stack

`docker-e2e.sh` runs the Playwright suite (`frontend/e2e/`) against a Turbo EA stack built from the
working tree, in a compose project of its own for each checkout and branch, with a throwaway database
seeded with the demo data. Two branches (two worktrees, two sessions), or two clones on the same
branch, can run it at the same time. It
exists for specs that write data (the Initiative pages, `pml-financials`), which must never run
against your own instance. The CI job (`Frontend E2E`) does not use it: CI runs the read-mostly
suite against `vite preview` and a backend on `:8000` (`make e2e`).

## Run it

```bash
scripts/e2e/docker-e2e.sh up                       # build the five images, start the stack (about 5 to 10 minutes cold)
scripts/e2e/docker-e2e.sh test                     # the PPM set: initiative-card-page, ppm-overview, ppm-plan-budget, pml-financials
scripts/e2e/docker-e2e.sh test e2e/login.spec.ts   # any other args replace the default set
scripts/e2e/docker-e2e.sh down                     # remove this branch's containers, volumes and images
scripts/e2e/docker-e2e.sh all                      # up + test + down (down runs even if the tests fail)
scripts/e2e/docker-e2e.sh info                     # print this branch's project name, URL and ports (no docker)
scripts/e2e/docker-e2e.sh list                     # every branch's e2e projects, images and volumes
scripts/e2e/docker-e2e.sh prune tea-e2e-<slug>     # the same removal for another branch whose run died before `down`
make e2e-stack                                     # the same as `all`; ARGS="e2e/x.spec.ts" picks specs
```

After a change to the frontend or backend, run `up` again (the images rebuild from the tree and the
changed containers are recreated), then `test`. The report is `frontend/playwright-report/`, traces and
screenshots of failures are in `frontend/test-results/` (both git-ignored).

## One stack per branch

The script reads the branch of the working tree it lives in (a linked worktree included) and prints
the result on its first line, for example:

```text
==> e2e stack tea-e2e-feat-survey-cost-items-0a1b2c3d (branch feat/survey-cost-items): http://localhost:19123, TLS port 19623
```

- **Slug**: the branch name in lower case with every character outside `[a-z0-9]` turned into `-`,
  cut at 32 characters, then 8 hex digits of the checksum (`cksum`) of the checkout's path and the
  branch name. So `feat/x` and `feat-x` stay apart, and so do two clones of the repository on the
  same branch. A detached HEAD is named `detached-<short commit>`.
- **Ports**: HTTP is `19000 + checksum % 500` (19000 to 19499) and TLS is HTTP + 500 (19500 to
  19999), from the same checksum. The same branch in the same checkout always gets the same ports. `E2E_HOST_PORT` / `E2E_TLS_PORT` force them.
- **A port already taken**: two checksums can land on the same port (500 slots), and another
  program may hold it. `up` then stops and asks for `E2E_HOST_PORT` (or `E2E_TLS_PORT`); it never
  picks another port by itself. Pass the same variable to `test` and `down`.
- **Disk**: a stack is five images (about 1.8 GB) and an npm cache volume. `down`, and so the end
  of `all`, removes all of it with the containers and the database volume, so a finished test
  leaves nothing behind; only Docker's build cache stays, which is what keeps the next `up` from
  starting cold (`docker builder prune` clears it). The price is a fresh `npm ci` on the next
  run. A run that was killed before its `down` leaves its stack: `list` shows every branch's, and
  `prune tea-e2e-<slug>` removes the projects you name and refuses one that is running. A branch
  still building its images has no container yet, so it is not refused: never prune a branch
  whose `up` is in progress.

## What it isolates

| What | Value |
|------|-------|
| Compose project | `tea-e2e-<slug>`, one per branch (`docker compose -p` with that name only) |
| Images | `turboea-e2e-<slug>-{db,backend,frontend,nginx,mcp-server}:local`, built with `docker build --target` |
| Ports | loopback only, computed from the checkout path and branch name: HTTP 19000 to 19499, TLS 19500 to 19999; `E2E_HOST_PORT` / `E2E_TLS_PORT` override, validated (below) |
| Secrets, `SEED_DEMO=true` | `e2e.env`, passed with `--env-file`; the repository `.env` is never read |
| Allowed origins, public and MCP URLs | derived from `E2E_HOST_PORT` by the script, so a port override stays consistent |
| Environment | compose runs under `env -u` for every variable the compose files interpolate (derived by grep) and `COMPOSE_*`, so an exported `SMTP_*`, `AI_PROVIDER_URL`, `NVD_API_KEY`, `TURBO_EA_PROXY_AUTH_*` or `TURBO_EA_TAG` never reaches the stack: compose prefers an exported variable to `--env-file` |
| Test runner | `mcr.microsoft.com/playwright:v1.63.0-noble` pinned by digest (`PW_PINNED_IMAGE`), npm pinned to `11.19.0` (`NPM_PINNED`), `frontend/` mounted, `node_modules` in the volume `tea-e2e-<slug>-nm` |

## Guards

- **Ports**: `E2E_HOST_PORT` and `E2E_TLS_PORT` must be 1 to 5 digits, from 1024 to 65535, differ from
  each other and not be one of `8920 8930 5433 9443 9444 18920 18443 8000 8001 4173 5173`. They are
  normalised to decimal first (`08920` is 8920, which docker would publish) and the normalised value
  is used everywhere. The script exits before any docker or curl call. `up` refuses a port that
  something other than this branch's stack listens on. `test` also requires this branch's nginx
  container to publish exactly `127.0.0.1:<port>`; a port that merely answers `/api/health` is
  refused.
- **Specs** (`isDisposableTarget`, `frontend/scripts/disposable-target.ts`, called by
  `requireDisposableStack()`): an allowlist. A set `E2E_BASE_URL` is accepted only on a loopback host
  (`localhost`, `127.0.0.1`, `host.docker.internal`) and on the stack's own
  port, `E2E_HOST_PORT` (no default: unset, the URL is refused; it must be a valid, non-reserved
  port, and the script passes it into the Playwright container), and only with `E2E_PML_DISPOSABLE=1`. Any other port, and a URL
  with no explicit port (80/443), is refused even with the flag. With `E2E_BASE_URL` unset the suite
  runs only when `CI` is exactly `true` or `1` (the CI job: `vite preview` and a throwaway seeded
  database) or with the flag; `CI=false`, `CI=0` and an empty `CI` do not count.
  `pml-financials.spec.ts` uses the same guard.
- **Pins**: bumping `@playwright/test` makes the script stop until `PW_PINNED_VERSION`,
  `PW_PINNED_IMAGE` (`docker image inspect --format '{{index .RepoDigests 0}}' <tag>` after a pull)
  and `NPM_PINNED` (`npx -y npm@11 --version` inside the image) are updated. `E2E_PW_IMAGE` still
  overrides the image and prints a warning.

It does not touch your instance (`turbo-ea-aruba-*`, `:8920`), the VAPT stack (`:8930`), the test
databases (`:5433`, and `:5440` to `:5539`, one per checkout), the docs stack (`tea-docs`, `:18920`) or another branch's e2e stack. The demo admin is `admin@turboea.demo`
(public password), which is why the ports are bound to loopback.

## Add a spec

1. Put `<name>.spec.ts` in `frontend/e2e/`; import `test` and `expect` from `./fixtures` (the coverage
   `page` fixture and the `demo` lookups live there), labels through `t("ns:key")` from `./i18n`.
2. Create what the test needs through the API with `Scratch` (`ppm-support.ts`: an Initiative with
   budgets, costs, reports and risks, a Provider card, a throwaway user) and `dispose()` it in a
   `finally` or `afterAll`. A test that writes calls `requireDisposableStack()` first.
3. Every wait is a web-first assertion or `expect.poll`, never a sleep; scope row assertions to their
   own table or region. Run it alone: `scripts/e2e/docker-e2e.sh test e2e/<name>.spec.ts`.
4. To run it by default, add it to `DEFAULT_SPECS` in `docker-e2e.sh`.

The Initiative pages feature owes at least 10 tests per page: `initiative-card-page.spec.ts` (the card
page), `ppm-overview.spec.ts` (the PPM Overview), `ppm-plan-budget.spec.ts` (the Plan Budget table).
Keep each at 10 or more when you change that page.

## Troubleshooting

- **`the stack is not up`**: run `up` first; `test` needs this branch's nginx container publishing the port (`info` prints both), and `/api/health` answering.
- **A first test times out on a cold start**: the specs warm the page in `beforeAll` (`warmUp`); a
  cold first load took 25 s against 5 to 10 s afterwards.
- **A donut's centre total or legend cannot be read from the DOM**: ECharts draws it in a canvas.
  `installChartTextProbe` records every string the canvas draws; read it with `lastNumberDrawn` and
  click a legend entry with `clickChartText`.
- **`npm ci` fails with "not in sync"**: the lockfile is written by npm 11, which the script
  installs with `npx npm@11`; remove the volume (`docker volume rm tea-e2e-<slug>-nm`) to force a clean install.
- **`127.0.0.1:<port> is already in use`**: another branch's stack or another program holds the
  computed port. Run with `E2E_HOST_PORT=<free port>` (and the same value for `test` and `down`).
- **Leftovers**: after `down`, `list` shows no project, image or volume for this branch. Before stacks were per branch the
  names were fixed (project `tea-e2e`, images `turboea-e2e-<svc>:local`, volume `tea-e2e-nm`, port
  18930): once no branch runs the old script, remove them with `docker compose -p tea-e2e down -v`,
  `docker volume rm tea-e2e-nm` and `docker image rm` of the five images.
