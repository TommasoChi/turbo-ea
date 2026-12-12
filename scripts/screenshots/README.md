# Screenshot Capture Automation

Automated screenshot capture for Turbo EA documentation and marketing site using [Playwright](https://playwright.dev/).

> Looking for the browser **tests**? Those live in `frontend/e2e/` (the `Frontend E2E`
> CI job) and share this script's idioms — the API login, the demo-data lookups and the
> DrawIO ready selector. `scripts/e2e/install-drawio.sh` fetches the DrawIO build the
> image ships so the suite can run against `vite preview` without Docker.

## Capture on the isolated demo stack

Use Bash or Git Bash from the repository root with Docker running. The wrapper builds
the current checkout, starts the `tea-docs` project with demo data, runs Playwright
on its Docker network and removes the stack and its volumes on exit. Run one
capture at a time across checkouts. Each run starts with a fresh demo database.

The browser uses only `http://tea-docs-nginx:8080` for Turbo EA. The wrapper
supplies the origin and clears inherited Compose and database settings.
A direct capture without the runner environment fails before browser launch.
Custom URLs are refused. Never use an existing installation for screenshots.

### Screenshot 27 needs an AI provider

`27_ai_suggest_panel` clicks the sparkle button on a card, which the app only
renders once `GET /ai/status` reports **both** `enabled` and `configured` —
i.e. the workspace has an AI provider URL *and* a model set. Without one the
click is a silent `WARNING` and the capture falls through to plain card
detail, which is how that file once shipped byte-identical to
`04_card_detail.png`. Configure a provider only on the disposable demo stack,
and check the captured file actually differs from `04`. The entry
waits up to two minutes for the answer, so a small local model on CPU
(e.g. Ollama with `gemma3:1b`) is enough.

### The diagram shots need DrawIO

`99_diagram_editor`, `99a_diagram_sync_drawer` and `99b_diagram_viewer_legend`
open the DrawIO editor, which the app loads same-origin from `/drawio/`. The
demo stack serves it. Screenshot `99b` saves a colour view on the demo diagram
to display its legend. The change lasts only for that capture run.

## Usage

```bash
# All documentation screenshots in all ten languages
./scripts/docs/docker-docs.sh capture

# English only, selected IDs
./scripts/docs/docker-docs.sh capture --locale en --only 01,03,10

# Diagram legend
./scripts/docs/docker-docs.sh capture --locale en --only 99b

# Marketing only, or both sets
./scripts/docs/docker-docs.sh capture --marketing
./scripts/docs/docker-docs.sh capture --all
```

The `npm run capture` shortcuts in `scripts/screenshots/` use the same wrapper.
To list planned screenshots without starting Docker or a browser, run the
following from the repository root.

```bash
cd scripts/screenshots
npm ci
npx tsx capture.ts --dry-run --only 01
```

## Output Locations

| Mode | Output Directory | Naming |
|------|------------------|--------|
| Docs | `docs/assets/img/{locale}/` | `NN_description.png` (locale-specific names) |
| Marketing | `marketing-site/assets/screenshots/` | `kebab-case.png` |

## Adding a New Screenshot

1. Add an entry to `pages.ts` in either `DOC_PAGES` or `MARKETING_PAGES`
2. Provide `route`, `waitFor` selector, optional `actions`, and per-locale `filenames`
3. Run `./scripts/docs/docker-docs.sh capture --only <id>` to test it
4. Reference the image from the matching doc page in all 10 locale files

Routes can carry ids looked up in the demo data at run time:
`{{cardId:<key>}}` (`CARD_LOOKUPS`), `{{draftId:<key>}}` (a draft flow version
of that process), `{{diagramId:<key>}}` (`DIAGRAM_LOOKUPS`, by exact name) and
`{{riskId:<key>}}` (`RISK_LOOKUPS`, by reference). Besides `click`, `scroll`,
`hover`, `type` and `wait`, an action can be `waitFor` — wait for a selector,
with its own timeout, for state that takes an unpredictable time to appear —
and a `scroll` can take `align: "start"` to put its target just under the app
bar instead of wherever the browser centres it.

## How It Works

1. Launches headless Chromium via Playwright
2. Logs in via `POST /api/v1/auth/login`, which sets the httpOnly auth cookie on the browser context
3. Resolves card UUIDs from demo data (e.g., "SAP S/4HANA" → UUID)
4. For each locale: switches the user locale — via `PATCH /users/{id}` *and* the
   `turboea-locale` localStorage key the SPA's detector actually reads (see
   `detection.lookupLocalStorage` in `frontend/src/i18n/index.ts`; writing
   i18next's default `i18nextLng` is inert, and getting this wrong makes the
   login page — the one screen with no signed-in user — render in English for
   every locale) — then navigates through each page definition
5. Waits for selectors, executes actions (scroll, click, hover), then captures the screenshot
6. Saves to the appropriate output directory with the correct locale-specific filename
