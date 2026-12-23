# Automations in core — design

**Shipped:** PR 1 of 5, [TommasoChi/turbo-ea#192](https://github.com/TommasoChi/turbo-ea/pull/192); PR 2 of 5, [TommasoChi/turbo-ea#201](https://github.com/TommasoChi/turbo-ea/pull/201); PR 3 of 5, [TommasoChi/turbo-ea#207](https://github.com/TommasoChi/turbo-ea/pull/207).

**Status: approved by the owner · 18 December 2026.** Builder check done twice, each time by a fresh `spec-plan-reviewer`; the findings of both rounds are applied.

## What this is and why

Automations is a rules engine: *when* something happens in the landscape (a card is created or changed, a relation is added, a to-do is completed, a schedule comes round), *if* conditions hold, *then* a list of actions runs (change the card, create a to-do, raise a risk, file a draft decision, notify people, send a survey, call another system).

Today it exists as a vendor extension (`automations` 1.10.0, about 10,000 lines of Python and 8,000 of JSX) installed on the owner's instance. The owner has the author's permission to bring it into the fork and wants it to become **part of the core, no longer an extension**: its own folders, the project's conventions (ORM, `CardReadScope`, audit log, i18n, TypeScript, MUI, design tokens), its own rule file, rows in the feature map, a rewritten manual, the agents updated, and a better-looking, easier-to-use interface than the extension has.

## Goals

- Every capability of the extension is available as a core feature, behind core permissions, with no dependency on the extension framework (no SDK context, no manifest, no grants, no licence gate, no `ext` prefix anywhere: tables, permissions, routes, notification types, settings keys, links, log names, UI text).
- The rule logic that the extension's tests already pin (condition evaluation, validation, templating, episodes, schedule matching, notification grouping, lifecycle derivation) keeps its behaviour. The tests move with it.
- The interface is redesigned for clarity: plain words instead of engine jargon, real URLs, visible actions, honest empty and error states, keyboard access.
- Each PR leaves a usable, documented, tested product.

## Non-goals

- No data is migrated from the installed extension. Core starts empty (owner's decision). The extension's `ext_automations_*` tables are not read, changed or dropped by any migration.
- No MCP tools for Automations (a tool that fires rules or webhooks would be an outbound-call vector driven by an assistant).
- No new SDK bridges and no SDK version change (`SDK_VERSION` 1.5 and `UI_SDK_VERSION` 1.19 stay frozen).
- No rule chaining: a write made by a rule never triggers another rule (as today).
- No multi-replica support beyond what core already has: the engine keeps in-process state, like the card watch registry.
- No existing core file is moved out of `backend/app/services/extensions/`. The fork syncs from upstream and a moved file conflicts on every sync. `lifecycle_gate.py` stays where it is (it is the core rule every card writer already calls); Automations imports nothing else from that package.
- The two other vendor extensions (SAP Signavio Sync, Roadmap Studio) are separate projects with their own specs.

## Anti-goals

- A rule must never act with more authority than the person who wrote it was allowed to give it (role-granting actions stay behind their own permission; Organization cards stay behind the Admin rule).
- A reader must never learn about a card they cannot read through run history, a test run, the card chip or a notification.
- Nothing in the UI, the API, the database or the docs may read as "an extension".
- A backend restart, a failed action or a full queue must never leave a card "handled" when the action did not happen, and must never repeat a to-do, risk or decision that was already created. One exception, the owner's, for the `webhook` action alone: see "Webhooks", decision O2.

## Approaches

| | Approach | Trade-off |
|---|---|---|
| A | One PR with everything | One review round, but about 18,000 lines plus tests, docs and nine locales in a single diff: review findings chase each other |
| **B** | **Several PRs, each usable on its own (chosen)** | The owner sees and accepts one piece at a time and reviews stay readable; the feature is complete only at the last PR |
| C | Copy the extension's code into core folders almost as it is | Fast, but keeps raw SQL, the SDK context and extension references. Ruled out by the owner |

The owner chose **B**, in five PRs (section "PR split"). Within B there is one construction choice, made by the agent:

- **Keep the pure logic, rewrite the edges.** Modules that only compute (`model`, `conditions`, `templating`, `cron`, `episodes`, `batching`, `inherit`, `survey_subject`, the pure parts of `notify_digest` and `survey_reminders`) are ported with their tests and only renamed where they say "extension". The two edges are rewritten: `store.py` (raw SQL) becomes ORM models and a repository module, and every call on the SDK context becomes a call on one internal module, `gateway.py`, which calls core services directly. The engine, the actions and the lifecycle pass keep their structure and call `gateway` where they called `ctx`.
- The alternative, rewriting the engine around core services call by call, would discard about 6,500 lines of tests that describe behaviour the owner wants to keep.

## Decisions the owner has taken

1. Part of the core, not an extension; no reference to the extension anywhere.
2. Tables are named `automations_*`.
3. Core starts empty: no data is copied from the installed extension.
4. Menu: **Admin** section of the user menu, right after **Surveys**, at `/admin/automations`.
5. Folder layout (section "Where the code lives").
6. Templates are *used*, not *installed*: the button reads **Use this template**.
7. Visual and usability improvements are left to the agent's judgement, shown to the owner with screenshots before the review chain (Visual Acceptance).
8. Five PRs, each usable; lifecycle from relations is the fifth, on its own (the third was split on 22 December 2026).
9. At the end the project agents are updated too.
10. A rule's definition never shows the id of a card the caller cannot read (section "Read scope"; taken while PR 1 was being built).
11. A text a rule writes never carries the value of a cost field (section "Read scope"; taken while PR 1 was being built).

## What exists today (facts from the extension, read on 18 December 2026)

- Nine trigger kinds: `card.created`, `card.updated`, `card.archived`, `card.restored`, `relation.created`, `relation.deleted`, `todo.completed`, `schedule` (five-field cron, UTC), `maintain` (lifecycle from relations).
- Conditions: one level of nesting (a group inside the root group), up to 50 members a group, AND/OR. Fields: card fields, attributes by metamodel type, lifecycle dates and current phase, end-of-life status (Application, ITComponent), tags, stakeholders by role, relations by type, and "what changed" on `card.updated`. Eleven operator families.
- 22 action kinds plus the hidden `inherit_lifecycle`: `set_field`, `clear_field`, `set_lifecycle_date`, `set_subtype`, `set_parent`, `set_name`, `set_description`, `set_tags`, `create_related_card`, `link_relation`, `archive_card`, `assign_stakeholder`, `remove_stakeholder`, `create_todo`, `notify`, `send_survey`, `remind_survey`, `create_risk`, `update_risk`, `create_decision`, `webhook`, `stop`.
- "Once per card": a rule that fired for a card holds it until the card stops matching (an *episode*); the hold is a row per (rule, card).
- A *scan* (schedule, nightly catch-up, Run now, simulation) walks the cards of the rule's type in pages; an *event run* handles the cards of one event.
- Every run that writes is one audit batch with Rollback; a scan is one batch for all its cards, rotated at 400 writes (the extension cap is 500).
- Notifications are grouped: one per person per rule per run, or per grouping window on the event path.
- A rule can be about surveys instead of cards (schedule only) and can remind people who have not answered.
- Lifecycle from relations keeps chosen phases of a card equal to what its relations' dates say and locks them against other writers.
- Fourteen shipped templates.
- Tests shipped: 20 backend files (6,555 lines, pure logic through a stub package), one live engine test (814 lines), 15 frontend files. Almost no API tests, no browser tests.

Defects found while reading, fixed by the port (each gets a regression test):

- Template *new provider webhook* names a secret that fails the engine's own prefix check, so it can never run.
- The Runs grid's context menu reads two variables that are out of scope and throws on any row with a subject.
- The plain-language summary shows raw paths (`attributes.costTotalAnnual`) for set and clear field.
- The "Card" filter chip on Runs does nothing when removed.
- Enabling a rule from the list skips the "simulate first" safeguard the editor insists on.
- "Use template" stays clickable for a template the instance cannot run.
- Changing the card type in the editor silently clears trigger, conditions and all actions.
- Load failures are swallowed and shown as "No rules" / "No runs".
- The end-of-life source vocabulary lacks core's `custom` value.
- The option `chained` is stored and never read.

## Design

### Names

| Thing | In the extension | In core |
|---|---|---|
| Tables | `ext_automations_*` | `automations_*` |
| Permissions | `ext.automations.view` / `.manage` / `.grant_roles` | `automations.view` / `automations.manage` / `automations.grant_roles` |
| API | `/api/v1/ext/automations/*` | `/api/v1/automations/*` |
| Page | `/ext/automations` | `/admin/automations` and sub-routes |
| Notification types | `ext.automations.notice`, `ext.automations.survey_reminder` | `automation_notice`, `automation_survey_reminder` (core types are snake_case) |
| Settings keys | `ext.automations.<name>` | `automations.<name>` |
| Audit batch | tool `ext:automations`, origin `ext` | tool `automation`, origin `automation`, summary carrying the rule name |
| Own-write marker on events | `data["ext"] = "automations"`, origin `ext` | origin `automation` (`data["origin"]`, stamped by the event bus from the `request_origin` context variable) |
| Channel on rows (`created_via` / `updated_via`) | `ext` | `automation` (a sixth value in `ORIGIN_VALUES`) |
| To-do provenance | `external_source = "automations"` | `external_source = "core:automations"` (a value no extension key can take), origin `automation` |
| Risk provenance | `source_type = "extension"`, `source_ref = "automations:<hash>"` | `source_type = "automation"`, `source_ref = <hash>` |
| Decision provenance | attributes `ext.automations.rule_id` / `.fire_key` | attributes `automation = {"rule_id", "ref"}` (`ref` = the hashed fire key), written by the service only |
| Logger | `ext.automations` | `app.services.automations` |
| i18n | one bundled `i18n.js` with ten locale maps | namespace `automations` (`frontend/src/i18n/locales/{locale}/automations.json`), `nav` key `admin.automations` |

### Where the code lives

| Part | Location |
|---|---|
| Routes | `backend/app/api/v1/automations.py`, registered in `router.py` |
| Schemas | `backend/app/schemas/automations.py` |
| Logic | `backend/app/services/automations/` (package) |
| Models | `backend/app/models/automation_*.py`, one file per table, imported in `models/__init__.py` |
| Migration | one Alembic migration per PR that adds tables |
| Permissions | `backend/app/core/permissions.py`, group `automations` |
| Templates | `backend/app/services/automations/templates/*.json` |
| Demo data | `backend/app/services/seed_demo_automations.py` |
| UI | `frontend/src/features/automations/` (TypeScript) |
| Types | `frontend/src/types/index.ts` |
| Manual | `docs/admin/automations.md` and the nine locale siblings |
| Rule | `.claude/rules/automations.md` (new, with `paths:`), rows in `.claude/rules/feature-map.md` |
| Tests | `backend/tests/services/automations/`, `backend/tests/api/test_automations*.py`, frontend tests next to the sources, `frontend/e2e/automations*.spec.ts` |

Modules of `services/automations/`: `model.py` (vocabulary and validator), `conditions.py`, `templating.py`, `episodes.py`, `batching.py`, `engine.py`, `actions.py`, `gateway.py` (the only module that calls other core services), `repository.py` (ORM reads and writes of the feature's own tables), `intake.py` (event relay and worker), `schedule.py` (the minute tick), `jobs.py` (Run now and test-run jobs), `notify_digest.py`, `survey_batch.py`, `survey_reminders.py`, `survey_subject.py`, `webhook.py`, `cron.py`, `inherit.py`, `maintain.py`, `dirty.py`.

### Data model

All tables use the ORM, `created_at` / `updated_at` with `server_default=sa.func.now()`, and UUID keys.

| Table | Purpose | Key columns |
|---|---|---|
| `automations_rules` | Stored rules | `id`, `name` (200), `description`, `subject_type`, `enabled`, `definition` (JSONB: trigger, conditions, actions, options), `template_key`, `last_run_at`, `last_outcome`, `created_by`, `updated_by` (FK users, SET NULL) |
| `automations_runs` | One row per card a run acted on, plus delivery rows (grouped notification, survey, reminder) | `id`, `rule_id` (FK, CASCADE), `execution_id`, `subject_id`, `subject_name`, `trigger_kind`, `state` (`running` / `done` / `failed`), `batch_id`, `summary` (JSONB), `error`, `started_at`, `finished_at`; indexes on (`rule_id`, `started_at`) and (`subject_id`, `started_at`) |
| `automations_holds` | "This rule is holding this card until it stops matching" | PK (`rule_id`, `subject_id`), `fingerprint`, `episode`, `run_id`, `fired_at` |
| `automations_notify_queue` | Notifications held for the grouping window | `rule_id`, `user_id`, `card_id`, `card_name`, `title`, `message`, `digest_title` |
| `automations_notify_state` | When a person last heard from a rule | PK (`rule_id`, `user_id`), `last_sent_at` |
| `automations_survey_reminders` | Reminder count per (survey, person) | PK (`survey_id`, `user_id`), `reminders`, `last_sent_at` |
| `automations_maintained_cards` | Which lifecycle rule owns which card, and the peer cards it was derived from | `card_id` PK, `rule_id` (no FK, so a row outlives a deleted rule until released), `peers` (JSONB), `derived` (JSONB) |

Dropped from the extension's nine tables:

- `rule_log` (rule change history, never shown by the extension's UI): rule changes are recorded in the **Security & admin log** instead, which the audit guard requires anyway.
- `demo` (demo ledger): replaced by the core seed marker.

Simulated runs are never stored (as today), so the `dry_run` column is dropped.

### Rule model

The rule shape, the trigger kinds, the condition fields and operators, the action kinds and their parameters, the limits (nesting depth 2, 50 members, 25 actions, 4,000-character templates) and the validator's messages stay as in the extension, with these changes:

- The option `chained` is removed.
- The end-of-life source values become `api`, `manual`, `custom`.
- The "grants" that hid actions the manifest did not allow are gone. What a caller may author is decided by permissions only: every action needs `automations.manage`; `assign_stakeholder` and `remove_stakeholder` also need `automations.grant_roles`.
- **The vocabulary has one home, the backend.** `GET /automations/vocabulary` returns trigger kinds, field catalogue for a card type, operators per field type, action kinds available to the caller and the limits. The frontend keeps labels and layout only; it no longer mirrors the tables. Client-side checks while typing read the fetched vocabulary; the backend stays authoritative on save.
- Validation problems and run notes are returned as **codes with parameters** (`{"code": "role_not_on_type", "params": {...}}`), never as English sentences, and the frontend renders them through i18n. The extension matched English sentences with regular expressions; that is removed.

### The engine in core

**Identity.** A rule writes with system authority, as the extension did: `WriteActor(user_id=None, display_name="Automation: <rule name>")`, unchanged `WriteActor`. It is not attributed to the rule's author or to the person who pressed Run now. Organization cards keep requiring the Admin role: the actor has no role, so an action on an Organization card is refused and the run is recorded as failed with that reason. The validator warns when a rule's subject type is Organization.

**Who can make a rule write what.** Whoever holds `automations.manage` can write a rule that changes any card the rule matches, including cards that person can only read or cannot see (scheduled and event runs cover every card). That is what the permission means, and why only Admin has it by default. The Roles page describes it in those words.

**Origin.** Every write a rule makes runs with the `request_origin` context variable set to `automation` (the pattern `calculation_fill` uses with `system`). The event bus already stamps it on every event as `data["origin"]`, and the provenance columns already store it as `created_via` / `updated_via`, so no service needs a new parameter. `resolve_origin` passes any non-empty value through and `MutationBatch.origin` is an unconstrained `String(20)`, so neither changes. Every place that enumerates the origins does:

| Place | Change |
|---|---|
| `ORIGIN_VALUES` (`models/provenance.py`) | Add `automation` |
| `created_via` filter pattern in `api/v1/cards.py` (`^(mcp\|web\|api\|ext\|system)$`) | Add `automation`, or the inventory filter answers 422 |
| `components/originMeta.ts` (`RecordOrigin`, `ORIGIN_META`) | Add the value with its icon and colour token; `OriginChip` renders nothing for an origin it does not know |
| `InventoryFilterSidebar.tsx`, `filterModelDisplay.ts` and its test | Add the option |
| `AuditLogFilterSidebar.tsx` (`AuditOrigin`, the origin list) | Add the option |
| `liveChangeSummary.ts`, `CardDetailContent.tsx` | The live "who changed what" line reads the card's `updated_via`: it says "Automation" (no rule name, the card does not store one) |
| i18n `common:origin.*`, `cards:liveUpdate.subject.*`, `admin:auditLog.origins.*` | New keys |

**The rule's name on events.** A second context variable beside `request_origin`, `request_automation` (`{"rule_id", "rule_name"}`), is set by the worker and stamped by `event_bus.publish` as `data["automation"]`, the way it already stamps the impersonator. The card History tab reads it and shows "Automation: <rule name>". It is written on the event itself, not read from the batch, because batches are deleted after `MUTATION_BATCH_RETENTION_DAYS` (15) and the event outlives them.

**Event intake.** `intake.py` starts one relay task in the backend lifespan. It subscribes to the event bus with a predicate that accepts the prefixes `card.`, `relation.` and `todo.` and refuses any message whose `data["origin"]` is `automation` (loop guard: a rule's own writes never trigger rules). The bus removes a subscriber whose queue is full and ends its generator; the relay resubscribes, as the extension relay does (`_bus_messages` in `extensions/events.py` is the pattern to copy, not to import). Accepted messages go to a private bounded queue (5,000, drop-oldest) drained by one worker task. The worker opens its own short session per event. Delivery is at most once; the nightly catch-up (03:00 UTC) is what makes missed events harmless for `card.created` and `card.updated` rules.

The event bus publishes before the writer commits. The worker therefore reads the card in a fresh session and, when the card is not there yet or does not yet show the change the event announces, tries once more after two seconds before giving up on that event.

**Schedule.** `schedule.py` runs once a minute from a lifespan task (`_automations_tick_loop` in `main.py`, the work in the service module). Each tick, in order: flush grouped notifications, drain the lifecycle dirty set, then scan every enabled rule that is due (a schedule rule whose cron matches the current UTC minute; `card.created` / `card.updated` rules with *check again every night* at 03:00; lifecycle rules at 03:00). A rule's scan runs inside a per-rule `try`, so one broken rule never stops the others.

**Sessions.** No session is held across slow work. A scan reads a page of cards in a short session, closes it, evaluates, and writes each firing card in a fresh short session. A webhook call happens with no session open. Helpers never commit a session they were handed. `update_card` writes its `card_updated` notifications on the open session and sends e-mail inline; every rule write passes `deferred_notifications` and delivers them with `deliver_notification_batch` after the commit. `todo_service.create_todo` and `risk_service.sync_owner_todo` call `create_notification` inline and have no such parameter today: both gain the same optional `deferred_notifications` list (default unchanged, so every existing caller behaves as before), and the gateway uses it. `create_card` sends nothing. With that, no rule write holds a session across SMTP; a test in `test_db_session_holding.py` pins it.

**Audit batches.** A scan is one mutation batch (`tool_name="automation"`, `origin="automation"`, `actor=None`, summary with rule id and name), opened on the first card that fires, rotated at 400 estimated writes (the extension's value, kept so one Rollback stays a reviewable size), closed in a `finally`. An event run is one batch. A batch that recorded no write leaves no row. Rollback works through the existing rollback service for the writes it already supports (cards, relations, tags, stakeholders, risks, decisions, survey sent). To-dos need one change: `rollback_service` reverses a `todo.created` event only when it carries `data["ext"]`; it also accepts origin `automation`, under the same conditions (the to-do is still open and not a system to-do). Notifications already sent are never recalled.

**Caps.** The extension's pacing existed to stay under limits core imposes on extensions; those limits do not apply to core code, so `pacing.py` is not ported. What remains: the per-scan card cap (setting, default 2,000, 100 to 20,000), the batch rotation at 400 writes, the bounded intake queue, one worker for events, and the lifecycle fast path's own budget (200 cards a pass, 400 a minute).

**Jobs.** Run now and test runs are background jobs polled by the UI (`202` with a job id, `GET /automations/jobs/{id}`), kept in memory for 15 minutes, one running job per rule. A restart forgets jobs; the UI says "Lost track of this run" (as today). A job is started from a request and would inherit its context variables: it starts in a fresh context (`contextvars.Context()`), so the request's batch, endpoint and impersonation stamps never reach the rule's events. The read scope of a person-started job is built in the request, before the job starts, with the caller's effective identity at that moment (the impersonated role, when an admin is impersonating); it is a frozen value that holds no session, and the job applies it to each page of cards it reads.

**Single process.** The job registry, the dirty set, the intake queue and the "already scanned this minute" map live in the backend process. This matches core's existing in-process state; the manual and the rule file say so.

### Actions and the core service each one calls

All calls go through `gateway.py`.

| Action | Core service |
|---|---|
| `set_field`, `clear_field`, `set_lifecycle_date`, `set_subtype`, `set_parent`, `set_name`, `set_description` | `card_write_service.update_card`. It replaces `attributes` whole, so `gateway` reads the card's current attributes under the row lock and sends the merged dict: a rule never wipes a key it does not name |
| `create_related_card` | `card_write_service.create_card` + `upsert_relation` (through `relation_orientation`) |
| `link_relation` | `card_write_service.upsert_relation` |
| `archive_card` | `card_write_service.resolve_archive_delete_set` + `archive_card_set` |
| `set_tags` | `tag_service.set_card_tags` |
| `assign_stakeholder`, `remove_stakeholder` | the stakeholder sequence the SDK bridge uses today (locks, role check, idempotence, event, rescore, last-required-holder guard), extracted into `stakeholder_service.assign` / `remove` so the bridge and Automations share one implementation |
| `create_todo` | `todo_service.create_todo` with `TodoActor(user_id=None, display_name=...)`, `external_source="core:automations"`, `external_ref=<hashed fire key>` |
| `create_risk`, `update_risk` | `risk_service.create_risk`, `link_cards`, `sync_owner_todo`, `publish_risk_event`; `source_type="automation"` |
| `create_decision` | `adr_service.create_decision` (always a draft; a rule never signs or transitions) |
| `notify` | `notification_service.deliver_notification_batch`, type `automation_notice` |
| `send_survey` | `survey_service.resolve_targets`, `expand_fields`, `activate_survey`; notifications delivered after the commit |
| `remind_survey` | reads `SurveyResponse` rows, delivers with `deliver_notification_batch`, type `automation_survey_reminder` |
| `webhook` | `automations/webhook.py` (new, section "Webhooks") |
| `inherit_lifecycle` | `card_write_service.update_card(..., lifecycle_maintainer="core:automations")` (section "Lifecycle from relations") |
| `stop` | none |

Core changes that follow from the table:

- **To-do origin `automation`**: added to `TODO_ORIGINS` and to `derive_origin`, whose new branch (`external_source == "core:automations"`) sits before the existing one that turns any to-do with an `external_source` and no creator into `extension`; its label in the To-dos page.
- **Risk source `automation`**: `SourceLiteral` (`schemas/risk.py`), `SOURCE_VALUES` and the source coercion in `risk_service.py`, the filter and the label.
- **Stakeholder assign / remove** extracted into `stakeholder_service` (`stakeholder_service` has no such functions today; the sequence lives in the SDK bridge).
- **Decision attribute `automation`**: `adr_service.create_decision` already accepts any attributes; the REST route keeps refusing non-`ext.*` keys from clients, so only the service can set it. It is the first decision attribute core owns. `duplicate` and `revise` copy `attributes`; they drop the `automation` key, so a copy is never mistaken for the decision a run created. `test_workspace_io_id_bearing_columns.py` allow-lists `("Adrs", "attributes")` as "an extension's own bag"; its reason is rewritten to cover the core key too (the rule id is preserved by transfer; the fire key only matters for a retry on the instance that ran it, so it is left as it is). That edits a guard's reason map: the `guard-change-approved` label.

Idempotence is kept: the *fire key* (`<rule id>:<card id>:<episode>`) is stored **hashed** (40 hex characters) as the to-do's `external_ref`, the risk's `source_ref` and the decision's `automation.ref`, so a retried run finds what it already created. It is never stored as it is: it contains the card's id, and to-dos and decisions are returned to people who may not read that card.

### API

All under `/api/v1/automations`. Every mutating route records to the Security & admin log or is listed as a probe.

| Method and path | Permission | Notes |
|---|---|---|
| `GET /vocabulary?type=` | view | Vocabulary for the editor |
| `GET /overview` | view | Rule count, enabled count, executions and failures in 30 days |
| `GET /rules`, `GET /rules/{id}` | view | With problems and warnings |
| `POST /rules`, `PUT /rules/{id}` | manage (+ grant_roles for role actions) | Validated; saved paused unless `enabled` |
| `DELETE /rules/{id}` | manage | Runs cascade; lifecycle claims released |
| `POST /rules/{id}/enabled` | manage (+ grant_roles when enabling a role-granting rule) | Enabling re-validates |
| `POST /rules/{id}/test-run`, `POST /rules/test-run` (unsaved draft) | manage | Probe: writes nothing |
| `POST /rules/{id}/run` | manage (+ grant_roles) | Rule must be enabled; `{"again": true}` ignores holds |
| `DELETE /rules/{id}/holds` | manage | "Let it act again": clears the rule's holds; 404 on an unknown rule |
| `GET /jobs/{id}` | manage | A job's result lists only cards its starter could read, so only the starter gets it; anyone else gets 404 |
| `GET /runs`, `GET /runs/{id}` | view | Filter by rule, card, state; read scope applied |
| `GET /cards/{card_id}/runs` | view + the card readable | 404 when the card is hidden |
| `GET /templates` | view | Each with `usable` and the reasons when not |
| `POST /templates/{key}/use` | manage | Creates a paused rule |
| `GET /settings`, `PUT /settings` | manage | |
| `GET /webhook-secrets`, `PUT /webhook-secrets/{name}`, `DELETE /webhook-secrets/{name}` | manage | Names only on read; values write-only |

Path parameters are typed UUIDs (the extension let a malformed id reach the database). `docs/api/openapi.json` is regenerated in every PR that adds or changes a route.

### Permissions

Group `automations` in `APP_PERMISSIONS`:

- `automations.view` — see rules, activity and templates.
- `automations.manage` — create, edit, enable, test, run and delete rules; settings.
- `automations.grant_roles` — author rules that assign or remove a stakeholder role (a role gives card permissions to the person who receives it).

No built-in role other than Admin (wildcard) receives them, so no role migration is needed. A stored rule keeps running whatever happens to its author's permissions ("gate the pen, not the page"), as today.

### Read scope

- `GET /runs`, `GET /runs/{id}` and `GET /cards/{card_id}/runs` take `CardReadScope` in `mode="module"`. A run row whose subject is a card the caller cannot read is not returned and not counted. `GET /cards/{card_id}/runs` answers 404 for a hidden card.
- Other cards named inside a run's summary (a created related card, a link target) are stored as structured references (`{"id", "name", "type"}`), and references the caller cannot read are removed from the payload.
- Run summaries never store the values of cost or licence fields; they say which field changed.
- A test run and Run now **started by a person** act on, list and count only the cards that person can read. A scheduled or event-driven run has no caller and covers every card (the precedent is the calculations admin Run).
- `GET /overview` counts run rows through the same scope as `GET /runs`, so its two run figures never count a card the caller cannot read. A rule's `last_run_at` / `last_outcome` are facts about the rule (it ran, it failed), name no card and count none, and are shown to every holder of `automations.view`.
- **A rule's definition never shows a card the caller cannot read** (owner's decision, taken while PR 1 was being built). A rule can name a card: a card reference of an action (`{"kind": "card", "card_id"}`) or a card id used as a condition value. `GET /rules`, `GET /rules/{id}` and every other payload that returns a definition (the answer of a save, of use-template, of a copy) take the caller's `CardReadScope` in `mode="module"` and replace each id of a card the caller cannot read, or that no longer exists, with an opaque token (`{"kind": "card", "hidden": "<token>"}` for a reference, the string `"hidden:<token>"` for a condition value). The token is a keyed hash (HMAC with the application secret) of the rule id and the card id, so it is stable for one rule, says nothing about the card and cannot be confirmed against a guessed id. On a write (create from a copy, update), a token is turned back into the stored id it stands for in the rule being updated, so a caller who never saw a reference keeps it by saving; a token that matches no stored reference of that rule is refused (`card_ref_unknown`). The UI words a hidden reference with a neutral phrase and keeps it as it is; it can be removed or replaced, never read.
- **A hidden-card token is valid only where the rule holds that card.** The token is computed from the rule id, the role the card is held in (`condition` for a condition value, `<action kind>.<parameter>` for an action's reference) and the card id. A token moved to a reference of another role is refused like an unknown one (`card_ref_unknown`), so a caller who cannot read a card cannot turn a condition on it into a write to it.
- **A text a rule writes never carries the value of a cost field** (owner's decision, taken while PR 1 was being built). A rule runs with no caller, and its to-dos, risks, decisions, names and descriptions are read by people who may not hold cost access. In every template an action renders, a placeholder that resolves to a cost field of the card (`{{card.attributes.<cost field>}}`, the derived annual total included), or to the old or new value of a change to a cost field (`{{change.old}}`, `{{change.new}}`, `{{changes.…}}`), renders as an empty string, like a missing path. Which fields are cost fields is decided by the existing cost-field helpers (`cost_field_filter`), not by a list of its own. The editor's **Insert variable** menu does not offer cost fields. Conditions may still test a cost field, and `set_field` may still write one: neither copies the value into a text.
- The module joins `test_card_read_scope_guard.py` by taking the scope, and the sentinel sweep covers its GET routes.

### Audit

- `automations.py` is added to `PURE_ADMIN_MODULES` in the audit guard. Create, update, enable, disable, delete, run now, clear holds, use template, settings and webhook-secret changes each call `audit_log.record` (`category="admin"`, actions `admin.automation.created` and so on, target `("automation", id, name)`).
- A rule edit is a structural change: new item kinds in `AUDIT_ITEM_KINDS` (`automation.trigger_changed`, `automation.condition_added` / `_removed` / `_changed`, `automation.action_added` / `_removed` / `_changed`, `automation.option_changed`), built by pure builders in `audit_changes.py`, with one sentence template per kind in all ten locales. Values are labels, never keys or ids.
- Test runs are probes and go in `NOT_AN_ADMIN_ACTION` with a reason. That is a growth of a guard's reason map: the Guard Ratchet check needs the maintainer's `guard-change-approved` label on the PR, which only the owner applies.
- What a rule does to cards is card history and the Audit Log batch, not the Security & admin log.

### Notifications

- Two entries in `NOTIFICATION_TYPE_SPECS`: `automation_notice` (in-app on, e-mail off) and `automation_survey_reminder` (in-app on, e-mail on), both user-configurable, with `preferences.*` labels in the `notifications` namespace and entries in the frontend `NotificationType`, icon and colour maps.
- Grouping is kept as it is: a scan sends one notification per person per rule; the event path sends the first notification of a quiet period at once and holds the rest for the grouping window (setting, default 15 minutes, 0 to 1,440).
- **A person is never notified about a card they cannot read.** The check is made when sending, per recipient: each (recipient, card) pair goes through the card detail gate (`card_detail_readable_ids`) and unreadable pairs are dropped before the text is built, so neither the message nor the payload names such a card. Nothing changes in `GET /notifications`.
- A grouped notification opens its details in the app (`data.open = "detail"`). `NotificationDetailDialog` (`frontend/src/components/`) gains a core section for `automation_notice`: the rule's name and one chip per card. The payload holds card ids; the dialog resolves names with `fetchCardsByIdsLenient`, so a card that became unreadable after sending shows nothing. The **Open** button to the Activity page shows only to people who can open it.
- A single-card notification links straight to the card.

### Surveys

- `send_survey` (schedule rules only) collects every matched card and, at the end of the scan, sends one survey about the set through the survey services: up to 500 cards, the roles to ask, the fields to review. It joins the scan's batch, so Rollback closes the survey and withdraws unanswered requests. A rule with this action needs `surveys.manage` besides `automations.manage`, and can run at most once a day (owner decisions, 2026-12-22).
- A rule can be about **surveys** instead of a card type (schedule only): each active survey is one subject with flat fields (name, card type surveyed, days since sent, requests, answered, pending, completion, people asked). Allowed actions: remind, notify named users, webhook, stop.
- `remind_survey` sends each person one reminder for everything they still owe across the matched surveys, with a quiet window and a per-survey cap, counted in `automations_survey_reminders`.
- A rule never closes a survey and never applies answers. Those stay human acts in Admin → Surveys.

### Webhooks

Core has no helper for outbound calls to admin-chosen hosts, so `automations/webhook.py` is new code with its own tests and a VAPT pass.

- `https` only, no credentials in the URL, no redirects followed, 10-second timeout, only the status code of the answer is read.
- The host is resolved by the helper; the call is refused when any resolved address is private, loopback, link-local, reserved, multicast, carrier-grade NAT or IPv6 unique-local; the connection goes to the vetted address with the original name as `Host` and SNI (no DNS rebinding).
- **Off until an administrator lists the allowed hosts** (setting `automations.webhook_allow_hosts`, exact host names). The extension allowed any public host when the list was empty; core refuses.
- The body carries the event, the rule, the fire key and the card **as a reader without cost and licence access would see it** (cost and licence fields redacted with the existing redaction helpers), capped at 200,000 bytes.
- Signing: optional HMAC-SHA256 in `X-Signature-256`. Secrets are named values stored encrypted (`encrypt_value`) under `automations.webhook_secrets`, written through their own write-only routes, shown as names only. An action names the secret it signs with; a named secret that no longer exists fails the action instead of sending unsigned.
- The call runs outside any database session.

**Owner decisions on webhooks (23 December 2026).**

- **O2. A call that fails, or whose host is not allowed, on a card event is not retried.** The card stays handled for that episode, the failure is a failed action in the rule's run history, and the manual says so. There is no retry queue and no table for one. This is the exception to the anti-goal about a card left "handled"; it is never silent, because the run is failed and the rule shows under Needs attention.
1. The full webhook address is shown only with `automations.manage`; everybody else sees the host. Addresses often contain a token.
2. The full address travels in a workspace transfer file, with a warning in the manual. Allowed hosts and secrets stay on the instance.
3. A failed call keeps only the host and the status code, never the text of the answer (it often repeats the address).
4. A card whose own call fails during a scan (schedule, nightly check, Run now) is treated as on an event: handled, not repeated, the run is failed.
5. When the host stops answering, a scan stops there. The cards not yet reached stay untouched and the next scan calls them.
6. Three calls in a row without an answer pause the host for five minutes; after the pause, the first unanswered call pauses it again. The pause lives in memory. A host that answers slowly never pauses.
7. The call leaves the server directly and ignores `HTTPS_PROXY`, because a proxy would resolve the name itself. Webhooks do not work where only a proxy may go out.
8. Any port is accepted on an allowed host. The list holds host names; the port is not part of the match.
9. Rules are a section of the shared workspace-transfer engine, which reads and writes the rules table itself.

### Lifecycle from relations

A rule of this kind states an invariant instead of reacting to one event: every active card of the type that matches the conditions has the chosen phases its relations' dates say. The derivation rules (`inherit.py`), the dirty set, the fast path, the confirmation re-read, the nightly reconcile and orphan sweep, and the ownership table are ported as they are, with their tests.

What changes is the lock. Today `cards.lifecycle_maintained = {"ext": "<key>", "phases": [...]}` is in force only while an *extension* holds a grant, and a guard test pins that free core has no path to set it. Core Automations becomes a second kind of owner:

- The marker for a core owner is `{"owner": "core:automations", "phases": [...]}`. The `core:` prefix cannot be an extension key, so it never collides with an extension that is itself called `automations` (the vendor one, if still installed). The maintainer passed to the write path is the same string: `update_card(..., lifecycle_maintainer="core:automations")`.
- `lifecycle_gate.py` is where the rule changes, and every place that reads the marker's `ext` key changes with it:

  | Function (today) | Change |
  |---|---|
  | `parse_marker` (requires `ext`) | Accepts either `ext` or `owner`; returns one owner string either way |
  | `effective_lock` (in force only while the extension holds the grant) | A `core:` owner is always in force; extension owners unchanged |
  | `lock_payload` (returns `{ext, name, phases}`) and the 403 body of `maintained_error` (`{error, message, phases, extension}`) | **One rule for both**: each gains `owner`. For an extension owner nothing else changes. For a core owner `ext`, `name` and `extension` are null and the frontend builds the label from `owner` through i18n ("Automations"); the backend's English `message` says "maintained by Automations", never "installed extension" |
  | `release_extension_claims` (filters on `["ext"]`) | Unchanged for extensions; a sibling `release_core_claims(owner)` is what rule disable and delete call |
  | `rollback_service` (takes the maintainer from `data["ext"]`) | Takes it from the event's `lifecycle_maintainer`, which already exists, for both kinds of owner |
  | `card_write_service.update_card` (compares `lock.ext` with `lifecycle_maintainer`) | Compares the owner string |
  | `schemas/card.py` (`CardResponse.lifecycle_maintained`), `frontend/src/types/index.ts` | The payload gains `owner`; `name` becomes nullable; OpenAPI regenerated |
  | Frontend `lifecycleMaintained.ts`, `LifecycleSection.tsx`, `LifecycleDateFields.tsx`, `excelImport.ts` (read `name` and `extension`) | Go through one helper that returns the owner's label for either kind |
  | i18n `inventory.json` ("by the {{name}} extension") and the sibling keys | A second wording for a core owner, with no word "extension" in it |
  | MCP server (`mcp-server/turbo_ea_mcp/server.py`, the lifecycle tool and the card reads that show the lock's `name` / `ext` / `extension`) | Show the owner label for a core owner; `mcp-dev` change with its test |

- `test_lifecycle_maintained_gating.py` pins that no free path sets the column and allow-lists the files that write it or build the marker (`WRITERS_OK`: `card_write_service.py`, `data_service.py`, `lifecycle_gate.py`). The core marker is built inside `lifecycle_gate.py`, which is already listed; `automations/maintain.py` only passes the maintainer string and joins the list only if the scan flags it. What changes either way is the rule the test states ("free core has no path to set the marker"): it is rewritten to "only `automations/maintain.py` passes a `core:` maintainer". This changes a guard test, so the PR needs the `guard-change-approved` label, which only the owner applies.
- Disabling or deleting the rule releases the claim and keeps the dates, as today.
- Survey apply, ServiceNow sync, platform migration and bulk edit already go through `effective_lock` and keep working once it recognises the core owner; each gets a test with a core-owned card.
- The orphan sweep finds claims by querying cards for the `core:automations` owner, so the extension's `maintained_types` setting is not ported.

### Settings

Small keys in `app_settings.general_settings`, written key-scoped in SQL, never a read-modify-write of the whole blob. Today each caller writes its own key-scoped statement inline (`ppm_timeline.py`, `relation_lifecycle_sweep.py`, `ppm_field_settings.py`, `extensions/jobs.py`); PR 1 adds a small core helper (`services/general_settings.py`: get and set of named keys in one statement) and Automations uses that. The existing callers are left alone:

| Key | Meaning | Default |
|---|---|---|
| `automations.fallback_user_id` | Who receives to-dos, notifications, role assignments and risk ownership when a reference resolves to nobody | none |
| `automations.max_cards_per_scan` | Cards a scheduled scan checks | 2,000 |
| `automations.notify_window_minutes` | Grouping window for event notifications | 15 |
| `automations.webhook_allow_hosts` | Hosts a webhook may call | empty (webhooks off) |
| `automations.webhook_secrets` | Named signing secrets, encrypted | empty |

None of them is read at boot, so nothing is added to `/settings/bootstrap`. There is no module switch: the page appears for whoever holds `automations.view`, and an instance with no enabled rule does no work per event beyond one in-memory check.

### Workspace transfer

- **Rules travel; everything else stays local.** `automations_rules` becomes an `EntitySection` of the workspace bundle. The columns `enabled`, `last_run_at` and `last_outcome` are excluded from the sheet, and `enabled` defaults to false, so every imported rule arrives **paused**, whatever it was at the source (the precedent is content-pack surveys arriving as drafts): an import can never start writing cards, e-mailing people or calling out.
- Rules keep their id, like every module row. The generic engine skips a row whose id already exists on the destination, so a rule already there is left exactly as it is, on or paused; a re-import is all-skip.
- A rule's `definition` holds ids: specific cards, tags and users. It is declared id-bearing with a rewrite in `workspace_io/remap.py` (cards and tags through the id map, users by e-mail). A reference that cannot be resolved on the destination is left in place and shows up as a validation problem on the rule, which blocks enabling until fixed.
- `created_by` / `updated_by` are user foreign keys, remapped by e-mail.
- Runs, holds, notification queue and state, survey reminder counts and lifecycle ownership are instance-local by design; each model says so in a comment and the feature map lists them as not covered.
- All `automations.*` settings are instance-local and added to the secret-strip lists (the fallback person is a local user, the allowlist and secrets are credentials of this instance).
- Until the PR that adds the section, the tables are declared instance-local in the same comment, so the checklist is answered in every PR that adds a table.

### Demo data

`seed_demo_automations.py`, key `automations` in `seed_markers`, called from `_migrate_and_seed` with the other demo seeders:

- Each PR seeds only rules its own actions can run, each under its own marker key, so a demo stack seeded by an earlier version gets the later rules too: PR 1 `automations` (five rules built from card, people and governance actions, among them a nested AND/OR group and a relation trigger), PR 2 `automations_templates` (the templates the demo metamodel can run), PR 3 `automations_surveys` (a weekly schedule that sends a survey), PR 5 `automations_lifecycle` (one lifecycle rule).
- **All paused**: a demo stack never writes cards, never e-mails and never calls out because of them, and the browser tests of other features are not disturbed by rules firing.
- Adds a handful of example run rows on demo cards, so Activity, the KPI tiles and the card chip are not empty in the manual's screenshots.
- The extension's **Load demo data / Remove demo data** buttons and its demo ledger are not ported: core demo data comes from `SEED_DEMO`, like every other feature.

### The interface

The extension's UI is one page whose state lives in query strings, with the editor replacing the tabs, a grid whose row actions hide in a right-click menu, and wording taken from the engine. The core version follows the Surveys admin pages (real routes, list page and editor page, tests next to each file) and core's components.

The owner left the look to the agent ("mi lascio al tuo intuito"); no mockup was requested or shown. The text sketches below fix the layout and the wording; the rendered pages are shown to the owner as screenshots from the isolated stack, and accepted or corrected, in each PR's Visual Acceptance before the review chain.

**Routes** (all lazy, all in `ROUTE_PERMISSIONS`):

| Route | Page | Permission |
|---|---|---|
| `/admin/automations` | Rules | view |
| `/admin/automations/activity` | Activity (run log) | view |
| `/admin/automations/templates` | Templates | view |
| `/admin/automations/settings` | Settings | manage |
| `/admin/automations/rules/new` | Rule editor | manage |
| `/admin/automations/rules/:id` | Rule editor (read-only without manage) | view |

The nav entry is `{ labelKey: "admin.automations", icon: "smart_toy", path: "/admin/automations" }` in `ADMIN_ITEM_DEFS`, after Surveys.

**Rules page.** A header with the title and the primary button, four tiles, tabs, then the list.

```
 Automations                                        [ Start from a template ] [ New rule ]
 ┌ Rules 12 ┐ ┌ On 8 ┐ ┌ Runs, 30 days 214 ┐ ┌ Failed, 30 days 2 ┐     tiles filter the list / open Activity
 Rules | Activity | Templates | Settings
 [ Search rules…        ]  All 12 · On 8 · Paused 3 · Needs attention 1     [ Card type ▾ ]
 ┌──────────────────────────────────────────────────────────────────────────────────────┐
 │ ● Application without an owner                                      [ On ●━ ]   ⋮   │
 │   When an Application is updated, if nobody is Business Owner, raise a risk and      │
 │   notify the Technical Owner.                                                        │
 │   ⚡ When updated · ▣ Application · ⚠ Raise a risk · 🔔 Notify      Last run 2 h ago ✓ │
 └──────────────────────────────────────────────────────────────────────────────────────┘
```

- A list of cards, not a data grid: a typical instance has tens of rules, each needs a sentence, and cards reflow on a narrow screen. Each row shows the name, the plain-language sentence, labelled chips (trigger, card type, actions), last run and outcome, the on/off switch and a visible **⋮** menu (Open, Run now, Duplicate, Let it act again, Delete), all reachable by keyboard.
- Status tabs with live counts; **Needs attention** collects rules with problems and rules whose last run failed. Search filters the loaded list on the raw input (no debounce, the list is in memory) and orders matches with `searchRank` / `compareByRank`.
- Turning a rule on from the list opens the same "test it first?" dialog as the editor.
- Empty state: what Automations is in one sentence, **Start from a template** and **New rule**. A load failure shows an error with **Try again**, never an empty list.

**Rule editor.** A page with its own URL, the unsaved-changes guard on every way out, and a two-column layout on wide screens.

```
 ← Rules    [ Application without an owner            ]     Paused ▸ [ Turn on ]  [ Test run ]  [ Save ]
 ┌ 1 · When ───────────────────────────────┐  ┌ In plain words ─────────────────────────┐
 │ Card type [ Application ▾ ]             │  │ When an Application is updated,          │
 │ It starts [ when the card is updated ▾ ]│  │ if nobody is Business Owner,             │
 └─────────────────────────────────────────┘  │ then raise a risk and notify the         │
 ┌ 2 · If ─────────────────────────────────┐  │ Technical Owner.                         │
 │ All of these  ▾                         │  │                                          │
 │ [ Business Owner ▾ ] [ has nobody ▾ ]  ✕│  │ ⚠ 1 thing to fix                         │
 │ + Add condition   + Add group           │  │   · Step 3: choose who owns the risk     │
 └─────────────────────────────────────────┘  └──────────────────────────────────────────┘
 ┌ 3 · Then ───────────────────────────────┐   (sticky; below the steps on a narrow screen)
 │ ① Raise a risk            ↑ ↓ ✕         │
 │ ② Notify people           ↑ ↓ ✕         │
 │ + Add action                            │
 └─────────────────────────────────────────┘
 ▸ More options (description, act once per card, check again every night)
```

- Three numbered steps; the sentence and the list of things to fix stay in view beside them. Each item in the list scrolls to its field. An action card shows every problem it has, not only the first.
- **Schedule** is a small form (every hour / day / week / month / quarter, time, weekday or day), with "Next run: Monday 22 December, 07:00 your time (06:00 UTC)" under it and an **Advanced** switch for the raw five-field expression. The stored value stays the cron string.
- Changing the card type asks before clearing conditions and actions. Deleting a filled condition or action offers **Undo** in a snackbar.
- Pickers are core's: `CardPicker` / `CardMultiPicker`, the user picker, `TagPicker`, `DateField`, `OptionChip`, and the entity-aware label hooks (`useTypeLabel`, `useFieldLabel`, `useOptionLabel`, `useRelationLabel`, `useSubtypeLabel`). Free text (descriptions) renders through `LinkifiedText`. No pinned labels, no raw colours, icons through `MaterialSymbol`.
- **Test run** shows progress, then what the rule *would* do: counts first ("would update 3 cards, raise 2 risks"), then per card. **Turn on** offers "Test it first" as the primary choice.
- **Run now** says what it will do and asks whether to include cards the rule already acted on.

**Activity.** The run log is a dense table that people filter and sort, so it is an AG Grid built to core's grid rules (`displayColumns`, `useColumnFreeze`, `useColumnOrder`, the display-text contract test): started, rule, card, what started it, outcome, summary, link to the Audit Log batch. Filters for rule, outcome and card are in the URL, so the card chip and notifications can link to a filtered view. A row opens a detail dialog with the action lines. Row actions are in a visible menu.

**Templates.** Cards grouped by category. Each shows the sentence the rule would read as, the chips, and **Use this template**. A template the instance cannot run has the button disabled and says what is missing (a card type, a field, a role). Template names and descriptions are i18n keys, not strings from the backend.

**Settings.** Fallback person (user picker), cards per scheduled scan, grouping window, and, with webhooks, allowed hosts and signing secrets, each field with validation messages and a one-line explanation.

**Card header chip.** On a card with runs: "3 automation runs", coloured by the last outcome, linking to Activity filtered on the card. It renders nothing without runs and is not requested at all for a user without `automations.view`. It sits beside the extension slot in the card header row and follows the same `boScoped` gate.

**Wording.** The engine's terms are replaced in the UI and the manual:

| Extension | Core |
|---|---|
| Install (template) | Use this template |
| Runs | Activity |
| Simulate | Test run |
| Enabled / Paused | On / Paused |
| Fire once per card | Act once per card |
| Nightly catch-up | Check again every night |
| Forget what already fired | Let it act again |
| Fire again for cards it already handled | Include cards it already acted on |
| Digest title / grouped notification | Summary title / summary notification |
| Schedule (cron, UTC) | Schedule, with next-run preview; cron under Advanced |
| Webhook | Call another system (webhook) |
| Secret name | Signing secret |
| Keep the lifecycle in step with relations | Lifecycle from relations |

### Internationalisation

- New namespace `automations` (about 800 keys in English), registered with the others; `nav` gains `admin.automations`, `notifications` gains the two preference labels, `admin` gains the audit sentence templates.
- English only in the implementation sessions; `/translate` fills the nine locales before each PR. The extension's translations are **not** copied: its wording is being replaced, its placeholders use a different syntax (`{n}` against core's `{{n}}`), and its plurals are home-made.
- In French a card is « fiche ».

### Manual, rule file, feature map, agents

- `docs/admin/automations.md` (new page, English, then nine siblings via `/translate`), in `mkdocs.yml` next to Surveys, with screenshots registered in `scripts/screenshots/pages.ts` under the two-way contract. The page is rewritten from the extension's README, not translated from it. `docs/guide/notifications.md`, `docs/guide/card-details.md`, `docs/guide/tasks.md` and the glossary get short cross-references. The page is started in PR 1 and completed section by section in the later PRs, because every UI change must update the manual in the PR that makes it.
- `.claude/rules/automations.md` (new, with `paths:` covering the routes, the service package, the models, the frontend feature and the tests) is created in **PR 1**, so the agents that build PR 2 to 5 and the reviewers already load it; each later PR extends it. The rows for `.claude/rules/feature-map.md` (a new feature row, its relations, its "Where to look" row) follow the same rhythm. Both are **proposed to the owner file by file, with the exact lines, and written only after a yes**.
- `.claude/agents/backend-dev.md` and `frontend-dev.md` get their row for the new rule file in PR 1 too, since the row only points at the rule file; again after the owner's yes on the exact lines.
- `.claude/rules/extensions-backend.md` says core owns no decision attribute; the `automation` key changes that. The corrected sentence is proposed to the owner with PR 1.

### The extension on the owner's instance

Before the first deploy of a core that contains Automations, the owner uninstalls the extension in Admin → Extensions; otherwise the menu shows two entries and a card shows two chips. Uninstalling never deletes data: the `ext_automations_*` tables stay in the database, untouched. Removing them is a separate, manual decision. Deploys to that instance happen only on the owner's request, through `scripts/release-local.py`.

## PR split

Each PR: tests of every kind the change needs, browser specs for its pages on the isolated stack, Visual Acceptance, `/translate`, the manual, OpenAPI, VAPT (each adds routes or tables), version bump and changelog.

| PR | Branch | What a person can do after it | Main content |
|---|---|---|---|
| 1 | `feat/automations-1` | Write a rule that reacts to card, relation and to-do events or to a schedule, test it, turn it on, run it, see what it did and roll it back | Tables `rules`, `runs`, `holds`; permissions; vocabulary and validator; conditions; templating; engine, intake, schedule, jobs, batches; card actions (11), stakeholder actions, to-do, risk, decision, stop; the origin `automation` and its core changes; API; Rules, editor, Activity; Settings (fallback person, scan cap) and the settings helper; nav; namespace; demo seed (paused rules built from these actions, example runs); manual page, first version; rule file, feature-map rows and agent rows proposed |
| 2 | `feat/automations-2` | Notify people without flooding them, start from a template, see a card's automation runs on the card | `notify` and grouping (2 tables); notification type and detail view; Templates page with the templates that need nothing later, and their demo seed; card header chip; grouping-window setting; rule file and feature map extended |
| 3 | `feat/automations-3` | Send surveys from rules and remind the people who have not answered | `send_survey`, surveys as a subject, `remind_survey` (1 table, 1 column, 1 notification type); the two survey templates and the survey demo rule; rule file and feature map extended |
| 4 | `feat/automations-4` | Call another system, move rules between instances | webhook helper, allowlist, secrets; the webhook template; workspace transfer of rules; rule file and feature map extended |
| 5 | `feat/automations-5` | Keep lifecycle dates equal to what relations say | Lifecycle from relations: `inherit`, `maintain`, `dirty` (1 table); the core lock owner (backend, frontend and MCP server); template 14 and its demo rule; manual complete; rule file and feature map complete |

On 22 December 2026 the owner split PR 3: surveys stay in PR 3, webhooks and workspace transfer became PR 4, and lifecycle from relations moved to PR 5.

The owner first agreed to three PRs, then approved a fourth for lifecycle from relations (18 December 2026): it is about a third of the backend, it has the hardest concurrency, and it changes a guarded core rule (who may lock lifecycle phases).

## Tests

- **Ported**: the extension's pure backend tests, moved to `backend/tests/services/automations/` with normal imports instead of the stub package; the pure frontend tests (`ruleModel`, `summary`, preferences) rewritten in TypeScript next to their sources.
- **New, backend**: API tests for every route (success, 403, 404 for a hidden card, one rejected input); engine tests on the database fixtures replacing the extension's live test (event run, scan, hold and release, batch and rollback, retry finds what exists, loop guard, publish-before-commit retry, Organization card refused); read-scope tests for runs, card runs, test runs and notification payloads; audit-log tests; webhook helper tests (every refused address class, rebinding, redirect, timeout, signature, missing secret, cost redaction); workspace round-trip with remapped ids and paused arrival; seed tests; migration tests.
- **New, frontend**: a Vitest file next to every component, hook and helper, covering what it renders and its main interaction, including the parts the extension never tested (template gallery, settings, per-action forms, nested groups, value inputs, discard guard, activity row menu).
- **Browser**: specs for creating a rule from scratch, using a template, a test run, turning on, Run now and its Activity row, the card chip, and the notification detail, on the isolated stack.
- **Guards the feature must satisfy**: route auth, API conventions, permission keys, card read scope (static scan and sentinel sweep), audit log, workspace id-bearing columns, timestamp defaults, seed compatibility, lazy routes, route permissions parity, static labels, raw colours, unused i18n keys, grid scans (Activity).
- **Mutation gate**: reported per PR after CI.

## Agent's calls

Decisions the agent took where the owner or the code left a choice. Each can be changed at review.

1. Keep the pure logic and its tests; rewrite only storage and the calls into core (one `gateway.py`).
2. Seven tables, not nine: rule history goes to the Security & admin log, the demo ledger to the seed marker.
3. Notification types are `automation_notice` and `automation_survey_reminder` (core's snake_case), not `automations.notice`.
4. The manual page is `docs/admin/automations.md`, not `docs/guide/automations.md`, because the page sits in the Admin menu next to Surveys, whose page is `docs/admin/surveys.md`.
5. The Rules page is a card list, not a data grid; Activity is a data grid.
6. Real routes for Rules, Activity, Templates, Settings and the editor, instead of one page with query strings.
7. The vocabulary is served by the backend; problems and notes are codes, rendered by the frontend.
8. A run started by a person covers only the cards that person can read; scheduled and event runs cover all.
9. Rules run with system authority and no role, so they cannot write Organization cards.
10. Webhooks are off until hosts are allow-listed; the payload has cost and licence fields redacted; a missing signing secret fails the action.
11. Rules travel in workspace transfer and always arrive paused; all Automations settings stay local.
12. Demo rules are all paused, with example run rows; no Load / Remove demo buttons.
13. The extension's translations are not reused; `/translate` produces the nine locales from the new English.
14. The extension's pacing module and grant gating are not ported.
15. The demo seeder and the Settings page (fallback person, scan cap) arrive in PR 1, earlier than first told to the owner, because PR 1's screenshots and person-addressed actions need them.
16. Schedule matching is the extension's 93-line matcher ported into the package (`automations/cron.py`) with its tests. Core's other cron parser lives in `services/extensions/` and belongs to the extension job runner; Automations does not import it.
17. Stakeholder assign and remove are extracted into `stakeholder_service` so the SDK bridge and Automations share one implementation.
18. A rule's own writes are recognised by a new origin value, `automation`, set through the existing `request_origin` context variable; `WriteActor` is not changed. The rule's name travels on each event through a second context variable, so History keeps showing it after the batch is deleted; the live line says "Automation" without the name.
19. To-dos a rule created are removed by Rollback while still open (one change in `rollback_service`), as they were when the extension created them.
20. A person is never notified about a card they cannot read; the check is made when sending.
21. A rule that already exists on the destination is left untouched by an import (the engine skips it); only new rules arrive, paused.
22. The demo seeder grows with each PR, one marker key per PR.
23. The rule file, the feature-map rows and the agent rows are proposed from PR 1, not only at the end, so the later PRs are built and reviewed with them.
24. The lifecycle lock's core owner is written `core:automations`, so it cannot collide with an extension key.
25. `lifecycle_gate.py` stays in `services/extensions/`: moving it would conflict on every upstream sync.
26. The Admin role is the only one that gets the three permissions by default; `automations.manage` lets its holder make rules change any card.
27. Batches rotate at 400 writes, the extension's value.

28. `create_todo`, `sync_owner_todo` and `create_risk` gain an optional list to defer their notifications, so a rule never sends e-mail with a database session open.
29. A Run now or test-run job starts in a clean context, and the read scope that limits its cards is fixed in the request that started it.
30. The fire key is stored only as a hash on to-dos, risks and decisions (plan review, 18 December 2026: the plain key would give a card's id to people who cannot read the card).
31. The Automations settings are instance-local: their keys join `INSTANCE_LOCAL_GENERAL_KEYS`, so workspace transfer never carries them.
32. The origin chip for `automation` uses the icon `bolt`; `smart_toy` stays the menu icon and is already the MCP origin's icon.
33. A to-do a rule creates is marked `external_source = "core:automations"`, not `"automation"` (task review, 18 December 2026): an extension's to-dos carry its key in the same column and the extension bridge lets an extension touch the to-dos that carry its key, and `automation` is a valid extension key. A value with a colon can never be one. It is the string PR 5 uses for the lifecycle owner. The origin people see stays `automation`.
34. The lifecycle phase a condition reads is core's own (`current_lifecycle_phase` in `services/lifecycle.py`), not the extension's separate computation (task review, 18 December 2026): a rule sees the phase the card page shows. Two differences from the extension follow. A card whose only lifecycle date is in the future is in that phase, where the extension said it had none. A phase whose date cannot be read counts as set, so a card with only that phase is in it. Both also apply to the "entered phase" and "left phase" conditions: setting only a future date on a phase counts as entering it.
35. The vocabulary the backend returns carries identifiers only, never display text (task review, 18 December 2026): a field is `{path, type, group, source, key?, options?}` and an option is `{key}`. The frontend finds the label: an i18n key for built-in fields, the entity-aware hooks for metamodel fields, options, subtypes, relation types and stakeholder roles.
36. An action the release offers but the caller may not author (a stakeholder action without `automations.grant_roles`) is reported with its own code, `role_permission_required`; `not_available` means only "not in this release".
37. A run row records its subject's card type (`automations_runs.subject_type`), so the run of a card that was later deleted for good can still be hidden from a reader whose role may not see that type (task review, 18 December 2026): without it the row would show the deleted card's former name and id to someone who could never read the card. The filter is the one the event history uses (`ref_clause`).
38. The vocabulary lists which whole-number operators count things (`count_value_ops`), so the sentence reads "at least 3", not "at least 3 days".

Builder check (18 December 2026): two rounds, each by a fresh `spec-plan-reviewer`. Round 1: four blocking findings and sixteen corrections. Round 2, on the corrected text: five blocking findings and seven corrections, all about how existing core code behaves, none about the design. All applied above. None needed the owner beyond the PR count. The corrections of round 2 have not been re-read; the plan review checks them again against the code.
## Feature map coverage

Automations is a new feature; its own rows are proposed for the map at the end of each PR. The spec changes these existing features: Cards & inventory (1), Card page (2), Stakeholders (5), ADR & SoAW (23), Risk Register (24), Surveys & Todos (28), Notifications (29), Live updates (30), Users & auth (33), Settings (34), Audit & history (35), Workspace transfer (36), Extensions (42), MCP server (43), User manual (45), Demo data (46). One row per relation in §2a that starts or ends at one of them, then the §2b rows.

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| 1 Cards & inventory | 10 Costs | Nothing: rule writes go through `card_write_service`, which keeps unseen cost values and recomputes the total as for any writer |
| 1 Cards & inventory | 27 Calculations | Nothing: a rule's card write reruns calculations through the same path; the manual says a rule edit can move calculated fields |
| 1 Cards & inventory | 8 Data quality & flags | Nothing: rule writes rescore through the write path |
| 1 Cards & inventory | 6 Org chart & cones | Rule writes carry no role, so Organization cards are refused; validator warning added |
| 1 Cards & inventory | 17 Data Modeller | Nothing: `archive_card` uses `archive_card_set`, which already removes business-object rows |
| 1 Cards & inventory | 12 PPM / Initiatives | Nothing: a rule that sets a PPM-mapped Initiative date is refused by the write path and the run is recorded as failed with that reason |
| 1 Cards & inventory | 29 Notifications | Nothing in the types; a rule's card write notifies subscribers as any write does. The manual says so |
| 1 Cards & inventory | 42 Extensions | PR 5: the lifecycle lock gains a core owner (`core:automations`); extension-contributed fields are kept because updates merge attributes |
| 1 Cards & inventory | 4 Relations | Nothing: `create_related_card` and `link_relation` go through `upsert_relation` and `relation_orientation` |
| 1 Cards & inventory | 9 Global search | Nothing: no search surface changes |
| 1 Cards & inventory | 35 Audit & history | Card events from rules carry origin `automation` and `data["automation"]` (rule id and name), stamped by the event bus; the `changes` payload shape is unchanged; History shows "Automation: <rule>" |
| 2 Card page | 13 BPM | Nothing: no BPM tab change |
| 2 Card page | 12 PPM / Initiatives | Nothing: the PPM page renders the card content and so shows the new chip; gated the same way |
| 2 Card page | 23 ADR & SoAW | Nothing in the tab: decisions filed by a rule appear as drafts. Behind it, decisions gain a core-owned attribute `automation`, dropped by duplicate and revise |
| 2 Card page | 24 Risk Register | Nothing in the tab; risks raised by a rule appear with source Automation |
| 2 Card page | 25 TurboLens & Compliance | Nothing |
| 2 Card page | 21 Reports | Nothing |
| 2 Card page | 10 Costs | Nothing |
| 2 Card page | 11 Licensing | Nothing |
| 2 Card page | 26 EOL | Nothing: conditions read EOL status through `eol_service.resolve_eol_statuses` |
| 2 Card page | 8 Data quality & flags | Nothing |
| 2 Card page | 27 Calculations | Nothing |
| 2 Card page | 30 Live updates | Rule writes publish card events with the card id, so an open card refreshes. The "who changed what" line gains a subject for the new channel and says "Automation" (`liveChangeSummary.ts`, `CardDetailContent.tsx`, new i18n key) |
| 2 Card page | 4/5/7/28/29/31/35 Relations, Stakeholders, Tags, Todos, Comments, Resources, History | To-dos tab shows origin Automation; History shows the rule as the writer; others unchanged |
| 2 Card page | 42 Extensions | PR 2: a core chip sits beside the header slot in the same row; the slot contract is unchanged |
| 3 Metamodel admin | 5 Stakeholders | Nothing: rules read role definitions through `roles_for_type`; a role removed from a type shows as a problem on the rule |
| 3 Metamodel admin | 42 Extensions | Nothing |
| 4 Relations | 1 Cards & inventory | Nothing: the relation-lifecycle sweep is unchanged; PR 5 reads relation dates only |
| 5 Stakeholders | 8 Data quality & flags | Nothing: the extracted assign / remove keeps the rescore |
| 5 Stakeholders | 6 Org chart & cones | Nothing: the extracted functions keep the organization-chart read |
| 5 Stakeholders | 33 Users & auth | A rule can give a role, hence card permissions: authoring needs `automations.grant_roles` |
| 6 Org chart & cones | 1 Cards & inventory | Nothing |
| 6 Org chart & cones | 34 Settings | Nothing |
| 8 Data quality & flags | 5 Stakeholders | Nothing: the score still counts required roles; a rule that assigns or removes a role rescores through the extracted functions |
| 9 Global search | 1 Cards & inventory | Nothing |
| 10 Costs | 2 Card page | Nothing |
| 10 Costs | 36 Workspace transfer | Nothing |
| 11 Licensing | 42 Extensions | Nothing |
| 12 PPM / Initiatives | 1 Cards & inventory | Nothing |
| 12 PPM / Initiatives | 28 Surveys & Todos | Nothing: to-do columns unchanged; one new origin value |
| 12 PPM / Initiatives | 29 Notifications | Nothing |
| 12 PPM / Initiatives | 2 Card page | The PPM initiative page shows the chip because it renders the card content |
| 12 PPM / Initiatives | 24 Risk Register | Nothing |
| 12 PPM / Initiatives | 34 Settings | Nothing |
| 13 BPM | 28 Surveys & Todos | Nothing |
| 13 BPM | 29 Notifications | Nothing |
| 15 Catalogues & principles | 1 Cards & inventory | Nothing: catalogue imports publish `card.created`, so rules on that trigger fire for imported cards; the manual says so |
| 17 Data Modeller | 1 Cards & inventory | Nothing |
| 21 Reports | 23 ADR & SoAW | Nothing: the EA delivery report lists a rule-filed draft like any draft |
| 22 Dashboards | 1 Cards & inventory | Nothing: saved inventory views are untouched |
| 23 ADR & SoAW | 28 Surveys & Todos | Nothing: a rule files drafts only, so no signer to-do |
| 23 ADR & SoAW | 29 Notifications | Nothing: a draft sends no sign notification |
| 23 ADR & SoAW | 18 Diagrams | Nothing: a rule links no diagram to a decision |
| 23 ADR & SoAW | 12 PPM / Initiatives | Nothing: a rule files decisions, never a SoAW |
| 25 TurboLens & Compliance | 23 ADR & SoAW | Nothing: architect commit calls the same `create_decision`, whose signature is unchanged; it sets no `automation` key |
| 24 Risk Register | 25 TurboLens & Compliance | Nothing |
| 24 Risk Register | 28 Surveys & Todos | Nothing: a rule-raised risk gets its owner to-do through `sync_owner_todo` |
| 24 Risk Register | 29 Notifications | Nothing: `risk_assigned` is sent by `create_risk` as for any risk |
| 25 TurboLens & Compliance | 1 Cards & inventory | Nothing |
| 25 TurboLens & Compliance | 29 Notifications | Nothing |
| 26 EOL | 35 Audit & history | Nothing |
| 27 Calculations | 35 Audit & history | Nothing: Automations batches are a new origin beside fill runs |
| 28 Surveys & Todos | 5 Stakeholders | Nothing: `send_survey` targets by role through `resolve_targets` |
| 28 Surveys & Todos | 1 Cards & inventory | Nothing: applying answers is unchanged and stays a human act |
| 28 Surveys & Todos | 10 Costs | Nothing |
| 28 Surveys & Todos | 11 Licensing | Nothing |
| 28 Surveys & Todos | 8 Data quality & flags | Nothing |
| 28 Surveys & Todos | 29 Notifications | `todo_assigned` and `survey_request` unchanged; new type `automation_survey_reminder` |
| 29 Notifications | 42 Extensions | Nothing: extension channels and declared types are untouched; the detail dialog gains a core section beside the slot |
| 29 Notifications | 30 Live updates | Nothing: the bell is fed as before |
| 30 Live updates | 1 Cards & inventory | Nothing: every rule write publishes a card event |
| 30 Live updates | 17 Data Modeller | Nothing: the change feed's business-object filter is untouched |
| 30 Live updates | 43 MCP server | Nothing: the stream's MCP-session check is untouched |
| 30 Live updates | 44 Deploy | Nothing new: the Automations intake is in-process too, correct with one backend replica like the watch registry |
| 31 Documents & resources | 42 Extensions | Nothing: Automations stores no resource rows |
| 32 Web portals | 5 Stakeholders | Nothing |
| 32 Web portals | 33 Users & auth | Nothing |
| 33 Users & auth | 40 Custom locales | Nothing |
| 33 Users & auth | 8 Data quality & flags | Nothing |
| 34 Settings | 10 Costs | Nothing |
| 34 Settings | 41 AI features | Nothing |
| 34 Settings | 29 Notifications | Nothing |
| 34 Settings | 42 Extensions | Nothing |
| 36 Workspace transfer | 16 ArchiMate | Nothing |
| 36 Workspace transfer | 18 Diagrams | Nothing |
| 41 AI & ServiceNow | 1 Cards & inventory | Nothing: ServiceNow writes publish card events, so rules fire on them; the manual says so |
| 41 AI & ServiceNow | 42 Extensions | PR 5: ServiceNow respects the lock whoever owns it, through `lifecycle_gate` |
| 42 Extensions | 1 Cards & inventory | The stakeholder sequence moves from the bridge into `stakeholder_service`; the bridge calls it. Events written by an extension still trigger rules; events written by a rule are still delivered to extensions |
| 42 Extensions | 36 Workspace transfer | Nothing: content packs cannot ship rules (the sheet is not in `CONTENT_ALLOWED_SHEETS`) |
| 42 Extensions | 23 ADR & SoAW | Nothing: the decisions bridge still accepts only `ext.{own key}.*` attributes, so an extension cannot set or forge the `automation` key |
| 42 Extensions | 24 Risk Register | Nothing: `source_type` gains a fourth value beside `extension` |
| 42 Extensions | 28 Surveys & Todos | Nothing: to-do origin gains `automation` beside `extension` |
| 42 Extensions | 18 Diagrams | Nothing |
| 42 Extensions | 16 ArchiMate | Nothing |
| 42 Extensions | 43 MCP server | Nothing: extension tools are untouched |
| 46 Demo data | 25 TurboLens & Compliance | Nothing |
| 46 Demo data | 23 ADR & SoAW | Nothing |
| 46 Demo data | 13 BPM | Nothing |
| 34 Settings / module flags (§2b) | — | No module switch for Automations; five key-scoped settings; settings writes are audited |
| 36 Workspace transfer (§2b) | — | Covers: automation rules (arrive paused, ids remapped). Does not cover, by design: runs, holds, notification queue and state, reminder counts, lifecycle ownership, Automations settings and secrets |
| 43 MCP server (§2b) | — | No tool for Automations, by decision. An MCP card write triggers rules like any write. PR 5: the lifecycle tool and the card reads show the lock's owner label when the owner is core |
| 42 Extensions, grants (§2b) | — | Nothing: no grant or bridge added; SDK versions unchanged |
| 38 Excel import/export (§2b) | — | No Excel for Automations. An Excel import publishes card events, so rules fire on imported cards; grouping keeps notifications to one summary |
| 39 REST / OpenAPI / OData (§2b) | — | New path group `/automations` in `docs/api/openapi.json`; no OData |
| 35 Audit log / history / rollback (§2b) | — | Audit guard lists `automations.py`; new audit item kinds; batches with origin `automation` roll back what rollback already supports, plus to-dos a rule created while they are still open (one change in `rollback_service`); the Audit Log origin filter gains the value; notifications already sent stay |
| 30 Live updates (§2b) | — | Admin pages stay outside live updates; the card chip refreshes with the card; the live line names the new channel "Automation" |
| 40 Custom locales (§2b) | — | The `automations` namespace is part of the UI strings a custom language translates |
| 44 Deploy (§2b) | — | No new environment variable. Engine state is in-process: correct with one backend replica, like the card watch |
| 45 User manual (§2b) | — | New admin page `automations` with screenshots; cross-references from notifications, card details, tasks |
| 46 Demo data (§2b) | — | Covers automation rules (paused) and example runs |
| 37 Platform migration (§2b) | — | Nothing: a LeanIX import publishes card events like any import |
