# Automations in core, PR 3 (surveys) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task, with the project's named agents (`backend-dev`, `frontend-dev`, `e2e-tester`, `docs-keeper`). Subagents never commit: the calling session commits after each task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A scheduled rule can send one survey about the cards it matched, and a rule about surveys can remind the people who have not answered.

**Architecture:** During a scan the engine collects the cards of `send_survey` (or the surveys of `remind_survey`) and acts once at the end. `survey_batch.py` sends the survey inside the scan's mutation batch and closes the cards' holds in the same transaction. `survey_reminders.py` claims each reminder in one statement, commits, then sends. A card whose survey has not gone out keeps an open hold, and the next scan resumes only the survey for it.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, Alembic, pytest; React 19, MUI 6, Vitest, Playwright; MkDocs.

**Status:** draft. It needs the `spec-plan-reviewer` pass before it is presented as approved.

**Spec:** `docs/superpowers/specs/2026-12-18-automations-core-design.md`. The owner split the spec's PR 3 on 22 December 2026: surveys here, webhooks and workspace transfer in PR 4, lifecycle from relations in PR 5. Task 1 writes that into the spec.

**Reference source (read-only, private, never copied into the repo as a file, never committed or quoted in public text):** `SRC` = `C:\Users\tommaso.chiarella\claude-work\software\automations-porting\automations-src`. "Port" means: rewrite in the core location under the core names. If the folder is gone, stop and tell the calling session.

## Global Constraints

- The "Global Constraints" of the PR 1 and PR 2 plans still hold, except their lists of offered actions and their version lines. In particular: no reference to the extension anywhere, ORM only, no session held across slow work, the `gateway.py` / `repository.py` boundaries, origin `automation`, system authority, one mutation batch per scan, jobs in memory, problems and results are codes, English strings only.
- This PR releases `send_survey`, `remind_survey` and the subject `__surveys__`. `webhook`, `inherit_lifecycle` and the trigger `maintain` stay `not_available`.
- Limits: 500 cards per survey, 20 fields per survey, one `send_survey` or `remind_survey` per rule, 200 active surveys per scan, 5,000 waiting requests per scan, counting only those about cards the person can open; a reminder after 1 to 365 days (default 7), 1 to 20 per person and survey (default 3).
- Days are counted as UTC calendar days, never as 24-hour spans.
- A person is asked or reminded only about cards they can open, and only with an active, unexpired account. A text never names a card and never carries a cost value.
- A rule never closes a survey and never applies an answer.
- `.claude/**`, `CLAUDE.md` and `AGENTS.md` change only after the owner's yes, one file at a time.
- Never lower a guard: no skip, no `no cover`, no shorter list.
- Browser specs never log in: they use the stored admin state and `VIEWER_STORAGE_STATE`.
- Version: `/VERSION` 2.250.0 → 2.251.0 (or the next minor if main moved), with its `CHANGELOG.md` heading.

## Review Focus

1. **The retry repeats the rule's other actions.** A card waiting for its survey must not get its name prefixed twice, a second to-do or a second notification. Pinned by `test_a_retry_resumes_only_the_survey` (Task 3).
2. **A crash between the send and the closing of the holds sends the survey twice.** Both are one transaction. Pinned by `test_the_send_and_the_holds_commit_together` (Task 3).
3. **An empty card list surveys every card of the type.** `survey_service.resolve_targets` ignores an empty `card_ids`. Pinned by `test_no_active_card_left_never_calls_the_survey_service` (Task 3).
4. **Two rules remind the same person about the same survey at once, or the weekly reminder skips weeks by a few milliseconds.** Pinned by `test_a_reminder_is_claimed_once` (Task 2) and `test_a_weekly_rule_reminds_every_week` (Task 4).
5. **A survey reaches or names something its reader may not see:** a card the person cannot open, or a survey shown in Activity to somebody without `surveys.manage`. Pinned by `test_a_person_is_not_asked_about_a_card_they_cannot_open` (Task 3) and `test_survey_rows_need_surveys_manage` (Task 4).

## File Structure

| File | Responsibility |
|---|---|
| `backend/app/models/automation_survey_reminder.py` (new) | The reminder counts, one row per survey and person |
| `backend/alembic/versions/233_automations_surveys.py` (new) | That table, and `survey_pending` on the holds |
| `backend/app/services/automations/survey_batch.py` (new) | Compose and send the scan's survey; the `Delivery` result |
| `backend/app/services/automations/survey_subject.py` (new) | A survey as a rule subject (pure) |
| `backend/app/services/automations/survey_reminders.py` (new) | Compose, claim and send reminders |
| `backend/app/services/automations/{model,actions,engine,gateway,notices,repository,rule_service,templates,batching}.py` | Extended |
| `backend/app/api/v1/automations.py` | Survey vocabulary, the `surveys.manage` gate, survey rows in Activity |
| `frontend/src/features/automations/SurveyForms.tsx` (new) | The two new action forms |

**Order.** Backend 2 → 3 → 4 → 5, frontend 6 → 7. The frontend lane may start after Task 2, since the interfaces below are fixed. `actionCodes.test.ts` and `TemplatesPage.test.tsx` read backend files as text, so they are a gate only at the end of Task 7.

---

### Task 1: The spec says five PRs

**Agent:** calling session. No runtime effect, no test.

**Files:** modify `docs/superpowers/specs/2026-12-18-automations-core-design.md`.

- [ ] **Step 1:** the "Shipped" line (line 3) becomes: `**Shipped:** PR 1 of 5, [TommasoChi/turbo-ea#192](https://github.com/TommasoChi/turbo-ea/pull/192); PR 2 of 5, [TommasoChi/turbo-ea#201](https://github.com/TommasoChi/turbo-ea/pull/201).`
- [ ] **Step 2:** decision 8 reads "Five PRs, each usable; lifecycle from relations is the fifth, on its own (the third was split on 22 December 2026)". Line 45 reads "in five PRs".
- [ ] **Step 3:** in "PR split", row 3 becomes surveys only: *Send surveys from rules and remind the people who have not answered* — `send_survey`, surveys as a subject, `remind_survey` (1 table, 1 column, 1 notification type), the two survey templates and the survey demo rule. A new row 4, `feat/automations-4`: *Call another system, move rules between instances* — webhook helper, allowlist, secrets, the webhook template, workspace transfer of rules. The old row 4 becomes row 5, `feat/automations-5`. One sentence under the table records the split and its date.
- [ ] **Step 4:** the other mentions of the lifecycle PR change from PR 4 to PR 5: line 365 ("Demo data", `automations_lifecycle`), line 472 ("PR 2 to 4" becomes "PR 2 to 5"), line 539 (Agent's call 33, the lifecycle owner string) and the coverage rows at lines 560, 580, 639 and 653 (in 580 and 653 the words are inside the cell, not at its start). Check with `grep -n "PR 4\|PR 2 to 4\|four PR\|Four PR"`: only text added in Step 3 may still say "PR 4". Line 491 ("approved a fourth", 18 December) is history and stays.
- [ ] **Step 5:** commit `Split the surveys out of the third Automations PR`.

**Not part of this task's edits:** line 39 of `.claude/rules/automations.md` ("Jobs live in memory: one per rule…") is out of date. The calling session changes it in this PR with the text the owner approved on 22 December 2026. No agent writes it.

### Task 2: Pending holds, reminder counts, delivery rows

**Agent:** backend-dev. **Rules:** `workspace-transfer.md`, `settings-and-seed.md`, `db-sessions-events-audit.md`.

**Files:** create the model and the migration above; modify `models/__init__.py`, `models/automation_hold.py`, `automations/repository.py`; tests `tests/services/test_alembic_233_automations_surveys.py` (new), `automations/test_repository.py`, `test_workspace_io_local_state.py`.

**Interfaces — Produces:**
- `automations_holds.survey_pending`: Boolean, not null, `server_default=sa.false()`. True means: the rule acted on this card and the survey it is owed has not gone out.
- `automations_survey_reminders`: PK (`survey_id`, `user_id`), FKs to `surveys.id` and `users.id` (CASCADE), `reminders` (Integer, not null), `last_sent_at` (timestamptz, not null), `created_at`, `updated_at` with `server_default=sa.func.now()`.
- `repository.record_hold(..., survey_pending: bool = False)`; an update writes the flag too. `get_hold` returns it.
- `repository.settle_holds(db, rule_id, subject_ids: Sequence[str]) -> None`: sets the flag to false on those rows.
- `repository.due_survey_requests(db, survey_ids, *, before: datetime, now: datetime, max_reminders: int, after: tuple[datetime, str] | None, limit: int) -> list[dict]`: `{response_id, sent_at, survey_id, survey_name, card_id, user_id}` (ids as text, `sent_at` a datetime), ordered by (`sent_at`, `response_id`); `after` is that pair of the last row of the previous page. One query over `SurveyResponse` joined to its survey, card and person and outer-joined to the counts: survey `active`, `sent_at < before`, answer `pending`, card `ACTIVE`, person active and not expired at `now`, and no count row or one with `last_sent_at < before AND reminders < max_reminders`. So nobody who can no longer be reminded is read. It is in the repository because it reads the counts, as `_visible_subjects` joins `Card`.
- `repository.claim_reminders(db, user_id, survey_ids, *, now, before, max_reminders) -> set[str]`: one `INSERT … ON CONFLICT DO UPDATE SET reminders = reminders + 1, last_sent_at = :now WHERE last_sent_at < :before AND reminders < :max RETURNING survey_id`. The rows are inserted in `survey_id` order, so two callers lock them in the same order and cannot deadlock.
- `repository.DELIVERY_KINDS = ("summary", "survey", "survey_reminder")`; `repository.record_delivery_run(db, *, rule_id, execution_id, trigger_kind, state, summary: dict, subject_type: str | None = None, error: str | None = None, batch_id: str | None = None) -> None`: one closed run about no single subject (`subject_id` null). `subject_type` is `__surveys__` for a rule about surveys, so its rows fall under the survey filter of Task 4; it is null for a card rule. `record_summary_run` becomes a call on it.
- `repository.run_counts` leaves out a row of `DELIVERY_KINDS` unless its state is `failed`.

**Workspace-transfer checklist.**

| Item | Answer |
|---|---|
| 1. New module table | `automations_survey_reminders` is instance-local: the counts describe what this instance sent. Its model says so in a comment. No `EntitySection` |
| 2. New config table | None |
| 3. New column on a bespoke core model | None |
| 4. New column on an entity-section model | None: `automations_holds` is instance-local already |
| 5. New settings | None |
| 6. Incompatible shape | No. `FORMAT_VERSION` stays |
| 7. A column that stores ids | None in a transferred table |
| 8. ArchiMate | Not concerned |

- [ ] **Step 1: tests.**
  - `test_a_reminder_is_claimed_once`: two real sessions (the `async_sessionmaker(test_engine)` pattern of `test_claim_is_won_once`) claim the same pair; one set is `{survey}`, the other empty, and `reminders == 1`.
  - `test_a_claim_waits_for_the_quiet_period`, `test_a_claim_stops_at_the_limit`: the third claim with a maximum of 2 returns an empty set.
  - `test_two_claims_in_opposite_order_do_not_deadlock`: two sessions, surveys `[a, b]` and `[b, a]`, both finish within 5 seconds.
  - `test_due_requests_leave_out_answered_archived_closed_and_exhausted`: one row of each kind and one due row; only the due row comes back.
  - `test_people_at_their_limit_do_not_use_up_the_limit`: two exhausted requests older than a due one, `limit=1` → the due one.
  - `test_inactive_and_expired_people_do_not_use_up_the_limit`: the same with an inactive and an expired person.
  - `test_due_requests_page_without_gaps_or_repeats`: three requests with the same `sent_at`, `limit=2`, two pages → each once.
  - `test_deleting_a_survey_or_a_person_deletes_the_counts`.
  - `test_a_hold_keeps_its_episode_when_it_becomes_final`: record pending, settle → `survey_pending` false, same `episode`.
  - `test_a_failed_delivery_counts_as_a_failure_and_a_good_one_does_not_count`.
  - Migration: up, down, up; an existing hold gets `survey_pending = false`.
  - `test_automations_tables_are_instance_local` gains `automations_survey_reminders`.
- [ ] **Step 2:** run `./scripts/test.sh tests/services/automations/test_repository.py tests/services/test_alembic_233_automations_surveys.py tests/services/test_workspace_io_local_state.py` — they fail.
- [ ] **Step 3:** implement. Check that 233 is still the next free number.
- [ ] **Step 4:** green; `test_alembic_timestamp_defaults.py`; Ruff, mypy. Commit `Count survey reminders and keep a card open until its survey is sent`.

### Task 3: Send a survey

**Agent:** backend-dev. **Rules:** `surveys.md`, `card-read-scope.md`, `db-sessions-events-audit.md`. **Port from:** `SRC/backend/turbo_ext_automations/survey_batch.py`, the survey flush in `engine.py`, and their tests.

**Files:** create `automations/survey_batch.py`, `tests/services/automations/test_survey_batch.py`; modify `automations/model.py`, `actions.py`, `engine.py`, `gateway.py`; tests `automations/test_model.py`, `test_actions.py`, `test_engine.py`, `test_gateway.py`, `tests/services/test_db_session_holding.py`, `tests/services/test_rollback_service.py`, `tests/api/test_automations.py`.

**Interfaces — Consumes:** Task 2; `survey_service.resolve_targets(db, survey) -> (targets, cards)`, `expand_fields(db, type, [{key, action}])`, `activate_survey(db, survey, targets, *, actor_id) -> ActivationResult`; `stakeholder_service.roles_for_type`. **Produces:**
- `ACTION_KINDS["send_survey"] = ("name_template", "roles", "fields")`, optional `message_template`, `description_template`; category `people`; removed from `UNRELEASED_ACTIONS`. `roles` is a list of role keys, `fields` a list of `{"key", "action": "maintain" | "confirm"}`.
- `model.MAX_SURVEY_CARDS = 500`, `model.MAX_SURVEY_FIELDS = 20`, `model.SURVEY_TEXT_PLACEHOLDERS = frozenset({"rule.name", "today"})`.
- New problem codes:

  | Code | Path | When |
  |---|---|---|
  | `action_needs_schedule` | `actions[i].kind` | the trigger is not `schedule` |
  | `survey_action_repeated` | `actions[i].kind` | a second `send_survey` (or `remind_survey`, Task 4) in the rule |
  | `too_many_survey_fields` | `actions[i].fields` | more than 20 (`{"max"}`) |
  | `survey_field_repeated` | `actions[i].fields[j]` | the key is listed twice |
  | `survey_field_is_cost` | `actions[i].fields[j]` | the key is in the type's `cost_fields` |

  Reused: `role_unknown` at `roles[j]`, `action_field_unknown` and `action_value_invalid` at `fields[j]`, `placeholder_unknown` at a text.
- `gateway.SurveySent(survey_id: str | None, cards: int, people: int, requests: int)`; `survey_id` is null when nothing was sent.
- `gateway.send_survey(*, name: str, message: str, description: str, card_type: str, card_ids: Sequence[str], roles: list[str], fields: list[dict], settle: Callable[[AsyncSession, list[str]], Awaitable[None]] | None, dry_run: bool) -> SurveySent`.
- `gateway.send_notices(recipients, *, notif_type: str = "automation_notice") -> int`; user and card ids may be `UUID` or text.
- `survey_batch.Delivery(kind: str, state: str, code: str, params: dict)`, `as_dict()`; also used by Task 4.
- `survey_batch.compose(rule: dict, action: dict, today: date) -> dict[str, str]` (pure): `name`, `message`, `description`. The name is one line of at most 200 characters and falls back to the rule's name.
- `survey_batch.flush(rule, action, card_ids, *, once: bool, dry_run: bool, today: date) -> tuple[Delivery, str | None]`: the delivery and the survey's id. It never raises.
- `survey_batch.record(rule_id, execution_id, delivery, *, subject_type: str | None = None, batch_id: str | None = None) -> None`: the Activity row through `record_delivery_run`, with `trigger_kind=delivery.kind`, `summary={"code", **params}` and, for a failed delivery, `error=code`, in its own session; it never raises.
- `ScanResult.deliveries: list[dict]`; `counters["surveys"]` is 1 when a survey was sent, or would be.
- `run_rule(..., survey_room: bool = True)`.

**How it works.**
- *During the scan.* `act_send_survey` writes nothing: it returns `survey_card_added` and counts `survey_cards` (already in `batching.NOT_WRITES`). Outside a scan or a test run (`collector is None`) it fails with `action_not_available`. The scan adds the card to its list **after** `run_rule` returned, so a card whose hold could not be stored is not surveyed.
- *The hold.* `_close_run` records `survey_pending=True` when the run counted `survey_cards`, even if a later action failed.
- *The retry (B1).* A hold with `survey_pending` does not skip the card. `run_rule` then executes **only** the rule's `send_survey` action, with the hold's episode; every other action is left out, `notify` included. If the rule no longer has a `send_survey` action the hold counts as final (`already_fired`). A card that stopped matching is released as today and is not surveyed. **Known exception:** when another action of the same rule takes the card out of the rule's own conditions (it fills the field the condition calls empty) and the send then fails, the next scan releases the card and its survey is lost. This is documented and not retried (Agent's call 10). Run now with "include cards it already acted on" ignores the hold and runs everything, as the person asked.
- *The cap.* Before running a card's actions, a rule with `send_survey` checks `survey_room`. The 501st card that would fire is not touched: no action, no hold. `run_rule` returns `skipped_reason="survey_full"`, which is the signal: the scan breaks out of its loop, sets the note `survey_full`, and leaves the card to the next run. A scan of exactly 500 cards has no note.
- *After the last card, before `batches.close()`,* inside the scan's `try`, when the list is not empty:
  - A **real run** first checks that the rule still exists, and sends nothing if it was deleted. It then takes the batch from `batches.provide()` and calls `flush`, so Rollback of the scan closes the survey. `provide()` is inside the same error handling as the send: if the batch cannot open, the delivery is `failed` with `unexpected_error` and still gets its Activity row.
  - A **test run** does neither: a draft has a random id and no row, and a test run opens no batch. It calls `flush(dry_run=True)` and fills `deliveries`.
  - If the loop itself raised, nothing is sent and the holds stay pending.
- *`gateway.send_survey`,* inside `_write`:
  1. Keep the cards that are active, of `card_type`, and of a visible type. **None left: return without calling `survey_service` (B3).** The outcome is `nobody_to_ask` with 0 cards, and every hold stays pending: those cards were never considered.
  2. Check the roles against `roles_for_type` (`Refused("role_unknown")`) and the fields against the type's cost fields (`Refused("survey_field_is_cost")`): the metamodel may have changed since the rule was saved. `expand_fields` raises `ValueError`; it becomes `Refused("survey_field_unknown")`.
  3. `resolve_targets` on an unsaved `Survey` with `target_filters={"card_ids": [...]}`. For each person keep the cards `readable_for` returns; a missing, inactive or expired person keeps none.
  4. Dry run: return the counts here, before `activate_survey`, which publishes live events.
  5. Somebody left: add the survey (`created_by` null), `activate_survey(actor_id=None)`, count one write.
  6. `settle(db, ids from step 1)`, whether or not somebody was left, then the commit. **The send and the closing of the holds are one transaction (B2).** A card dropped in step 1 keeps its pending hold.
  7. After the session closed: `send_notices(recipients, notif_type="survey_request")`. Not through `pending`: `_deliver` requires a card on each row and would drop them all.
- `settle` is `repository.settle_holds` bound to the rule, or `None` for a rule that does not act once per card: such a rule has no holds, and its next run starts from scratch.
- *Outcomes.* `survey_sent` (`{"survey_id", "cards", "people", "requests"}`) and `nobody_to_ask` (`{"cards"}`) are `done`; `nobody_to_ask` closes the holds of the active cards only, so none when all were archived. A refusal, or `unexpected_error` for a crash, is `failed`: the holds stay pending, the row says why, and **`result.failed` goes up by one**, because the rule's last outcome is derived from that number alone. The same holds for a failed reminder delivery (Task 4). One row per scan, `trigger_kind="survey"`, with the scan's `execution_id`, and the `batch_id` when a survey was sent. A test run writes no row and fills `deliveries`.

- [ ] **Step 1: tests.**
  - Model: a valid action; each code of the table with its path; an event trigger; 21 fields; `{{card.name}}` and `{{count}}` refused in the name; `roles: []` → `action_param_required`; the vocabulary offers `send_survey`.
  - API (`test_automations.py`): `POST /rules` with a valid survey rule 201; with `automations.view` only 403; enabled with a cost field 422 and the code at its path.
  - `compose`: the date, a line break in the name, an empty name.
  - Gateway: `test_no_active_card_left_never_calls_the_survey_service` (two cards of the type exist, both ids passed are archived, `resolve_targets` patched to fail the test; result 0 people, no `Survey` row), `test_an_archived_card_is_left_out_and_the_rest_are_asked`, `test_a_person_is_not_asked_about_a_card_they_cannot_open`, `test_an_inactive_or_expired_holder_is_not_asked`, `test_a_role_or_field_removed_since_is_a_refusal`, `test_a_test_run_counts_the_same_people_and_publishes_nothing` (no row, `event_bus.publish` not called), `test_one_request_notification_per_person`, `test_send_notices_takes_uuids_and_text`.
  - Engine: `test_a_scan_sends_one_survey_for_all_its_cards`; `test_the_survey_joins_the_scans_batch`.
  - `test_a_retry_resumes_only_the_survey`: a rule that prefixes the name, creates a to-do, notifies and sends a survey; the first send is refused; after the second scan the name has one prefix, there is one to-do and one notification, and one survey went out.
  - `test_the_send_and_the_holds_commit_together`, on real sessions because the shared fixture's session cannot roll back: `settle_holds` made to raise → no survey row, both holds still pending; the next scan sends exactly one survey and the holds are final.
  - `test_a_card_whose_hold_was_not_stored_is_not_surveyed`, `test_a_pending_card_that_stopped_matching_is_released_and_not_asked`, `test_a_pending_hold_is_final_once_the_action_is_removed`, `test_a_card_the_rule_archived_is_not_surveyed`, `test_the_501st_card_waits_untouched` (limit patched to 2, three cards; the third has no run and no hold; note `survey_full`), `test_exactly_the_limit_has_no_note`, `test_a_rule_deleted_mid_scan_sends_no_survey`, `test_a_test_run_of_a_draft_fills_deliveries` (a rule dict with a random id and no row: `deliveries` holds `survey_sent` with the people and cards; no batch, no run row, no survey), `test_a_failed_survey_marks_the_rule_failed` (`failed == 1`, `last_outcome == "failed"`), `test_a_batch_that_cannot_open_leaves_a_failed_row`, `test_a_rule_that_changes_its_own_condition_loses_a_failed_survey` (condition: a field is empty; actions: set that field, send a survey; the first send is refused; the second scan releases the card and sends nothing), `test_all_cards_archived_is_nobody_to_ask_and_keeps_the_holds`, `test_nobody_to_ask_is_done_and_closes_the_holds` (active cards nobody holds a role on), `test_a_rule_that_repeats_keeps_no_hold_and_asks_again`.
  - Rollback: `test_rolling_back_the_scan_closes_its_survey_and_keeps_the_answers`.
  - Session guard: `send_survey` calls no delivery inside a session; the list of calls to `deliver_notification_batch` in `gateway.py` stays `[True, True]`.
- [ ] **Step 2:** fail. **Step 3:** implement. **Step 4:** green, the whole `tests/services/automations`, `test_survey_service.py`, `test_survey_targets.py`; Ruff, mypy. Commit `Let a scheduled rule send a survey`.

### Task 4: Rules about surveys, and reminders

**Agent:** backend-dev. **Rules:** `surveys.md`, `card-read-scope.md`, `db-sessions-events-audit.md`. **Port from:** `SRC/backend/turbo_ext_automations/survey_subject.py`, `survey_reminders.py`, the survey branch of `engine.py`, and their tests.

**Files:** create `automations/survey_subject.py`, `automations/survey_reminders.py`, `tests/services/automations/test_survey_subject.py`, `test_survey_reminders.py`; modify `automations/model.py`, `actions.py`, `engine.py`, `gateway.py`, `notices.py`, `repository.py`, `rule_service.py`, `batching.py`, `api/v1/automations.py`, `models/user.py`, `services/survey_service.py` (`delete_survey`); tests `automations/test_model.py`, `test_actions.py`, `test_batching.py` (`reminder_cards` at line 65 becomes `reminder_surveys`), `test_engine.py`, `test_notices.py`, `test_repository.py`, `tests/services/test_survey_service.py`, `tests/api/test_automations.py`, `tests/api/test_automations_jobs.py`, `tests/api/test_automations_runs.py`, `test_notification_type_registry.py`, `test_notification_preferences_exact.py`; regenerate `docs/api/openapi.json` if it changes.

**Interfaces — Consumes:** Tasks 2 and 3. **Produces:**
- `SURVEY_SUBJECT_RELEASED = True`. A rule about surveys accepts only the trigger `schedule` (`trigger_invalid`, `allowed=["schedule"]`) and `model.SURVEY_ACTIONS = ("remind_survey", "notify", "stop")`. New code `action_not_for_subject` at `actions[i].kind`, also for `remind_survey` in a card rule. A recipient of its `notify` must be `{"kind": "user"}` (`person_ref_invalid`, `allowed=["user"]`).
- `normalise_rule` stores `once_per_subject` and `reconcile` as false for it.
- `ACTION_KINDS["remind_survey"] = ("title_template",)`, optional `message_template`, `after_days`, `max_reminders`; new code `number_out_of_range` (`{"min", "max"}`) at the parameter. Texts accept `rule.name`, `count`, `surveys`, `today`. The texts of `notify` about a survey accept `survey.<field>` for every key of `SURVEY_FIELDS` except `target_type`, plus `rule.name` and `today`; its summary title accepts `rule.name`, `count`, `surveys`.
- `gateway.SurveyData(id, name, target_type, sent_at: datetime, requests, answered, people)`; `gateway.active_surveys(limit: int) -> list[SurveyData]`: newest send first, the counts from one grouped query.
- `gateway.can_manage_surveys(db, user_id: str) -> bool`: active, not expired, and holds `surveys.manage`.
- `survey_subject.to_subject(survey, today) -> conditions.Subject`: the flat dict `conditions.read_field` already reads, with `type = "__surveys__"`. `sent_days_ago` is a difference of UTC dates. `completion` is a whole number; 100 when the survey asked nobody.
- `survey_reminders.compose(rule, action, items: list[dict], today) -> dict` (pure): `title`, `message`, `link`, `card_id`, `data`.
- `survey_reminders.flush(rule, action, survey_ids, *, dry_run: bool, now: datetime) -> survey_batch.Delivery`. It never raises.
- `notices.SurveyNotice(user_id, survey_id, survey_name, title, message, summary_title=None)`. A class of its own, so `Notice` and the queue do not change. `Collector.add` takes both.
- `NotificationTypeSpec("automation_survey_reminder", email_default=True)` after `automation_notice`.
- `rule_service.require_survey_access(rule: dict, *, can_manage: bool, scope: CardReadScope) -> None`: **the one place** that decides which rules need `surveys.manage`. It asks `_survey_permission_paths(rule) -> list[str]` and, without the permission, refuses with the new code `survey_permission_required` at each path. Today the function returns `["subject_type"]` for a rule about surveys and nothing for a rule that only sends one. For a rule about surveys it also refuses a scope that misses a card (`read_scope_restricted`). `save`, `set_enabled` (switching on), `ensure_runnable` and `draft_for_scan` gain `can_manage_surveys: bool` and call it; `ensure_runnable` gains `scope`. Switching off is always allowed.
- **PENDING OWNER DECISION: `send_survey` may become `automations.manage` + `surveys.manage`.** If the owner says so, `_survey_permission_paths` also returns `actions[i].kind` for each `send_survey` (one line), and `test_sending_a_survey_needs_only_automations_manage` flips from 201 to 422 (one test). No other gate changes.
- `repository.list_runs`, `get_run` and `run_counts` gain `surveys: bool = False`: a row whose `subject_type` is `__surveys__` is returned only with `surveys=True` and an unrestricted scope. This covers the rows about one survey and the delivery rows of a rule about surveys, which carry the same `subject_type`. Without it `ref_clause` would let the first through, and an unrestricted reader would see both. The routes pass the caller's `surveys.manage`.
- `GET /automations/vocabulary?type=__surveys__`: triggers `["schedule"]`, the eight `SURVEY_FIELDS` with group and source `survey` (`target_type` lists the card type keys), the three actions, `person_refs: ["user"]`, `card_refs: []`. The vocabulary of a card type leaves `remind_survey` out.
- `model.audit_codes()` gains the survey fields; the log calls the subject "Surveys" instead of `__surveys__`.

**How it works.**
- *Scan.* A rule about surveys walks `active_surveys(201)`: 200 are checked, a 201st gives the note `survey_scan_limit`. No hold is read or written and no batch opens (`needs_batch` is already false). Run rows carry the survey's id, name and `subject_type="__surveys__"`.
- *`remind_survey`* returns `survey_reminder_added` and counts `reminder_surveys` (renames the unused `reminder_cards` in `NOT_WRITES` and in `test_batching.py`). After the scan, `flush` computes `before` = midnight UTC of today − `after_days` + 1 day and reads `due_survey_requests` in pages of 1,000. In each page it keeps, per person, the requests about cards `readable_for` returns. It reads on until it has 5,000 of those or there are no more: a block of old requests about cards nobody can open does not stop the newer ones. One more openable request than 5,000 gives the note `reminder_limit`, and the next run goes on. The requests are read after the scan, so an answer or a closing made meanwhile counts.
- *Each person, in a `try` of their own:* one short session: check `readable_for` again, because earlier sends may have taken minutes, `claim_reminders` for those surveys, keep the claimed ones, commit. With no session open: `send_notices(..., notif_type="automation_survey_reminder")`. Nothing readable: nothing is claimed. A crash after the commit loses that reminder and never doubles it.
- *The notification.* One request: its answer form, `card_id` set, `data={"rule_id", "survey_id"}`. Several: `/todos?tab=surveys`, the surveys named and no card, `data={"rule_id", "survey_ids"}`. Title 200 characters, one line; message 2,000.
- *Outcome.* One row, `trigger_kind="survey_reminder"`: `reminders_sent` (`{"people", "requests", "surveys"}`) or `nobody_to_remind`. A crash of the whole flush is `failed` with `unexpected_error` and adds one to `result.failed`. The row is written with `subject_type="__surveys__"`. A test run counts the same people, claims and sends nothing. `counters["reminded"]` counts people.
- *`notify` about a survey.* Sent at the end of the scan, never queued, only to people for whom `can_manage_surveys` is true. One survey links to `/admin/surveys/<id>/results`, several to `/admin/surveys`; `data={"rule_id", "survey_ids"}` without `open`, so the details dialog, whose content is cards, does not open. The Activity row is `Delivery("summary", "done", "survey_summary_sent", {"people", "surveys"})`, written with `survey_batch.record(..., subject_type="__surveys__")`; a card rule keeps `notices.record_summary`.
- `delete_survey` also deletes the `automation_survey_reminder` notifications whose `data.survey_id` is that survey.

- [ ] **Step 1: tests.**
  - Pure: `to_subject` (sent yesterday at 23:59 is one day ago; 0 requests → 100), `compose` for one and for several requests.
  - Model: the three allowed actions; `create_todo` and `send_survey` refused; `remind_survey` in a card rule refused; an event trigger; a role recipient; `after_days` 0 and 366; `max_reminders` 0 and 21; `true` as a number; two `remind_survey`; `{{survey.target_type}}` refused; both options stored as false.
  - Engine: `test_a_survey_rule_walks_the_active_surveys_only`, `test_a_survey_rule_opens_no_batch_and_holds_nothing`, `test_more_than_200_surveys_says_so` (limit patched).
  - Reminders: `test_a_weekly_rule_reminds_every_week` (sent Monday 08:00:00.900; runs on the next two Mondays at 08:00:00.500 both remind), `test_one_reminder_per_person_for_all_surveys`, `test_an_answer_given_during_the_scan_is_not_chased`, `test_a_survey_closed_during_the_scan_is_not_chased`, `test_a_card_the_person_cannot_open_is_not_counted`, `test_unopenable_requests_do_not_block_the_newer_ones` (page size and limit patched to 2; three older requests about cards their people cannot open, one newer that can be: it is reminded), `test_a_failed_reminder_marks_the_rule_failed`, `test_inactive_or_expired_gets_nothing_and_claims_nothing`, `test_run_now_after_the_schedule_sends_nothing`, `test_a_failing_person_does_not_stop_the_others`, `test_a_test_run_claims_nothing_and_counts_the_same_people`.
  - Notices: `test_a_survey_notice_needs_surveys_manage`, `test_several_surveys_are_one_notification`, `test_a_survey_notice_is_never_queued`; the existing `Notice` tests pass unchanged.
  - API: the vocabulary (200, 403 without view, 404 for an unknown type); saving, switching on, Run now and both test runs of a survey rule: success, 422 `survey_permission_required` without `surveys.manage`, 422 `read_scope_restricted` for a restricted reader, 403 with view only; switching off works without `surveys.manage`; `test_survey_rows_need_surveys_manage` (a row about one survey, a `survey_reminder` row and a `survey_summary_sent` row, for an unrestricted reader without the permission: absent from the list, 404 one by one, not in the overview counts; present with it; a card rule's `survey` row stays visible to both); `test_sending_a_survey_needs_only_automations_manage` (201 for a card rule; PENDING OWNER DECISION); the log entry reads "Surveys".
  - `test_deleting_a_survey_removes_its_reminders`; the registry and preference tests list the new type, e-mail on.
- [ ] **Step 2:** fail. **Step 3:** implement; `python scripts/dump_openapi.py` and commit the file if it differs. **Step 4:** green, the whole `tests/services/automations`; `test_route_auth_guard.py`, `test_audit_log_guard.py`, `test_api_conventions_guard.py`, `test_permission_keys_guard.py`, `test_read_scope_sentinel_sweep.py`, `test_card_read_scope_guard.py`; Ruff, mypy. Commit `Let a rule follow up the surveys nobody answered`.

### Task 5: Templates and demo rule

**Agent:** backend-dev. **Rules:** `settings-and-seed.md`. **Port from:** `SRC/backend/turbo_ext_automations/templates/` files 12 and 13, and the survey rule of `demo_data.py`.

**Files:** modify `automations/templates.py` (`_rule` gains `options: dict | None = None`), `seed_demo_automations.py`, `main.py`; tests `automations/test_templates.py`, `tests/api/test_automations.py`, `test_seed_demo_automations.py`, `test_main_startup.py`.

- `quarterly-data-refresh`, category `data_quality`: Application, cron `0 7 1 1,4,7,10 *`, `data_quality` below 100, roles `responsible` and `technicalApplicationOwner`, fields `businessCriticality` (confirm) and `hostingType` (maintain), name "Quarterly data refresh, {{today}}". `once_per_subject` and `reconcile` are **false**: with a hold, a card that stays below 100 would be asked only in the first quarter. The source's cost field and `{{count}}` are dropped.
- `survey-reminder`, category `data_quality`: about surveys, cron `0 8 * * 1`, `completion` below 100 and `sent_days_ago` at least 7, `after_days` 7, `max_reminders` 3, title "Reminder: {{count}} survey requests waiting for you", message naming `{{surveys}}`. Both options false.
- `seed_demo_automation_surveys(db) -> dict`, marker `automations_surveys`, called from `_migrate_and_seed` after the templates seeder: one paused rule, "Mission-critical application below the data-quality target", cron `0 7 * * 1`, `attributes.businessCriticality` is `missionCritical` and `data_quality` below 90, a survey to `technicalApplicationOwner` with the two fields above, once per card. Nothing is sent, no survey and no run row is created.

- [ ] **Step 1: tests.** The existing template tests run over ten templates; `test_the_quarterly_template_asks_again_every_quarter` (both options false), `test_no_survey_template_asks_for_a_cost_field`; API: using each of the two gives 201, paused, with its `template_key`, 403 with view only, and `survey-reminder` 422 without `surveys.manage`. Seed: `test_the_survey_rule_is_seeded_once_and_paused`, `test_a_stack_seeded_by_pr2_gets_the_survey_rule`, `test_seeding_sends_no_survey`, and `test_no_two_demo_rules_share_a_name` still green.
- [ ] **Step 2:** fail. **Step 3:** implement. **Step 4:** green; Ruff, mypy. Commit `Offer the survey templates`.

### Task 6: The survey forms

**Agent:** frontend-dev. **Rules:** `frontend-patterns.md`, `i18n-locales.md`.

**Files:** create `SurveyForms.tsx`, `SurveyForms.test.tsx`; modify `types/index.ts` (`AutomationFieldSource` gains `"survey"`), `actionModel.ts` (icons, defaults, `MAX_SURVEY_FIELDS`), `actionForms.tsx`, `ActionsEditor.tsx`, `ruleModel.ts`, `WhenStep.tsx`, `RuleEditorPage.tsx`, `useSentenceNames.ts`, `summary.ts`, `problemWords.ts`, `vocabularyFixture.ts`, `en/automations.json`; the test file next to each.

**Behaviour:**
- *When.* The first list reads **About** and offers the card types, then **Surveys**, which only a person with `surveys.manage` sees; a rule already about surveys keeps its choice. Choosing Surveys asks before clearing, as a type change does, sets the schedule, and hides **Act once per card** and **Check again every night**.
- *Send a survey.* Name, message, description, the roles to ask, and the fields to review, each with **Confirm** or **Update**. Cost fields are not offered. A line says "One survey for all the cards of a run, up to 500. Each person is asked only about cards they can open." The action is in the menu only for a schedule and only once; one already there stays visible with its problem.
- *Remind people.* Title, message, "Wait at least (days)", "At most (reminders per person and survey)". Only for Surveys.
- *Notify* in a rule about surveys offers named users only and says that only people who manage surveys receive it.
- *Insert variable* offers for each text exactly what the server accepts for it.
- *Sentences.* "…, then send one survey to the Technical Owner." "Every Monday at 08:00, for each active survey, if completion is less than 100, then remind the people who have not answered."

- [ ] **Step 1: tests.**
  - `SurveyForms.test.tsx`: adding a field writes `{key, action: "maintain"}`; switching to Confirm; removing; the add button is disabled at 20; no cost field on offer; the wait and maximum fields write numbers.
  - `WhenStep.test.tsx`: Surveys absent without `surveys.manage`; choosing it with work asks first, then sets the schedule trigger.
  - `ActionsEditor.test.tsx`: the menu with a schedule, with an event, and with a survey action already there.
  - `RuleEditorPage.test.tsx`: the two options are hidden for Surveys, and saving posts `subject_type: "__surveys__"`.
  - `summary.test.ts`: both sentences. `problemWords.test.ts`: each of the eight new codes has its own sentence.
- [ ] **Step 2:** `npm run test:run -- src/features/automations` fails. **Step 3:** implement. **Step 4:** green except the two tests named under "Order"; lint, Biome, `tsc`. Commit `Write survey actions in the rule editor`.

### Task 7: Results, Activity and the bell

**Agent:** frontend-dev. **Rules:** `frontend-grids.md`, `extensions-ui.md`, `i18n-locales.md`.

**Files:** modify `jobWords.ts`, `runWords.ts`, `JobPanel.tsx`, `TemplatesPage.tsx`, `activityColumns.tsx`, `ActivityPage.tsx`, `RunDetailDialog.tsx`, `RulesPage.tsx`, `TemplatesPage.test.tsx`, `actionCodes.test.ts`, `types/index.ts` (`NotificationType`, `AutomationScanResult.deliveries`, the summary's new counts), `components/NotificationBell.tsx`, `theme/tokens.ts`, `features/admin/securityLogAutomation.ts`, `en/automations.json`, `en/notifications.json`; the test file next to each.

**Behaviour:**
- *Test run and Run now.* "It would send 1 survey" and "It would remind 3 people" join the headline sentence; one line per entry of `deliveries` gives the people and cards, or why the survey could not be sent. "Cards that ran into a problem" is `failed` minus the failed deliveries, which the backend counts there too. The notes `survey_full`, `survey_scan_limit` and `reminder_limit` have a sentence each.
- *Activity.* "Survey sent to 8 people about 12 cards", linked to the survey's results for a person with `surveys.manage`; "Nobody to ask"; "3 people reminded about 2 surveys"; "Nobody to remind"; a failed delivery with its reason. A row about a survey links to its results, never to a card. Started by: "Survey" and "Survey reminder".
- *Bell.* `automation_survey_reminder` has the icon `assignment_late`, a colour token and a row in the preferences. A click follows its link.
- *Rules list and log.* The type chip and filter say "Surveys"; the survey condition fields have words in the security log.
- *Templates.* Name, description and texts of the two templates, in English. Without `surveys.manage`, **Use this template** is disabled on a template about surveys, with the sentence of `survey_permission_required` beside it. The route keeps refusing it (Task 5): the button is a courtesy, not the gate.
- `actionCodes.test.ts` also reads `survey_batch.py` and `survey_reminders.py`: every delivery code has a `delivery.*` sentence and every refusal a `failure.*` one.

- [ ] **Step 1: tests** for each sentence above, in the file next to its source; `NotificationBell.test.tsx`: the icon, its colour, and a click that navigates; `ActivityPage.test.tsx`: a survey row has no card link, and no results link without `surveys.manage`; `TemplatesPage.test.tsx`: `survey-reminder` is disabled with its reason without `surveys.manage` and posts with it, and `quarterly-data-refresh` stays enabled in both cases; `JobPanel.test.tsx`: a failed delivery is not counted as a card with a problem. **Step 2:** fail. **Step 3:** implement. **Step 4:** green, with `actionCodes.test.ts` and `TemplatesPage.test.tsx`; lint, Biome, knip, `tsc`. Commit `Show surveys and reminders in Automations`.

### Task 8: Manual and screenshot

**Agent:** the calling session writes the English text; docs-keeper checks. **Rules:** `docs.md`.

- `docs/admin/automations.md`: **Send a survey** (schedule only, one per rule, up to 500 cards, who is asked, no cost fields; what happens when it cannot be sent: the next run sends it and repeats nothing else, except when another action of the rule already took the card out of the rule's conditions: then the card is not asked, so do not let a survey rule change the field its conditions read; Rollback closes the survey; for a rule that does not act once per card, the 500 limit means the same first 500 each time, so narrow its conditions), **Rules about surveys** (who can write one, reminders and their two limits, counted across all rules), the actions table, Templates, Activity.
- `docs/admin/surveys.md`: a rule can send a survey; such a survey has no author. `docs/guide/notifications.md`: the new type. `docs/guide/tasks.md`: one line on reminders.
- Screenshot `129_admin_automations_survey` (the demo rule's Send a survey form) in `scripts/screenshots/pages.ts` and in the page. 124 and 127 are retaken: one more rule, two more templates.

- [ ] Write; `scripts/docs/docker-docs.sh` with `mkdocs build --strict`. Commit `Document survey rules and reminders`.

### Task 9: Browser spec

**Agent:** e2e-tester. **Files:** create `frontend/e2e/automations-surveys.spec.ts`, with the helpers of `automations-notify.spec.ts` (`requireDisposableStack`, `Scratch`).

1. *Send.* In the editor, a scheduled rule with **Send a survey** over two throwaway Applications whose Technical Owner is the stored admin. The test run says one survey and one person, and no survey exists yet. Turn on, Run now; the Activity row opens the survey's results; My Surveys lists both cards; a second Run now sends nothing; Rollback of the batch closes the survey.
2. *Remind.* A rule about surveys: the editor offers only the schedule and the survey actions. Run now on a survey sent today reminds nobody and says so (the shortest wait is one day).
3. *Denied.* With `VIEWER_STORAGE_STATE`, the vocabulary route for `__surveys__` answers 403.

The spec deletes the rules, surveys and cards it creates.

- [ ] Write; run in Task 10. Commit `Browser spec for survey rules`.

### Task 10: Close

**Agent:** calling session.

- [ ] **Step 1:** `/translate` on a clean tree, allowlist checked; then `docs-keeper` with `capture --only 124,127,129`.
- [ ] **Step 2:** the test files named in Tasks 2 to 7 and the guards of the areas touched; mypy on a refreshed venv; Vitest on the changed files.
- [ ] **Step 3:** `docker-e2e.sh all e2e/automations-surveys.spec.ts e2e/automations-rules.spec.ts e2e/automations-run.spec.ts e2e/automations-notify.spec.ts e2e/survey-costs-licenses.spec.ts`.
- [ ] **Step 4:** Visual Acceptance by the owner: both forms, the About list, a test run, Activity, the two templates.
- [ ] **Step 5:** `vapt` (a new table and a changed permission gate); report first.
- [ ] **Step 6:** `/VERSION`; `CHANGELOG.md`, **Added**: "Automations: a scheduled rule can send one survey about the cards it matches." "Automations: a rule can watch surveys and remind the people who have not answered." "Automations: two templates, Quarterly data refresh and Weekly survey reminder."
- [ ] **Step 7:** the calling session changes line 39 of `.claude/rules/automations.md` (already approved). It shows the owner the lines below, one file at a time, and writes only what gets a yes.
- [ ] **Step 8:** ask the owner which learnings to save.
- [ ] **Step 9:** merge updated `origin/main` (also at every task boundary), re-run the tests of the diff.
- [ ] **Step 10:** review chain in the order of `CLAUDE.md`, each step by a fresh agent; every finding fixed.
- [ ] **Step 11:** push, open the PR. No `guard-change-approved` label is expected; if the ratchet asks for one, stop and tell the owner.
- [ ] **Step 12:** after CI: CodeQL red is fixed before the merge; a red mutation job does not block (owner, 21 December 2026).

## Proposed guidance lines (each needs the owner's yes)

**`.claude/rules/automations.md`**
- "**One scan sends one survey, and a rule has at most one survey action.** The send and the closing of the holds are one transaction (`survey_batch.py`, `gateway.send_survey`). A hold with `survey_pending` resumes only `send_survey`: never run the rule's other actions for it."
- "**Never call `survey_service.resolve_targets` with an empty card list**: it surveys every card of the type."
- "**A reminder is claimed before it is sent** (`repository.claim_reminders`), and days are UTC calendar days."
- "**A rule about surveys needs `surveys.manage`**, and so does seeing its runs in Activity."

**`.claude/rules/feature-map.md`**
- §1, row 47: add surveys and reminders.
- §2a, 28 → 47: "A to-do event starts the rules that listen for it; an active survey is a subject a scheduled rule can check"; breaks if "the `todo.*` events, or the survey status and answer columns change".
- §2a, 47 → 28: "Rules create to-dos with origin Automation, send surveys through the survey service, and remind people who have not answered".
- §2a, 47 → 29: add `automation_survey_reminder` and `survey_request`.
- §2a, 47 → 33: add that a rule about surveys needs `surveys.manage`.
- §2b, row 36: add the reminder counts to what stays local. Row 46: one more paused rule.

## Rule files by feature changed

| # | Feature | Rule files |
|---|---|---|
| 28 | Surveys & Todos | `surveys.md`, `card-read-scope.md`, `cost-items.md`, `licensing-items.md`, `extensions-sdk-bridges.md` |
| 29 | Notifications, comments, subscriptions | `db-sessions-events-audit.md`, `extensions-ui.md`, `automations.md` |
| 35 | Audit & history | `db-sessions-events-audit.md`, `mcp-server.md` |
| 36 | Workspace transfer | `workspace-transfer.md` |
| 45 | User manual | `docs.md`, `i18n-locales.md` |
| 46 | Demo data | `settings-and-seed.md`, `testing-ci.md`, `docs.md`, `bpm.md`, `ppm.md`, `licensing-items.md`, `automations.md` |
| 47 | Automations | `automations.md`, `card-read-scope.md`, `db-sessions-events-audit.md`, `relations.md`, `workspace-transfer.md`, `frontend-grids.md` |

Every change: `api-contracts.md`, `frontend-patterns.md`, `i18n-locales.md`, `docs.md`, `testing-ci.md`, `workspace-transfer.md`, `vapt.md`.

## Feature map coverage

One row per relation of `.claude/rules/feature-map.md` that starts or ends at a feature this PR changes (28, 29, 35, 36, 45, 46, 47).

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 1 Cards & inventory | 29 Notifications | Nothing | — |
| 1 Cards & inventory | 35 Audit & history | Nothing | — |
| 1 Cards & inventory | 47 Automations | Nothing: same events | — |
| 2 Card page | 4/5/7/28/29/31/35 Relations, Stakeholders, Tags, Todos, Comments, Resources, History | History shows a survey a rule sent, through the existing `survey.sent` event | 3 |
| 2 Card page | 47 Automations | The chip counts the runs that put the card in a survey, like any run. Runs about surveys never reach it | 3, 4 |
| 3 Metamodel admin | 47 Automations | A role or field a survey action names, once removed, is a problem on the rule and a refusal at sending | 3 |
| 4 Relations | 47 Automations | Nothing | — |
| 10 Costs | 36 Workspace transfer | Nothing | — |
| 12 PPM / Initiatives | 28 Surveys & Todos | Nothing | — |
| 12 PPM / Initiatives | 29 Notifications | Nothing | — |
| 13 BPM | 28 Surveys & Todos | Nothing | — |
| 13 BPM | 29 Notifications | Nothing | — |
| 23 ADR & SoAW | 28 Surveys & Todos | Nothing | — |
| 23 ADR & SoAW | 29 Notifications | Nothing | — |
| 24 Risk Register | 28 Surveys & Todos | Nothing | — |
| 24 Risk Register | 29 Notifications | Nothing | — |
| 25 TurboLens & Compliance | 29 Notifications | Nothing | — |
| 26 EOL | 35 Audit & history | Nothing | — |
| 27 Calculations | 35 Audit & history | Nothing | — |
| 28 Surveys & Todos | 5 Stakeholders | Nothing in the service: a rule asks by role through `resolve_targets` | 3 |
| 28 Surveys & Todos | 1 Cards & inventory | Nothing: applying an answer stays a human act | — |
| 28 Surveys & Todos | 10 Costs | A rule's survey cannot ask for a cost field | 3 |
| 28 Surveys & Todos | 11 Licensing | Nothing: a rule's survey asks attribute fields only | — |
| 28 Surveys & Todos | 8 Data quality & flags | Nothing | — |
| 28 Surveys & Todos | 29 Notifications | `survey_request` unchanged; deleting a survey also removes its single reminders | 3, 4 |
| 28 Surveys & Todos | 47 Automations | An active survey becomes a rule subject; to-do events unchanged | 4 |
| 29 Notifications | 42 Extensions | The new core type also reaches extension channels that ask for it | 4 |
| 29 Notifications | 30 Live updates | Nothing | — |
| 29 Notifications | 47 Automations | New type in the bell and the preferences; the summary dialog stays for cards only | 4, 7 |
| 34 Settings | 29 Notifications | Nothing | — |
| 36 Workspace transfer | 16 ArchiMate | Nothing | — |
| 36 Workspace transfer | 18 Diagrams | Nothing | — |
| 42 Extensions | 36 Workspace transfer | Nothing | — |
| 42 Extensions | 28 Surveys & Todos | Nothing: the surveys bridge is untouched | — |
| 46 Demo data | 25 TurboLens & Compliance | Nothing | — |
| 46 Demo data | 23 ADR & SoAW | Nothing | — |
| 46 Demo data | 13 BPM | Nothing | — |
| 46 Demo data | 47 Automations | One more paused rule under a new marker | 5 |
| 47 Automations | 1 Cards & inventory | A survey keeps only cards still active; no new card write | 3 |
| 47 Automations | 4 Relations | Nothing | — |
| 47 Automations | 5 Stakeholders | A survey asks the holders of the chosen roles, read when it is sent | 3 |
| 47 Automations | 6 Org chart & cones | Nothing: a survey about Organization cards writes no card | — |
| 47 Automations | 7 Tags | Nothing | — |
| 47 Automations | 10 Costs | A cost field is refused when the rule is saved and again when the survey is sent | 3 |
| 47 Automations | 8 Data quality & flags | One template and the demo rule read the score | 5 |
| 47 Automations | 26 EOL | Nothing | — |
| 47 Automations | 17 Data Modeller | Nothing | — |
| 47 Automations | 23 ADR & SoAW | Nothing: a retry of the survey files no second decision | 3 |
| 47 Automations | 24 Risk Register | Nothing: a retry of the survey raises no second risk | 3 |
| 47 Automations | 28 Surveys & Todos | Rules send surveys and remind people; a retry creates no second to-do | 3, 4 |
| 47 Automations | 29 Notifications | `survey_request` and `automation_survey_reminder`, only about cards the person can open | 3, 4 |
| 47 Automations | 33 Users & auth | No new key: a rule about surveys needs `surveys.manage`; inactive and expired people are neither asked nor reminded | 3, 4 |
| 47 Automations | 34 Settings | Nothing | — |
| 47 Automations | 35 Audit & history | The survey joins the scan's batch and Rollback closes it; a reminder is no audited write | 3, 4 |
| 47 Automations | 44 Deploy | Nothing | — |
| 34 Settings / module flags (§2b) | — | Nothing | — |
| 36 Workspace transfer (§2b) | — | The reminder counts and the new hold column stay on the instance; rules travel in PR 4 | 2 |
| 43 MCP server (§2b) | — | Nothing: no tool for Automations | — |
| 42 Extensions, grants (§2b) | — | Nothing | — |
| 38 Excel import/export (§2b) | — | Nothing: survey rules start on a schedule only | — |
| 39 REST / OpenAPI / OData (§2b) | — | No new operation or body; the spec is regenerated if a description changed | 4 |
| 35 Audit log / history / rollback (§2b) | — | "Survey sent" rollback now also serves rules; a sent notification is never recalled | 3, 8 |
| 30 Live updates (§2b) | — | Nothing | — |
| 40 Custom locales (§2b) | — | New keys in existing namespaces | 6, 7 |
| 44 Deploy (§2b) | — | Nothing | — |
| 45 User manual (§2b) | — | New sections, one screenshot, three cross-references | 8 |
| 46 Demo data (§2b) | — | See 46 → 47 | 5 |
| 37 Platform migration (§2b) | — | Nothing | — |

## Agent's calls

**For the owner to look at first**
1. A rule **about surveys** needs `surveys.manage` to save, switch on, test or run, and so does seeing its runs. The spec is silent; without it, `automations.view` would show survey names and answer counts that Admin → Surveys keeps for people with `surveys.manage`. The precedent is cost fields.
2. **PENDING OWNER DECISION: may become `automations.manage` + `surveys.manage`.** `send_survey` needs `automations.manage` only, as the spec says for every action. A person with that permission and without `surveys.manage` can therefore send a survey through a rule. By default only Admin has either. The check sits in `rule_service.require_survey_access`; the other answer is one line and one test (Task 4).
3. When nobody can be asked about the matched cards, the cards count as handled, as with "nobody to notify". They are not asked later if somebody gets the role, until the card stops matching or **Let it act again**. Reason: it is what the other actions do, and an open hold would try the same card at every run without end.

**Narrower than the spec requires**
4. At most one `send_survey` or `remind_survey` per rule, so one hold flag is enough and nobody gets two surveys from one run.
5. A person is asked or reminded only about cards they can open, with an active account. A survey a person sends from Admin → Surveys is unchanged.
6. A rule's survey cannot ask for a cost field, and its texts take only the rule's name and the date: a count would be the whole survey's, not the reader's.
7. A `notify` in a rule about surveys reaches only people who can manage surveys.
8. Reminders: at least 1 day apart and at most 20 per person and survey, counted across all rules. The source's "no limit" is not offered.

**Behaviour**
9. After a failed send the next run resumes only the survey. A card that stopped matching meanwhile is not asked.
10. The exception to call 9 is documented, not retried: when the rule itself moved the card out of its conditions and the send failed, the survey for that card is lost. Reason: asking about a card that no longer matches would break the rule's own condition, and it takes two events together. A person can still send that survey by hand.
11. A run stops at 500 cards for a survey, before touching the next one. A rule that does not act once per card has no holds, so it meets the same first 500 each time, and after a failure its next run repeats every action, as such a rule always does.
12. A card archived before the send is dropped and keeps its open hold: it is asked if it is restored and still matches.
13. A reminder is claimed before it is sent, and a survey is committed before its notifications go out: a crash can lose a notification, never double it. The requests stay visible in My Surveys.
14. One new table (`automations_survey_reminders`), as in the spec. The holds cannot carry the counts: a hold is per rule and card, a count per survey and person, across rules. The waiting state does fit in the holds, as one column.

## The review of the draft, point by point

| Point | Where |
|---|---|
| B1 the retry resumes only the survey | Task 3, "The retry" |
| B2 the hold closes with the send; one survey action per rule | Task 3, step 6 of `send_survey`; `survey_action_repeated` |
| B3 an empty card list | Task 3, step 1 of `send_survey` |
| C1 calendar days | Tasks 2 and 4, `before` |
| C6 the quarterly template | Task 5 |
| C8 `Notice.about` breaks the queue | Task 4: `SurveyNotice` is a class of its own |
| C9 ids as UUID or text | Task 3, `send_notices` |
| C10 the test run stops before `activate_survey` | Task 3, step 4 |
| C11 `expand_fields` raises `ValueError`; costs checked again | Task 3, step 2 |
| C12 people at their maximum use up the limit | Task 2, `due_survey_requests` |
| C13 deadlock in the claim | Task 2, `claim_reminders` |
| C14 parallel tasks on one test file | No parallel backend tasks |
| C15 the feature map is protected | Task 10, step 7 |
| Minor: a false "truncated" at exactly 500 | Task 3, "The cap" |
| B4, C2 to C5, C7, C16, the other minors | Webhooks and transfer: PR 4 |

## Not in this PR

Webhooks, their settings and secrets, their template, workspace transfer of rules, and the check that a card or person a rule names still exists (PR 4). Lifecycle from relations (PR 5). Any change to survey targeting, to the surveys bridge or to the MCP server. Reminders sent by hand from the Surveys page.
