# Browser e2e in an isolated stack

`docker-e2e.sh` runs the Playwright suite (`frontend/e2e/`) against a Turbo EA stack built from the
working tree, in a compose project of its own for each checkout and branch, with a throwaway database
seeded with the demo data. Two branches (two worktrees, two sessions), or two clones on the same
branch, can run it at the same time. All local browser runs use that stack.
Only GitHub Actions uses Vite preview with a seeded backend on `:8000`.

## Run it

```bash
scripts/e2e/docker-e2e.sh up                       # build the five images, start the stack (about 5 to 10 minutes cold)
scripts/e2e/docker-e2e.sh test                     # the PPM set: initiative-card-page, ppm-overview, ppm-plan-budget, pml-financials, ppm-build-cost
scripts/e2e/docker-e2e.sh test e2e/login.spec.ts   # any other args replace the default set
scripts/e2e/docker-e2e.sh down                     # remove this branch's containers, volumes and images
scripts/e2e/docker-e2e.sh all                      # up + test + down (down runs even if the tests fail)
scripts/e2e/docker-e2e.sh info                     # print the project and preferred ports without contacting Docker
scripts/e2e/docker-e2e.sh list                     # every branch's e2e projects, images and volumes
scripts/e2e/docker-e2e.sh prune tea-e2e-<slug>     # the same removal for another branch whose run died before `down`
make e2e                                           # all specs in the isolated stack, or pass ARGS="e2e/login.spec.ts"
make e2e-coverage                                  # same, with V8 coverage from the stack's frontend build
make e2e-stack                                     # the same as `all`; ARGS="e2e/x.spec.ts" picks specs
```

After a change to the frontend or backend, run `up` again (the images rebuild from the tree and the
changed containers are recreated), then `test`. The report is `frontend/playwright-report/`, traces and
screenshots of failures are in `frontend/test-results/` (both git-ignored).

## Password emails

Run the invitation and password reset flow on its own from the worktree:

```bash
bash scripts/e2e/docker-e2e.sh all e2e/password-mailpit.spec.ts
```

CI runs this test with the browser suite. The local default runs only the five PPM specs. Compose starts a Mailpit container on the private network
of this checkout and branch. The backend sends to `mailpit:1025`. Playwright reads the messages
for its unique synthetic recipient from `http://mailpit:8025` on that same network. Neither port
is published on the host. No shared inbox, manual network connection or local SMTP configuration
is needed. The GitHub Actions browser job starts a separate Mailpit service on runner loopback.

The test follows the actual email links in Chromium, checks the first session and the password
reset, rejects both used links and the old password, and verifies the new login. It removes its
test user and restores the application URL. The mailbox lasts until Compose removes its container.
When upgrading Mailpit, update the image digest here in `docker-compose.e2e.yml` and in the
`frontend-e2e` job in `.github/workflows/ci.yml` together.

## One stack per branch

The script reads the branch of the working tree it lives in (a linked worktree included) and prints
the selected ports before starting the stack. For example,

```text
==> e2e stack tea-e2e-feat-survey-cost-items-0a1b2c3d (branch feat/survey-cost-items): http://localhost:XXXXX, TLS port YYYYY
```

- **Slug**: the branch name in lower case with every character outside `[a-z0-9]` turned into `-`,
  cut at 32 characters, then 8 hex digits of the checksum (`cksum`) of the checkout's path and the
  branch name. So `feat/x` and `feat-x` stay apart, and so do two clones of the repository on the
  same branch. A detached HEAD is named `detached-<short commit>`.
- **Ports**: `XXXXX` is the HTTP port assigned by the script (19000–19499). `YYYYY` is the
  TLS port (19500–19999). The checkout and branch select the starting point in each range.
  `E2E_HOST_PORT` and `E2E_TLS_PORT` can select a different starting point within their ranges.
  `info` shows preferences only. On a new stack, `up` uses Python 3 to find available ports by binding on loopback.
  Use the URL printed by `up`. Later runs discover both bindings from this project's nginx.
  `down` selects the project by name. No port needs to be copied into a test command.
- **Disk**: a stack uses five local images, the pinned Mailpit image and an npm cache volume.
  `down` and `all` remove this project's containers, volumes and local image tags. The Mailpit
  image stays cached for other worktrees. Docker also keeps its build cache (`docker builder prune` clears it). The price is a fresh `npm ci` on the next
  run. A run that was killed before its `down` leaves its stack: `list` shows every branch's, and
  `prune tea-e2e-<slug>` removes the projects you name and refuses one that is running. A branch
  still building its images has no container yet, so it is not refused: never prune a branch
  whose `up` is in progress.

## What it isolates

| What | Value |
|------|-------|
| Compose project | `tea-e2e-<slug>`, one per branch (`docker compose -p` with that name only) |
| Images | `turboea-e2e-<slug>-{db,backend,frontend,nginx,mcp-server}:local`, built with `docker build --target` |
| Ports | loopback only, computed from the checkout path and branch name: HTTP 19000 to 19499, TLS 19500 to 19999; `E2E_HOST_PORT` / `E2E_TLS_PORT` set preferences inside those ranges |
| Secrets, `SEED_DEMO=true` | `e2e.env`, passed with `--env-file`; the repository `.env` is never read |
| Allowed origins, public and MCP URLs | derived from the project DNS alias and the selected local HTTP port |
| Environment | compose runs under `env -u` for every variable the compose files interpolate (derived by grep) and `COMPOSE_*`, so an exported `SMTP_*`, `AI_PROVIDER_URL`, `NVD_API_KEY`, `TURBO_EA_PROXY_AUTH_*` or `TURBO_EA_TAG` never reaches the stack: compose prefers an exported variable to `--env-file` |
| Test runner | `mcr.microsoft.com/playwright:v1.63.0-noble` pinned by digest (`PW_PINNED_IMAGE`), npm pinned to `11.19.0` (`NPM_PINNED`), `frontend/` mounted, `node_modules` in the volume `tea-e2e-<slug>-nm` |

## Guards

- **Ports**: the script rejects preferences outside the two ranges before contacting Docker.
  Before health checks or tests, it verifies the loopback bindings of this project's nginx.
- **Playwright**: the runner joins the project's Docker network and reaches nginx through
  `http://<project>:8080`. The script supplies the project name, URL and actual HTTP port.
  Playwright rejects a missing or inconsistent target before login. Never set `E2E_BASE_URL`
  yourself. Only the GitHub Actions job uses Vite preview without stack settings.
- **Pins**: bumping `@playwright/test` makes the script stop until `PW_PINNED_VERSION`,
  `PW_PINNED_IMAGE` (`docker image inspect --format '{{index .RepoDigests 0}}' <tag>` after a pull)
  and `NPM_PINNED` (`npx -y npm@11 --version` inside the image) are updated. `E2E_PW_IMAGE` still
  overrides the image and prints a warning.

It does not touch the owner's local instance (`:8920`), the VAPT stack (`:8930`), the test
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

- **`the stack is not up`**: run `up` first; `test` needs this branch's nginx container publishing the port (`up` prints the actual ports), and `/api/health` answering.
- **A first test times out on a cold start**: the specs warm the page in `beforeAll` (`warmUp`); a
  cold first load took 25 s against 5 to 10 s afterwards.
- **A donut's centre total or legend cannot be read from the DOM**: ECharts draws it in a canvas.
  `installChartTextProbe` records every string the canvas draws; read it with `lastNumberDrawn` and
  click a legend entry with `clickChartText`.
- **`npm ci` fails with "not in sync"**: the lockfile is written by npm 11, which the script
  installs with `npx npm@11`; remove the volume (`docker volume rm tea-e2e-<slug>-nm`) to force a clean install.
- **Port range exhausted**: wait for a free port in the indicated range. Do not stop other stacks.
  computed port. Run with `E2E_HOST_PORT=<free port>` (and the same value for `test` and `down`).
- **Leftovers**: after `down`, `list` shows no project, image or volume for this branch. Before stacks were per branch the
  names were fixed (project `tea-e2e`, images `turboea-e2e-<svc>:local`, volume `tea-e2e-nm`, port
  18930): once no branch runs the old script, remove them with `docker compose -p tea-e2e down -v`,
  `docker volume rm tea-e2e-nm` and `docker image rm` of the five images.
