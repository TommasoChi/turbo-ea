# Automations in core, PR 4 (webhooks and workspace transfer) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task, with the project's named agents (`backend-dev`, `frontend-dev`, `e2e-tester`, `docs-keeper`). Subagents never commit: the calling session commits after each task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A rule can call another system over HTTPS, and rules move between Turbo EA instances through workspace transfer, always arriving paused.

**Architecture:** `automations/webhook.py` is the one place that calls out: it resolves the host, refuses non-public addresses, connects to the address it checked and reads only the status. The action builds a redacted body, signs it if asked and calls the helper with no database session open. Allowed hosts and named secrets are key-scoped, instance-local settings. Rules join workspace transfer as one `EntitySection` whose rewrite translates card, tag and user ids; `enabled` is never carried.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, httpx, pytest; React 19, MUI 6, Vitest, Playwright; MkDocs. No new dependency, no migration.

**Status:** draft. Reviewed by a fresh `spec-plan-reviewer` on 23 December 2026, findings applied. It needs the owner's answers to "Open points for the owner"; it is written on the recommended answers.

**Spec:** `docs/superpowers/specs/2026-12-18-automations-core-design.md`: PR 4 in "PR split", "Webhooks", "Workspace transfer", "Settings", "Read scope". Lifecycle from relations is PR 5.

## Global Constraints

- The "Global Constraints" of the PR 1 to PR 3 plans still hold, except their lists of offered actions and their version lines: no reference to the extension anywhere, ORM only, no session held across slow work, the `gateway.py` / `repository.py` boundaries, origin `automation`, problems and results are codes, English strings only.
- This PR releases `webhook`. `inherit_lifecycle` and the trigger `maintain` stay `not_available`.
- **Owner decision O2 (23 December 2026):** a webhook call that fails, or whose host is not allowed, on a card event is **not** retried. The card stays handled for that episode, the failure is a failed action in the rule's run history, and the manual says so. No retry queue, no new table. O2 was taken for **card events only**; what a scan does (schedule, nightly check, Run now) is open points 4 and 5.
- **How O2 fits the spec's anti-goal** ("a failed action must never leave a card 'handled' when the action did not happen"): it is the owner's exception to it, for this one action. It is never silent: the run is failed, the rule is under **Needs attention**, and **Let it act again** repeats the call. Task 1 writes the exception into the spec.
- **Owner decision (22 December 2026):** a rule with `send_survey` needs `surveys.manage` besides `automations.manage`. A transferred rule does not get round it: it arrives paused and is switched on through `rule_service.set_enabled` and its existing checks.
- Rules arrive **paused** from a transfer. Every `automations.*` setting, allowed hosts and secrets included, stays on the instance.
- Webhook, from the spec: `https` only, no credentials in the URL, no redirects, 10-second timeout, body at most 200,000 bytes, HMAC-SHA256 in `X-Signature-256`, an empty host list means webhooks are off, a missing named secret fails the action and never sends unsigned.
- `.claude/**`, `CLAUDE.md` and `AGENTS.md` change only after the owner's yes, one file at a time. No line proposed for a rule file may state an exception to "`gateway.py` is the only path" or "`repository.py` is the only module that touches the Automations tables".
- No MCP tool for Automations. `SDK_VERSION` and `UI_SDK_VERSION` are not touched.
- Never lower a guard: no skip, no `no cover`. Where the ratchet asks for `guard-change-approved`, tell the owner; only he applies it.
- No test contacts the network beyond loopback. Browser specs never log in and never call a public host.
- No webhook address, secret or body in a log line, an audit entry, a run summary or an error.
- Version: the next minor over `/VERSION` at implementation time (2.252.1 today, so 2.253.0), with its `CHANGELOG.md` heading.

## Review Focus

1. **The server is made to call an internal address**: a name that resolves to a private address, changes its answer between check and connection, or answers with a redirect. The call must be refused or reach only the checked address. Pinned by `test_every_non_public_address_is_refused`, `test_the_call_goes_to_the_checked_address`, `test_a_redirect_is_a_failure_and_is_not_followed` (Task 3).
2. **A secret or a token in the address leaks** through logs, the audit log, a run summary, an API answer or a transfer file. Pinned by `test_nothing_about_the_address_is_logged` (Task 3), `test_a_secret_never_leaves` (Task 2), `test_a_viewer_never_sees_the_full_address` (Task 4), `test_settings_and_secrets_never_travel` (Task 6).
3. **The body names a cost value, or a card other than the rule's own.** Pinned by `test_the_body_carries_no_cost_and_names_no_other_card` (Task 4).
4. **A dead host blocks every rule or uses up a whole scan's cards, or a connection is held during the call.** Pinned by `test_three_failures_in_a_row_pause_the_host` (Task 3), `test_a_scan_stops_at_a_paused_host` and `test_no_session_is_open_during_the_call` (Task 4).
5. **A transferred rule arrives on, points at ids of the source, or breaks the Rules page.** Pinned by `test_an_edited_bundle_cannot_switch_a_rule_on`, `test_a_rule_follows_its_cards_tags_and_people`, `test_a_malformed_rule_is_refused_and_the_list_still_loads` (Task 6), `test_a_rule_naming_nobody_cannot_be_switched_on` (Task 5).

## File Structure

| File | Responsibility |
|---|---|
| `backend/app/services/automations/webhook_url.py` (new) | `normalise_host` and `host_of`: is this a usable host, a usable address (pure, standard library only, so `model.py` stays free of the database) |
| `backend/app/services/automations/webhook.py` (new) | Resolve, check the addresses, connect, sign, pause a dead host. Knows no card, rule or database |
| `backend/app/services/automations/webhook_body.py` (new) | The body of a call (pure) |
| `backend/app/services/automations/webhook_secrets.py` (new) | Named secrets: names, set, delete, read |
| `backend/app/services/automations/rule_transfer.py` (new) | Whether an incoming rule may be stored |
| `backend/app/services/automations/{settings,model,actions,engine,gateway,rule_service,templates}.py` | Extended |
| `backend/app/schemas/automations.py`, `backend/app/api/v1/automations.py` | Hosts in the settings, three secret routes, the masked address |
| `backend/app/services/workspace_io/{sections,remap,secrets}.py` | The `AutomationRules` section, its rewrite, two local keys |
| `frontend/src/features/automations/WebhookForm.tsx` (new) | The action's form |
| `frontend/src/features/automations/WebhookSettings.tsx` (new) | `WebhookHosts` and `WebhookSecrets` on the Settings tab |

**Order.** Backend 2 → 3 → 4 → 5 → 6, frontend 7 → 8. The frontend lane may start after Task 4. `actionCodes.test.ts` reads backend files as text and `TemplatesPage.test.tsx` their templates: both are a gate only at the end of Task 8.

---

### Task 1: The spec records where it stands

**Agent:** calling session. No runtime effect, no test.

**Files:** modify `docs/superpowers/specs/2026-12-18-automations-core-design.md`.

- [ ] **Step 1:** the "Shipped" line gains `; PR 3 of 5, [TommasoChi/turbo-ea#207](https://github.com/TommasoChi/turbo-ea/pull/207)`.
- [ ] **Step 2:** under "Webhooks", add O2 with its date, one sentence beside the anti-goal it is an exception to, and the owner's answers to the open points below. If an answer differs from the recommendation, change the task that builds it before starting.
- [ ] **Step 3:** commit `Record the webhook decisions in the Automations spec`.

### Task 2: Allowed hosts and signing secrets

**Agent:** backend-dev. **Rules:** `settings-and-seed.md`, `api-contracts.md`, `db-sessions-events-audit.md`, `workspace-transfer.md` (item 5).

**Files:** create `automations/webhook_url.py`, `automations/webhook_secrets.py`, `tests/services/automations/test_webhook_url.py`, `test_webhook_secrets.py`; modify `automations/settings.py`, `automations/model.py` (problem codes), `schemas/automations.py`, `api/v1/automations.py`, `workspace_io/secrets.py`, `main.py` (the 422 handler); tests `automations/test_settings.py`, `tests/api/test_automations.py`, `tests/services/test_workspace_io_unit.py`; regenerate `docs/api/openapi.json`.

**Interfaces — Produces:**
- `AutomationSettings.webhook_allow_hosts: tuple[str, ...] = ()`; `NAMES` gains `webhook_allow_hosts`; stored as a list under `automations.webhook_allow_hosts`.
- `settings.MAX_WEBHOOK_HOSTS = 50`; `webhook_url.normalise_host(raw: str) -> str | None`: trimmed, lower case, one trailing dot removed; `None` unless it is an ASCII host name (labels of 1 to 63 of `[a-z0-9-]`, not starting or ending with `-`, at most 253 characters) and not an IP address. No scheme, port, path or wildcard.
- `webhook_secrets.KEY = "automations.webhook_secrets"`: `{name: encrypt_value(value)}`. Secrets are deliberately not a field of `AutomationSettings`, so no settings payload can carry them.
- `webhook_secrets.names(db: AsyncSession) -> list[str]` (sorted); `put(db, name: str, value: str) -> bool` (true when new); `delete(db, name: str) -> bool` (false when unknown); `read(name: str) -> str | None` in its own short session. `read` returns `None` for an unknown name and for a value that no longer decrypts (`decrypt_value` returns `""` then).
- `put` and `delete` lock the `app_settings` row (`with_for_update`, as `ppm_timeline.py` does) before reading the map: `general_settings.set_keys` replaces a top-level key whole, so two unlocked writers would lose a secret. They flush and never commit.
- Limits: name `^[a-z0-9][a-z0-9_-]{0,49}$`, value 16 to 500 characters, 20 secrets.
- Schemas: `SettingsOut.webhook_allow_hosts: list[str]`; `SettingsIn.webhook_allow_hosts: list[Annotated[str, StringConstraints(max_length=1000)]] | None` (null keeps the stored list, `max_length=200` items); `WebhookSecretIn.value: SecretStr`; `WebhookSecretsOut.names: list[str]`.
- Problem codes: `webhook_host_invalid` at `webhook_allow_hosts[i]`, `webhook_too_many_hosts` (`{"max"}`) at `webhook_allow_hosts`, `webhook_secret_invalid` (`{"min", "max"}`) at `value`, `webhook_too_many_secrets` (`{"max"}`) at `name`. The service words them; the schema holds only wide bounds, because a bound in the schema answers first with raw English.
- `settings.clean_hosts(raw: Sequence[str]) -> tuple[list[str], list[model.Problem]]` (pure): the normalised list without duplicates, and the host problems. `put_settings` calls it **before** `settings.save` and answers 422 with those problems: its `except ValueError` turns every error of `save` into `fallback_user_invalid`, and stays for the fallback person alone. `save` still raises `ValueError` for a bad host from any other caller.
- **The 422 handler echoes the refused input** (`validation_error_handler` in `main.py`), also for a `SecretStr`, and for a missing field it echoes the whole body. It drops `input` when the route's path ends with `/webhook-secrets/{name}`, as it already does for the dashboards.
- Routes, all `automations.manage`, writes at 30/minute and refused for a restricted reader (`require_full_read_scope`), as `PUT /settings`:

  | Route | Answer | Audit |
  |---|---|---|
  | `GET /webhook-secrets` | 200 `WebhookSecretsOut` | — |
  | `PUT /webhook-secrets/{name}` | 200 `WebhookSecretsOut`; 422 | `admin.automation.webhook_secret_added` or `…_replaced` |
  | `DELETE /webhook-secrets/{name}` | 204; 404 unknown | `admin.automation.webhook_secret_deleted` |

- Audit: the three actions are literals in the route module, target `("automation_webhook_secret", name, name)`, nothing about the value. A host change is `changes["webhook_allow_hosts"] = {"old": [...], "new": [...]}` in the existing `settings_changed` entry. **No new item kind**: nothing here is a structural change, so the three-place rule does not apply.
- `INSTANCE_LOCAL_GENERAL_KEYS` gains `automations.webhook_allow_hosts` and `automations.webhook_secrets`.

- [ ] **Step 1: tests.**
  - `normalise_host`: `"Hooks.Example.com."` → `"hooks.example.com"`; `None` for `https://a.b`, `a.b:8443`, `a.b/x`, `*.a.b`, `10.0.0.1`, `[::1]`, `""`, `"a..b"`, `"münchen.de"`.
  - `test_two_secrets_written_at_once_are_both_kept`: two real sessions (the `async_sessionmaker(test_engine)` pattern), each `put` a different name → both names are there.
  - `test_a_secret_is_stored_encrypted` (`is_encrypted`), `test_a_secret_that_no_longer_decrypts_is_missing`.
  - API: each of the three routes 200/204, 403 with `automations.view` only, one refusal (value of 15 characters, unknown name, a 21st secret, a name `A b`); replacing returns the same names; a host list saved, normalised, without duplicates, null keeps it, `[]` empties it, an address refused at its index with `webhook_host_invalid` and never `fallback_user_invalid`; a bad host and a bad fallback person in one request report the host.
  - `test_a_secret_never_leaves`: after `PUT` with a known value, the value is in no answer (five refusals included, each with the value somewhere in the body: too short, over the service limit, over the schema's bound, a list instead of a text, and a misspelt field name), no `audit_log` row, no captured log record, and not in the `general_settings` row as plain text.
  - `test_automations_settings_are_instance_local`: `portable_general_settings` drops both keys, also when a bundle carries a plain-text secret.
- [ ] **Step 2:** `./scripts/test.sh tests/services/automations/test_settings.py tests/services/automations/test_webhook_url.py tests/services/automations/test_webhook_secrets.py tests/api/test_automations.py tests/services/test_workspace_io_unit.py` — the new ones fail.
- [ ] **Step 3:** implement; `python scripts/dump_openapi.py`.
- [ ] **Step 4:** green, with `test_route_auth_guard.py`, `test_audit_log_guard.py`, `test_api_conventions_guard.py`, `test_permission_keys_guard.py`, `test_read_scope_sentinel_sweep.py`; Ruff, mypy. Commit `Store the hosts and signing secrets of webhooks`.

### Task 3: The helper that calls out

**Agent:** backend-dev. **Rules:** `db-sessions-events-audit.md`, `testing-ci.md`. Precedent for the address check: `mcp-server/turbo_ea_mcp/logo_fetch.py` (another package: a model, not an import).

**Files:** create `automations/webhook.py`, `tests/services/automations/test_webhook.py`; modify `automations/webhook_url.py` and its test.

**Interfaces — Produces:**
- `webhook.TIMEOUT_SECONDS = 10`, `MAX_BODY_BYTES = 200_000`, `PORT = 443`, `PAUSE_AFTER = 3`, `PAUSE_SECONDS = 300`.
- `webhook.WebhookError(code: str, params: dict[str, Any] | None = None)`. Codes: `webhook_url_invalid`, `webhook_host_not_allowed`, `webhook_body_too_large`, `webhook_address_refused`, `webhook_unreachable`, `webhook_timeout`, `webhook_redirected`, `webhook_rejected` (`{"status"}`), `webhook_host_paused`. Every one after the first also carries `{"host"}`. Its text is the code: no address, no library message.
- `webhook_url.MAX_URL_LENGTH = 2000`; `webhook_url.host_of(url: str) -> str | None`: the normalised host of a usable address. `None` unless the scheme is `https`, there is no user or password, the port is absent or 443, the host passes `normalise_host`, it has at most 2,000 characters, and it holds no `{{`, whitespace or control character. The fragment is ignored and never sent.
- `webhook.vetted(addresses: Sequence[str]) -> str` (pure): the first address, or `webhook_address_refused` when the list is empty or **any** address is refused.
- `webhook.sign(secret: str, body: bytes) -> str`: `"sha256=" + hex HMAC-SHA256` over the exact bytes sent.
- `webhook.check(url: str, body: bytes, allow_hosts: Collection[str]) -> str`: the host, or `WebhookError` for the address, the host list or the size, in that order. It resolves nothing and calls nobody. `send` starts with it and a test run stops after it.
- `webhook.paused(url: str) -> str | None`: the host when it is paused now, else `None`.
- `webhook.send(url: str, body: bytes, *, allow_hosts: Collection[str], secret: str | None, resolve: Resolver = resolve_host, exchange: Exchange = exchange) -> int`: the status, 200 to 299, or `WebhookError`. `Resolver = Callable[[str], Awaitable[list[str]]]`; `Exchange = Callable[[str, httpx.Request], Awaitable[int]]`, given the address and the request, returning the status.

**How it works.**
- *Order:* `check`, host paused, then resolve, vet and call, the last three inside one `asyncio.timeout(TIMEOUT_SECONDS)`. Nothing is resolved for a host that is not allowed.
- *Refused addresses:* anything where `is_global` is false, or `is_multicast`, `is_reserved` or (IPv6) `is_site_local` is true. `is_global` alone is not enough: for IPv4 it leaves multicast in, and for IPv6 the standard library defines it as "not private", so `::7f00:1`, `fec0::1` and `4000::1` count as global. Two IPv6 forms are judged on the IPv4 address inside them and on nothing else: `ipv4_mapped` and NAT64 `64:ff9b::/96` (its last 32 bits), which the library calls reserved. 6to4 and Teredo need no case: both lie in ranges the library calls private, so they are refused whole.
- *Connection:* the request's URL holds the vetted address, with the original name in the `Host` header and in `extensions={"sni_hostname": host}`, so the certificate is checked against the name. `resolve_host` uses the loop's `getaddrinfo`; it is called once.
- *Transport:* `httpx.AsyncHTTPTransport(verify=True, trust_env=False)` driven through `handle_async_request`, not `AsyncClient`. The transport follows no redirect, uses no proxy variable, keeps no cookie, and writes no "HTTP Request: POST https://…" line, which the client logs at INFO with the whole address.
- *Answer:* only the status is read; the body is never read, and the response is closed. 3xx is `webhook_redirected`, any other status outside 2xx `webhook_rejected`. A library or TLS error becomes `webhook_unreachable`, raised `from None`.
- *Headers:* `Content-Type: application/json`, `User-Agent: Turbo-EA-Automations`, and `X-Signature-256` when a secret is given.
- *Dead host:* `webhook_unreachable` and `webhook_timeout` count per host in memory. The third in a row pauses the host for five minutes, in which every call answers `webhook_host_paused` without waiting. After the pause **one** more unanswered call pauses it again; any status received, an error included, clears the count. `webhook_address_refused` does not count, because it costs no waiting. A comment says it is per process, like the rest of the engine's state. A host that answers slowly never pauses.

- [ ] **Step 1: tests**, with a fake `resolve` and `exchange`.
  - `host_of`: a good address; `None` for `http://`, `https://user:pw@h/`, `https://h:8443/`, `https://127.0.0.1/`, `https://h/{{card.name}}`, `https://h/a b`, 2,001 characters, `"nonsense"`.
  - `test_every_non_public_address_is_refused`, parametrised: `10.0.0.1`, `172.16.0.1`, `192.168.1.1`, `127.0.0.1`, `169.254.169.254`, `100.64.0.1`, `0.0.0.0`, `224.0.0.1`, `240.0.0.1`, `::1`, `::`, `fe80::1`, `fc00::1`, `ff02::1`, `::ffff:10.0.0.1`, `64:ff9b::7f00:1`, `2002:7f00:1::`, `::7f00:1`, `fec0::1`, `4000::1`. `test_one_bad_address_among_good_ones_refuses_the_call`: `["93.184.216.34", "10.0.0.1"]`. `93.184.216.34`, `2606:4700::1111`, `::ffff:8.8.8.8` and the NAT64 form of a public address, `64:ff9b::808:808`, pass.
  - `test_the_call_goes_to_the_checked_address`: the resolver returns a public address the first time and `127.0.0.1` the second; it is called once, `exchange` gets the public one, `Host` and SNI are the name, and path and query arrive unchanged.
  - `test_the_certificate_is_checked_against_the_name`: a TLS server on loopback with a certificate for `hooks.test` made with `cryptography`; the lowest-level exchange accepts it under that name and answers `webhook_unreachable` under another. This is the only real connection in the suite: let the internal function take the port and SSL context.
  - `test_a_host_not_on_the_list_is_never_resolved` (also with an empty list), `test_a_redirect_is_a_failure_and_is_not_followed` (301, 302, 307, 308; one exchange), `test_a_status_outside_2xx_is_a_failure` (400, 500), `test_200_201_and_204_succeed`.
  - `test_the_ten_seconds_cover_resolution_and_answer` (constant patched to 0.05; a slow resolver, then a slow exchange → `webhook_timeout`).
  - `test_a_body_over_the_limit_is_not_sent` (200,000 passes, 200,001 does not); `test_the_signature_is_over_the_bytes_sent` (a fixed secret and body against a literal digest); no header without a secret.
  - `test_nothing_about_the_address_is_logged`: path token `tok-123`, records captured at INFO for every logger, on success and on each failure; neither the token nor the secret appears, nor in `str(error)` or its `params`.
  - `test_three_failures_in_a_row_pause_the_host`: the fourth call resolves nothing; another host is unaffected; a 500 in between resets the count; after the pause (clock patched) it calls again, one unanswered call then pauses it at once, and one answer clears it. `test_check_calls_nobody_and_refuses_what_send_refuses` (the three refusals, resolver patched to fail).
- [ ] **Step 2:** `./scripts/test.sh tests/services/automations/test_webhook.py tests/services/automations/test_webhook_url.py` fails. **Step 3:** implement. **Step 4:** green; Ruff (the `S` rules included), mypy. Commit `Call an allowed host safely`.

### Task 4: The webhook action

**Agent:** backend-dev. **Rules:** `automations.md`, `card-read-scope.md`, `cost-items.md`, `db-sessions-events-audit.md`, `api-contracts.md`.

**Files:** create `automations/webhook_body.py`, `tests/services/automations/test_webhook_body.py`; modify `automations/model.py`, `actions.py`, `engine.py`, `rule_service.py`, `templates.py`, `api/v1/automations.py`; tests `automations/test_model.py`, `test_actions.py`, `test_engine.py`, `test_batching.py`, `test_templates.py`, `tests/api/test_automations.py`, `test_automations_jobs.py`, `tests/services/automations/test_repository.py`, `tests/services/test_db_session_holding.py`; modify `automations/repository.py` (`DELIVERY_KINDS`); regenerate the OpenAPI file if it changes.

**Interfaces — Consumes:** Tasks 2 and 3. **Produces:**
- `ACTION_KINDS["webhook"] = ("url",)`, optional `secret`; category `integration`; removed from `UNRELEASED_ACTIONS`; `SURVEY_ACTIONS = ("remind_survey", "notify", "webhook", "stop")` (the spec allows it there; PR 3 left it out). `batching.NOT_AUDITED_KINDS` and `NOT_WRITES["webhooks"]` hold it already.
- Problem codes: `webhook_url_invalid` at `actions[i].url` (in `validate_rule`, through `webhook_url.host_of`); `webhook_host_not_allowed` (`{"host"}`) at `actions[i].url` and `webhook_secret_unknown` (`{"name"}`) at `actions[i].secret`.
- `model.webhook_setup_problems(rule: dict, hosts: Collection[str], secret_names: Collection[str]) -> list[Problem]` (pure), added by `rule_service.check` when the rule has a webhook. `rule_service.WebhookSetup(hosts: frozenset[str], secrets: frozenset[str])` (NamedTuple) and `webhook_setup(db) -> WebhookSetup`; `check(rule, *, can_grant_roles, webhooks: WebhookSetup | None = None)`. `present`, `save` and `set_enabled` read it once and pass it; without it `check` reads it in a short session of its own, and only for a rule with a webhook. They are real problems: such a rule can be saved paused, but not switched on, tested or run.
- `RunContext.cost_keys -> frozenset[str]`, taken out of `template_context`, which now uses it.
- `webhook_body.build(*, trigger: str, rule: dict, fire_key: str, timestamp: str, subject: dict, survey: bool, changes: dict | None, drop: frozenset[str]) -> bytes` (pure): the JSON as sent. The top-level keys are those the feature sent before it came into core, so an existing receiver keeps working:

  | Key | Value |
  |---|---|
  | `rule` | `{"id", "name"}` |
  | `trigger` | the event (`card.created`, `relation.created`, …), `schedule` for every scan, Run now included |
  | `card` | `id, type, subtype, name, description, reference, alias, status, approval_status, lifecycle, attributes, data_quality, created_at, updated_at`; no key of `drop` in `attributes` |
  | `survey` | instead of `card`, for a rule about surveys: `id` and the `SURVEY_FIELDS`. The other key is absent, never empty |
  | `changes` | on `card.updated`, `{field: {"old", "new"}}`, only for the fields of `card` above; `null` otherwise |
  | `fire_key` | `episodes.short_ref(fire_key)`: hashed, unlike before, because the plain key holds the card's id (spec, Agent's call 30) |
  | `timestamp` | the event's own time, else now; ISO 8601, UTC. Before, it was empty for a scan |

  `drop` is `ctx.cost_keys | {COST_ITEMS_KEY} | LICENSE_KEYS` (`cost_event_redaction`) and applies to `attributes` **and** to both sides of `changes["attributes"]` and `changes` itself (`strip_change_keys`). Both lists of fields are allowlists: the parent, the other end of a relation, people and the event's author are left out, because a receiver has no read scope. A body over `MAX_BODY_BYTES` is built again with only `id` and `name` in `card` and `changes` null, as before.
- `act_webhook(a, ctx) -> ActionResult`: result `webhook_sent`, params `{"host", "status"}`; counts `webhooks`. A `WebhookError` becomes `ActionError` with its code and params. A named secret that `webhook_secrets.read` does not find is `webhook_secret_missing` (`{"name"}`). A test run checks the secret, calls `webhook.check` instead of `webhook.send`, and returns `webhook_sent` with the host only.
- `rule_service.present(db, scope, rows, *, full_urls: bool)`: without it each webhook `url` reads `https://<host>/…`. The routes pass whether the caller holds `automations.manage`; the answers of writes pass true. A stored address that is not usable reads `""`.
- `model.TEMPLATE_SETUP_CODES = frozenset({"webhook_host_not_allowed"})`: `list_templates` and `use_template` ignore it when they decide whether a template is usable, since the rule it makes is paused and the editor lists what to fix.
- Template `new-provider-webhook`, category `governance`, "New provider, tell another system": type `Provider`, trigger `card.created`, no condition, one webhook to `https://hooks.example.invalid/new-provider` (a name that can never exist, so a rule switched on by mistake sends nothing), no secret, options `once_per_subject` true and `reconcile` **false** (with it on, the first night would call once for every provider already there).

**How it works.** The settings and the secret are read in their own short sessions and closed; then the body is built; then `webhook.send` runs with nothing open. O2 needs no code of its own: `_close_run` already holds the card after a failed run, and the first failing action ends the list, so the actions after a failed webhook do not run either. A scan or event with only webhooks opens no batch.

*A scan and a dead host (open points 4 to 6).* In a real scan `run_rule` asks `webhook.paused` for the webhooks it is about to run, at the place where it asks `survey_room`: conditions matched, nothing written yet. A paused host answers `skipped_reason="webhook_paused"`: no action, no run row, no hold. The scan leaves its loop as for `survey_full`, sends the survey and the notifications of the cards already done, and sets the note `webhook_paused`. The remaining cards are untouched and the next scan calls them. It also records one failed delivery row, `Delivery("webhook", "failed", "webhook_host_paused", {"host"})`, adds one to `result.failed`, and stamps the rule `failed` even when no card fired: otherwise a scan that finds the host already paused would leave no trace. `repository.DELIVERY_KINDS` gains `"webhook"`.
A card whose own call fails in a scan (no answer, or an error status) is held and failed as on an event: its earlier actions have already run, and repeating the card would repeat them. So a dead host costs a scan at most three cards, and one card per scan while it stays dead.

- [ ] **Step 1: tests.**
  - Model: valid with and without `secret`; each bad address of Task 3 → `webhook_url_invalid`; host missing from the list and an empty list; unknown secret; `secret: 5` → `action_value_invalid`; allowed for `__surveys__`; the vocabulary offers it. The tests that used `webhook` as the unreleased kind move to `inherit_lifecycle`.
  - `test_the_body_carries_no_cost_and_names_no_other_card`: a card with a cost field, the derived annual total, a parent, and a `card.updated` event that changed the cost, the parent, cost items, licences and the name; a cost-item key and a licence key planted in `attributes` too. In the JSON text: no cost value old or new, no parent id or name, no licence count, no cost key; the name change is there. The same for `relation.created`: no name or id of the other end.
  - `test_the_body_has_the_agreed_keys` (exactly the six keys for a card and for a survey), `test_a_large_body_keeps_only_id_and_name` (a description that takes it over 200,000 bytes).
  - `test_the_body_reads_the_card_as_earlier_actions_left_it` (a `set_name` before it).
  - Action: `test_a_missing_secret_sends_nothing`, `test_a_test_run_calls_nobody` (`webhook.send` and the resolver patched to fail the test), `test_the_summary_names_the_host_and_never_the_path`.
  - Engine: `test_a_failed_webhook_keeps_the_card_handled`: an event run fails with 500; the run is `failed` with `webhook_rejected`, the hold exists, a second event and the nightly scan call nobody, `last_outcome == "failed"`. `test_a_paused_host_on_an_event_is_a_failed_run_and_a_hold` (O2). `test_actions_after_a_failed_webhook_do_not_run`. `test_a_webhook_only_rule_opens_no_batch`. `test_a_survey_rule_calls_once_per_survey`. `test_a_scan_stops_at_a_paused_host`: a rule that renames the card and then calls, six cards, a host that never answers: three failed runs with holds, the last three neither renamed nor held, note `webhook_paused`, one failed delivery row; the next scan with the host back calls exactly those three. `test_a_scan_that_starts_paused_marks_the_rule_failed` (nothing fired, `last_outcome == "failed"`). `test_a_test_run_ignores_the_pause`.
  - `test_no_session_is_open_during_the_call`: `async_session` wrapped to count open sessions, across `settings`, `webhook_secrets`, `gateway`, `engine`; the count is 0 when `webhook.send` is entered, on an event and in a scan. The scan table of `test_db_session_holding.py` gains `("app/services/automations/actions.py", "act_webhook", "webhook.send(")`.
  - API: `POST /rules` 201; 403 with view only; switching on with a host not allowed 422 at its path; `test_a_viewer_never_sees_the_full_address` (list and single rule: host only; a manager sees all of it). Switching on, the test run and Run now all refuse `webhook_secret_unknown`.
  - Template: usable with no host listed, `201` paused with its key and the problem listed, 403 with view only; `test_the_provider_template_does_not_call_for_existing_providers` (`reconcile` false).
- [ ] **Step 2:** `./scripts/test.sh tests/services/automations tests/api/test_automations.py tests/api/test_automations_jobs.py tests/services/test_db_session_holding.py` — the new ones fail. **Step 3:** implement. **Step 4:** green, with the guards of Task 2 and `test_card_read_scope_guard.py`; Ruff, mypy. Commit `Let a rule call another system`.

### Task 5: A rule that names a card or person who is gone

**Agent:** backend-dev. **Rules:** `card-read-scope.md`. Left to this PR by the PR 3 plan. Today `set_enabled` checks tags, roles and types, but not that a named card or user exists, so a transferred rule could be switched on with an id of the source.

**Files:** modify `automations/model.py`, `gateway.py`, `rule_service.py`; tests `automations/test_model.py`, `test_gateway.py`, `tests/api/test_automations.py`.

**Interfaces — Produces:**
- `model.user_refs(rule: dict) -> list[tuple[str, str]]` (pure): `(user id, path)` of every `{"kind": "user"}` reference (`assignee`, `owner`, `recipients[j]`) and of every value of a `USER_VALUE_OPS` condition, nested groups included.
- `gateway.existing_ids(db, *, cards: Collection[str], users: Collection[str]) -> tuple[set[str], set[str]]`: one query each; an archived card and an inactive user exist; an id that is no UUID does not.
- `rule_service.reference_problems(db, rules: Sequence[dict]) -> list[list[model.Problem]]`: `card_ref_unknown` at each card (paths from `hidden_refs.raw_refs`), new code `person_ref_unknown` at each user.
- Used by `save` when the rule is on, by `set_enabled` when switching on, and by `present`, in one call for all rows. `present` adds them only for a reader with an unrestricted scope: anybody else keeps today's answer, which does not tell a deleted card from a hidden one.
- Run now and scheduled runs do **not** check, so a rule already on behaves as today: a deleted person is still returned by `resolve_people`, the fallback person does not step in, and a to-do or a risk for them fails with `not_found`; a notification skips them. What is new is that the rule shows the problem.
- `present` reads the webhook setup and the existing ids once for all rows.

- [ ] **Step 1: tests.** `user_refs` over every shape; `test_a_rule_naming_nobody_cannot_be_switched_on` (a deleted card as a target, one as a condition value, a deleted user as recipient and as condition value: 422 with each code at its path); an archived card and an inactive user pass; `test_a_running_rule_with_a_deleted_person_fails_as_before_and_shows_why` (Run now is accepted, the to-do's run is failed with `not_found`, the rule lists `person_ref_unknown`); `test_a_restricted_reader_is_not_told_a_card_is_gone`; `present` makes the same number of queries for 1 and for 20 rules, each with a webhook, a card and a person. Existing tests that switch on a rule with an invented user id create the user.
- [ ] **Step 2:** `./scripts/test.sh tests/services/automations/test_model.py tests/services/automations/test_gateway.py tests/api/test_automations.py` — the new ones fail. **Step 3:** implement. **Step 4:** green, the whole `tests/services/automations` and `tests/api/test_automations*.py`; Ruff, mypy. Commit `Show and refuse a rule that names somebody who is gone`.

### Task 6: Rules travel, paused

**Agent:** backend-dev. **Rules:** `workspace-transfer.md` (all of it).

**Files:** create `automations/rule_transfer.py`, `tests/services/test_workspace_io_automation_rules.py`; modify `workspace_io/sections.py`, `workspace_io/remap.py`, the docstring of `models/automation_rule.py`; tests `test_workspace_io_id_remap.py`, `test_workspace_io_roundtrip.py`, `test_workspace_io_remap.py`, `test_workspace_io_id_bearing_columns.py`, `test_workspace_io_local_state.py`, `test_extension_content_pack.py`.

**Interfaces — Produces:**
- `EntitySection("AutomationRules", AutomationRule, user_fk_columns=("created_by", "updated_by"), exclude_columns=("enabled", "last_run_at", "last_outcome"), rewrite=remap.rewrite_automation_rule_row, id_bearing_columns=("definition",), refuse=rule_transfer.transfer_problem)`, last in `ENTITY_SECTIONS`. An excluded column is neither written nor read, so `enabled` falls to the server default, false. No `natural_key`: rules match by their own id, two rules may share a name, and one already on the destination is left as it is, on or paused. One exception, common to every section (`heal_row`): a rule whose definition is still exactly the one in the file, while its cards, tags or people have other ids here, gets those ids corrected and is counted as updated. Nothing else in it changes, `enabled` included.
- `remap.rewrite_automation_rule_row(kwargs, ctx) -> RewriteTally`: known places through `map_id` / `map_id_list`, which count an id with no match as `unresolved` and leave it: `card_id` of a `card` reference, values of `parent_id` and `change.parent_id` (cards); `tag_ids`, values of `tags` and `change.tags` (tags); `user_id` of a `user` reference, values of `has_user` and `not_has_user` (`ctx.ids.users`). Then `replace_mapped_ids` over the rest, as saved reports do.
- `rule_transfer.transfer_problem(values: dict) -> str | None`: a reason when the row is not a rule the editor could have saved: it is validated as `RuleIn`, then `identity_problems` and `structure_problems`. `template_key` must be empty or a text of at most 100 characters, the column's width. The reason is `invalid rule: <code>` with the first problem's code; when `RuleIn` refuses there is no code, so it is `invalid rule: <field>`, the location only (`actions.0`), never the message or the value; `invalid rule: template_key` for the key. `RuleIn` is imported inside the function, because `audit_log` imports `workspace_io.secrets`, hence this package.

**Workspace-transfer checklist.**

| Item | Answer |
|---|---|
| 1. New module table | No new table. `automations_rules` gets its `EntitySection` and a round-trip test |
| 2. New config table | None |
| 3. New column on a bespoke core model | None |
| 4. New column on an entity-section model | None. `created_by` and `updated_by` are declared user FKs |
| 5. New settings | `automations.webhook_allow_hosts` and `automations.webhook_secrets` stay local, on export and import (Task 2) |
| 6. Incompatible shape | No: an older instance ignores a sheet it does not know. `FORMAT_VERSION` stays |
| 7. A column that stores ids | `definition` is id-bearing with a rewrite, proved on a wiped inventory. `description` is prose. The reason of `("Adrs", "attributes")` loses "inert elsewhere until rules transfer": the rule id is now kept by the transfer |
| 8. ArchiMate | Not concerned |

- [ ] **Step 1: tests.**
  - `test_a_rule_follows_its_cards_tags_and_people` (wiped inventory, one user under a new id): a rule with a parent condition, a tag condition in a nested group, `has_user`, `set_parent`, `set_tags`, `create_todo` to a user and `notify` to two; every id is the destination's; `created_by` is the user with the same e-mail. `_seed_every_blob` gains such a rule, so the canary covers it.
  - `test_every_rule_arrives_paused` (a rule that was on, with a last run), `test_an_edited_bundle_cannot_switch_a_rule_on` (the row gets `enabled: true` and `last_outcome`), `test_a_rule_already_there_is_left_alone` (on and renamed on the destination: still on, still renamed, counted as skipped), `test_the_same_bundle_twice_changes_nothing`, `test_a_rule_identical_to_the_file_gets_its_ids_corrected_and_stays_on` (counted as updated), `test_the_preview_counts_what_the_apply_does`.
  - `test_an_id_with_no_match_stays_and_blocks_switching_on`: the card is not in the bundle; `unresolved` is counted, the rule lists `card_ref_unknown`, switching it on is 422.
  - `test_a_malformed_rule_is_refused_and_the_list_still_loads`: `actions` as a list of strings, 26 actions, no trigger, an empty cell, a `template_key` of 101 characters; each is one conflict with a reason, the good rule beside them lands, `GET /rules` is 200.
  - `test_a_transferred_survey_rule_needs_surveys_manage_to_switch_on`; the same with `automations.grant_roles` for a role action, and with a webhook whose host and secret the destination lacks.
  - `test_settings_and_secrets_never_travel`: hosts and a secret are set; neither the names, the values nor the hosts list are in any member of the ZIP; an edited bundle that carries them changes nothing.
  - `test_automations_tables_are_instance_local` loses `automations_rules` and gains an assertion that it has exactly one section; the sections that hold ids gain `"AutomationRules": ("definition",)`; `ID_FREE_COLUMNS` gains `("AutomationRules", "description"): PROSE`; `"AutomationRules" not in CONTENT_ALLOWED_SHEETS`.
- [ ] **Step 2:** `./scripts/test.sh tests/services/test_workspace_io_automation_rules.py tests/services/test_workspace_io_id_remap.py tests/services/test_workspace_io_roundtrip.py tests/services/test_workspace_io_remap.py tests/services/test_workspace_io_id_bearing_columns.py tests/services/test_workspace_io_local_state.py tests/services/test_extension_content_pack.py` — the new ones fail. **Step 3:** implement. **Step 4:** green, with every `tests/services/test_workspace*` file and `tests/api/test_workspace_transfer*`; Ruff, mypy; `python scripts/guard_ratchet.py --base origin/main`. The changed reason maps may need `guard-change-approved`: note what it prints for Task 11. Commit `Carry automation rules in a workspace transfer`.

### Task 7: The webhook in the rule editor

**Agent:** frontend-dev. **Rules:** `frontend-patterns.md`, `i18n-locales.md`, `automations.md`.

**Files:** create `WebhookForm.tsx`, `WebhookForm.test.tsx`; modify `actionModel.ts` (icon `webhook` or the nearest one in the icon set, default `{kind, url: ""}`, category `integration` after `governance`), `actionForms.tsx`, `ActionsEditor.tsx`, `ruleModel.ts`, `summary.ts`, `problemWords.ts`, `api.ts`, `types/index.ts`, `vocabularyFixture.ts`, `problemCodes.test.ts`, `en/automations.json`; the test file next to each. The tests that used `webhook` as the unknown kind move to `inherit_lifecycle`.

**Behaviour:**
- The action is **Call another system (webhook)**; the menu group is **Other systems**.
- *Form:* **Address** (`https://…`, `maxLength` 2000) and **Signing secret**, a select of the secret names with **Do not sign** first. A stored name that no longer exists stays shown, with its problem. Hosts and names come from `GET /settings` and `GET /webhook-secrets` through `useApiQuery`, only when the form is editable; a failed load says so and leaves the address usable.
- Under the address: with no host allowed, "Webhooks are off until an administrator lists the allowed hosts in Settings.", linked; otherwise "Allowed hosts: …". A line says: "Turbo EA sends the card without cost and license data. A call that fails is not repeated, and the actions after it do not run, so put it last."
- *Sentence:* "…, then call hooks.example.com." The path is never shown; an unreadable address reads as the missing text.
- *Problems:* a sentence for each new code; `problemText` passes `host` and `name`, and `problemCodes.test.ts`, which pins the exact set of placeholders, gains those two.
- *Reader without `automations.manage`:* sees the sentence, as for every action; the two GETs are not sent.

- [ ] **Step 1: tests.** `WebhookForm.test.tsx`: typing writes `url`; choosing a secret writes `secret` and **Do not sign** removes the key; the off state with its link; a name that is gone; a failed load; no request when disabled. `summary.test.ts`: host only, and an empty address. `ActionsEditor.test.tsx`: offered for cards and for Surveys, under its group. `problemWords.test.ts`: each code with its host or name.
- [ ] **Step 2:** `npm run test:run -- src/features/automations` fails. **Step 3:** implement. **Step 4:** green except the two files named under "Order"; lint, Biome, `tsc`. Commit `Write a webhook in the rule editor`.

### Task 8: Settings, template and run history

**Agent:** frontend-dev. **Rules:** `frontend-patterns.md`, `frontend-grids.md`, `i18n-locales.md`.

**Files:** create `WebhookSettings.tsx`, `WebhookSettings.test.tsx`; modify `SettingsPage.tsx`, `api.ts`, `jobWords.ts`, `runWords.ts`, `actionCodes.test.ts`, `types/index.ts`, `en/automations.json`, `en/admin.json`, `features/admin/securityLogAutomations.test.tsx`; the test file next to each.

**Behaviour:**
- *Allowed hosts* (`WebhookHosts`): a multi-line field, one host per line, saved with the page's **Save**. Help: "Only these hosts can be called. Leave it empty to keep webhooks off." A refused host is named beside the field.
- *Signing secrets* (`WebhookSecrets`): the list of names, each with **Delete**; under it **Name**, **Secret** (`type="password"`, `autoComplete="new-password"`) and **Save secret**, disabled until both are valid. Saving clears the value, whatever the answer. A name that exists says "This replaces the secret." Delete asks first: "Rules that sign with it will fail." The value is never shown, and the page says so.
- *Run history:* "Call hooks.example.com" in the tenses the other actions use; counters `counts.would.webhooks` / `counts.did.webhooks`; one `failure.*` sentence per code of `webhook.py` and for `webhook_secret_missing`, such as "hooks.example.com answered with status 500" and "hooks.example.com did not answer within 10 seconds". `failureText` passes `host`, `status` and `name`. The failed row looks like any failed action. A scan stopped by a paused host has its own row: started by "Webhook" (`OWN_WORDS`), "hooks.example.com does not answer. The remaining cards wait for the next run." (`deliveryText` gains the kind `webhook`), and the note `webhook_paused` in the Run now panel.
- *Template:* name and description in English; usable with no host listed.
- *Security log:* labels for the three secret actions, the field `webhook_allow_hosts` and the target type `automation_webhook_secret`.
- `actionCodes.test.ts` also reads `WebhookError("…"` in `webhook.py`: a code with no sentence fails it.

- [ ] **Step 1: tests.** `WebhookSettings.test.tsx`: hosts split, trimmed and sent as a list; a problem at `webhook_allow_hosts[1]` names the second host; add, replace and delete call the right route and refresh the names; the value is empty after a success and after a failure; delete asks first. `SettingsPage.test.tsx`: saving sends the hosts beside the other settings. `jobWords.test.ts` / `runWords.test.ts`: success, three failures and the row of a stopped scan. `TemplatesPage.test.tsx`: the template posts. **Step 2:** `npm run test:run -- src/features/automations src/features/admin` fails. **Step 3:** implement. **Step 4:** green, now with `actionCodes.test.ts` and `TemplatesPage.test.tsx`; lint, Biome, knip, `tsc`. Commit `Manage webhook hosts and secrets, and show calls in Activity`.

### Task 9: Manual and screenshots

**Agent:** the calling session writes the English text; docs-keeper checks. **Rules:** `docs.md`. Synthetic names only.

- `docs/admin/automations.md`:
  - The actions table gains the row; a new section **Call another system** covers: the allowed hosts, public addresses on port 443 only, no redirects, 10 seconds; the call leaves directly and does not use a proxy; the body as a short JSON example with the keys of Task 4 and what is left out; checking `X-Signature-256` (the `sha256=` prefix, over the raw body) with a six-line Python example; `fire_key` names the rule, the card and the time it matched, so two calls can carry the same one. A body over 200,000 bytes carries only the card's id and name.
  - **A failed call is not repeated** (O2): the card counts as handled, Activity shows why, the actions after it do not run, so put it last. To send it again: **Let it act again**, or **Run now** with **Include cards it already acted on**. After three calls in a row without an answer the host is left alone for five minutes. A change made in that time counts as a failed call. A run over many cards stops instead, and the cards it did not reach wait for the next run; after **Run now** with **Include cards it already acted on**, start it again. A host that answers, but slowly, is not left alone: up to 10 seconds per card, during which other scheduled rules wait.
  - One call per card: pause such a rule before a large import.
  - Do not put a password in the address: people who can manage rules see it and a workspace transfer carries it; use a signing secret.
  - Rules about surveys: webhook joins the allowed actions. Templates: the new one. "What a rule cannot do": recall a call. Settings table: allowed hosts, signing secrets. A rule that names a deleted card or person cannot be switched on.
- `docs/admin/workspace-transfer.md`: automation rules under "What's included", always paused, a rule already there is left as it is, what blocks switching one on; the Automations settings, hosts and secrets under "never included". `docs/admin/audit-log.md`: the three secret actions. `docs/reference/glossary.md`: **Webhook**. `docs/admin/kubernetes.md`: with `networkPolicy.egress.enabled: true` the calls are blocked until the hosts' addresses are added to `networkPolicy.egress.extraRules`.
- `charts/turbo-ea/values.yaml`: the comment above `egress` lists the outbound destinations; it gains the webhook hosts. A comment only, made by the calling session, which owns Helm; read `deploy.md` first.
- Screenshot `130_admin_automations_settings` (`/admin/automations/settings`, waiting for the hosts field by its label through `i18nLabels`) in `scripts/screenshots/pages.ts` and in the page. 127 is retaken: one more template.

- [ ] Write; `scripts/docs/docker-docs.sh check`. Expected: the strict build passes; the new screenshot is taken in Task 11. Commit `Document webhooks and the transfer of rules`.

### Task 10: Browser spec

**Agent:** e2e-tester. **Files:** create `frontend/e2e/automations-webhook.spec.ts`, with the helpers of `automations-notify.spec.ts` (`requireDisposableStack`, `Scratch`).

1. *Set up and use.* Settings: allow `localhost`, add a secret; the value is not on the page after saving. Use the provider template: the editor lists the host to fix. Change the address to `https://localhost/hook`, choose the secret and add the condition *name contains* the run's own stamp, because the template matches every demo Provider. The test run says one call would be made, for the one throwaway Provider with that stamp.
2. *A refused call.* Change the trigger to **When the card is updated**, turn the rule on and edit a throwaway Provider: Activity shows the failed row with the refused address (`localhost` is loopback, so nothing leaves the stack). Edit it again: still one row.
3. *Not allowed.* A rule with a host that is not listed cannot be turned on and says why.
4. *Denied.* With `VIEWER_STORAGE_STATE`, `GET /webhook-secrets` answers 403.

The spec deletes the rules, secrets and cards it creates and restores the host list.

- [ ] Write; run in Task 11. Commit `Browser spec for webhooks`.

### Task 11: Close

**Agent:** calling session. The order is that of `CLAUDE.md`, "Before opening a PR".

- [ ] **Step 1:** `/translate` on a clean tree, `HEAD` recorded, allowlist checked. Expected: clean report, ten locales.
- [ ] **Step 2:** `docs-keeper`: `docker-docs.sh capture --only 127,130`: one run, one image build, and it ends with both checks (`check` and `images`). Run `docker-docs.sh all` again only if the manual changes after it. Expected: strict build passes, no missing image.
- [ ] **Step 3:** the test files named in Tasks 2 to 8 and the guards of the areas touched; `python -m mypy app/` on a refreshed venv; Vitest on the changed files. Expected: green.
- [ ] **Step 4:** `docker-e2e.sh all e2e/automations-webhook.spec.ts e2e/automations-rules.spec.ts e2e/automations-run.spec.ts e2e/automations-surveys.spec.ts e2e/workspace-transfer.spec.ts`. Expected: green.
- [ ] **Step 5:** Visual Acceptance by the owner: the form (off, ready, with a problem), Settings, the template, a failed row and a stopped run in Activity. No review starts before his yes.
- [ ] **Step 6:** `vapt` on `turboea-vapt`: three new routes and the first call to an admin-chosen host. Ask for SSRF (private, mapped and NAT64 addresses, rebinding, redirect), secrets in answers and errors, and the 403s. Report first; each fix has a test. Repeat it if a later fix touches a route, a permission or `webhook.py`.
- [ ] **Step 7:** `/VERSION`; `CHANGELOG.md`, **Added**: "Automations: a rule can call another system over HTTPS, signed if you want. Webhooks stay off until an administrator lists the allowed hosts." "Automations: rules move between instances with a workspace transfer and always arrive paused." "Automations: a template, New provider, tell another system." **Changed**: "Automations: a rule that names a deleted card or person says so and cannot be switched on."
- [ ] **Step 8:** show the owner the "Proposed guidance lines", one file at a time, English with the Italian under it; write only what gets a yes, in English.
- [ ] **Step 9:** ask the owner which learnings to save, one at a time. Candidates: why the transport and not the client (it logs the address); why a failed call is not retried.
- [ ] **Step 10:** merge updated `origin/main` (also at every task boundary), re-run the tests of the diff.
- [ ] **Step 11:** review chain, each step by a fresh agent, every finding fixed with its test: `code-simplifier` → tests → `code-reviewer` → fixes → `guidance-reviewer` → fixes → `security-reviewer` (both checklists; last, within 30 minutes of the PR).
- [ ] **Step 12:** push and open the PR with `.github/pull_request_template.md`, when the owner asks for it. If the ratchet wants `guard-change-approved` for the reason maps of Task 6, tell him the exact lines. A push after the label needs it again.
- [ ] **Step 13:** after CI: report the mutation scores in chat; CodeQL red is fixed before the merge.

## Proposed guidance lines (each needs the owner's yes)

**`.claude/rules/automations.md`**, new bullets after "Settings are key-scoped":

- "**A webhook leaves only through `webhook.py`**: `https`, port 443, a host an administrator listed (an empty list means off), public addresses only, a connection to the address that was checked, no redirect, 10 seconds. Never log or store the address, the body or the secret; a result names the host only."
  *Una chiamata esterna parte solo da `webhook.py`: `https`, porta 443, un host elencato da un amministratore (lista vuota = spento), solo indirizzi pubblici, connessione all'indirizzo verificato, nessun redirect, 10 secondi. Mai scrivere nei log o salvare l'indirizzo, il contenuto o il segreto; il risultato nomina solo l'host.*
- "**A failed webhook is not repeated**: the card stays handled and the run is failed. A scan stops before the next card when the host is paused (`webhook.paused`), and that card gets no hold."
  *Una chiamata fallita non si ripete: la card resta gestita e l'esecuzione risulta fallita. Una scansione si ferma prima della card successiva quando l'host è in pausa (`webhook.paused`), e quella card non viene segnata come gestita.*
- "**A webhook body has no cost or licence value and names no other card.** Its fields are an allowlist (`webhook_body.py`)."
  *Il contenuto di una chiamata non ha valori di costo o di licenza e non nomina altre card. I suoi campi sono un elenco chiuso (`webhook_body.py`).*
- "**Rules arrive paused from a workspace transfer**, with their ids translated. A new place in a definition that holds an id goes in `remap.rewrite_automation_rule_row`."
  *Le regole arrivano in pausa da un trasferimento, con gli id tradotti. Un nuovo punto della definizione che contiene un id va in `remap.rewrite_automation_rule_row`.*

**`.claude/rules/feature-map.md`**

- §1, row 47: add "call another system" after "send surveys". *Aggiungere "chiamano un altro sistema".*
- §2a, new row 36 → 47, *data*: "Rules travel with their card, tag and user ids translated, and arrive paused"; breaks if "the rule definition gains a place that holds an id". *Le regole viaggiano con gli id di card, tag e utenti tradotti e arrivano in pausa; si rompe se la definizione acquista un nuovo punto con un id.*
- §2a, 47 → 10: add "a webhook body leaves cost values out". *Il contenuto di una chiamata esclude i costi.*
- §2a, new row 47 → 11, *data*: "A webhook body leaves licence changes out"; breaks if "the licence event keys change". *Il contenuto di una chiamata esclude le variazioni di licenza; si rompe se cambiano le chiavi degli eventi di licenza.*
- §2a, 47 → 34: "Fallback person, scan limit, grouping window, allowed webhook hosts and encrypted signing secrets are key-scoped settings that stay on the instance". *Aggiungere host consentiti e segreti cifrati.*
- §2b, row 36: move "automation rules" from "Does NOT cover" to "Covers" as "automation rules (arrive paused)"; the runs, holds, queues, counts and settings stay where they are. *Spostare le regole tra ciò che è coperto.*

**`.claude/rules/workspace-transfer.md`**, in "Generic entity sections", the list in brackets: after "surveys" add "automation rules (never `enabled`: they arrive paused)". *Nell'elenco delle sezioni generiche, dopo "surveys", aggiungere le regole di automazione, che arrivano in pausa.*

## Rule files by feature changed

| # | Feature | Rule files |
|---|---|---|
| 34 | Settings | `settings-and-seed.md` |
| 35 | Audit & history | `db-sessions-events-audit.md`, `mcp-server.md` |
| 36 | Workspace transfer | `workspace-transfer.md` |
| 44 | Deploy | `deploy.md`, `release-audit.md` |
| 45 | User manual | `docs.md`, `i18n-locales.md` |
| 47 | Automations | `automations.md`, `surveys.md`, `card-read-scope.md`, `db-sessions-events-audit.md`, `relations.md`, `workspace-transfer.md`, `frontend-grids.md` |

Every change: `api-contracts.md`, `frontend-patterns.md`, `i18n-locales.md`, `docs.md`, `testing-ci.md`, `workspace-transfer.md`, `vapt.md`.

## Feature map coverage

One row per relation of `.claude/rules/feature-map.md` that starts or ends at a feature this PR changes (34, 35, 36, 45, 47).

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 1 Cards & inventory | 35 Audit & history | Nothing, because a webhook writes no card | — |
| 1 Cards & inventory | 47 Automations | Nothing in the events; `changes` is now also read for the body | 4 |
| 2 Card page | 4/5/7/28/29/31/35 Relations, Stakeholders, Tags, Todos, Comments, Resources, History | Nothing, because a call leaves no card event | — |
| 2 Card page | 47 Automations | The chip counts a webhook run like any run, a failed one in red | 4 |
| 3 Metamodel admin | 47 Automations | Nothing new: a removed type or field is already a problem; it now also shows on a transferred rule | 6 |
| 4 Relations | 47 Automations | Nothing in the events; the body never names the other end | 4 |
| 6 Org chart & cones | 34 Settings | Nothing, because the cone columns are untouched | — |
| 10 Costs | 36 Workspace transfer | Nothing, because the bundle check is unchanged | — |
| 12 PPM / Initiatives | 34 Settings | Nothing, because the new keys are written key-scoped | — |
| 26 EOL | 35 Audit & history | Nothing, because its entries are unchanged | — |
| 27 Calculations | 35 Audit & history | Nothing, because its batches are unchanged | — |
| 28 Surveys & Todos | 47 Automations | A rule about surveys can call another system with the survey's counts | 4, 7 |
| 29 Notifications | 47 Automations | Nothing, because a webhook notifies nobody | — |
| 34 Settings | 10 Costs | Nothing, because the fiscal year is untouched | — |
| 34 Settings | 41 AI features | Nothing, because the AI block is untouched | — |
| 34 Settings | 29 Notifications | Nothing, because the e-mail settings are untouched | — |
| 34 Settings | 42 Extensions | Nothing, because the store settings are untouched | — |
| 36 Workspace transfer | 16 ArchiMate | Nothing, because no ArchiMate sheet changes | — |
| 36 Workspace transfer | 18 Diagrams | Nothing, because the Diagrams sheet is unchanged | — |
| 36 Workspace transfer | 47 Automations (new) | Rules travel, paused, with ids translated | 5, 6 |
| 42 Extensions | 36 Workspace transfer | Nothing: a content pack still cannot ship rules; a test pins it | 6 |
| 46 Demo data | 47 Automations | Nothing, because no demo rule calls out; the seeded rules travel like any rule | — |
| 47 Automations | 1 Cards & inventory | A named card that was deleted blocks switching on | 5 |
| 47 Automations | 4 Relations | Nothing, because no relation write changes | — |
| 47 Automations | 5 Stakeholders | A transferred rule that gives a role still needs `automations.grant_roles` | 6 |
| 47 Automations | 6 Org chart & cones | Nothing: calling out about an Organization card writes nothing to it | — |
| 47 Automations | 7 Tags | Tag ids in a rule are translated by a transfer | 6 |
| 47 Automations | 10 Costs | The body has no cost value | 4 |
| 47 Automations | 11 Licensing (new) | The body has no licence change | 4 |
| 47 Automations | 8 Data quality & flags | The body carries the score | 4 |
| 47 Automations | 26 EOL | Nothing, because the body has no end-of-life lookup | — |
| 47 Automations | 17 Data Modeller | Nothing: the body names no relation, so the ownership attribute stays out | 4 |
| 47 Automations | 23 ADR & SoAW | The rule id on a decision keeps its meaning after a transfer; the guard's reason says so | 6 |
| 47 Automations | 24 Risk Register | Nothing, because no risk write changes | — |
| 47 Automations | 28 Surveys & Todos | A transferred survey rule needs `surveys.manage` to be switched on | 6 |
| 47 Automations | 29 Notifications | Nothing, because no notification type changes | — |
| 47 Automations | 33 Users & auth | No new key. The full address needs `automations.manage`. A deleted person blocks switching on | 4, 5 |
| 47 Automations | 34 Settings | Two more key-scoped settings, one encrypted | 2, 8 |
| 47 Automations | 35 Audit & history | Three new actions and one changed field; a webhook joins no batch and cannot be rolled back | 2, 4 |
| 47 Automations | 44 Deploy | The pause of a dead host lives in the process, like the rest of the engine. The backend needs outbound HTTPS to the allowed hosts; the Helm egress policy blocks it until a rule is added | 3, 9 |
| 34 Settings / module flags (§2b) | — | Nothing: no module switch; an empty host list is the switch | 2 |
| 35 Audit log / history / rollback (§2b) | — | Host and secret changes are recorded; a call is not rollbackable, and the manual says so | 2, 9 |
| 36 Workspace transfer (§2b) | — | Gains rules; runs, holds, queues, counts, hosts and secrets stay local | 2, 6 |
| 37 Platform migration (§2b) | — | Nothing, because LeanIX has no rules | — |
| 38 Excel import/export (§2b) | — | An import of many cards can make many calls, one per card; the manual says to pause such rules first | 9 |
| 39 REST / OpenAPI / OData (§2b) | — | Three operations and the settings body; the spec is regenerated | 2, 4 |
| 40 Custom locales (§2b) | — | New keys in existing namespaces | 7, 8 |
| 42 Extensions, grants (§2b) | — | Nothing: no grant, SDK versions unchanged | — |
| 43 MCP server (§2b) | — | Nothing: no tool for Automations, by decision | — |
| 44 Deploy (§2b) | — | No new environment variable; the egress comment of the Helm values names the webhook hosts | 9 |
| 45 User manual (§2b) | — | New section, one screenshot, three other pages | 9 |
| 46 Demo data (§2b) | — | Nothing: the spec plans no demo rule for this PR | — |
| 30 Live updates (§2b) | — | Nothing: admin pages stay out of live updates | — |

## Agent's calls

**For the owner to look at first: what other systems will receive.** Once a system reads this body, changing it breaks that system. The key names are those of the original feature. Example, for a rule on *card updated*:

```json
{
  "rule": {"id": "5d0c…", "name": "Tell procurement about provider changes"},
  "trigger": "card.updated",
  "card": {
    "id": "8a41…", "type": "Provider", "subtype": null, "name": "Example Hosting Ltd",
    "description": "Hosting services", "reference": "PRV-12", "alias": null,
    "status": "ACTIVE", "approval_status": "DRAFT",
    "lifecycle": {"active": "2026-01-01"},
    "attributes": {"website": "https://hosting.example.com"},
    "data_quality": 80,
    "created_at": "2026-11-02T09:00:00+00:00", "updated_at": "2026-12-23T10:15:00+00:00"
  },
  "changes": {"name": {"old": "Example Hosting", "new": "Example Hosting Ltd"}},
  "fire_key": "9f2b… (40 characters)",
  "timestamp": "2026-12-23T10:15:00+00:00"
}
```

1. Four differences from the original body, each because of the spec: cost and licence values are out; the parent and end-of-life data are out (a receiver has no read scope); `fire_key` is hashed; `timestamp` is always filled in. The signature has the original form, `sha256=<hex>`.
2. The template: key `new-provider-webhook`; name "New provider, tell another system"; description "When a provider is created, send its card to another system, such as a purchasing tool. Set the address before you turn the rule on."; category Governance; no signing secret (the original named one that could not exist).
3. A host that is not allowed, or a missing secret, is a problem that stops switching on, testing and running, not only a failure at run time. Reason: the transfer section already works that way. O2 covers what changes after the rule is on.
4. Exact ASCII host names, no wildcard and no IP address in the list. The address takes no placeholder: a card's text must not choose where data goes.
5. If one of a host's addresses is not public the call is refused, even when others are.
6. A body over the limit is cut to the card's id and name, as the original did.
7. The webhook is allowed in a rule about surveys: the spec says so, and today's code leaves it out only because the action did not exist.
8. A named secret that no longer decrypts counts as missing.
9. A malformed rule in a bundle is refused, because one would break the Rules page for everybody.
10. Which fields are costs follows the metamodel snapshot, up to 60 seconds old, as for the texts a rule writes. A field turned into a cost field a moment ago could leave in that minute.
11. No demo webhook rule: a demo stack must never look ready to call out.

## Not in this PR

A retry queue. A free body or custom headers. Lists of hosts per rule. Webhooks to a private network. Lifecycle from relations (PR 5). MCP tools. Any SDK change.

## Open points for the owner

1. **Who sees the full webhook address?** Addresses of chat and flow services often contain a token, and the spec lets anybody with `automations.view` read a rule. *Show the full address only with `automations.manage`, and just the host to everybody else?* Recommended: **yes**.
2. **The address in a transfer file.** Hosts and secrets stay on the instance, but the address is part of the rule. *Let the whole address travel in the file, which only people with `admin.export_workspace` can download?* Recommended: **yes**, with the warning in the manual; without it every transferred rule must be typed in again.
3. **The text of a failed answer.** The spec keeps up to 200 characters of an error. Servers often repeat the address there, token included, and Activity is read with `automations.view` only. *Keep only the host and the status code?* Recommended: **yes**.
4. **A card whose call fails during a scan** (schedule, nightly check, Run now). You decided "not retried" for card events. *Treat it the same way: the card counts as handled and the run is failed?* Recommended: **yes**. The alternative is to call it again at the next scan, but then the rule's other actions run again too: a second to-do, a name prefixed twice.
5. **The cards a scan has not reached when the host stops answering.** *Stop the scan there and leave those cards untouched, so the next scan calls them?* Recommended: **yes**, as a full survey already does. The alternative is to go on and mark every remaining card as failed and handled: with a host down for one night, a rule over 2,000 cards would lose nearly all its calls. On card events your decision stays: not retried.
6. **When a host counts as "not answering".** *After three calls in a row without an answer, fail the calls to that host at once for five minutes, and after that pause again at the first call without an answer?* Recommended: **yes**. The alternative is to wait up to 10 seconds for every card: more than five hours for 2,000 cards, while other scheduled rules wait. With **no** here, point 5 does not apply. **What this does not solve:** a host that answers slowly, in 9 seconds for example, never pauses and can still hold up the other rules for hours.
7. **Company proxy.** To connect to the address it checked, the call must leave the server directly and ignore `HTTPS_PROXY`. Where only a proxy may go out, webhooks will not work. *Is that acceptable?* Recommended: **yes**; a proxy would resolve the name itself and undo the protection.
8. **Only port 443?** The spec asks for `https` and names no port. *Accept only the standard port, so `https://host:8443/…` is refused?* Recommended: **yes**, because public services use it and an unusual port is often an internal tool; the alternative is any port on an allowed host.
9. **The rule file says `repository.py` is the only module that touches the Automations tables.** The spec makes rules a section of workspace transfer, whose shared engine reads and writes every feature's table itself, this one included. *Build it that way, with no exception written in the rule file?* Recommended: **yes**; a separate path only for rules would duplicate the engine. The `guidance-reviewer` may report this as a difference from the rule file; the answer to it is this decision, because you do not want exceptions written there.
