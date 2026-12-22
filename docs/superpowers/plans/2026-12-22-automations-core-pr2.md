# Automations in core, PR 2 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task, with the project's named agents (`backend-dev`, `frontend-dev`, `e2e-tester`). Subagents never commit: the calling session commits after each task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A rule can notify people without flooding them, a person can start from a ready-made template, and a card shows how many automation runs touched it.

**Architecture:** A new module `automations/notices.py` is the only path a rule's notification takes: it checks who may read which card, groups, claims the quiet period and delivers after the commit. Templates are data in `automations/templates.py`; using one goes through `rule_service.save`, the path a hand-written rule takes. The card chip reads one small endpoint. Two leftovers of PR 1 close here: old runs are deleted, and a test run no longer blocks the real one.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, Alembic, pytest; React 19, MUI 6, Vitest, Playwright; MkDocs.

**Status:** reviewed against the spec and the code by a fresh `spec-plan-reviewer` on 22 December 2026 (5 blocking findings, 13 corrections), then read again by a second fresh reviewer (1 blocking, 9 corrections); all applied below. The owner delegated the three open choices with the instruction to be conservative; they are Agent's calls 11 to 13.

**Spec:** `docs/superpowers/specs/2026-12-18-automations-core-design.md`, row "PR 2" of its "PR split".

**Reference source (read-only, private, never copied into the repo as a file, never committed or quoted in public text):** `SRC` = `C:\Users\tommaso.chiarella\claude-work\software\automations-porting\automations-src`. "Port" means: rewrite in the core location under the core names. If the folder is gone, stop and tell the calling session.

## Global Constraints

- Everything in PR 1's plan, "Global Constraints", still holds, except its list of offered actions and its version line. In particular: no reference to the extension anywhere, ORM only, no session held across slow work, `gateway.py` / `repository.py` boundaries, origin `automation`, problems and results are codes, English strings only.
- This PR releases one more action, `notify`. `send_survey`, `remind_survey`, `webhook`, `inherit_lifecycle` stay `not_available`.
- Limits: title 200 characters, message 2,000, 10 detail lines, 50 card ids in a payload, grouping window default 15 minutes, 0 to 1,440 (0 = send at once), 20 recipient entries per action.
- Runs are kept 90 days (owner, 22 December 2026).
- A person is never told about a card they cannot read; a text never carries a cost value. A notification text never names another card either: `{{trigger.source_name}}`, `{{trigger.target_name}}`, `{{card.parent_id}}` and the old and new values of a `parent_id` change render empty in the texts of `notify`, and its form does not offer the two names.
- Every call into permissions, card reads and `notification_service` goes through `gateway.py`; `notices.py` calls the gateway and the repository only.
- `.claude/rules/**`, `CLAUDE.md`, `AGENTS.md`, `.claude/agents/**` change only after the owner's yes.
- Never lower a guard. Guard edits this PR needs are listed in Task 14 for the owner's label.
- Version: `/VERSION` 2.249.0 → 2.250.0 (or the next minor if main moved), with its `CHANGELOG.md` heading.

## Review Focus

1. Two events for the same person and rule at the same moment, or an event while the minute tick flushes: one notification is sent, the other joins the next summary; none is sent twice. Both cases have a test in Task 2.
2. A recipient who can read some of the cards of a summary: count, names and ids cover only those; with none readable, nothing is sent and nothing is stamped.
3. A person who lost access, was deactivated or expired between queueing and sending: checked at sending, not at queueing.
4. A rule deleted or paused with notifications queued: deleted removes them; paused still delivers what was already earned.
5. A template whose texts contain `{{card.name}}` going through i18next: the placeholder reaches the saved rule unchanged in every language.

## File Structure

| File | Responsibility |
|---|---|
| `backend/app/models/automation_notify_queue.py`, `automation_notify_state.py` (new) | One table each |
| `backend/alembic/versions/232_automations_notify.py` (new) | The two tables |
| `backend/app/services/automations/notices.py` (new) | Compose (pure), read check, claim, deliver, flush |
| `backend/app/services/automations/templates.py` (new) | The eight templates and their text slots |
| `backend/app/services/automations/{model,actions,engine,schedule,repository,settings,scan_jobs,subjects,gateway,rule_service}.py` | Extended |
| `backend/app/api/v1/automations.py`, `schemas/automations.py` | Templates, card runs, new setting |
| `frontend/src/features/automations/TemplatesPage.tsx`, `CardRunsChip.tsx` (new) | Gallery, chip |
| `frontend/src/components/AutomationNoticeDetail.tsx` (new) | The section of the notification dialog |

---

### Task 1: Queue tables, settings key, run retention

**Agent:** backend-dev. **Rules:** `workspace-transfer.md`, `settings-and-seed.md`, `db-sessions-events-audit.md`.

**Files:** create the two models and the migration above; modify `models/__init__.py`, `automations/repository.py`, `automations/settings.py`, `workspace_io/secrets.py`, `main.py`; tests `tests/services/test_alembic_232_automations_notify.py`, `automations/test_repository.py`, `automations/test_settings.py`, `test_workspace_io_local_state.py`, `test_workspace_io_unit.py`, `test_main_startup.py`.

**Interfaces — Produces:**
- `automations_notify_queue`: `id`, `rule_id` (FK rules, CASCADE), `user_id` (FK users, CASCADE), `card_id` (FK cards, CASCADE), `card_name` (500), `title` (200), `message` (Text), `summary_title` (Text, null), `created_at`, `updated_at`; index (`rule_id`, `user_id`).
- `automations_notify_state`: PK (`rule_id`, `user_id`), same FKs, `last_sent_at`, `created_at`, `updated_at`.
- `repository.enqueue_notice(db, *, rule_id, user_id, card_id, card_name, title, message, summary_title) -> None`
- `repository.queued_pairs(db, *, sent_before: datetime) -> list[tuple[str, str]]`: (rule, person) with queued rows whose state is absent or `last_sent_at <= sent_before`, oldest first.
- `repository.lock_queued(db, rule_id, user_id) -> list[dict]`: the pair's rows, oldest first, `FOR UPDATE SKIP LOCKED`.
- `repository.delete_queued(db, ids: Sequence[str]) -> None`
- `repository.last_notice_sent(db, rule_id, user_id) -> datetime | None`
- `repository.claim_quiet_period(db, rule_id, user_id, *, now, sent_before) -> bool`: one `INSERT … ON CONFLICT DO UPDATE … WHERE last_sent_at <= :sent_before RETURNING`; true for exactly one of two concurrent callers. With a window of 0 the caller skips the claim and stamps.
- `repository.stamp_notice_sent(db, rule_id, user_id, *, now) -> None`: unconditional upsert of `last_sent_at`, used with a window of 0 and by a scan.
- `repository.record_summary_run(db, *, rule_id, execution_id, people, cards) -> None`: one closed run row, `subject_id=None`, `trigger_kind="summary"`, `state="done"`, summary `{"code": "summary_sent", "people", "cards"}`.
- `repository.RUN_RETENTION_DAYS = 90`; `repository.purge_runs(db, *, now) -> int`: deletes rows with `started_at` before the cut-off and state other than `running`; holds and rules are untouched.
- `AutomationSettings.notify_window_minutes: int` (key `automations.notify_window_minutes`, clamped 0 to 1,440, default 15), added to `INSTANCE_LOCAL_GENERAL_KEYS`.
- `main._purge_automation_runs_loop`, the shape of `_purge_mutation_batches_loop`, same interval.

- [ ] **Step 1: tests.** Repository: `test_claim_is_won_once` (two real sessions), `test_claim_is_free_again_after_the_window`, `test_queued_pairs_skips_a_pair_in_its_quiet_period`, `test_deleting_a_rule_deletes_its_queue_and_state`, `test_stamp_always_writes`, `test_purge_runs_keeps_day_89_and_running_rows` (day 91 goes, day 89 stays, an old `running` row stays, the hold stays). Settings: default 15, clamps −1 → 0 and 5,000 → 1,440. Transfer: both tables instance-local, the key not exported. Startup: the loop is started and cancelled with the others. Migration: up, down, up.
- [ ] **Step 2:** run them — they fail.
- [ ] **Step 3:** implement; each model says in a comment that it is instance-local.
- [ ] **Step 4:** green; `test_alembic_timestamp_defaults.py` green; Ruff, mypy. Commit `Queue rule notifications and delete runs after 90 days`.

### Task 2: Notices — compose, read check, delivery

**Agent:** backend-dev. **Rules:** `card-read-scope.md`, `db-sessions-events-audit.md`. **Port from:** `SRC/backend/turbo_ext_automations/notify_digest.py` and `SRC/backend/tests/test_notify_digest.py` (card items only; survey items are PR 3).

**Files:** create `automations/notices.py`, `tests/services/automations/test_notices.py`; modify `automations/gateway.py` and its test, `models/user.py` (`NOTIFICATION_TYPE_SPECS`: `NotificationTypeSpec("automation_notice")` after `approval_status_changed`), `tests/services/test_db_session_holding.py`.

**Interfaces — Consumes:** Task 1. **Produces:**
- `gateway.readable_for(db, user_id: str, card_ids: Sequence[str]) -> set[str] | None`: `None` when the user is missing, inactive or expired; else the ids `card_detail_readable_ids` keeps. It reads through the session it is given and never commits it.
- `gateway.send_notices(recipients: list[dict]) -> int`: converts `user_id` / `card_id` to `uuid.UUID`, calls `deliver_notification_batch(..., notif_type="automation_notice", actor_id=None)` **without** `require_card_read` (its module-mode check would drop every summary, whose `card_id` is `None`; the read check is `readable_for`). No session of its own is open during the call.
- `@dataclass(frozen=True) Notice(user_id, card_id, card_name, title, message, summary_title=None)`
- `compose(rule: dict, notices: list[Notice]) -> Composed` (pure): one card → its own title and message, `link="/cards/<id>"`, `card_id` set, `data={"rule_id"}`. Several → title from `summary_title` rendered with `rule.name`, `count`, `cards`, else `"<rule name> (<n>)"`; first message line is the card names (90 characters, then `+k`), then up to 10 lines `• <card> — <title>`, then `+k`; `link="/admin/automations/activity?rule=<id>"`; `card_id=None`; `data={"open": "detail", "rule_id", "rule_name", "count", "card_ids"}` (50 ids at most, no names). A card appears once.
- `send_or_queue(rule, notices) -> Sent(sent: int, queued: int, cards: int)`: the event path. `sent` counts people a notification was handed over for, not bell rows; `cards` the cards those notifications cover.
- `class Collector: add(notice); async flush(rule, *, dry_run) -> Sent`: the scan path, one notification per person.
- `flush_queue(now) -> list[Flushed(rule_id, people, cards)]`: the minute tick, one entry per rule that sent something.
- The rendered title is clipped to 200 characters and the message to 2,000 before they are sent or queued; an empty title falls back to the rule's name.

**How a delivery works.**
- *Event, per person:* one short session.
  1. Read the pair's `last_sent_at`. Inside the window (and the window is not 0): insert only the new notices into the queue, commit, done. The read check waits for the flush.
  2. Otherwise take the pair's queued rows (`lock_queued`), add the new notices and ask `gateway.readable_for`.
  3. Person gone or nothing readable: delete the taken rows, commit, done. Nothing is stamped.
  4. Else claim the quiet period (with a window of 0, stamp it). Claim lost to a concurrent sender: insert the new notices into the queue, leave the taken rows where they are, commit, done.
  5. Claim won: delete the taken rows, commit, then `gateway.send_notices` with no session open.
- *Tick (`flush_queue`), per due pair:* steps 2 to 5 with no new notices. A pair whose rows are locked by an event is skipped (`SKIP LOCKED`) and waits for the next minute.
- *Scan (`Collector.flush`), per person:* take the pair's queued rows (`lock_queued`), join them to the scan's notices, read check, stamp `last_sent_at` (`stamp_notice_sent`, never a claim), delete the taken rows, commit, send. With nothing readable: delete the taken rows, stamp nothing. A dry run takes, stamps and deletes nothing. Without this a nightly scan would push the queued rows back every night.
- Each person is handled inside its own `try`: one failure is logged and the others go on. A flush for a rule that no longer exists does nothing.
- Delivery is at most once: a crash between the commit and the send loses that notification, never doubles it.

- [ ] **Step 1: tests.** Ported pure tests of `compose`. Database: `test_first_event_is_sent_and_the_second_is_queued`, `test_the_tick_sends_one_summary_when_the_window_ends`, `test_an_event_after_the_window_takes_the_queue_with_it`, `test_a_scan_sends_one_notification_per_person`, `test_a_scan_takes_the_queue_with_it`, `test_a_long_title_is_clipped_and_an_empty_one_is_the_rule_name`, `test_unreadable_cards_are_left_out_of_title_text_count_and_ids`, `test_nothing_readable_sends_and_stamps_nothing`, `test_access_is_checked_when_sending_not_when_queueing`, `test_inactive_or_expired_person_gets_nothing`, `test_window_zero_sends_every_event`, `test_a_paused_rule_still_flushes_its_queue`, `test_two_concurrent_events_send_once` (two sessions), `test_an_event_during_the_tick_flush_is_sent_once`, `test_a_lost_claim_only_inserts_the_new_notice` (the rows already queued keep their `created_at`), `test_one_failing_person_does_not_stop_the_others`, `test_a_flush_for_a_deleted_rule_does_nothing`. Gateway: `readable_for` for an inactive, an expired and a partly allowed user; `send_notices` accepts string ids. Session guard: no session is open while the batch is delivered.
- [ ] **Step 2:** run — import error. **Step 3:** implement. **Step 4:** green; Ruff, mypy. Commit `Group and deliver rule notifications`.

### Task 3: The `notify` action in the model, engine and tick

**Agent:** backend-dev.

**Files:** modify `automations/model.py`, `subjects.py`, `actions.py`, `engine.py`, `schedule.py`, `repository.py`; their tests (`test_repository.py:251-254` today pins that a restricted reader sees subject-less rows: it is inverted here).

**Interfaces — Produces:**
- `ACTION_KINDS["notify"] = ("recipients", "title_template")`, optional `message_template`, `summary_title_template`; category `people`; removed from `UNRELEASED_ACTIONS`. `recipients` is a list of 1 to 20 person references; problems reuse the person codes with path `actions[i].recipients[j]`; new code `too_many_recipients`. `summary_title_template` accepts only `rule.name`, `count`, `cards` (new code `placeholder_unknown`).
- `subjects._action_needs` reads `recipients` too, so a rule whose only use of a role is a recipient still loads the card's stakeholders.
- In the texts of `notify`, `trigger.source_name`, `trigger.target_name`, `card.parent_id` and the old and new values of a `parent_id` change render empty. `RunContext.template_context()` is cached and shared with the other actions, so `act_notify` renders on a **copy** with those values blanked and never changes the cache.
- `actions.act_notify(a, ctx) -> ActionResult`: people resolved over all recipients and de-duplicated; the fallback person is used only when no recipient at all resolves. Codes: `notified` (`{"count": sent, "queued"}`) when anyone was sent to; else `notice_queued` (`{"count"}`) when anything was queued; else `nobody_to_notify`. `RunContext.collector: notices.Collector | None`. Counters: with a collector (a scan, a test run) the action counts only `queued`, and the flush alone sets `notified` = people; without one (an event) the action counts `notified` and `queued` from `send_or_queue`.
- `engine.scan` creates the collector, passes it to each run and flushes it once in the `finally`, after the batches close; `ScanResult.counters["notified"]` = people reached. A test run flushes with `dry_run=True`: it counts the people and sends nothing. When the rule was deleted during the scan there is no flush.
- A flush that sent something writes one run row **per rule** (`repository.record_summary_run`): `engine.scan` writes it for a scan, with the scan's `execution_id`; `schedule.tick` writes it for each entry `flush_queue` returns, with a new `execution_id` (the column is not null). An event that takes the queue with it writes none. `run_counts` ignores `summary` rows. `_visible_subjects` stops returning rows without a subject to a restricted reader: their card count would include hidden cards.
- `schedule.tick` calls `notices.flush_queue(now_utc)` first, inside its own `try`: a failure there never stops the scans.

- [ ] **Step 1: tests.** Model: valid notify, empty recipients, 21 recipients, unknown summary placeholder, `notify` offered by the vocabulary. Actions: each code, a mixed outcome (one sent, one queued), fallback used only when nobody resolves (one empty role and one filled: the fallback person gets nothing), one person holding two roles is told once, a cost placeholder renders empty. Engine: `test_a_scan_over_three_cards_sends_one_notification`, `test_a_test_run_sends_nothing`, `test_a_failing_card_does_not_lose_the_others_notices`, `test_a_role_recipient_is_resolved_without_a_stakeholder_condition` (event path, through `handle_event`), `test_three_cards_one_person_counts_one_notified`, `test_a_rule_deleted_mid_scan_flushes_nothing`. Templating: the other-card placeholders render empty in a notify text and still render in a to-do text of the same run. Repository: `test_run_counts_ignore_summary_rows`, `test_a_restricted_reader_sees_no_summary_row`. Tick: `test_a_failing_flush_does_not_stop_the_scans`.
- [ ] **Step 2:** fail. **Step 3:** implement. **Step 4:** green, whole `tests/services/automations`; Ruff, mypy. Commit `Let a rule notify people`.

### Task 4: A test run no longer holds the rule's slot

**Agent:** backend-dev.

**Files:** modify `api/v1/automations.py` (`test_run_draft`, `test_run_saved_rule`), `scan_jobs.py` docstring; `tests/api/test_automations_jobs.py`, `tests/services/automations/test_schedule.py`.

**Behaviour:** the slot of a test run is `test:<user id>:<rule id, or "draft">`: one test run per person and rule, never in the way of Run now or of a scheduled scan, and a 409 still points at the job of the same rule. The existing test that a draft has a slot of its own (`test_automations_jobs.py:150-176`) keeps passing. A test run still leaves no log entry (it writes nothing), which is acceptable now that it can no longer hold anything back.

- [ ] **Step 1: tests.** `test_run_now_starts_while_a_test_run_is_going`, `test_a_scheduled_scan_runs_while_a_test_run_is_going`, `test_a_second_test_run_of_the_same_rule_by_the_same_person_answers_409`, `test_one_person_can_test_two_rules_at_once`, `test_two_people_can_test_the_same_rule`.
- [ ] **Step 2:** fail. **Step 3:** implement. **Step 4:** green. Commit `Keep test runs out of the way of real runs`.

### Task 5: Templates

**Agent:** backend-dev. **Port from:** `SRC/backend/turbo_ext_automations/templates/` files 01 to 03, 05, 06, 08, 09 and 11 (10, 12, 13 and 14 need PR 3 or 4; 04 and 07 are left out, Agent's calls 12 and 13).

**Files:** create `automations/templates.py`, `tests/services/automations/test_templates.py`; modify `automations/rule_service.py` (`save` gains `template_key: str | None = None`, added to the data only when it creates a rule; `stored_form` is unchanged, or a later edit would erase the key), `schemas/automations.py`, `api/v1/automations.py`, `frontend/src/i18n/locales/en/admin.json` (`securityLog.fields.template`), `tests/api/test_automations.py`.

**Interfaces — Produces:**
- `templates.TEMPLATES: tuple[Template, ...]`, eight entries: `unowned-cost-centre`, `eol-within-180-days`, `new-app-without-capability`, `low-data-quality`, `phase-out-entered`, `initiative-kickoff`, `critical-without-technical-owner`, `component-end-of-life`; categories `governance`, `lifecycle`, `data_quality`, `delivery`. `Template(key, category, name, description, rule)`.
- A **text slot** is a text parameter of an action (`*_template`), addressed `actions.<i>.<param>`. `templates.slots(t) -> dict[str, str]`: slot → English text.
- `templates.build(t, *, name, description, texts) -> dict`: the rule payload with the given texts; an unknown slot raises `ValueError`; a missing one keeps the English text.
- Changes from the source: the two texts of `unowned-cost-centre` that print the annual cost are reworded without it; descriptions say what the rule does today (the source's `phase-out-entered` mentions a tag it never sets, `critical-without-technical-owner` names the wrong owner, `new-app-without-capability` says "fallback architect" but assigns the creator). `responsible` exists on Initiative and ITComponent in the seed and is kept.
- `GET /automations/templates` (view) → `[{key, category, name, description, definition, subject_type, texts, usable, problems}]`; `problems` come from the rule validator.
- `POST /automations/templates/{template_key}/use` (manage), body `{name, description, texts}` → `201 RuleOut`: saved through `rule_service.save` with `template_key`, always paused, with every check a hand-written rule passes (full read scope, cost access). The route runs `rule_service.check` first: `save` alone would store a rule with problems as paused. Unknown key 404; unusable template 422 with the problems; unknown slot 422. Audit `admin.automation.created` with context `{"card_type", "template"}`.

- [ ] **Step 1: tests.** `test_every_template_is_valid_on_the_seeded_metamodel`, `test_no_template_text_prints_a_cost_field`, `test_no_template_uses_an_unreleased_action`, `test_build_replaces_only_known_slots`. API: list (200; 403 without view; a template whose role was removed is not usable and says why), use (201 paused with the sent texts; 403 with view only; 404; 422 unknown slot; 422 unusable; a restricted reader and a caller without cost access are refused as `POST /rules` refuses them; the log entry; `test_editing_a_rule_keeps_its_template_key`).
- [ ] **Step 2:** fail. **Step 3:** implement. **Step 4:** green; guards `test_route_auth_guard.py`, `test_audit_log_guard.py`, `test_api_conventions_guard.py`. Commit `Offer rule templates`.

### Task 6: Runs of a card, settings route, OpenAPI

**Agent:** backend-dev. **Rules:** `card-read-scope.md`, `api-contracts.md`.

**Files:** modify `schemas/automations.py`, `api/v1/automations.py`, `repository.py`, `frontend/src/i18n/locales/en/admin.json` (`securityLog.fields.notify_window_minutes`), `frontend/src/features/admin/securityLogAutomations.test.tsx`; `tests/api/test_automations_runs.py`, `tests/api/test_read_scope_sentinel_sweep.py`; regenerate `docs/api/openapi.json`.

**Interfaces — Produces:** `GET /automations/cards/{card_id}/runs` (view, then `require_card_readable(mode="module")`) → `{count, last_state, last_rule_name, last_started_at}`, all but `count` null when there is none. Counts the runs of the last 90 days that still exist. `SettingsIn` / `SettingsOut` gain `notify_window_minutes` (0 to 1,440), recorded in the log like the others.

- [ ] **Step 1: tests.** No runs, several runs, last one failed; 403 without view; 404 hidden card and unknown card with the same body; settings round trip, 422 outside the range, log entry. The sweep calls the new route.
- [ ] **Step 2:** fail. **Step 3:** implement; `python scripts/dump_openapi.py`. **Step 4:** green. Commit `Show how many runs touched a card`.

### Task 7: Demo data and the two Sonar warnings

**Agent:** backend-dev (demo, `test_file_text.py` by mcp-dev), frontend-dev (`filePreview.test.ts`).

**Files:** modify `seed_demo_automations.py`, `main.py`, `tests/services/test_seed_demo_automations.py`; `mcp-server/tests/test_file_text.py` lines 180, 183, 186; `frontend/src/lib/filePreview.test.ts` lines 85 to 89.

- Marker `automations_templates`: the templates PR 1's demo does not already cover (`unowned-cost-centre`, `low-data-quality`, `initiative-kickoff`, `component-end-of-life`), paused, plus one `summary` run row. Nothing is sent.
- In the two test files write the replacement character as its escape `\ufffd`. The assertions do not change.

- [ ] **Step 1: tests.** `test_template_rules_are_seeded_once_and_paused`, `test_a_stack_seeded_by_pr1_gets_the_new_rules`, `test_no_two_demo_rules_share_a_name`. **Step 2:** fail. **Step 3:** implement. **Step 4:** green, both edited test files green. Commit `Seed demo rules from templates`.

### Task 8: The Notify form, its words and Activity

**Agent:** frontend-dev. **Rules:** `frontend-patterns.md`, `frontend-grids.md`, `i18n-locales.md`.

**Files:** modify `types/index.ts`, `actionModel.ts`, `actionForms.tsx`, `summary.ts`, `jobWords.ts`, `ActionLine.tsx`, `runWords.ts` (`OWN_WORDS`, `runSummary`: the words of a `summary` row), `activityColumns.tsx`, `RunDetailDialog.tsx`, `SettingsPage.tsx`, `en/automations.json`; their tests.

**Behaviour:** *Notify people*: a list of people (each with the existing person control; **Add a person**, remove), title, message, and under the message "When several cards match, one summary is sent" with the summary title. `templateVariables` leaves out `trigger.source_name` and `trigger.target_name` when the action is `notify`; the summary title's menu offers only `rule.name`, `count` and `cards`. The sentence reads "notify the Technical Owner and Anna Rossi". Test run: "would notify 3 people". Activity shows a delivery row as "Summary sent to 3 people about 12 cards", with no card. Settings gains "Group notifications for" (minutes) with one line of explanation; 0 reads "send each one at once".

- [ ] **Step 1: tests** for each behaviour above, plus every new problem and result code has a sentence (`actionCodes.test.ts`). **Step 2:** fail. **Step 3:** implement. **Step 4:** green; lint, Biome, `tsc`. Commit `Write a notification in the rule editor`.

### Task 9: Templates page

**Agent:** frontend-dev.

**Files:** create `TemplatesPage.tsx` and its test; modify `AutomationsLayout.tsx` (tab for everyone with view; button **Start from a template** beside **New rule** for manage), `RulesPage.tsx` (empty state), `App.tsx`, `lib/routePermissions.ts`, `lib/pageTitle.ts`, `api.ts`, `types/index.ts`, `en/automations.json`; their tests.

**Behaviour:** cards grouped by category: name, description, the sentence from `summary.ts`, the chips of the Rules list, **Use this template**. Unusable: button disabled, reasons listed with the existing problem sentences. After use the editor opens on the new paused rule. A load failure shows an error with **Try again**. Without manage there is no button.
Names, descriptions and slot texts are the keys `templates.<key>.name`, `.description`, `.texts.<slot>` (dots of the slot written as `_`), read with `t(key, { skipInterpolation: true })`, so `{{card.name}}` stays as it is. The page sends the texts in the person's language, and the sentence on each card is computed from those texts, not from the backend's English ones. The parity test's placeholder pattern (`frontend/src/i18n/i18n.test.ts:54`, `\{\{\w+\}\}`) is widened to `[\w.]+`, as `scripts/i18n/check_locales.py:50` already does, so a translation that drops `{{card.name}}` fails.

- [ ] **Step 1: tests.** Grouping, sentence, use → `POST` body with localised texts and intact placeholders, navigation, unusable reasons, no button with view only, retry; `every template key and slot the backend ships has its English strings` (reads `backend/app/services/automations/templates.py` as text, the way `actionCodes.test.ts` reads the backend). **Step 2:** fail. **Step 3:** implement. **Step 4:** green; `routePermissions.test.ts`, `pageTitle.test.ts`, lazy-route guard. Commit `Add the Automations templates page`.

### Task 10: Notification type and detail

**Agent:** frontend-dev. **Rules:** `extensions-ui.md`.

**Files:** create `components/AutomationNoticeDetail.tsx` and its test; modify `NotificationDetailDialog.tsx`, `NotificationBell.tsx`, `NotificationPreferencesDialog.tsx`, `theme/tokens.ts`, `types/index.ts`, `en/notifications.json`; their tests.

**Behaviour:** `automation_notice` has an icon (`bolt`), a colour token and a row in the preferences. A summary opens the dialog: the rule's name, the count, one chip per card resolved with `fetchCardsByIdsLenient`; a card no longer readable shows nothing; 51 or more cards end with "+k more". **Open** (Activity) shows only with `automations.view`, which the dialog's `canAccessPath` check already decides. The extension slot is untouched.

- [ ] **Step 1: tests** for each sentence above. **Step 2:** fail. **Step 3:** implement. **Step 4:** green. Commit `Show which cards a rule notification is about`.

### Task 11: The chip on the card

**Agent:** frontend-dev.

**Files:** create `features/automations/CardRunsChip.tsx` and its test; modify `features/cards/CardDetailContent.tsx` and its test, `en/automations.json`.

**Behaviour:** first in the row `card-header-slot`, before the extension slot, gated on `!boScoped` and `automations.view` (without it no request is made). "3 automation runs", border and icon by the last outcome, tooltip with the last rule and when; a link to `/admin/automations/activity?card=<id>`. Renders `null` with no runs, while loading and on error, so the row's `&:empty` still hides it. Re-reads when the card's `updated_at` changes.

- [ ] **Step 1: tests** for each sentence above, and that the PPM initiative page shows it. **Step 2:** fail. **Step 3:** implement. **Step 4:** green. Commit `Show automation runs on the card`.

### Task 12: Manual and screenshots

**Agent:** docs-keeper for checks; the calling session writes the English text. **Rules:** `docs.md`.

`docs/admin/automations.md`: Notify people and grouping, Templates, the new setting, "Activity keeps 90 days", test runs do not block real ones. Short cross-references in `docs/guide/notifications.md` (new type, summary dialog) and `docs/guide/card-details.md` (chip). The manual says that the first notification of a quiet period goes out at once and the rest follow as one summary per window, also for an import. Screenshots `127_admin_automations_templates` and `128_admin_automations_notify` in `scripts/screenshots/pages.ts` and in the page; 124, 125 and 126 are retaken (new button, new tab, more rules).

- [ ] Write, `mkdocs build --strict` through `docker-docs.sh`. Commit `Document notifications and templates`.

### Task 13: Browser specs

**Agent:** e2e-tester. **Files:** create `frontend/e2e/automations-notify.spec.ts`.

Three journeys on the isolated stack: use a template, turn it on, change a card, the recipient sees the notification; Run now on a rule that matches two cards → one summary whose dialog shows both chips; the chip on the card opens Activity filtered on it. The spec deletes what it creates.

- [ ] Write; run in Task 14. Commit `Browser specs for rule notifications and templates`.

### Task 14: Close

**Agent:** calling session.

- [ ] **Step 1:** `/translate` on a clean tree, allowlist checked; then `docs-keeper` with `capture --only 124,125,126,127,128`.
- [ ] **Step 2:** the test files named in Tasks 1 to 11 and the guards of the areas touched; mypy on a refreshed venv; Vitest on the changed files. Independent groups run side by side.
- [ ] **Step 3:** `docker-e2e.sh all e2e/automations-notify.spec.ts e2e/automations-rules.spec.ts e2e/automations-run.spec.ts`.
- [ ] **Step 4:** Visual Acceptance: Templates, the Notify form, a summary's dialog, the chip, Settings. The owner is away for this run and delegated it (22 December 2026): the calling session checks the screenshots and leaves them for the owner to see afterwards.
- [ ] **Step 5:** `vapt` (new routes and tables); report first.
- [ ] **Step 6:** `/VERSION`, `CHANGELOG.md` (**Added**: rules can notify people, templates, runs on the card; **Changed**: Activity keeps 90 days, a test run no longer delays a real run).
- [ ] **Step 7:** merge updated `origin/main` (also at every task boundary, at least hourly), re-run the tests of the diff.
- [ ] **Step 7b:** update `.claude/rules/feature-map.md` with this PR's couplings (asked by the owner, 22 December 2026). Write down, for the owner to approve later and without editing those files: the lines for `.claude/rules/automations.md` (notices, templates, and "Jobs live in memory: one per rule" becoming "one real run per rule; test runs have their own slot"), lines b1 to b7 of PR 1's guidance review that are still true, the agents' rows, and the learnings worth saving.
- [ ] **Step 8:** review chain in the order of `CLAUDE.md`, each step by a fresh agent; every finding fixed.
- [ ] **Step 9:** push, open the PR. If main moved after the security review, merge it only when GitHub reports a conflict, at most twice, and run the security review again. Guard edits that may need the owner's `guard-change-approved` label, each with its reason: `UNMAPPED_PARAMS` (`template_key`, not a card).
- [ ] **Step 10:** after CI: CodeQL red is fixed before the merge; a red mutation job does not block (owner, 21 December 2026). The Guard Ratchet label can only come from the owner: if it is needed, stop before the merge. Otherwise merge, check main's CI, report.

## Rule files by feature changed

| # | Feature | Rule files |
|---|---|---|
| 2 | Card page | `card-read-scope.md`, `cost-items.md`, `licensing-items.md`, `ppm.md`, `risk-register.md`, `turbolens-grc.md`, `archimate.md`, `diagrams.md` |
| 29 | Notifications, comments, subscriptions | `db-sessions-events-audit.md`, `extensions-ui.md` |
| 34 | Settings | `settings-and-seed.md` |
| 35 | Audit & history | `db-sessions-events-audit.md`, `mcp-server.md` |
| 36 | Workspace transfer | `workspace-transfer.md` |
| 45 | User manual | `docs.md`, `i18n-locales.md` |
| 46 | Demo data | `settings-and-seed.md`, `testing-ci.md`, `docs.md`, `bpm.md`, `ppm.md`, `licensing-items.md` |
| 47 | Automations | `automations.md`, `card-read-scope.md`, `db-sessions-events-audit.md`, `relations.md`, `workspace-transfer.md`, `frontend-grids.md` |

Every change: `api-contracts.md`, `frontend-patterns.md`, `i18n-locales.md`, `docs.md`, `testing-ci.md`, `workspace-transfer.md`, `vapt.md`.

## Feature map coverage

One row per relation of `.claude/rules/feature-map.md` that starts or ends at a feature this PR changes (2, 29, 34, 35, 36, 45, 46, 47).

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 1 Cards & inventory | 29 Notifications | Nothing | — |
| 1 Cards & inventory | 35 Audit & history | Nothing | — |
| 1 Cards & inventory | 47 Automations | Nothing: same events | — |
| 2 Card page | 13 BPM | Nothing | — |
| 2 Card page | 12 PPM / Initiatives | The PPM initiative page shows the chip because it renders the card content | 11 |
| 2 Card page | 23 ADR & SoAW | Nothing | — |
| 2 Card page | 24 Risk Register | Nothing | — |
| 2 Card page | 25 TurboLens & Compliance | Nothing | — |
| 2 Card page | 21 Reports | Nothing | — |
| 2 Card page | 10 Costs | Nothing | — |
| 2 Card page | 11 Licensing | Nothing | — |
| 2 Card page | 26 EOL | Nothing | — |
| 2 Card page | 8 Data quality & flags | Nothing | — |
| 2 Card page | 27 Calculations | Nothing | — |
| 2 Card page | 30 Live updates | The chip re-reads when the open card refreshes | 11 |
| 2 Card page | 4/5/7/28/29/31/35 Relations, Stakeholders, Tags, Todos, Comments, Resources, History | Nothing | — |
| 2 Card page | 42 Extensions | The core chip sits before the header slot in the same row; the slot contract is unchanged | 11 |
| 3 Metamodel admin | 47 Automations | A template whose field or role is missing is shown as not usable, with the reason | 5, 9 |
| 4 Relations | 47 Automations | Nothing | — |
| 6 Org chart & cones | 34 Settings | Nothing | — |
| 10 Costs | 2 Card page | Nothing | — |
| 10 Costs | 36 Workspace transfer | Nothing | — |
| 12 PPM / Initiatives | 29 Notifications | Nothing | — |
| 12 PPM / Initiatives | 2 Card page | The PPM initiative page shows the chip | 11 |
| 12 PPM / Initiatives | 34 Settings | Nothing | — |
| 13 BPM | 29 Notifications | Nothing | — |
| 23 ADR & SoAW | 29 Notifications | Nothing | — |
| 24 Risk Register | 29 Notifications | Nothing | — |
| 25 TurboLens & Compliance | 29 Notifications | Nothing | — |
| 26 EOL | 35 Audit & history | Nothing | — |
| 27 Calculations | 35 Audit & history | Nothing | — |
| 28 Surveys & Todos | 29 Notifications | Nothing | — |
| 28 Surveys & Todos | 47 Automations | Nothing | — |
| 29 Notifications | 42 Extensions | The detail dialog gains a core section beside the slot; a new core type also reaches extension channels that ask for it | 10 |
| 29 Notifications | 30 Live updates | Nothing | — |
| 34 Settings | 10 Costs | Nothing | — |
| 34 Settings | 41 AI features | Nothing | — |
| 34 Settings | 29 Notifications | Nothing: the grouping window belongs to Automations settings | — |
| 34 Settings | 42 Extensions | Nothing | — |
| 36 Workspace transfer | 16 ArchiMate | Nothing | — |
| 36 Workspace transfer | 18 Diagrams | Nothing | — |
| 42 Extensions | 36 Workspace transfer | Nothing | — |
| 46 Demo data | 25 TurboLens & Compliance | Nothing | — |
| 46 Demo data | 23 ADR & SoAW | Nothing | — |
| 46 Demo data | 13 BPM | Nothing | — |
| 46 Demo data | 47 Automations | Four more paused rules and a delivery row, under a new marker | 7 |
| 47 Automations | 1 Cards & inventory | Nothing in the write path; new read of a card's runs behind the card read check | 6 |
| 47 Automations | 4 Relations | One template reads relations | 5 |
| 47 Automations | 5 Stakeholders | Recipients are resolved through the same person references | 3 |
| 47 Automations | 6 Org chart & cones | Nothing | — |
| 47 Automations | 7 Tags | Nothing | — |
| 47 Automations | 10 Costs | Notification texts keep cost values empty; a template with a cost condition needs cost access, as a rule does | 3, 5 |
| 47 Automations | 8 Data quality & flags | One template reads the quality score | 5 |
| 47 Automations | 26 EOL | One template reads end of life | 5 |
| 47 Automations | 17 Data Modeller | Nothing | — |
| 47 Automations | 23 ADR & SoAW | Two templates create draft decisions with the existing action | 5 |
| 47 Automations | 24 Risk Register | Three templates raise risks with the existing action | 5 |
| 47 Automations | 28 Surveys & Todos | Four templates create to-dos with the existing action | 5 |
| 47 Automations | 29 Notifications | New type `automation_notice`, grouped, sent only about cards the person can read | 2, 3, 10 |
| 47 Automations | 33 Users & auth | Nothing new: templates and chip use `view` and `manage` | 5, 6, 11 |
| 47 Automations | 34 Settings | New key `automations.notify_window_minutes`, instance-local | 1, 6 |
| 47 Automations | 35 Audit & history | `notify` is not an audited write; using a template is logged as a rule created; delivery rows in Activity | 3, 5 |
| 34 Settings / module flags (§2b) | — | One more key-scoped setting, no module switch | 1, 6 |
| 36 Workspace transfer (§2b) | — | Queue, quiet periods and the new setting stay on the instance | 1 |
| 43 MCP server (§2b) | — | Nothing: no tool for Automations | — |
| 42 Extensions, grants (§2b) | — | Nothing | — |
| 38 Excel import/export (§2b) | — | Nothing in code; an import that fires a rule sends the first notification at once and one summary per window after it, and the manual says so | 2, 12 |
| 39 REST / OpenAPI / OData (§2b) | — | Three new operations in the spec | 6 |
| 35 Audit log / history / rollback (§2b) | — | A sent notification is never recalled by a rollback; the manual says so | 12 |
| 30 Live updates (§2b) | — | The bell is fed as before | — |
| 40 Custom locales (§2b) | — | New keys in existing namespaces | 8, 9, 10 |
| 44 Deploy (§2b) | — | No new environment variable | — |
| 45 User manual (§2b) | — | New sections, two screenshots, two cross-references | 12 |
| 46 Demo data (§2b) | — | See 46 → 47 | 7 |
| 37 Platform migration (§2b) | — | Nothing | — |

## Agent's calls

1. Template texts are saved in the language of the person who uses the template, not in English: people receive those to-dos and notifications.
2. Templates are Python data, not JSON files: they are type-checked and need no packaging rule.
3. Grouping claims the quiet period in one database statement, so two simultaneous events cannot both send. The source reads, then writes.
4. A notification is sent at most once; a crash at the wrong moment can lose one, never double it.
5. The summary's payload holds card ids, not names; the dialog resolves them for the reader.
6. `GET /cards/{card_id}/runs` returns the count and the last outcome, not the list: the chip needs only that, and Activity shows the list.
7. A reader who cannot see every card does not see delivery rows in Activity, because their count includes hidden cards.
8. A test run takes a slot of its own per person and rule and still leaves no log entry.
9. PR 1's demo already has four of the eight template rules, so the demo adds the other four.
10. Old runs are deleted by a background loop like the one for change batches; the 90 days are a constant, not a setting.
11. Delegated choice, conservative: a notification text never names another card (the ends of a relation, the parent's id); those placeholders render empty and the Notify form does not offer the names. To-dos, risks and decisions of PR 1 use the same placeholders and are **not** changed here: left for the owner.
12. Delegated choice, conservative: the template "Card archived with open relations" is left out. It validates but can never fire: when the event arrives the card is archived, and the engine reads neither the relations nor the people of an archived card. Changing that read changes PR 1's engine, so it is left for the owner.
13. Delegated choice, conservative: the template "Approved card edited" is left out: core already notifies every stakeholder when an approval breaks, so its recipient would be told twice.

## Not in this PR

Surveys, webhooks and workspace transfer of rules (PR 3); lifecycle from relations (PR 4). The four templates that need them, and the two left out by Agent's calls 12 and 13.
