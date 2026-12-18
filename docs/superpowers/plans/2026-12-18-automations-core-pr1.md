# Automations in core, PR 1 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task, with the project's named agents (`backend-dev`, `frontend-dev`, `e2e-tester`). Subagents never commit: the calling session commits after each task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A person with `automations.manage` can write a rule that reacts to card, relation and to-do events or to a schedule, test it, turn it on, run it, see what it did in Activity and roll it back.

**Architecture:** A new core package `backend/app/services/automations/` holds the rules engine. The extension's pure modules are ported with their tests; its storage (`store.py`) becomes ORM models plus `repository.py`, and every SDK-context call becomes a call on `gateway.py`, the only module that calls other core services. A lifespan relay feeds events to one worker; a minute tick runs schedules. The UI is a new TypeScript feature folder `frontend/src/features/automations/` with real routes under `/admin/automations`.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, Alembic, pytest; React 19, MUI 6, AG Grid, Vitest, Playwright; MkDocs.

**Status:** reviewed against the spec and the code by a fresh `spec-plan-reviewer` on 18 December 2026 (6 blocking findings, 13 corrections, all applied; the applied text was not re-read). Not yet seen by the owner.

**Spec:** `docs/superpowers/specs/2026-12-18-automations-core-design.md` (approved 18 December 2026). This plan covers the row "PR 1" of its "PR split". PR 2, 3 and 4 get their own plans.

**Reference source (read-only, never copied into the repo as a file, never committed):** the vendor extension, called `SRC` below:
`C:\Users\tommaso.chiarella\AppData\Local\Temp\claude\16c28b15685ab832\0f9ccbf8-8ba5-4f6c-b097-56fefd47ce16\scratchpad\automations-src`
`SRC/backend/turbo_ext_automations/` (Python), `SRC/backend/tests/`, `SRC/frontend/src/` (JSX), `SRC/frontend/test/`. "Port" means: rewrite the named file in its core location following the spec's Names table, the project's lint rules and TypeScript for the frontend. If the folder is gone, stop and tell the calling session.

## Global Constraints

- No reference to the extension anywhere: no `ext`, `ext.`, `ext_`, "extension", "install", "plug-in", SDK, manifest, grant or licence in tables, permissions, routes, settings keys, notification types, links, log names, i18n keys, UI text or docs of this feature.
- Tables `automations_*`; permissions `automations.view`, `automations.manage`, `automations.grant_roles`; API under `/api/v1/automations`; pages under `/admin/automations`; settings keys `automations.<name>`; logger `app.services.automations`; origin `automation`; mutation batch `tool_name="automation"`, `origin="automation"`.
- No import from `app.services.extensions` inside `app/services/automations/` (PR 4 will import `lifecycle_gate` only). No core file is moved.
- `SDK_VERSION` (1.5) and `UI_SDK_VERSION` (1.19) are not touched.
- ORM only, no raw SQL. Every new table: UUID key, `created_at` / `updated_at` with `server_default=sa.func.now()`.
- No database session is held across non-database work; a helper never commits a session it was handed.
- Rules write with `WriteActor(user_id=None, display_name="Automation: <rule name>")`; `WriteActor` is not changed.
- A rule's own writes never trigger rules (events whose `data["origin"]` is `automation` are refused by the intake).
- Limits, kept from the extension: group depth 2, 50 members a group, 25 actions, name 200 characters, template text 4,000 characters, batch rotation at 400 writes, scan page 100 cards, scan cap default 2,000 (setting 100 to 20,000), test-run cap 5,000, jobs kept 15 minutes, at most 200 jobs, intake queue 5,000 drop-oldest.
- PR 1 offers these actions only: `set_field`, `clear_field`, `set_lifecycle_date`, `set_subtype`, `set_parent`, `set_name`, `set_description`, `set_tags`, `create_related_card`, `link_relation`, `archive_card`, `assign_stakeholder`, `remove_stakeholder`, `create_todo`, `create_risk`, `update_risk`, `create_decision`, `stop`. Triggers: the eight kinds except `maintain`. Subjects: card types only (no surveys).
- Frontend: TypeScript, MUI 6, tokens from `theme/tokens.ts`, `MaterialSymbol` icons, `api.*` client, request hooks (`useApiQuery`, `useAbortableEffect`), `CardPicker` / `CardMultiPicker`, entity-aware label hooks, `LinkifiedText` for free text, no pinned labels. English strings only, in `frontend/src/i18n/locales/en/`; no other locale file is opened.
- Wording (spec, "Wording"): Activity, Test run, On / Paused, Act once per card, Check again every night, Let it act again, Include cards it already acted on, Schedule with next-run preview.
- Never lower a guard: the guard edits this PR needs (`NOT_AN_ADMIN_ACTION`, `UNMAPPED_PARAMS` in the sentinel sweep, the `Adrs.attributes` reason in `test_workspace_io_id_bearing_columns.py`) are listed in Task 26 for the owner's `guard-change-approved` label.
- The fire key (`<rule id>:<card id>:<episode>`) is never stored on a to-do, a risk or a decision: only its hash is (`episodes.short_ref`).
- Version: `/VERSION` 2.247.0 → 2.248.0, with a `## [2.248.0] - <date>` heading in `CHANGELOG.md`.

## Review Focus

1. A card write whose event reaches the worker before the writer commits: the rule must still see the change (one retry after two seconds), and must not act twice.
2. A rule action that fails halfway through its list: the run is `failed`, later actions do not run, the card is still held, and Rollback of the batch undoes what was written.
3. A person with `automations.view` but no read access to a card: no run row, count, name or id of that card in `/runs`, `/runs/{id}`, `/overview` or a job result.
4. A rule that changes its own subject on `card.updated`: no loop (its own event is refused), and a second user edit later is evaluated normally.
5. A backend restart while a scan runs: no duplicate to-do, risk or decision for a card already handled (fire key lookup), and the job is reported as lost, not as done.

## File Structure

Backend, new:

| File | Responsibility |
|---|---|
| `backend/app/models/automation_rule.py`, `automation_run.py`, `automation_hold.py` | The three tables of PR 1 |
| `backend/alembic/versions/226_automations_core.py` | Creates them |
| `backend/app/schemas/automations.py` | Request and response models |
| `backend/app/api/v1/automations.py` | Routes (controller only) |
| `backend/app/services/general_settings.py` | Key-scoped get / set on `app_settings.general_settings` |
| `backend/app/services/automations/__init__.py` | Package marker, logger name |
| `.../model.py` | Vocabulary, limits, validator (problems as codes) |
| `.../conditions.py`, `templating.py`, `episodes.py`, `batching.py`, `cron.py`, `jobs.py` | Ported pure modules |
| `.../repository.py` | ORM reads and writes of the feature's tables |
| `.../gateway.py` | The only caller of other core services |
| `.../actions.py` | One executor per action kind |
| `.../engine.py` | `run_rule`, `scan`, `handle_event` |
| `.../intake.py` | Bus relay and worker |
| `.../schedule.py` | The minute tick |
| `.../settings.py` | The feature's settings (names, defaults, clamps) |
| `backend/app/services/seed_demo_automations.py` | Demo rules and example runs |

Backend, changed: `models/__init__.py`, `models/provenance.py`, `core/permissions.py`, `api/v1/router.py`, `api/v1/cards.py`, `main.py`, `services/event_bus.py`, `services/todo_service.py`, `services/risk_service.py`, `schemas/risk.py`, `services/stakeholder_service.py`, `services/extensions/data_service.py`, `services/rollback_service.py`, `services/adr_service.py`, `services/audit_changes.py` (item kinds and builder), `services/workspace_io/secrets.py`, `docs/api/openapi.json`.

Frontend, new (`frontend/src/features/automations/`), each with a `*.test.ts(x)` beside it: `api.ts`, `useVocabulary.ts`, `ruleModel.ts`, `summary.ts`, `schedule.ts`, `AutomationsLayout.tsx`, `RulesPage.tsx`, `RuleCard.tsx`, `TurnOnDialog.tsx`, `RuleEditorPage.tsx`, `WhenStep.tsx`, `SchedulePicker.tsx`, `ConditionBuilder.tsx`, `ValueInput.tsx`, `refs.tsx`, `ActionsEditor.tsx`, `actionForms.tsx`, `PlainWordsPanel.tsx`, `useJob.ts`, `TestRunDialog.tsx`, `RunNowDialog.tsx`, `ActivityPage.tsx`, `RunDetailDialog.tsx`, `SettingsPage.tsx`; `frontend/src/i18n/locales/en/automations.json`.

Frontend, changed: `App.tsx`, `lib/routePermissions.ts` and its test, `layouts/navItems.ts` and the two `AppLayout` tests that pin the admin menu order, `i18n` namespace registration, `types/index.ts`, `components/originMeta.ts`, `features/inventory/InventoryFilterSidebar.tsx`, `filterModelDisplay.ts`, `features/admin/AuditLogFilterSidebar.tsx`, `features/cards/liveChangeSummary.ts`, `features/cards/CardDetailContent.tsx`, `features/cards/sections/HistoryTab.tsx`, `features/admin/securityLogDetails.ts`, the to-do origin and risk source label maps, `en/common.json`, `en/cards.json`, `en/admin.json`, `en/nav.json`.

Other: `docs/admin/automations.md`, `mkdocs.yml`, `scripts/screenshots/pages.ts`, `frontend/e2e/automations-*.spec.ts`, `VERSION`, `CHANGELOG.md`.

## How every task runs

- **Agent:** named in the task. The calling session writes the brief, commits, and never lets the author review its own work.
- **Order of steps in every task:** write the tests listed → run them and see them fail for the stated reason → implement → run them green → `cd backend && ruff format . && ruff check .` (backend tasks) or `cd frontend && npm run lint && npm run lint:biome` (frontend tasks) → the calling session commits.
- **Backend test command:** `./scripts/test.sh <paths without the backend/ prefix>` from the repo root. **Frontend:** `cd frontend && npm run test:run -- <paths>`.
- Before a task that touches a feature, the agent reads that feature's rule files (`.claude/rules/`), listed per task.

---

### Task 1: Origin `automation` and the rule name on events (backend)

**Agent:** backend-dev. **Rules to read:** `db-sessions-events-audit.md`, `api-contracts.md`.

**Files:** Modify `backend/app/models/provenance.py`, `backend/app/services/event_bus.py`, `backend/app/api/v1/cards.py` (the `created_via` query pattern and the filter's description text beside it). Test: `backend/tests/services/test_event_bus.py`, `backend/tests/api/test_cards_origin_filter.py` (new).

**Interfaces — Produces:**
- `provenance.ORIGIN_VALUES = ("web", "mcp", "api", "ext", "system", "automation")`
- `event_bus.request_automation: ContextVar[dict[str, str] | None]` (default `None`), holding `{"rule_id": str, "rule_name": str}`
- `publish` stamps `data["automation"] = request_automation.get()` when it is set and the key is absent, next to the existing impersonation stamp.

- [ ] **Step 1: tests.** `test_publish_stamps_automation_rule`: with `request_origin="automation"` and `request_automation={"rule_id": "r1", "rule_name": "R"}`, the persisted `Event.data` has `origin == "automation"` and `automation == {"rule_id": "r1", "rule_name": "R"}`. `test_publish_without_rule_adds_no_key`: no `automation` key. `test_created_via_filter_accepts_automation`: `GET /cards?created_via=automation` → 200; `?created_via=bogus` → 422.
- [ ] **Step 2:** run `./scripts/test.sh tests/services/test_event_bus.py tests/api/test_cards_origin_filter.py` — the three new tests fail (unknown name `request_automation`, 422).
- [ ] **Step 3:** implement the three changes.
- [ ] **Step 4:** run the same command — green. Ruff. Commit `Add the automation origin and the rule stamp on events`.

### Task 2: Key-scoped settings helper

**Agent:** backend-dev. **Rules:** `settings-and-seed.md`.

**Files:** Create `backend/app/services/general_settings.py`, `backend/tests/services/test_general_settings.py`.

**Interfaces — Produces:**
- `async def get_keys(db: AsyncSession, names: Sequence[str]) -> dict[str, Any]` — one SELECT of the named top-level keys; a missing key is absent from the result.
- `async def set_keys(db: AsyncSession, values: Mapping[str, Any]) -> None` — one UPDATE using JSONB `||` (the statement shape of `relation_lifecycle_sweep.py` and `ppm_timeline.py`); a value of `None` removes the key; flushes, never commits. `||` alone would store a JSON `null`, so the statement is `(general_settings - <removed keys>) || <set values>`.

- [ ] **Step 1: tests.** `test_set_keys_leaves_other_keys_alone` (seed the blob with `{"a": 1}`, set `{"b": 2}`, blob is `{"a": 1, "b": 2}`); `test_set_keys_none_removes`; `test_get_keys_returns_only_named`; `test_concurrent_writers_do_not_lose_keys` (two sessions each set a different key, both survive after both commit).
- [ ] **Step 2:** run `./scripts/test.sh tests/services/test_general_settings.py` — fails, module missing.
- [ ] **Step 3:** implement. Existing inline writers are not refactored.
- [ ] **Step 4:** green. Ruff. Commit `Add a key-scoped helper for general settings`.

### Task 3: To-do origin, risk source, deferred notifications, to-do rollback

**Agent:** backend-dev. **Rules:** `surveys.md`, `risk-register.md`, `db-sessions-events-audit.md`.

**Files:** Modify `backend/app/services/todo_service.py`, `backend/app/services/risk_service.py`, `backend/app/schemas/risk.py`, `backend/app/services/rollback_service.py`. Tests: `tests/services/test_todo_service.py`, `tests/services/test_risk_service.py`, `tests/services/test_rollback_service.py`, `tests/services/test_db_session_holding.py`. Neither `risks.source_type` nor the to-do origin has a database CHECK or enum, so no migration is needed for the new values.

**Interfaces — Produces:**
- `TODO_ORIGINS` gains `"automation"`; `derive_origin` returns it when `external_source == todo_service.AUTOMATION_SOURCE` (`"core:automations"`, a value no extension key can take; see Agent's calls 12), tested **before** the branch that returns `"extension"`.
- `create_todo(..., deferred_notifications: list | None = None)`, `sync_owner_todo(..., deferred_notifications: list | None = None)` and `create_risk(..., deferred_notifications: list | None = None)` (which passes it to the `sync_owner_todo` it calls and to its own `risk_assigned` notification): when a list is given, the notification payloads are appended to it (the shape `card_write_service.update_card` already uses) instead of calling `create_notification`; `None` keeps today's behaviour.
- `SourceLiteral` and `SOURCE_VALUES` gain `"automation"`; the source coercion in `risk_service.py` accepts it.
- `rollback_service._plan_todo_created` also plans the delete when the event's `data["origin"] == "automation"`, under the same two conditions as today (to-do still open, not `is_system`).

- [ ] **Step 1: tests.** `test_derive_origin_automation` (external_source `core:automations`, no creator → `automation`; external_source `automation` → `extension`; external_source `foo` → `extension`, unchanged). `test_create_todo_defers_notification` (list given: nothing sent, list has one payload for the assignee). `test_sync_owner_todo_defers_notification`. `test_create_risk_defers_notification` (list given: no `risk_assigned` sent, the list holds it). `test_create_risk_accepts_automation_source`. `test_rollback_deletes_open_automation_todo`, `test_rollback_keeps_completed_automation_todo`, `test_rollback_keeps_person_todo` (origin `web`: still declined). In `test_db_session_holding.py`: `test_automation_todo_notification_sent_after_commit` is added in Task 10, not here.
- [ ] **Step 2:** run the three service test files — the new tests fail.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** green; also run `tests/api/test_todos.py tests/api/test_risks.py` unchanged and green. Ruff. Commit `Let to-dos and risks carry the automation origin`.

### Task 4: Stakeholder assign and remove in `stakeholder_service`

**Agent:** backend-dev. **Rules:** `card-read-scope.md`, `extensions-sdk-bridges.md`.

**Files:** Modify `backend/app/services/stakeholder_service.py`, `backend/app/services/extensions/data_service.py` (`ExtensionData.assign_stakeholder` / `remove_stakeholder` call the new functions). Test: `tests/services/test_stakeholder_service.py`.

**Interfaces — Produces** (flush, never commit; raise `StakeholderWriteError(ValueError)`, which the bridge turns into `ExtensionDataError` with the same message, as it does for `tag_service.TagWriteError`):
- `async def assign_stakeholder(db, *, card_id: uuid.UUID, user_id: uuid.UUID, role: str, actor_id: uuid.UUID | None, check_card_type: Callable[[str], None], event_extra: dict | None = None) -> tuple[Stakeholder, bool]` — the row (existing or new) and whether it was created.
- `async def remove_stakeholder(db, *, card_id: uuid.UUID, user_id: uuid.UUID, role: str, actor_id: uuid.UUID | None, check_card_type: Callable[[str], None], event_extra: dict | None = None) -> bool` — `True` when a row was removed; refuses to remove the last eligible holder of a required role (the existing guard).
- `check_card_type` is called with the card's type at each point where the bridge calls `_require_organization_admin` today (before and after the locks); the bridge passes that method, the Automations gateway passes a function that refuses `Organization`. `event_extra` is merged into the event as `extra=` (the bridge passes `{"ext": key}`, the gateway nothing).
- The body is the sequence in `ExtensionData.assign_stakeholder` / `remove_stakeholder` (`data_service.py`, the two `op` closures), moved, not rewritten; the bridge keeps id parsing, `_to_ext_stakeholder` and `_write`.

- [ ] **Step 1: tests.** `test_assign_is_idempotent`, `test_assign_refuses_role_not_on_type`, `test_remove_refuses_last_required_holder`, `test_assign_publishes_event_and_rescores`, `test_check_card_type_refusal_writes_nothing`, `test_event_extra_reaches_the_event`.
- [ ] **Step 2:** run `./scripts/test.sh tests/services/test_stakeholder_service.py` — fails, functions missing.
- [ ] **Step 3:** move the sequence; make the bridge call it.
- [ ] **Step 4:** green; `tests/services/test_extension_card_context_bridge.py` passes **unchanged**. Ruff. Commit `Share stakeholder assign and remove between the bridge and core`.

### Task 5: Decision attribute `automation`

**Agent:** backend-dev. **Rules:** `extensions-backend.md`, `workspace-transfer.md`.

**Files:** Modify `backend/app/services/adr_service.py` (the two places that copy `attributes`, in duplicate and revise), `backend/tests/services/test_workspace_io_id_bearing_columns.py` (the reason text of `("Adrs", "attributes")`). Tests: `tests/services/test_adr_service.py`, `tests/api/test_adr.py`, `tests/services/test_extension_adr_bridge.py`.

- [ ] **Step 1: tests.** `test_duplicate_drops_automation_key`, `test_revise_drops_automation_key` (other keys such as `ext.foo.bar` are still copied). `test_update_adr_still_refuses_automation_key_from_client` (PATCH with `attributes: {"automation": {...}}` → 422 or 400, as today for any non-`ext.` key). `test_bridge_still_refuses_automation_key`.
- [ ] **Step 2:** run the three files — the two copy tests fail.
- [ ] **Step 3:** implement; rewrite the allowlist reason to: "an extension's own ext.<key>.* bag, or core's `automation` key (a rule id, preserved by transfer, and a fire key meaningful only on the instance that ran it)".
- [ ] **Step 4:** green, including `tests/services/test_workspace_io_id_bearing_columns.py`. Ruff. Commit `Keep the automation key off copied decisions`.

### Task 6: Models, migration 226, permissions

**Agent:** backend-dev. **Rules:** `workspace-transfer.md`, `settings-and-seed.md`.

**Files:** Create the three model files and `backend/alembic/versions/226_automations_core.py`; modify `backend/app/models/__init__.py`, `backend/app/core/permissions.py`. Tests: `tests/services/test_alembic_226_automations_core.py` (pattern of the nearest existing `test_alembic_*`), `tests/services/test_permission_keys_guard.py` (existing).

**Interfaces — Produces:**
- `AutomationRule` (`automations_rules`): `id`, `name String(200)`, `description Text default ""`, `subject_type String(100)`, `enabled Boolean server_default false`, `definition JSONB` (`{"trigger", "conditions", "actions", "options"}`), `template_key String(100) null`, `last_run_at`, `last_outcome String(20) null`, `created_by` / `updated_by` (FK `users.id`, `SET NULL`), timestamps.
- `AutomationRun` (`automations_runs`): `id`, `rule_id` (FK, `CASCADE`), `execution_id UUID`, `subject_id UUID null`, `subject_name String(500) null`, `trigger_kind String(40)`, `state String(20)` (`running` / `done` / `failed`), `batch_id UUID null` (no FK: batches are deleted after 15 days), `summary JSONB default {}`, `error Text null`, `started_at`, `finished_at`; indexes (`rule_id`, `started_at`) and (`subject_id`, `started_at`).
- `AutomationHold` (`automations_holds`): PK (`rule_id` FK `CASCADE`, `subject_id`), `fingerprint String(64)`, `episode String(32)`, `run_id UUID null`, `fired_at`; index on `subject_id`.
- Each model carries the comment: "Instance-local: not part of workspace transfer" (rules too, until PR 3 adds their section).
- `APP_PERMISSIONS` group `automations`: `automations.view` ("See automation rules and their activity"), `automations.manage` ("Create, change, test, run and delete automation rules. A rule can change any card it matches, whatever its author can see"), `automations.grant_roles` ("Write rules that assign or remove a stakeholder role"). No built-in role but Admin gets them.

- [ ] **Step 1: tests.** Migration test: upgrade creates the three tables with the indexes and the `server_default` on both timestamps; downgrade drops them. Permission guard test passes with the three keys registered.
- [ ] **Step 2:** run them — fail.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** green; `tests/services/test_workspace_io_id_bearing_columns.py` and the timestamp-default guard stay green. Ruff. Commit `Add the Automations tables and permissions`.

### Task 7: Port the pure modules

**Agent:** backend-dev.

**Files:** Create `conditions.py`, `templating.py`, `episodes.py`, `batching.py`, `cron.py`, `jobs.py` under `backend/app/services/automations/`, each ported from the file of the same name in `SRC/backend/turbo_ext_automations/`. Tests ported to `backend/tests/services/automations/`: `test_conditions.py`, `test_templating.py`, `test_episodes.py`, `test_batching.py`, `test_cron.py`, `test_jobs.py`, with normal imports (`from app.services.automations import conditions`) instead of the stub package in `SRC/backend/tests/conftest.py`.

**Interfaces — Produces:** the public functions of each vendor module, same names and behaviour (for example `conditions.evaluate`, `evaluate_row`, `fingerprint`, `read_field`, `current_phase`; `episodes.short_ref`; the `jobs` registry with `JobBusy`). The names are whatever each vendor module exports: nothing is renamed, added or dropped, so the ported tests call them unchanged. `pacing.py` is **not** ported.

- [ ] **Step 1:** port the six test files; no assertion is weakened.
- [ ] **Step 2:** run `./scripts/test.sh tests/services/automations` — import errors.
- [ ] **Step 3:** port the six modules. Remove every mention of the extension (docstrings included); logger `app.services.automations`.
- [ ] **Step 4:** green. Ruff (the stricter post-edit hook too). Commit `Port the pure Automations modules with their tests`.

### Task 8: The rule model and validator, with problems as codes

**Agent:** backend-dev.

**Files:** Create `backend/app/services/automations/model.py` (from `SRC/.../model.py`) and `backend/tests/services/automations/test_model.py` (from `SRC/backend/tests/test_model.py`).

**Interfaces — Produces:**
- `@dataclass(frozen=True) class Problem: code: str; path: str; params: dict[str, Any]` with `as_dict()`. `path` locates the field (`"trigger.cron"`, `"conditions.members[1].value"`, `"actions[2].assignee"`).
- `validate_rule(rule: dict, meta: Metamodel, *, available_actions: frozenset[str], available_triggers: frozenset[str]) -> list[Problem]` and `rule_warnings(rule, meta, others) -> list[Problem]`.
- `RELEASED_ACTIONS: frozenset[str]` = the 18 kinds of Global Constraints; `RELEASED_TRIGGERS: frozenset[str]` = the eight kinds except `maintain`; `SURVEY_SUBJECT_RELEASED = False`. A kind outside them is refused with code `not_available`. These replace the extension's grant gating (`ACTION_GRANTS`, the `grants` argument); later PRs grow the sets.
- `action_kinds_available(*, can_grant_roles: bool) -> list[str]`: the released kinds, minus the two stakeholder actions without `automations.grant_roles`.
- `vocabulary(meta, subject_type, *, can_grant_roles) -> dict`: trigger kinds, the field catalogue for the type (path, type, label key or metamodel label, options), `operators` per field type, `no_value_ops`, `list_value_ops`, `int_value_ops`, action kinds with their parameter list, person-ref and card-ref kinds, risk vocabularies, limits. The vendor `model.py` has no such function: its sources are the tables the vendor frontend mirrors by hand in `SRC/frontend/src/ruleModel.js` (`CARD_FIELDS`, `OPERATORS`, `ATTRIBUTE_TYPES`, `NO_VALUE_OPS`, …), which must equal the constants of `model.py`, and the capabilities payload in `SRC/backend/turbo_ext_automations/routes.py` (around line 218). The backend becomes the one source; a test asserts every operator the validator accepts for a field type is in the vocabulary and the reverse.
- Changes from the vendor file: option `chained` removed (a stored `chained` key is ignored and dropped on save); `EOL_SOURCES = ("api", "manual", "custom")`; a rule whose `subject_type` is `Organization` gets the warning code `organization_needs_admin`; every English sentence the validator returned becomes a code. The code list is fixed in this task and exported as `PROBLEM_CODES: frozenset[str]` (Task 16 writes one i18n key per code and a test compares the two sets).

- [ ] **Step 1:** port `test_model.py`; each assertion on a sentence becomes an assertion on `(code, path)`; add `test_chained_is_dropped`, `test_eol_source_custom_is_valid`, `test_unreleased_action_is_refused` (a rule with `notify` → `not_available`), `test_maintain_trigger_is_refused_in_this_release`, `test_organization_subject_warns`, `test_every_problem_the_validator_can_return_is_in_problem_codes`.
- [ ] **Step 2:** run `./scripts/test.sh tests/services/automations/test_model.py` — import error.
- [ ] **Step 3:** port the module.
- [ ] **Step 4:** green. Ruff. Commit `Port the Automations rule model with coded problems`.

### Task 9: Repository

**Agent:** backend-dev. **Rules:** `db-sessions-events-audit.md`.

**Files:** Create `backend/app/services/automations/repository.py`, `backend/tests/services/automations/test_repository.py`.

**Interfaces — Produces** (every function takes `db: AsyncSession` first, flushes, never commits; rules and runs are returned as plain dicts in the shape the vendor `store.py` returned, so the engine port reads the same keys):
- Rules: `list_rules(db, *, enabled: bool | None = None)`, `get_rule(db, rule_id)`, `insert_rule(db, *, data: dict, user_id) -> dict`, `update_rule(db, rule_id, *, data: dict, user_id) -> dict | None`, `set_enabled(db, rule_id, enabled: bool, user_id) -> dict | None`, `delete_rule(db, rule_id) -> bool`, `stamp_rule_outcome(db, rule_id, outcome: str)`.
- Runs: `open_run(db, *, rule_id, execution_id, subject_id, subject_name, trigger_kind) -> uuid.UUID`, `close_run(db, run_id, *, state, summary, error, batch_id)`, `delete_run(db, run_id)`, `list_runs(db, *, rule_id=None, subject_id=None, state=None, limit=200, scope=None)`, `get_run(db, run_id, *, scope=None)`, `run_counts(db, *, days=30, scope=None) -> dict` (`executions`, `failed`, counted by distinct `execution_id`).
- `scope` is a `CardReadScope` (`mode="module"`): rows whose `subject_id` is a card the scope hides are not returned and not counted; rows with no subject are returned.
- Holds: `get_hold`, `record_hold` (upsert on the pair), `release_hold`, `clear_holds(db, rule_id) -> int`, `held_subject_ids(db, rule_id) -> set`, `holding_rule_ids(db, subject_id) -> set`.

- [ ] **Step 1: tests.** One test per function on the database fixtures; `test_list_runs_hides_rows_of_unreadable_cards`, `test_run_counts_ignore_unreadable_cards`, `test_delete_rule_cascades_runs_and_holds`, `test_record_hold_is_an_upsert`.
- [ ] **Step 2:** run — import error.
- [ ] **Step 3:** implement with the ORM.
- [ ] **Step 4:** green. Ruff. Commit `Add the Automations repository`.

### Task 10: Gateway

**Agent:** backend-dev. **Rules:** `card-read-scope.md`, `relations.md`, `db-sessions-events-audit.md`, `risk-register.md`, `surveys.md`.

**Files:** Create `backend/app/services/automations/gateway.py`, `backend/app/services/automations/settings.py`, `backend/tests/services/automations/test_gateway.py`; modify `backend/app/services/workspace_io/secrets.py`; add one test to `tests/services/test_db_session_holding.py`.

**Interfaces — Produces.** The gateway offers what the vendor engine and actions called on the SDK context, with the same call names and the same return fields, so their port is a rename (`ctx.data.x` → `gateway.x`). Return values are frozen dataclasses defined in `gateway.py` (`CardData`, `RelationData`, `StakeholderData`, `EolData`, `TodoData`, `RiskData`, `DecisionData`, `BatchHandle`) with the fields the vendor code reads from the SDK's wire shapes; nothing is imported from `app.services.extensions`. The pattern to follow (read, do not import) is `ExtensionData._write` and `open_batch` in `services/extensions/data_service.py`.
- Reads, each in its own short session: `card_types()`, `relation_types()`, `tag_groups()`, `get_card(card_id)`, `get_cards(ids, *, include_archived=False)`, `search_cards(card_type, *, page, page_size, scope=None)` (active cards of non-hidden types, ordered by name then id; `scope` narrows to what a person can read), `get_relations(card_id)` (in effect today, through `lifecycle_in_effect_sql`), `get_stakeholders_for(card_ids)`, `get_eol_status(card_ids)` (ids read in a session that closes before `resolve_eol_statuses` fetches), `get_card_tags(card_id)`, `get_user(user_id)`.
- `batch(rule: dict, *, label: str) -> AsyncContextManager[BatchHandle]`: creates one mutation batch (`tool_name="automation"`, `origin="automation"`, `actor=None`, summary with `rule_id`, `rule_name`, `label`), sets `request_batch_id`, `request_origin="automation"` and `request_automation` for its body, and deletes the batch on exit when it recorded no write.
- Writes, each in its own short session inside the batch context, `dry_run: bool` on every one (validate, then roll back, no event): `create_card`, `update_card(card_id, patch)` (reads the current `attributes` under the row lock and sends the merged dict; a `None` value deletes the key), `archive_card(card_id, *, cascade_children)`, `upsert_relation`, `set_card_tags(card_id, tag_ids, mode)`, `assign_stakeholder`, `remove_stakeholder` (Task 4), `find_todo(ref)`, `create_todo` (`external_source=todo_service.AUTOMATION_SOURCE`, `external_ref=<ref>`), `find_risk_by_source_ref`, `create_risk` (`source_type="automation"`, `source_ref=<ref>`), `update_risk` (title, description, owner, target date, added cards; never a status), `create_decision` (draft; `attributes={"automation": {"rule_id", "ref"}}`), `find_decision(ref)` (ignores rows that are a revision or a duplicate).
- `<ref>` is always `episodes.short_ref(fire_key)`, the 40-character hash the risk already used: the fire key itself (`<rule id>:<card id>:<episode>`) holds a card id, and to-dos and decisions are returned to people who may not read that card (`todos.py` returns `external_ref`, `adr.py` returns `attributes`), so it is never stored on them. The gateway takes the fire key and hashes it; no caller passes a ready-made ref.
- Card writes use `WriteActor(user_id=None, display_name=f"Automation: {rule_name}")`. A refusal by the write path (Organization card without the Admin role, a PPM-mapped date, a locked lifecycle phase, a validation error) is raised as `gateway.Refused(code: str, message: str)`.
- Every write passes `deferred_notifications` and delivers after its session has committed and closed: the collected payloads are grouped by `notif_type` (one `notification_service.deliver_notification_batch` call per type, since it takes a single type) with `require_card_read=True`, as `cards.py` and `surveys.py` do after their writes.
- `settings.py`: `NAMES = ("fallback_user_id", "max_cards_per_scan")`, `async def load() -> AutomationSettings` and `async def save(values)` over `general_settings.get_keys` / `set_keys` with keys `automations.<name>`; `max_cards_per_scan` clamped to 100..20000, default 2000; `fallback_user_id` must be an active user.
- Both keys are added to `INSTANCE_LOCAL_GENERAL_KEYS` in `backend/app/services/workspace_io/secrets.py`, so workspace transfer neither exports nor imports them (a user id of this instance must not reach another one).

- [ ] **Step 1: tests** (database fixtures). `test_update_card_merges_attributes`, `test_update_card_none_deletes_key`, `test_writes_carry_automation_origin_and_rule` (event `data.origin` and `data.automation`, card `updated_via == "automation"`), `test_batch_groups_writes_and_has_automation_origin`, `test_empty_batch_leaves_no_row`, `test_dry_run_writes_nothing_and_publishes_nothing`, `test_organization_card_is_refused`, `test_create_todo_is_found_by_fire_key`, `test_todo_and_decision_never_store_the_card_id` (neither `external_ref` nor `attributes` contains the subject's id), `test_create_risk_has_automation_source`, `test_risk_notification_is_deferred`, `test_deferred_notifications_are_grouped_by_type_and_check_card_read`, `test_create_decision_is_a_draft_with_the_key`, `test_automation_settings_are_not_exported` (in `tests/services/` beside the workspace-transfer settings tests), `test_search_cards_respects_scope`, `test_search_cards_skips_hidden_types`, `test_settings_clamp_and_default`, `test_fallback_user_must_be_active`. In `test_db_session_holding.py`: `test_automation_write_sends_notifications_after_its_session_closed` (card update and to-do).
- [ ] **Step 2:** run — import error.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** green. Ruff, `python -m mypy app/`. Commit `Add the Automations gateway to core services`.

### Task 11: Actions and engine

**Agent:** backend-dev. **Rules:** as Task 10.

**Files:** Create `actions.py` and `engine.py` under `backend/app/services/automations/` (from `SRC/.../actions.py` and `engine.py`), `backend/tests/services/automations/test_engine.py`, `test_actions.py` (new, database fixtures; they replace `SRC/live-tests/test_engine_live.py`, whose cases are the list to cover).

**Interfaces — Consumes:** Tasks 7 to 10. **Produces:**
- `actions.execute(action: dict, run: RunContext) -> ActionResult` and one executor per released kind; `ActionError(code, params)`; results carry **codes** and structured references (`{"id", "name", "type"}`), never sentences, and never the value of a `cost` field (the summary says which field changed).
- `engine.run_rule(rule, subject, *, trigger_kind, execution_id, event=None, dry_run=False, force=False, batch=None) -> RunOutcome`.
- `engine.scan(rule, *, trigger_kind, dry_run=False, force=False, max_subjects=None, scope=None, progress=None) -> ScanResult`: pages 100 cards, one batch for the scan opened on the first firing card, rotated at 400 estimated writes, closed in a `finally`; `scope` limits the cards (person-started runs).
- `engine.handle_event(message: dict) -> None`: the vendor flow (rules by trigger, holders, subjects, `run_rule`, release pass) under one `execution_id`.
- Left out of the vendor files in this PR: the notify sink, the survey sink, reminders, survey subjects, `dirty`, `maintain`, `inherit_lifecycle`, the rate-cap paths (`RateCapped`, pacer, deferred replay) and the webhook executor.
- Vendor behaviour kept: the first failing action stops the list and the run is `failed`; a hold is recorded even after a failed run; a test run writes no run row and no hold.

- [ ] **Step 1: tests.** `test_event_run_fires_matching_rule`, `test_non_matching_releases_hold`, `test_once_per_card_skips_held_card`, `test_force_ignores_hold`, `test_first_failure_stops_and_marks_failed`, `test_failed_run_still_holds_card`, `test_scan_is_one_batch`, `test_scan_rotates_batch_at_400_writes`, `test_scan_respects_cap`, `test_scan_with_scope_skips_unreadable_cards`, `test_test_run_persists_nothing`, `test_retry_finds_existing_todo_risk_decision` (run the same fire key twice: one of each), `test_rollback_of_batch_undoes_card_todo_risk_decision`, `test_organization_card_run_fails_with_reason`, `test_ppm_mapped_date_refusal_fails_the_run_with_reason`, `test_summary_never_holds_cost_values`, `test_relation_event_evaluates_both_ends`, one test per action executor in `test_actions.py` (success, and one refusal each).
- [ ] **Step 2:** run `./scripts/test.sh tests/services/automations/test_engine.py tests/services/automations/test_actions.py` — import errors.
- [ ] **Step 3:** port and cut.
- [ ] **Step 4:** green. Ruff, mypy. Commit `Port the Automations engine and its card, people and governance actions`.

### Task 12: Intake, schedule and lifespan wiring

**Agent:** backend-dev. **Rules:** `db-sessions-events-audit.md`.

**Files:** Create `intake.py` (new) and `schedule.py` (from `SRC/backend/turbo_ext_automations/schedule.py`, without its survey and lifecycle parts) under `backend/app/services/automations/`; modify `backend/app/main.py` (two lifespan tasks, started and cancelled like `_relation_lifecycle_sweep_loop`); tests `backend/tests/services/automations/test_intake.py`, `test_schedule.py`.

**Interfaces — Produces:**
- `intake.accepts(message: dict) -> bool`: true for events starting `card.`, `relation.` or `todo.` whose `data.origin` is not `automation`; in-memory, never raises.
- `async def intake.relay() -> None`: subscribes with `accepts`, resubscribes when the bus drops it (pattern of `_bus_messages` in `extensions/events.py`, read not imported), feeds a private `deque(maxlen=5000)`.
- `async def intake.worker() -> None`: drains the deque; each message runs in a fresh `contextvars.Context`; calls `engine.handle_event`; when the event's card is missing or does not yet show the announced change, retries that message once after 2 seconds; an exception is logged and never ends the worker.
- `schedule.due_rules(rules, now_utc) -> list[dict]` (pure): a `schedule` rule whose cron matches the minute; `card.created` / `card.updated` rules with `options.reconcile` at 03:00 UTC; each rule at most once a minute.
- `async def schedule.tick(now_utc) -> None`: scans each due rule inside its own `try`.
- `main.py`: `_automations_intake_loop` and `_automations_tick_loop` (60 s).

- [ ] **Step 1: tests.** `test_accepts_refuses_automation_origin`, `test_accepts_refuses_other_prefixes`, `test_relay_resubscribes_after_drop`, `test_queue_drops_oldest_at_5000`, `test_worker_retries_once_when_change_not_visible`, `test_worker_survives_handler_exception`, `test_own_write_does_not_retrigger` (end to end: a `card.updated` rule that sets a field fires once), `test_event_written_by_an_extension_triggers_rules` (`data["ext"]` set, origin `ext`: accepted), `test_rule_written_event_reaches_extension_subscribers` (the extension relay's own-write filter in `extensions/events.py` looks only at `data["ext"]`, which a rule's event does not carry), `test_due_rules_cron_minute`, `test_due_rules_nightly_reconcile`, `test_due_rules_never_reconciles_relation_rules`, `test_tick_isolates_a_failing_rule`.
- [ ] **Step 2:** run — import errors.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** green; `tests/services/test_db_session_holding.py` and `tests/services/test_event_bus.py` green. Ruff, mypy. Commit `Run Automations rules on events and on schedule`.

### Task 13: API, audit and read scope

**Agent:** backend-dev. **Rules:** `api-contracts.md`, `card-read-scope.md`, `db-sessions-events-audit.md`, `vapt.md`.

**Files:** Create `backend/app/schemas/automations.py`, `backend/app/api/v1/automations.py`; modify `backend/app/api/v1/router.py`, `backend/app/services/audit_changes.py` (`AUDIT_ITEM_KINDS` at its top, and the new builder), `backend/tests/services/test_audit_log_guard.py` (`PURE_ADMIN_MODULES` gains `automations.py`; `NOT_AN_ADMIN_ACTION` gains the two test-run routes with the reason "a probe: writes nothing"), `backend/tests/api/test_read_scope_sentinel_sweep.py`; regenerate `docs/api/openapi.json` with `scripts/dump_openapi.py`. Tests: `backend/tests/api/test_automations.py`, `test_automations_runs.py`, `test_automations_jobs.py`, `backend/tests/services/test_audit_changes.py` (existing, extended).

**Interfaces — Produces** (all under `/api/v1/automations`, path ids typed `uuid.UUID`):

| Route | Permission | Body / result |
|---|---|---|
| `GET /vocabulary?type=` | view | `model.vocabulary(...)`; action kinds filtered by the caller's `grant_roles` |
| `GET /overview` | view | `{rules, enabled, executions_30d, failed_30d}`, runs counted through the scope |
| `GET /rules`, `GET /rules/{id}` | view | `RuleOut` with `problems` and `warnings` (lists of `{code, path, params}`) |
| `POST /rules` (201), `PUT /rules/{id}` | manage; + grant_roles when the rule has a stakeholder action | `RuleIn` (`name` 1..200, `description`, `subject_type`, `trigger`, `conditions`, `actions`, `options`, `enabled=false`); a rule with problems is saved only when `enabled` is false; enabling with problems → 422 with the problems |
| `DELETE /rules/{id}` (204) | manage | |
| `POST /rules/{id}/enabled` | manage; + grant_roles when enabling a role-granting rule | `{enabled: bool}`; re-validates on enable |
| `POST /rules/{id}/test-run` (202), `POST /rules/test-run` (202) | manage | Starts a job (`engine.scan(dry_run=True, max_subjects=5000, scope=<caller's>)`); the second takes a `RuleIn` draft; slot per rule, or `draft:<user id>` |
| `POST /rules/{id}/run` (202) | manage; + grant_roles | `{again: bool = false}`; 409 when the rule is paused; scan with the caller's scope |
| `DELETE /rules/{id}/holds` | manage | `{cleared: int}`; 404 on an unknown rule |
| `GET /jobs/{id}` | manage | Job state and result; 404 unless the caller started it |
| `GET /runs`, `GET /runs/{automation_run_id}` | view | Filters `rule_id`, `subject_id`, `state`, `limit` ≤ 500; `CardReadScope(mode="module")`; references to cards the caller cannot read are removed from `summary` |
| `GET /settings`, `PUT /settings` | manage | `{fallback_user_id, max_cards_per_scan}` |

- 409 when a job already runs in the slot: `{error: "job_busy", job_id, job_kind}`.
- A job starts in a fresh `contextvars.Context`; the caller's scope is built in the request (`CardReadScope` dependency, `mode="module"`) and handed to the job. `CardReadScope` is a frozen dataclass that holds no session, so it outlives the request: the caller's identity and rights (the impersonated role included) are fixed when the request is made, and the job applies that scope to each page of cards it reads.
- The run path parameter is named `automation_run_id`, the job one `job_id`, the rule one `rule_id`. In `test_read_scope_sentinel_sweep.py`: the sweep's setup seeds one rule and one run whose subject is the sentinel card and maps `rule_id` and `automation_run_id` to them, so `/runs`, `/runs/{automation_run_id}` and `/overview` are really called and must not name the sentinel (`run_id` is already in `UNMAPPED_PARAMS` for TurboLens runs, which is why the new parameter does not reuse the name); `job_id` is added to `UNMAPPED_PARAMS` with the reason "in-memory job, readable by its starter only". That one line makes a reason map grow: it is listed for the owner's label in Task 26.
- Audit: every mutating route calls `audit_log.record(db, action="admin.automation.<verb>", category="admin", target=("automation", id, name), ...)` with verbs `created`, `updated`, `enabled`, `disabled`, `deleted`, `run_started`, `holds_cleared`, `settings_changed`. `audit_changes.automation_rule_items(before: dict, after: dict, labels: Mapping[str, str]) -> list[dict]` (a pure builder beside the others, using `item()`; the route resolves the labels from the metamodel and passes them in) builds items of the new kinds `automation.trigger_changed`, `automation.condition_added`, `automation.condition_removed`, `automation.condition_changed`, `automation.action_added`, `automation.action_removed`, `automation.action_changed`, `automation.option_changed`; every value is a label (field label, role label, type label), never a key or an id.

- [ ] **Step 1: tests.** For every route: success, 403 without the permission, one rejected input. Plus: `test_stakeholder_rule_needs_grant_roles` (create, update, enable, run), `test_enable_with_problems_is_422`, `test_run_paused_rule_is_409`, `test_second_job_in_slot_is_409`, `test_job_of_another_user_is_404`, `test_runs_hide_unreadable_cards` (list, detail → 404, overview counts), `test_run_summary_drops_unreadable_references`, `test_test_run_lists_only_readable_cards`, `test_malformed_id_is_422`, `test_holds_unknown_rule_is_404`, `test_every_mutation_records_an_admin_log_entry`, `test_automation_rule_items_use_labels` and one test per item kind in `test_audit_changes.py`. The existing guards must pass: `tests/services/test_route_auth_guard.py`, `tests/services/test_api_conventions_guard.py`, `tests/services/test_no_raw_sql_guard.py`, `tests/services/test_permission_keys_guard.py`, `tests/services/test_card_read_scope_guard.py`, `tests/api/test_read_scope_sentinel_sweep.py`, `tests/services/test_audit_log_guard.py`.
- [ ] **Step 2:** run the new files — 404s (router not registered).
- [ ] **Step 3:** implement; register the router; regenerate the OpenAPI spec.
- [ ] **Step 4:** green, guards included. Ruff, mypy. Commit `Add the Automations API`.

### Task 14: Demo data

**Agent:** backend-dev. **Rules:** `settings-and-seed.md`, `testing-ci.md`.

**Files:** Create `backend/app/services/seed_demo_automations.py`; modify `backend/app/main.py` (`_migrate_and_seed`, beside `seed_demo_licensing`); tests `backend/tests/services/test_seed_demo_automations.py`.

**Interfaces — Produces:** `async def seed_demo_automations(db) -> dict` guarded by `seed_markers.demo_seed_completed(db, "automations")` / `mark_demo_seed_completed`. It inserts five **paused** rules that validate against the demo metamodel, built only from released actions: (1) Application created without a business capability → to-do for the creator (from template 3); (2) Application whose end of life is within 180 days, weekly schedule → to-do for the technical owner (template 2); (3) Application without a technical owner and in phase active or phase-in, nightly schedule → risk (template 9); (4) Application entering phase-out → draft decision "Retire {{card.name}}" (template 6 without its notify); (5) a relation trigger on `relAppToInterface` created on an approved Application, with a nested any/all group → to-do. Plus eight example run rows (six `done`, two `failed`, across three rules and five demo Applications) so Activity, the tiles and later the card chip have content. A rule that does not validate is skipped and named in the result.

- [ ] **Step 1: tests.** `test_seeds_five_paused_rules`, `test_all_seeded_rules_validate_against_the_demo_metamodel`, `test_second_call_is_a_no_op_even_after_rules_were_deleted` (the marker, not the data, decides), `test_example_runs_point_at_existing_cards`.
- [ ] **Step 2:** run — import error.
- [ ] **Step 3:** implement and wire.
- [ ] **Step 4:** green; `tests/services/test_seed_demo.py` green. Ruff. Commit `Seed demo Automations rules`.

### Task 15: The new origin, to-do origin and risk source in the UI

**Agent:** frontend-dev. **Rules:** `frontend-patterns.md`, `frontend-grids.md`, `i18n-locales.md`.

**Files:** Modify `frontend/src/components/originMeta.ts`, `features/inventory/InventoryFilterSidebar.tsx`, the `filterModelDisplay.ts` that lists origins and its test, `features/admin/AuditLogFilterSidebar.tsx`, `features/admin/AuditLogBatchDrawer.tsx` (the colour chosen per origin), `features/cards/liveChangeSummary.ts`, `features/cards/CardDetailContent.tsx`, `features/cards/sections/HistoryTab.tsx`, the to-do origin label map and the risk source label / filter (found by grepping `"extension"` beside `"manual"` in `features/`), `en/common.json`, `en/cards.json`, `en/admin.json`; their tests.

**Interfaces — Produces:** `RecordOrigin` and `AuditOrigin` include `"automation"`; `ORIGIN_META.automation` with the fields `RecordOriginMeta` has today (no label field: the label is read from `common:origin.automation`), icon `bolt` (`smart_toy` is already the MCP origin's icon, and two origins must not look alike) and the colour token the `system` origin uses; the History row of an event whose `data.origin === "automation"` shows "Automation: {{rule}}" from `data.automation.rule_name` (falls back to "Automation" when absent); the live line says "Automation" as its subject; to-do origin chip "Automation"; risk source "Automation".

- [ ] **Step 1: tests.** `originMeta.test.ts`: the chip renders for `automation`. `HistoryTab.test.tsx`: `shows the rule name for an automation event`, `falls back to Automation without a rule name`. `liveChangeSummary.test.ts`: subject for `updated_via: "automation"`. `AuditLogFilterSidebar.test.tsx` and the inventory filter test: the option is offered. To-do and risk label tests.
- [ ] **Step 2:** `cd frontend && npm run test:run -- src/components/originMeta.test.ts src/features/cards src/features/admin/AuditLogFilterSidebar.test.tsx` — new tests fail.
- [ ] **Step 3:** implement; English keys only.
- [ ] **Step 4:** green; lint and biome. Commit `Show the automation origin across the UI`.

### Task 16: Feature shell, routes, navigation, Rules page

**Agent:** frontend-dev (the custom-language catalogue test is one backend test, written by backend-dev in the same task). **Rules:** `frontend-patterns.md`, `public-access.md`, `i18n-locales.md`, `custom-locales.md`; `frontend/UI_GUIDELINES.md`.

**Files:** Create `features/automations/api.ts`, `AutomationsLayout.tsx`, `RulesPage.tsx`, `RuleCard.tsx`, `TurnOnDialog.tsx`, `en/automations.json`, tests beside each; modify `App.tsx`, `lib/routePermissions.ts` (+ test), `layouts/navItems.ts` (+ the two `AppLayout` tests that pin the admin order), the i18n namespace list, `types/index.ts`, `en/nav.json`.

**Interfaces — Produces:**
- Types in `types/index.ts`: `AutomationRule`, `AutomationRuleDraft`, `AutomationProblem { code; path; params }`, `AutomationRun`, `AutomationJob`, `AutomationOverview`, `AutomationVocabulary`, `AutomationSettings`.
- `api.ts`: one function per route of Task 13 (`listRules`, `getRule`, `createRule`, `updateRule`, `deleteRule`, `setEnabled`, `startTestRun`, `startDraftTestRun`, `startRun`, `clearHolds`, `getJob`, `listRuns`, `getRun`, `getOverview`, `getVocabulary`, `getSettings`, `saveSettings`).
- Lazy routes: `/admin/automations` (Rules), `/admin/automations/activity`, `/admin/automations/settings`, `/admin/automations/rules/new`, `/admin/automations/rules/:id`; `ROUTE_PERMISSIONS`: `automations.view` for the first, second and last, `automations.manage` for settings and new. No Templates tab in this PR.
- Nav: `{ labelKey: "admin.automations", icon: "smart_toy", path: "/admin/automations" }` in `ADMIN_ITEM_DEFS`, right after Surveys.
- `AutomationsLayout`: title, buttons (**New rule**; no template button in this PR), four tiles (Rules, On, Runs 30 days, Failed 30 days; the first two filter the list, the last two open Activity, failed pre-filtered), tabs Rules / Activity / Settings as links, `<Outlet />`.
- `RulesPage`: card list as in the spec's sketch; status tabs All / On / Paused / Needs attention with counts (needs attention = has problems or `last_outcome === "failed"`); search on the raw input ordered with `compareByRank`; card-type filter; `RuleCard` with name, plain-words sentence (Task 17's `summary`), labelled chips (trigger, card type, actions), last run and outcome, the switch, a `⋮` menu (Open, Run now, Duplicate, Let it act again, Delete) reachable by keyboard; Delete and Let it act again ask for confirmation; turning on opens `TurnOnDialog` ("Test it first" primary, "Turn on now" secondary); empty state with one sentence and **New rule**; a load failure shows an error with **Try again**; a failed switch says what failed (not "saved").
- One i18n key per code in the backend's `PROBLEM_CODES`, under `automations:problems.<code>`.
- Namespace registration, English only in this task: in `frontend/src/i18n/index.ts` one import (`automationsEn`) and one entry in the `en` resources block; `"automations"` added to `NAMESPACES` in `src/test/i18nKeys.ts` (the two key guards read English only). The nine other imports and resource entries, and the entry in `i18n.test.ts`'s `NAMESPACES` (a parity check over all ten locales), are added in Task 25 after `/translate` has created the nine files: until then the other locales fall back to English.
- Custom languages need no list: their string set is every `en/*.json` (`backend/app/services/language_pack.py`), and `customLocales.ts` reads the English namespaces. A backend test asserts the catalogue a custom language is offered contains an `automations` key.

- [ ] **Step 1: tests.** `RulesPage.test.tsx`: renders rules; status tab counts; search narrows on the first character and ranks; the menu opens with the keyboard; delete asks first; switch on opens the dialog; a failed load shows the error and retries; empty state. `AutomationsLayout.test.tsx`: tiles and their links; the Settings tab is hidden without `automations.manage`. `routePermissions.test.ts`: the five routes. `problemCodes.test.ts`: every code in a fixture copied from `PROBLEM_CODES` has an English key (the fixture is regenerated by a line in the test's header comment).
- [ ] **Step 2:** run `npm run test:run -- src/features/automations src/lib/routePermissions.test.ts src/layouts` — fail.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** green; lint, biome, `npm run knip`. Commit `Add the Automations pages shell and the Rules list`.

### Task 17: Rule model helpers, plain-words summary, vocabulary hook, schedule helper

**Agent:** frontend-dev.

**Files:** Create `features/automations/ruleModel.ts`, `summary.ts`, `useVocabulary.ts`, `schedule.ts` and their tests (ported from `SRC/frontend/src/ruleModel.test.js`, `summary.test.js`, rewritten in TypeScript; `SRC/frontend/src/ruleModel.js` and `summary.js` are the behaviour reference).

**Interfaces — Produces:**
- `useVocabulary(subjectType: string | null)` → `{ vocabulary, loading, error }` through `useApiQuery`.
- `ruleModel.ts`: `emptyDraft()`, `draftFromRule(rule)`, `toPayload(draft)`, `clientProblems(draft, vocabulary): AutomationProblem[]` (only what can be checked while typing: empty required values, wrong value shape for the operator, limits), `clearForTypeChange(draft)`. The trigger, operator and action tables are **not** mirrored: they come from the vocabulary.
- `summary.ts`: `summarize(draft, labels): string` — the sentence "When …, if …, then …" with metamodel **labels** (field, role, relation, type, option), never a raw path.
- `schedule.ts`: `type ScheduleForm = { every: "hour" | "day" | "week" | "month" | "quarter"; minute; hour; weekday; day }`, `toCron(form): string`, `fromCron(cron): ScheduleForm | null` (null → the Advanced field), `nextRun(cron, from: Date): Date | null` (UTC matching, shown in local time).

- [ ] **Step 1:** port the two test files; add `summary uses the field label, not the path` (regression for the vendor defect), `clearForTypeChange keeps the name and description`, and for `schedule.ts`: `toCron/fromCron round trip` for each `every`, `fromCron returns null for an expression the form cannot show`, `nextRun for "0 6 * * 1" from a Wednesday is the next Monday 06:00 UTC`.
- [ ] **Step 2:** run `npm run test:run -- src/features/automations/ruleModel.test.ts src/features/automations/summary.test.ts src/features/automations/schedule.test.ts` — fail.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** green; lint, biome. Commit `Add the Automations rule helpers`.

### Task 18: Rule editor — page, When, If

**Agent:** frontend-dev. **Rules:** `frontend-patterns.md`.

**Files:** Create `RuleEditorPage.tsx`, `WhenStep.tsx`, `SchedulePicker.tsx`, `ConditionBuilder.tsx`, `ValueInput.tsx`, `PlainWordsPanel.tsx` and tests (behaviour reference: `SRC/frontend/src/RuleEditor.jsx`, `ConditionBuilder.jsx`, `ValueInput.jsx`).

**Interfaces — Consumes:** Tasks 16, 17. **Produces:**
- `RuleEditorPage` at `/admin/automations/rules/new` and `/rules/:id`: name field, state chip with **Turn on** / **Pause**, **Test run**, **Save**; two columns on wide screens (steps left, `PlainWordsPanel` sticky right; below the steps on a narrow screen); read-only without `automations.manage`; unsaved-changes guard on in-app navigation and on browser unload; "More options" (description, Act once per card, Check again every night).
- `WhenStep`: card type (metamodel types through `useTypeLabel`), "It starts" (the released trigger kinds from the vocabulary), relation type for relation triggers, `SchedulePicker` for `schedule`. Changing the card type of a draft that has conditions or actions asks before clearing them.
- `SchedulePicker`: the form of `schedule.ts`, "Next run: <local date and time> (<UTC time> UTC)" under it, an **Advanced** switch that shows the raw five-field text field with its validation.
- `ConditionBuilder`: root group All / Any, rows (field, operator, value), one nested group, limits from the vocabulary; deleting a filled row offers **Undo** in a snackbar.
- `ValueInput`: one input per field type (text, number, between, boolean, date and day counts, select, multi-select, phase, card via `CardPicker` / `CardMultiPicker`, tags via the tag picker, user via the user picker, relation count).
- `PlainWordsPanel`: the sentence, then "N things to fix" listing server and client problems; each item scrolls to and focuses its field (by `path`).

- [ ] **Step 1: tests.** `RuleEditorPage.test.tsx`: loads a rule; saves a new one and navigates to its URL; read-only without manage; the guard asks on leaving with changes; the problems list scrolls to the field. `WhenStep.test.tsx`: type change asks before clearing. `SchedulePicker.test.tsx`: weekly form writes `0 7 * * 1`; shows next run; Advanced round trip. `ConditionBuilder.test.tsx`: add row, add one group, no second-level group, undo after delete, limit of 50. `ValueInput.test.tsx`: one case per field type.
- [ ] **Step 2:** run `npm run test:run -- src/features/automations` — new tests fail.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** green; lint, biome, knip. Commit `Add the Automations rule editor: when and if`.

### Task 19: Rule editor — Then

**Agent:** frontend-dev.

**Files:** Create `ActionsEditor.tsx`, `actionForms.tsx`, `refs.tsx` and tests (reference: `SRC/frontend/src/ActionsEditor.jsx`, `refs.jsx`).

**Interfaces — Produces:**
- `ActionsEditor`: ordered action cards with move up / down / delete (Undo snackbar), **Add action** menu grouped as in the vocabulary (Card, People, Governance, Flow), limit 25, each card showing **all** its problems.
- `actionForms.tsx`: one form per released kind, 18 in all, fields per the backend model (`set_field` uses the field catalogue and `ValueInput`; date parameters offer today / today plus N days / a fixed date; `archive_card` needs an explicit confirmation checkbox; template fields show the available `{{…}}` placeholders as clickable chips).
- `refs.tsx`: `PersonRefInput` (a named user, the holder of a role, the person who triggered it, the holder of a role on the parent) and `CardRefInput` (a named card, this card, its parent, a related card by relation type, the other end of the triggering relation), options limited by trigger and type as the vocabulary says.
- The two stakeholder actions are absent from the menu without `automations.grant_roles`; a stored rule that has one shows it read-only with the reason.

- [ ] **Step 1: tests.** `ActionsEditor.test.tsx`: add, reorder, delete with undo, limit, all problems shown, stakeholder actions hidden without the permission. `actionForms.test.tsx`: one render-and-change case per kind (18). `refs.test.tsx`: options per trigger kind.
- [ ] **Step 2:** run — fail.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** green; lint, biome, knip. Commit `Add the Automations rule editor: then`.

### Task 20: Test run and Run now

**Agent:** frontend-dev.

**Files:** Create `useJob.ts`, `TestRunDialog.tsx`, `RunNowDialog.tsx` and tests (reference: `SRC/frontend/src/useScanJob.js`, `SimulatePanel.jsx`).

**Interfaces — Produces:**
- `useJob(jobId | null)` → `{ job, lost }`: polls `GET /jobs/{id}` every 1.5 s until done or failed; a 404 after a successful poll sets `lost`.
- `TestRunDialog`: starts the job (saved rule or draft), shows progress (cards checked), then counts first ("would update 3 cards, raise 2 risks"), then a per-card list with what would happen, rendered from codes; says when the cap of 5,000 was reached; "Lost track of this run" on `lost`; a 409 offers to follow the job already running.
- `RunNowDialog`: explains what will happen, a checkbox "Include cards it already acted on" (`again`), then the same progress and a link to Activity filtered on the rule.

- [ ] **Step 1: tests.** `useJob.test.ts`: polls to completion; lost after a 404; stops on unmount. `TestRunDialog.test.tsx`: counts then list; cap notice; 409 follow. `RunNowDialog.test.tsx`: sends `again`; link to Activity.
- [ ] **Step 2:** run — fail.
- [ ] **Step 3:** implement; wire **Test run** and **Run now** in the editor, the rule menu and `TurnOnDialog`.
- [ ] **Step 4:** green; lint, biome, knip. Commit `Add Automations test run and run now`.

### Task 21: Activity and Settings

**Agent:** frontend-dev. **Rules:** `frontend-grids.md`.

**Files:** Create `ActivityPage.tsx`, `RunDetailDialog.tsx`, `SettingsPage.tsx` and tests (reference: `SRC/frontend/src/RunsTab.jsx`, `SettingsTab.jsx`).

**Interfaces — Produces:**
- `ActivityPage`: an AG Grid built to the grid rules (`displayColumns`, `useColumnFreeze`, `useColumnOrder`): Started, Rule, Card (link to the card), Started by (trigger kind label), Outcome (`OptionChip`), Summary (built from codes), Audit Log (link to the batch when the row has one and the user holds `admin.events`); filters rule, outcome and card kept in the URL (`?rule=&state=&card=`) and removable as chips that really clear them; a visible row menu (Open details, Open card, Open rule); error and empty states.
- `RunDetailDialog`: the action lines of one run, the error if any, and the references the server returned.
- `SettingsPage`: fallback person (user picker, with one line of explanation), cards per scheduled scan (number, 100 to 20,000), validation messages, **Save**.

- [ ] **Step 1: tests.** `ActivityPage.test.tsx`: renders rows; URL filters are applied and a chip removes one; the row menu works with the keyboard; no Audit Log link without the permission; failed load shows the error. `RunDetailDialog.test.tsx`. `SettingsPage.test.tsx`: loads, validates the range, saves. The grid source scans (`useColumnFreeze.sourceScan.test.ts`, the display-text contract test) stay green.
- [ ] **Step 2:** run — fail.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** green; lint, biome, knip; `npm run test:run -- src/hooks/useColumnFreeze.sourceScan.test.ts src/theme/rawColours.sourceScan.test.ts src/i18n/unusedKeys.sourceScan.test.ts src/lazyRoutes.sourceScan.test.tsx`. Commit `Add Automations activity and settings`.

### Task 22: Admin-log sentences for rule changes

**Agent:** frontend-dev. **Rules:** `db-sessions-events-audit.md`.

**Files:** Modify `frontend/src/features/admin/securityLogDetails.ts`, `en/admin.json` (`securityLog.changes.automation_*`, the action names `admin.automation.*`); test `securityLogChanges.test.ts`.

- [ ] **Step 1: tests.** The existing test that every kind a writer passes has a template now covers the eight new kinds (it fails for the nine other locales until `/translate` runs in Task 25: expected, and stated in the report).
- [ ] **Step 2:** run `npm run test:run -- src/features/admin/securityLogChanges.test.ts` — fails on the new kinds.
- [ ] **Step 3:** add one English sentence per kind, e.g. `automation_condition_added`: "Added the condition “{{field}} {{operator}} {{value}}”".
- [ ] **Step 4:** green for English. Commit `Describe Automations rule changes in the admin log`.

### Task 23: Manual page and screenshots

**Agent:** calling session (English only), then `docs-keeper` in Task 25. **Rules:** `docs.md`.

**Files:** Create `docs/admin/automations.md`; modify `mkdocs.yml` (nav entry after Surveys, English label), `scripts/screenshots/pages.ts` (next free ids, English filenames): `NN_admin_automations` (Rules), `NN_admin_automations_editor` (a demo rule open), `NN_admin_automations_activity`; short cross-references in `docs/guide/tasks.md`, `docs/guide/card-details.md` (History shows "Automation: <rule>"), `docs/reference/glossary.md` (Automation rule, Activity, Test run).

- [ ] **Step 1:** write the page: what a rule is; who can do what (the three permissions, and that a rule can change any card it matches); When / If / Then with every released trigger and action; Act once per card and Check again every night; Test run, turning on, Run now, Let it act again; Activity and Rollback from the Audit Log; what triggers rules (imports from Excel, catalogues, ServiceNow, the MCP server and the API all do; a rule's own changes do not); what a rule's change sets off (calculated fields are recomputed, the card's subscribers are notified, an open card refreshes); what a rule cannot do (Organization cards, dates the PPM timeline owns); settings; one backend process. The three images are referenced from the English page by the English filenames of their `pages.ts` entries (ids 124, 125, 126).
- [ ] **Step 2:** the page names no "extension", "install" or "plug-in" (`grep -n -i "extension\|install\|plug-in" docs/admin/automations.md` prints nothing).
- [ ] **Step 3:** Commit `Document Automations in the manual`.

### Task 24: Browser specs

**Agent:** e2e-tester. **Rules:** `testing-ci.md`, `scripts/e2e/README.md`.

**Files:** Create `frontend/e2e/automations-rules.spec.ts`, `frontend/e2e/automations-run.spec.ts`.

- [ ] **Step 1:** `automations-rules.spec.ts`: open Admin → Automations (the entry sits after Surveys); the five demo rules are listed, all paused; create a rule from scratch (Application, when updated, one condition, one to-do action), see the sentence, save, find it in the list; a rule with a missing value shows "1 thing to fix" and cannot be turned on. `automations-run.spec.ts`: open a demo rule, Test run shows counts and cards; turn it on through "Test it first"; Run now; Activity shows the rows; the card's History shows "Automation: <rule name>"; the to-do exists; Rollback of the batch in the Audit Log removes it.
- [ ] **Step 2:** Commit `Add browser specs for Automations`. The specs are run in Task 25 step 4, after `/translate`, the manual check and the tests of the diff, in the order `CLAUDE.md` sets.

### Task 25: Translations, manual check, tests of the diff, acceptance, security test

**Agent:** calling session, with `/translate`, `docs-keeper`, `vapt`.

- [ ] **Step 1:** clean tree, record `HEAD`; run `/translate`; check the changed paths against its allowlist; spot-check French (« fiche »), and that no locale file still carries English for the new keys; check the nine `locales/<code>/automations.json` files exist. Commit.
- [ ] **Step 1b:** in `frontend/src/i18n/index.ts` add the nine `automations` imports and resource entries (one per locale block, beside `valuechain`), and add `"automations"` to `NAMESPACES` in `i18n.test.ts`; run `npm run test:run -- src/i18n` — green. Commit. (`index.ts` is outside `/translate`'s allowlist, so the calling session does it; no locale file is opened.)
- [ ] **Step 2:** `docs-keeper`: `scripts/docs/docker-docs.sh all`, then `capture --only <the three ids>`. Commit.
- [ ] **Step 3:** tests of the diff: `./scripts/test.sh tests/services/automations tests/api/test_automations.py tests/api/test_automations_runs.py tests/api/test_automations_jobs.py` plus every test file named in Tasks 1 to 14 and the guards (`test_audit_log_guard.py`, `test_card_read_scope_guard.py`, `test_read_scope_sentinel_sweep.py`, `test_permission_keys_guard.py`, `test_route_auth_guard.py`, `test_api_conventions_guard.py`, `test_no_raw_sql_guard.py`, `test_alembic_timestamp_defaults.py`, `test_relation_lifecycle_guard.py`, `test_publish_before_commit.py`, `test_workspace_io_id_bearing_columns.py`, `test_db_session_holding.py`, `test_updated_at_invariant.py`, `test_seed_demo.py`, `tests/core/test_guard_ratchet.py`); `cd backend && python -m mypy app/`; `cd frontend && npx vitest related <changed files>`; the OpenAPI spec is current (`python scripts/dump_openapi.py` leaves no diff).
- [ ] **Step 3b:** `e2e-tester` runs `scripts/e2e/docker-e2e.sh all e2e/automations-rules.spec.ts e2e/automations-run.spec.ts` on the isolated stack — green. A product bug goes back to `backend-dev` / `frontend-dev` with the failing step; a spec bug is fixed by `e2e-tester`.
- [ ] **Step 4:** Visual Acceptance: screenshots of Rules (list, empty state, needs attention), the editor (wide and narrow, with problems), Test run, Run now, Activity, Settings, the History row, from the isolated e2e stack with demo data; present them to the owner; wait for the approval or apply the corrections and show again.
- [ ] **Step 5:** `vapt` agent on the isolated `turboea-vapt` stack (new routes, tables and permissions); read its report to the owner; fix findings with a regression test each.

### Task 26: Version, guidance proposals, review chain, PR

**Agent:** calling session.

- [ ] **Step 1:** `/VERSION` → `2.248.0`; `CHANGELOG.md`: `## [2.248.0] - <date>` with **Added** "Automations (Admin → Automations): rules that react to card, relation and to-do changes or to a schedule, with a test run, an activity log and rollback" and **Changed** "Records, to-dos and risks can show Automation as their origin".
- [ ] **Step 2:** propose to the owner, one file per message with the exact lines, and write only after a yes: `.claude/rules/automations.md` (new: where the code lives; the gateway is the only caller of other services; origin `automation` and the loop guard; no session across slow work; problems and results are codes; released kinds grow per PR; read scope of runs and jobs; the guard tests), the new rows of `.claude/rules/feature-map.md` (§1 feature "Automations", its §2a relations, its §3 row), the row for the rule file in `.claude/agents/backend-dev.md` and `frontend-dev.md`, and the corrected sentence in `.claude/rules/extensions-backend.md` ("core owns no native ADR attributes" → "core owns one, `automation`, set only by the service"). `AGENTS.md` stays byte-identical to `CLAUDE.md` (neither is touched).
- [ ] **Step 3:** ask the owner whether to save learnings; write the approved ones with `trail note`; `trail check`.
- [ ] **Step 4:** review chain in order, each by a fresh agent: `code-simplifier` → rerun the tests of the files it touched → `code-reviewer` → fixes with tests → `guidance-reviewer` → fixes → `security-reviewer` (both checklists) → fixes. Every finding of every grade is fixed.
- [ ] **Step 5:** merge updated `origin/main` into the branch, rerun the tests of the diff, push, open the PR with the template. Test Plan: how it was verified, mutation `Pending CI`, and the guard edits that need the owner's `guard-change-approved` label (`NOT_AN_ADMIN_ACTION` +2 entries; `UNMAPPED_PARAMS` +1 entry, `job_id`; the `Adrs.attributes` reason text), each with its reason. Bind the PR and read its CI through the app's PR tools.
- [ ] **Step 6:** after CI, report each mutation job's score and surviving mutants to the owner in chat.

## Rule files by feature changed

From §3 of `.claude/rules/feature-map.md`, for the features PR 1 changes. The calling session names them in each brief (the per-task "Rules" line is the subset that task needs).

| # | Feature | Rule files |
|---|---|---|
| 1 | Cards & inventory | `card-read-scope.md`, `relations.md`, `frontend-grids.md`, `db-sessions-events-audit.md` |
| 2 | Card page | `card-read-scope.md`, `cost-items.md`, `licensing-items.md`, `ppm.md`, `risk-register.md`, `turbolens-grc.md`, `archimate.md`, `diagrams.md` |
| 5 | Stakeholders & roles | `card-read-scope.md`, `extensions-sdk-bridges.md` |
| 23 | ADR & SoAW | `db-sessions-events-audit.md`, `extensions-backend.md`, `uploads.md` |
| 24 | Risk Register | `risk-register.md` |
| 28 | Surveys & Todos | `surveys.md`, `card-read-scope.md`, `cost-items.md`, `licensing-items.md`, `extensions-sdk-bridges.md` |
| 30 | Live updates | `db-sessions-events-audit.md`, `extensions-ui.md`, `ppm.md`, `public-access.md` |
| 33 | Users & auth | `public-access.md`, `card-read-scope.md` |
| 34 | Settings | `settings-and-seed.md` |
| 35 | Audit & history | `db-sessions-events-audit.md`, `mcp-server.md` |
| 42 | Extensions | `extensions-backend.md`, `extensions-sdk-bridges.md`, `extensions-ui.md` |
| 40 | Custom locales & i18n | `custom-locales.md`, `i18n-locales.md` |
| 45 | User manual | `docs.md`, `i18n-locales.md` |
| 46 | Demo data | `settings-and-seed.md`, `testing-ci.md`, `docs.md`, `bpm.md`, `ppm.md`, `licensing-items.md` |

Every change: `api-contracts.md`, `frontend-patterns.md`, `i18n-locales.md`, `docs.md`, `testing-ci.md`, `workspace-transfer.md`, `vapt.md`, `spec-and-plan-review.md`. Features 29, 36 and 43 change in PR 2, 3 and 4.

## Feature map coverage

The spec's table, with the task that delivers each row in this PR. "—" = the spec says nothing changes, so no task. "PR 2 / 3 / 4" = delivered by that PR's plan.

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 1 Cards & inventory | 10 Costs | Nothing: rule writes go through `card_write_service` | — |
| 1 Cards & inventory | 27 Calculations | Nothing in code; the manual says a rule edit can move calculated fields | 23 |
| 1 Cards & inventory | 8 Data quality & flags | Nothing: the write path rescores | — |
| 1 Cards & inventory | 6 Org chart & cones | Organization cards are refused; validator warning | 8, 10, 11 |
| 1 Cards & inventory | 17 Data Modeller | Nothing: archive goes through `archive_card_set` | — |
| 1 Cards & inventory | 12 PPM / Initiatives | A PPM-mapped date is refused by the write path; the run is recorded failed with that reason | 10, 11 |
| 1 Cards & inventory | 29 Notifications | Nothing in the types; the manual says a rule's write notifies subscribers | 23 |
| 1 Cards & inventory | 42 Extensions | Extension-contributed fields are kept because updates merge attributes; the lock owner is PR 4 | 10; PR 4 |
| 1 Cards & inventory | 4 Relations | Nothing: `upsert_relation` and `relation_orientation` | — |
| 1 Cards & inventory | 9 Global search | Nothing | — |
| 1 Cards & inventory | 35 Audit & history | Origin `automation` and `data["automation"]` on card events; History shows "Automation: <rule>" | 1, 10, 15 |
| 2 Card page | 13 BPM | Nothing | — |
| 2 Card page | 12 PPM / Initiatives | The chip | PR 2 |
| 2 Card page | 23 ADR & SoAW | Decisions gain the core attribute `automation`, dropped by duplicate and revise | 5 |
| 2 Card page | 24 Risk Register | Risks raised by a rule show source Automation | 3, 15 |
| 2 Card page | 25 TurboLens & Compliance | Nothing | — |
| 2 Card page | 21 Reports | Nothing | — |
| 2 Card page | 10 Costs | Nothing | — |
| 2 Card page | 11 Licensing | Nothing | — |
| 2 Card page | 26 EOL | Nothing: conditions read `resolve_eol_statuses` | — |
| 2 Card page | 8 Data quality & flags | Nothing | — |
| 2 Card page | 27 Calculations | Nothing | — |
| 2 Card page | 30 Live updates | The live line gains the subject "Automation" | 15 |
| 2 Card page | 4/5/7/28/29/31/35 | To-dos tab shows origin Automation; History shows the rule as the writer | 15 |
| 2 Card page | 42 Extensions | The core chip beside the header slot | PR 2 |
| 3 Metamodel admin | 5 Stakeholders | A role removed from a type shows as a problem on the rule | 8 |
| 3 Metamodel admin | 42 Extensions | Nothing | — |
| 4 Relations | 1 Cards & inventory | Nothing | — |
| 5 Stakeholders | 8 Data quality & flags | The extracted assign / remove keeps the rescore | 4 |
| 5 Stakeholders | 6 Org chart & cones | The extracted functions keep the organization-chart read | 4 |
| 5 Stakeholders | 33 Users & auth | Authoring a role-granting rule needs `automations.grant_roles` | 6, 13, 19 |
| 6 Org chart & cones | 1 Cards & inventory | Nothing | — |
| 6 Org chart & cones | 34 Settings | Nothing | — |
| 8 Data quality & flags | 5 Stakeholders | A rule that assigns or removes a role rescores through the extracted functions | 4 |
| 9 Global search | 1 Cards & inventory | Nothing | — |
| 10 Costs | 2 Card page | Nothing | — |
| 10 Costs | 36 Workspace transfer | Nothing | — |
| 11 Licensing | 42 Extensions | Nothing | — |
| 12 PPM / Initiatives | 1 Cards & inventory | Nothing | — |
| 12 PPM / Initiatives | 28 Surveys & Todos | To-do columns unchanged; one new origin value | 3 |
| 12 PPM / Initiatives | 29 Notifications | Nothing | — |
| 12 PPM / Initiatives | 2 Card page | The chip on the PPM initiative page | PR 2 |
| 12 PPM / Initiatives | 24 Risk Register | Nothing | — |
| 12 PPM / Initiatives | 34 Settings | Nothing | — |
| 13 BPM | 28 Surveys & Todos | Nothing | — |
| 13 BPM | 29 Notifications | Nothing | — |
| 15 Catalogues & principles | 1 Cards & inventory | Nothing in code; the manual says rules fire for imported cards | 23 |
| 17 Data Modeller | 1 Cards & inventory | Nothing | — |
| 21 Reports | 23 ADR & SoAW | Nothing | — |
| 22 Dashboards | 1 Cards & inventory | Nothing | — |
| 23 ADR & SoAW | 28 Surveys & Todos | Nothing: drafts only | — |
| 23 ADR & SoAW | 29 Notifications | Nothing | — |
| 23 ADR & SoAW | 18 Diagrams | Nothing | — |
| 23 ADR & SoAW | 12 PPM / Initiatives | Nothing | — |
| 25 TurboLens & Compliance | 23 ADR & SoAW | `create_decision` signature unchanged (existing tests pass unchanged) | 5 |
| 24 Risk Register | 25 TurboLens & Compliance | Nothing | — |
| 24 Risk Register | 28 Surveys & Todos | A rule-raised risk gets its owner to-do through `sync_owner_todo` | 3, 10 |
| 24 Risk Register | 29 Notifications | `risk_assigned` sent as for any risk, after the session closed | 3, 10 |
| 25 TurboLens & Compliance | 1 Cards & inventory | Nothing | — |
| 25 TurboLens & Compliance | 29 Notifications | Nothing | — |
| 26 EOL | 35 Audit & history | Nothing | — |
| 27 Calculations | 35 Audit & history | Nothing: a new batch origin beside fill runs | — |
| 28 Surveys & Todos | 5 Stakeholders | `send_survey` | PR 3 |
| 28 Surveys & Todos | 1 Cards & inventory | Nothing | — |
| 28 Surveys & Todos | 10 Costs | Nothing | — |
| 28 Surveys & Todos | 11 Licensing | Nothing | — |
| 28 Surveys & Todos | 8 Data quality & flags | Nothing | — |
| 28 Surveys & Todos | 29 Notifications | New type `automation_survey_reminder` | PR 3 |
| 29 Notifications | 42 Extensions | The detail dialog's core section | PR 2 |
| 29 Notifications | 30 Live updates | Nothing | — |
| 30 Live updates | 1 Cards & inventory | Every rule write publishes a card event with `db=` | 10 |
| 30 Live updates | 17 Data Modeller | Nothing | — |
| 30 Live updates | 43 MCP server | Nothing | — |
| 30 Live updates | 44 Deploy | The intake is in-process: one backend replica; the manual says so | 12, 23 |
| 31 Documents & resources | 42 Extensions | Nothing | — |
| 32 Web portals | 5 Stakeholders | Nothing | — |
| 32 Web portals | 33 Users & auth | Nothing | — |
| 33 Users & auth | 40 Custom locales | Nothing | — |
| 33 Users & auth | 8 Data quality & flags | Nothing | — |
| 34 Settings | 10 Costs | Nothing | — |
| 34 Settings | 41 AI features | Nothing | — |
| 34 Settings | 29 Notifications | Nothing | — |
| 34 Settings | 42 Extensions | Nothing | — |
| 36 Workspace transfer | 16 ArchiMate | Nothing | — |
| 36 Workspace transfer | 18 Diagrams | Nothing | — |
| 41 AI & ServiceNow | 1 Cards & inventory | Nothing in code; the manual says rules fire on ServiceNow writes | 23 |
| 41 AI & ServiceNow | 42 Extensions | The lock's owner | PR 4 |
| 42 Extensions | 1 Cards & inventory | The stakeholder sequence moves into `stakeholder_service`; rule-written events still reach extensions, extension-written events still trigger rules | 4, 12 |
| 42 Extensions | 36 Workspace transfer | Nothing | — |
| 42 Extensions | 23 ADR & SoAW | The bridge still refuses the `automation` key | 5 |
| 42 Extensions | 24 Risk Register | `source_type` gains a fourth value | 3 |
| 42 Extensions | 28 Surveys & Todos | To-do origin gains `automation` | 3 |
| 42 Extensions | 18 Diagrams | Nothing | — |
| 42 Extensions | 16 ArchiMate | Nothing | — |
| 42 Extensions | 43 MCP server | Nothing | — |
| 46 Demo data | 25 TurboLens & Compliance | Nothing | — |
| 46 Demo data | 23 ADR & SoAW | Nothing | — |
| 46 Demo data | 13 BPM | Nothing | — |
| 34 Settings / module flags (§2b) | — | No module switch; in PR 1 two key-scoped settings (fallback person, scan cap), audited; the other three keys later | 2, 10, 13, 21; PR 2, PR 3 |
| 36 Workspace transfer (§2b) | — | PR 1: the three tables are marked instance-local. Rules as a section | 6; PR 3 |
| 43 MCP server (§2b) | — | No tool. The lock's owner label | —; PR 4 |
| 42 Extensions, grants (§2b) | — | Nothing | — |
| 38 Excel import/export (§2b) | — | No Excel; the manual says an import triggers rules | 23 |
| 39 REST / OpenAPI / OData (§2b) | — | New path group `/automations` in `docs/api/openapi.json` | 13 |
| 35 Audit log / history / rollback (§2b) | — | Guard lists `automations.py`; new item kinds; to-do rollback for origin `automation`; origin filter value | 3, 13, 15, 22 |
| 30 Live updates (§2b) | — | The live line names "Automation"; admin pages stay outside live updates | 15 |
| 40 Custom locales (§2b) | — | The `automations` namespace is in the UI string set a custom language translates | 16 |
| 44 Deploy (§2b) | — | No new environment variable; one backend replica | 23 |
| 45 User manual (§2b) | — | New admin page with screenshots and cross-references | 23, 25 |
| 46 Demo data (§2b) | — | Paused demo rules and example runs | 14 |
| 37 Platform migration (§2b) | — | Nothing | — |

## Agent's calls

Decided while writing and reviewing this plan; the owner checks them when reading it.

1. The fire key is stored only hashed on to-dos, risks and decisions (spec updated, call 30).
2. `create_risk` defers its notifications too (spec call 28).
3. The Automations settings never travel with workspace transfer (spec call 31).
4. The origin chip uses the icon `bolt` (spec call 32).
5. A person-started job receives the caller's read scope, fixed in the request, rather than a list of card ids (spec call 29, reworded).
6. The audit builders for rule changes live in `audit_changes.py`, as the spec says; no `automations/audit.py`.
7. The shared stakeholder functions take the card-type check as a parameter, so the extension bridge keeps its own rule and rules are refused on Organization cards.
8. The run path parameter is `automation_run_id`, so the read-scope sweep really calls the new routes; `job_id` is listed as unmapped (one guard line for the owner's label).
9. The `automations` namespace is registered for English during the build and for the nine other locales after `/translate`.
10. The browser specs are written in Task 24 and run in Task 25, after translations, manual and tests, in the order `CLAUDE.md` sets.
11. Not changed, for the owner to decide: the vendor source stays in the session scratchpad (a reboot can clear it; four PRs need it).
12. A to-do a rule creates carries `external_source = "core:automations"` (constant `todo_service.AUTOMATION_SOURCE`), not `"automation"`: the Task 3 review showed an extension keyed `automation` would pass the bridge's ownership check on those to-dos. A value with a colon can never be an extension key. The origin shown to people stays `automation`.
13. Calls made while the plan ran (18 December 2026), each recorded in the run's ledger with its reason:
    - Task order: the frontend track ran beside the backend track, and on the backend Tasks 7 and 8 ran before 4 to 6, so the vocabulary existed before the editor tasks.
    - `conditions.py` and its tests are ported in Task 8, not Task 7: the source module imports the rule model.
    - The rule model ports no validation of `inherit_lifecycle`, of the `maintain` trigger, or of the actions later PRs release (`notify`, `send_survey`, `remind_survey`, `webhook`): those kinds are refused with `not_available` and their validation arrives with each PR.
    - The vocabulary returns identifiers only (spec, Agent's calls 35); the lifecycle phase is core's (34); `role_permission_required` is its own code (36).
    - Task 17 created the feature's types, `api.ts` and the English namespace, so Task 16 only extended them; the `problemCodes` fixture test and the adaptation of the frontend to the final vocabulary are one frontend step after Task 8.
    - Screenshot ids are 124 to 126 (121 to 123 were taken).

## Not in this PR

Notifications from rules, templates, the card chip (PR 2); surveys, webhooks, workspace transfer of rules (PR 3); lifecycle from relations (PR 4). Their vendor code is not ported here, and the validator refuses their kinds with `not_available`.

