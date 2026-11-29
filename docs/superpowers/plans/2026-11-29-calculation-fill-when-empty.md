# Calculations that fill a field only when empty — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A calculation can be marked *Only fill when empty*: it writes only into an empty target, the field stays editable, every fill leaves a History event, and fills also run in the admin's Run and in a nightly pass; formulas gain `TODAY()` and `YEAR()`.

**Architecture:** One new boolean column on `calculations`, read by the engine (`calculation_engine.py`). Fill rules run only on paths that can record them: card create/update (inside the save's own event), and a new service `calculation_fill.py` that locks one card, fills it and publishes a whole-`attributes` event — used by the admin Run and by a nightly loop in `main.py`. Every other caller of `run_calculations_for_card` skips fill rules.

**Tech Stack:** FastAPI, SQLAlchemy 2 async, Alembic, simpleeval (backend); React 19, MUI 6, Vitest, i18next (frontend); MkDocs (docs); Playwright (e2e).

**Spec:** `docs/superpowers/specs/2026-11-29-calculation-fill-when-empty-design.md` (approved 2026-11-29).

## Global Constraints

- Branch `feat/calculation-fill-when-empty`, worktree `.claude/worktrees/calculation-fill-when-empty`; implementers (`backend-dev`, `frontend-dev`, `e2e-tester`, `docs-keeper`) never commit — the controlling session commits each task.
- Migration `207`, `revision = "207"`, `down_revision = "206"`; column `only_when_empty Boolean NOT NULL server_default=sa.false()`.
- "Empty" means: key absent, `None`, `""` or `[]` — nothing else (`0` and `False` are values).
- `TODAY()` returns the **UTC** date as `"YYYY-MM-DD"`; `YEAR(x)` returns `int` or `None`.
- A fill rule never removes a value: a `None` result writes nothing.
- A fill result for a `single_select` target is written only if it is an option key; `multiple_select` only if every element is. Otherwise nothing is written and the run counts as a success.
- Fill events: `event_bus.publish("card.updated", {"id", "source": "calculation_fill", "changes": {"attributes": {"old": <whole dict>, "new": <whole dict>}}}, db=db, card_id=..., user_id=<actor or None>)` — never per-field keys.
- A fill never breaks approval and never sends a notification.
- Nightly loop at **00:15 UTC**.
- Workspace import (`_finalize_cards`) does **not** apply fill rules.
- Ordinary (non-fill) calculations: behaviour, locking and History unchanged.
- English UI strings only (`frontend/src/i18n/locales/en/admin.json`); other locales via `/translate` before the PR.
- Every commit: `cd backend && ruff format . && ruff check .` when backend changed.

## Plan rulings (refine the spec; tell the owner when presenting)

- **Which paths apply fill rules.** The spec's table says "card save and every other write that runs calculations". Several callers of `run_calculations_for_card` publish no `attributes` event (relation create/update/delete in `relations.py` and `card_write_service.py`, PPM writes via `recalculate_and_rescore`, TurboLens apply, `PATCH /cards/bulk` at `cards.py:2197`, workspace import), so a fill there would change a card with no trace (an anti-goal). Ruling — fill rules run on:
  - `create_card`, `update_card` — and therefore everything that writes through them: survey answers (`survey_apply.py:724`), the extension data bridge, catalogue imports, `bo_relationship_writes.py`;
  - `POST /cards/bulk-create` (`cards.py:1107`) — new rows of the Excel import and the MCP `create_cards_bulk`; it publishes the same `card.created` event;
  - the admin Run and the nightly pass.
  Every other caller skips them; the nightly pass closes the gap within a day.
- **Run report** gains `cards_filled: int` (cards a fill changed), shown to the admin in the Run report.
- **Other readers of active calculation targets keep counting fill rules as today** — `field_gate.calculated_targets` (extension-locked fields), `cost_components.py` and the PPM Timeline mapping check (`ppm_timeline.py`). Only `GET /calculations/calculated-fields` (the card-page lock) leaves them out.
- **An empty result is not written**: `None`, `""` and `[]` all count as "nothing to fill" (reason `empty_result`), so a fill never produces an event without a visible value. A non-list result for a `multiple_select` target is not written.

## Review Focus

1. A person clears Priority and saves → it is refilled at once and the save's History entry shows the filled value, not "Low → —" (Task 3, `test_update_card_event_shows_filled_value`).
2. A person types a value while the nightly pass runs → the typed value survives (Task 4, `test_fill_card_rechecks_under_lock`).
3. Start Date in 2031 with options `fy24`–`fy27` → Fiscal Year stays empty, no error, the calculation is not red (Task 2, `test_fill_invalid_single_select_option_writes_nothing`).
4. An APPROVED Initiative filled overnight → still APPROVED, nobody notified (Task 4, `test_fill_card_keeps_approval_and_sends_no_notification`).
5. A card where the fill writes nothing but an ordinary calculation or the data-quality score changes in the same pass → `updated_at` unchanged, no event (Task 4, `test_fill_card_without_fill_pins_updated_at`).

---

### Task 1: The `only_when_empty` option end to end (model, API, transfer, editable field)

**Files:**
- Create: `backend/alembic/versions/207_calculation_only_when_empty.py`
- Modify: `backend/app/models/calculation.py` (after `blanks_as_zero`)
- Modify: `backend/app/api/v1/calculations.py` (`CalculationCreate`, `CalculationUpdate`, `CalculationResponse`, `_to_response`, create/update handlers, `get_calculated_fields`)
- Modify: `backend/app/services/workspace_io/schema.py` (Calculations `ConfigSection.columns`)
- Test: `backend/tests/services/test_alembic_207_calculation_only_when_empty.py`, `backend/tests/api/test_calculations.py`, `backend/tests/services/test_workspace_io_roundtrip.py`

**Interfaces:**
- Produces: `Calculation.only_when_empty: Mapped[bool]` (default `False`); API field `only_when_empty: bool` on create/update/response; `GET /calculations/calculated-fields` omits fill rules.

- [ ] **Step 1: Write the failing tests**
  - `test_alembic_207_...`: upgrade from 206 adds a NOT NULL column defaulting to false on existing rows; downgrade drops it (copy the shape of `test_alembic_206_required_stakeholder_roles.py`).
  - API: `test_create_calculation_with_only_when_empty` (POST with `true` → response `only_when_empty is True`); `test_update_only_when_empty` (PATCH flips it); `test_only_when_empty_defaults_false`; `test_calculated_fields_omits_fill_rules` (an active fill rule on `Initiative.Priority` → `"Priority" not in resp.get("Initiative", [])`); `test_calculated_fields_keeps_field_targeted_by_both` (an ordinary and a fill rule on the same field → field listed); `test_only_when_empty_requires_admin_metamodel` (member → 403); `test_only_when_empty_rejects_non_boolean` (`"yes"` → 422).
  - Workspace: `test_calculation_flags_round_trip` — export a calculation with `only_when_empty=True, blanks_as_zero=True`, import into an empty target → both `True`; import a bundle row without the columns over an existing row → existing values kept.
- [ ] **Step 2: Run them** — from the repo root, `./scripts/test.sh tests/services/test_alembic_207_calculation_only_when_empty.py tests/api/test_calculations.py tests/services/test_workspace_io_roundtrip.py` (paths without `backend/`; every later "Run" uses the same script) → FAIL.
- [ ] **Step 3: Implement** — model column; migration `207` (`op.add_column(..., server_default=sa.false())`); schemas mirror `blanks_as_zero`; `columns` of the Calculations section gains `"blanks_as_zero"` and `"only_when_empty"`; `get_calculated_fields` adds `Calculation.only_when_empty == False` to its `where`.
- [ ] **Step 4: Run them** → PASS; also `tests/services/test_workspace_io*.py` and the alembic guard tests (`test_alembic_timestamp_defaults.py`).
- [ ] **Step 5: Regenerate OpenAPI** — `python scripts/dump_openapi.py`; commit `docs/api/openapi.json` with the task.
- [ ] **Step 6: Commit** — `feat(calculations): only_when_empty option, kept editable, carried by workspace transfer`.

### Task 2: Engine — `TODAY()`, `YEAR()`, fill semantics, Validate dates

**Files:**
- Modify: `backend/app/services/calculation_engine.py` (`SAFE_FUNCTIONS`, new helpers, `apply_calculation`, `run_calculations_for_card`, `validate_formula` date seeding)
- Test: `backend/tests/services/test_calculation_fill_engine.py` (new), `backend/tests/services/test_calculation_engine_validate.py`

**Interfaces:**
- Consumes: `Calculation.only_when_empty` (Task 1).
- Produces:
  - `def _TODAY() -> str` and `def _YEAR(value: Any) -> int | None`, registered as `"TODAY"` / `"YEAR"` in `SAFE_FUNCTIONS`.
  - `def is_empty_value(value: Any) -> bool` (absent is checked by the caller as `attrs.get(key)`).
  - `def fill_value_allowed(field_def: dict | None, value: Any) -> bool` — `False` when `is_empty_value(value)`; `True` for non-select targets; option-key check for `single_select`; for `multiple_select` the value must be a list whose every element is an option key.
  - `apply_calculation(calc, card, context, *, field_def: dict | None = None) -> tuple[bool, str | None]` — signature extended with the keyword only.
  - `run_calculations_for_card(..., apply_fill_rules: bool = False) -> list[dict]`: when `False`, `only_when_empty` calculations are skipped (absent from the results); each result dict gains `"only_when_empty": bool` and `"wrote": bool` (target value changed by this calculation).
  - `def filled_fields(results: list[dict]) -> set[str]` — target fields of results with `only_when_empty and wrote`.
  - `def preview_fill(calc: Calculation, card: Card, context: dict, field_def: dict | None) -> dict` → `{"would_write": bool, "reason": "field_set" | "invalid_option" | "empty_result" | "error" | None, "value": Any, "error": str | None}`; evaluates the formula regardless of the current value and writes nothing. A formula that raises → `would_write False, reason "error"`, `error` = the engine's message (the same text `_failed` composes). Precedence when several apply: `error`, then `empty_result`, then `invalid_option`, then `field_set`.

- [ ] **Step 1: Write the failing tests** (`test_calculation_fill_engine.py`, pure where possible):
  - `test_today_is_utc_iso_date` (monkeypatch `calculation_engine.datetime` — the repo has no freezegun — to 2026-11-29T23:30Z → `"2026-11-29"`); `test_year_parses_iso_string_date_and_datetime`; `test_year_bad_input_is_none` (`None`, `""`, `"abc"`, `5` → `None`).
  - `test_is_empty_value` — `None`, `""`, `[]` → True; `0`, `False`, `"x"`, `["a"]` → False.
  - `test_fill_skips_non_empty_target` (attrs `{"Priority": "high"}`, formula `"low"` → stays `"high"`, success).
  - `test_fill_writes_into_absent_none_blank_and_empty_list` (parametrized).
  - `test_fill_none_result_writes_nothing` (target absent stays absent); `test_ordinary_none_result_still_removes`.
  - `test_fill_invalid_single_select_option_writes_nothing` (options `fy24..fy27`, result `"fy31"` → absent, success, no `last_error`).
  - `test_fill_multiple_select_requires_every_key` (also: a string result for a `multiple_select` target writes nothing).
  - `test_fill_blank_string_and_empty_list_results_write_nothing`.
  - `test_run_calculations_skips_fill_rules_by_default` and `test_run_calculations_applies_fill_rules_when_asked` (result carries `only_when_empty` and `wrote`; `filled_fields` returns `{"Priority"}`).
  - `test_preview_fill_reports_field_set_invalid_option_empty_result_error_and_value`.
  - In `test_calculation_engine_validate.py`: `test_validate_accepts_date_compared_with_today` (`IF(data.actualStart > TODAY(), "a", "b")` on Initiative → valid).
- [ ] **Step 2: Run them** — `./scripts/test.sh tests/services/test_calculation_fill_engine.py tests/services/test_calculation_engine_validate.py` → FAIL.
- [ ] **Step 3: Implement** — helpers as above; `run_calculations_for_card` loads the card type's `fields_schema` **only when** at least one fill rule is about to run, and passes each fill rule its `field_def`; `validate_formula` seeds `date` fields with an ISO string (`"2026-01-01"`) instead of `1`.
- [ ] **Step 4: Run them** → PASS; then every `tests/services/test_calculation_*.py` and `tests/api/test_calculations.py` (ordinary behaviour unchanged).
- [ ] **Step 5: Commit** — `feat(calculations): TODAY/YEAR and fill-only-when-empty semantics in the engine`.

### Task 3: Fill rules on card create, bulk create and update, shown in the save's History

**Files:**
- Modify: `backend/app/services/card_write_service.py` (`create_card` ~L817, `update_card` ~L921), `backend/app/api/v1/cards.py` (`POST /cards/bulk-create`, the `run_calculations_for_card` call ~L1107)
- Test: `backend/tests/services/test_card_write_fill_rules.py` (new), `backend/tests/api/test_cards_bulk_create.py` (or the existing bulk-create test file)

**Interfaces:**
- Consumes: `run_calculations_for_card(..., apply_fill_rules=True)`, `filled_fields` (Task 2).

- [ ] **Step 1: Write the failing tests**
  - `test_create_card_applies_fill_rule` (Initiative created without Priority, active fill rule `"low"` → `attributes["Priority"] == "low"`).
  - `test_update_card_event_shows_filled_value` (card with Priority `"high"`; update clears it → stored `"low"`; the `card.updated` event's `changes["attributes"]["new"]["Priority"] == "low"`).
  - `test_update_card_event_gains_attributes_when_only_external_id_changed` (Priority absent, update changes only `external_id` → event `changes` has `attributes` with `old` lacking `Priority` and `new` with `"low"`).
  - `test_update_card_fill_does_not_break_approval` (APPROVED card, update changes only `external_id` — `name` is in `STATUS_BREAKING_FIELDS` and would break it by itself — fill writes Priority → `approval_status` stays APPROVED).
  - `test_update_card_notification_lists_only_person_changes` (notification `data.changes == ["external_id"]`).
  - `test_bulk_create_applies_fill_rule` (`POST /cards/bulk-create` with an Initiative row lacking Priority → stored `"low"`).
  - Regression guard, passes before and after: `test_other_writers_do_not_fill` (creating a relation on a card with empty Priority leaves it empty).
- [ ] **Step 2: Run them** → the new-behaviour tests FAIL; the regression guard passes.
- [ ] **Step 3: Implement** — snapshot `attrs_before = dict(card.attributes or {})` before the update loop; call `run_calculations_for_card(..., apply_fill_rules=True)` in `create_card`, `update_card` and the bulk-create route; after the calculations, for `filled = filled_fields(results)`, put the filled values into `changes["attributes"]["new"]`, creating `changes["attributes"] = {"old": attrs_before, "new": <copy with filled keys>}` when the person did not change attributes. Compute `approval_broke` and the notification's field list from the person's changes **before** this step. Leave `recalculate_and_rescore` and all other callers on the default.
- [ ] **Step 4: Run them** → PASS; then `tests/services/test_card_write_service.py`, `tests/services/test_updated_at_invariant.py`, `tests/api/test_cards*.py` touching update.
- [ ] **Step 5: Commit** — `feat(calculations): fill rules on card create, bulk create and update, recorded in the save's history`.

### Task 4: Fill service — one locked card, admin Run, nightly loop

**Files:**
- Create: `backend/app/services/calculation_fill.py`
- Modify: `backend/app/api/v1/calculations.py` (`recalculate_type`: call the fill pass first; `RecalcReport.cards_filled: int = 0`), `backend/app/main.py` (`_calculation_fill_loop`, task registration beside `cost_rollover_task`, cancelled with the others on shutdown)
- `calculation_engine.run_calculations_for_type` is **not** changed (no import cycle: `calculation_fill` → `card_write_service` → `calculation_engine`, never back).
- Test: `backend/tests/services/test_calculation_fill.py`, `backend/tests/services/test_calculation_fill_loop.py` (copy the harness of `test_cost_rollover_loop.py`), `backend/tests/api/test_calculations.py`

**Interfaces:**
- Consumes: Task 2 helpers; `derived_maintenance` (`derived_writes.py`); `calc_data_quality`; `recompute_derived`; `_get_ppm_exclusions` (`card_write_service.py`); `mutation_batch_service` and `request_batch_id` / `request_origin` (`event_bus.py`); `rollback_service.plan_rollback` / `execute_rollback`.
- Produces (all in `backend/app/services/calculation_fill.py`):
  - `async def fill_types(db) -> dict[str, list[str]]` — type key → target field keys of active `only_when_empty` calculations.
  - `async def candidate_card_ids(db, type_key: str, field_keys: list[str]) -> list[uuid.UUID]` — ACTIVE cards of the type with at least one of those keys absent, JSON `null`, `""` or `[]`.
  - `async def fill_card(db, card_id: uuid.UUID, *, actor_id: uuid.UUID | None) -> bool` — never commits:
    1. load the card `select(Card).where(Card.id == card_id).with_for_update().execution_options(populate_existing=True)`; return `False` when no fill target of its type is still empty;
    2. `before = dict(card.attributes or {})`; then **inside `derived_maintenance(db)`**: `recompute_derived`, `run_calculations_for_card(..., apply_fill_rules=True, exclude_fields=<ppm exclusions>)`, `card.data_quality = await calc_data_quality(db, card)` — so autoflushes never re-date the card;
    3. if `filled_fields(results)` is empty → return `False` (the context manager kept `updated_at`);
    4. else, still inside the block, assign `card.updated_at = datetime.now(timezone.utc)` explicitly (the pin then carries the new value), publish the fill event (Global Constraints; `user_id=actor_id`) and return `True`.
  - `async def fill_cards_of_type(db, type_key: str, *, actor_id: uuid.UUID | None) -> int` — `fill_card` for each candidate on the caller's session; returns the number filled. Used by the admin Run, whose request session and batch already exist.
  - `async def run_nightly_fill(session_factory=async_session) -> dict[str, int]` → `{"examined", "changed", "failed"}`:
    1. one short session: create a `MutationBatch` (label `"Nightly calculation fill"`, origin `"system"`), commit it — the row exists before any card is touched, so a failing card's rollback cannot delete it;
    2. set `request_batch_id` and `request_origin` (`"system"`) with tokens and reset them in `finally` (the pattern of `extensions/data_service.py` `open_batch`, ~L443-456), so nothing leaks into later nights;
    3. read the candidate ids per type in one session and commit; then one session per card: `fill_card(actor_id=None)` + `commit`; an exception is logged, counted in `failed`, rolled back for that card only, and the loop continues;
    4. commit the batch summary when `changed > 0`; delete the empty batch row otherwise (same posture as `_drop_empty_batch`).
- The Run route becomes: `filled = await fill_cards_of_type(db, type_key, actor_id=user.id)` → `report = await run_calculations_for_type(db, type_key)` (its loop skips fill rules by default) → `report["cards_filled"] = filled`. Its row locks are held until the engine's commit: accepted, Run is an admin action.

- [ ] **Step 1: Write the failing tests**
  - `test_fill_card_publishes_whole_attributes_event` (old lacks `Priority`, new has `"low"`, `source == "calculation_fill"`, `user_id is None`, `updated_at` moved).
  - `test_fill_card_rechecks_under_lock` (set Priority to `"high"` after the candidate read, before `fill_card` → returns `False`, value `"high"`).
  - `test_fill_card_without_fill_pins_updated_at` (fill result `None`; an ordinary calc changes another field and the score changes → `updated_at` unchanged, no event).
  - `test_fill_card_keeps_approval_and_sends_no_notification`.
  - `test_candidate_card_ids_skips_archived_and_filled_cards`.
  - `test_run_nightly_fill_counts_and_survives_a_failing_card` (the first card raises after its publish → `failed == 1`, the others filled, their events reference the run's batch).
  - `test_run_nightly_fill_uses_one_batch_per_run_and_resets_context` (two runs → two batch ids; `request_batch_id.get()` is unset after each).
  - `test_run_nightly_fill_with_nothing_to_fill_leaves_no_batch`.
  - `test_rollback_of_nightly_batch_restores_empty_field` (`plan_rollback` + `execute_rollback` on the run's batch id → `Priority` absent again).
  - Loop: `test_calculation_fill_loop_sleeps_to_0015_utc_then_runs` and `test_calculation_fill_loop_backs_off_on_error` (mirror `test_cost_rollover_loop.py`).
  - API: `test_recalculate_reports_cards_filled_and_publishes_events` (POST `/calculations/recalculate/Initiative` → `cards_filled == 1`, one fill event with `user_id` = the admin).
  - Regression guard, passes before and after: `test_workspace_import_does_not_fill` (apply a bundle with an Initiative lacking Priority while a fill rule is active → Priority absent).
- [ ] **Step 2: Run them** → the new-behaviour tests FAIL; the regression guard passes.
- [ ] **Step 3: Implement** as in Interfaces. The loop mirrors `_cost_rollover_loop` (next 00:15 UTC, `logger.info` summary, `asyncio.sleep(3600)` on error).
- [ ] **Step 4: Run them** → PASS; then `tests/services/test_updated_at_invariant.py`, `tests/services/test_db_session_holding.py`, `tests/services/test_rollback_service.py`, `tests/services/test_cost_rollover_loop.py`.
- [ ] **Step 5: Regenerate OpenAPI** (`RecalcReport` changed) and commit — `feat(calculations): fill rules in admin Run and a nightly pass with history events`.

### Task 5: Test button reports whether a fill rule would write

**Files:**
- Modify: `backend/app/api/v1/calculations.py` (`test_calculation`)
- Test: `backend/tests/api/test_calculations.py`

**Interfaces:**
- Consumes: `preview_fill` (Task 2).
- Produces: the Test response gains `"fill_outcome": {"would_write", "reason", "value"}` when the calculation is `only_when_empty` (absent otherwise; existing keys unchanged).

- [ ] **Step 1: Write the failing tests** — `test_test_endpoint_fill_outcome_field_set` (Priority `"high"` → `would_write False, reason "field_set"`), `..._would_write_value` (empty → `True, None, "low"`), `..._invalid_option`, `test_test_endpoint_ordinary_has_no_fill_outcome`, member → 403.
  Also `test_test_endpoint_fill_rule_with_broken_formula_on_filled_field` (Priority `"high"`, formula raises → `success False`, `error` set, `fill_outcome.reason == "error"` — today it would answer success with the stored value).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** — for a fill rule: load `field_def` from the target type's `fields_schema` (`_type_label_and_schema` already reads it), build the context the way `execute_calculation` does, call `preview_fill`; `success`, `error` and `computed_value` come from that evaluation (not from `apply_calculation`), plus `fill_outcome`; still roll back. Ordinary calculations keep today's path. **Step 4: Run** → PASS. **Step 5: Regenerate OpenAPI and commit** — `feat(calculations): Test shows whether a fill rule would write`.

### Task 6: Admin UI and formula editor

**Files:**
- Modify: `frontend/src/types/index.ts` (`Calculation.only_when_empty?: boolean`; the Test result type gains `fill_outcome?: { would_write: boolean; reason: "field_set" | "invalid_option" | "empty_result" | "error" | null; value: unknown; error: string | null }`; `RecalcReport` (~L623) gains `cards_filled?: number`), `frontend/src/features/admin/CalculationsAdmin.tsx` (checkbox beside *Treat blank numbers as zero*, chip in the list, Test result line, function reference list), `frontend/src/features/admin/calculationRunReport.ts` (show `cards_filled` when > 0), `frontend/src/features/admin/FormulaEditor.tsx` (autocomplete: add `TODAY` and `YEAR` to the **non-legacy** list — `YEAR` already sits in the PML `legacy` list ~L111-115, leave that), `frontend/src/features/admin/formulaHighlight.ts` (function names), `frontend/src/i18n/locales/en/admin.json`
- Test: `frontend/src/features/admin/CalculationsAdmin.test.tsx`, a test beside `formulaHighlight.ts` / `FormulaEditor.tsx` if one exists, else `formulaHighlight.test.ts`

**Interfaces:**
- Consumes: API field `only_when_empty` (Task 1), `fill_outcome` (Task 5).
- i18n keys (English values exactly):
  - `calculations.onlyWhenEmpty`: "Only fill when empty"
  - `calculations.onlyWhenEmptyHelp`: "Writes the result only into an empty field, and never changes it afterwards. The field stays editable on the card. Runs when a card is saved, on Run and every night."
  - `calculations.onlyWhenEmptyChip`: "Fills empty"
  - `calculations.fillWouldWrite`: "Would write: {{value}}"
  - `calculations.fillFieldSet`: "Would not write: the field already has a value"
  - `calculations.fillInvalidOption`: "Would not write: {{value}} is not an option of this field"
  - `calculations.fillEmptyResult`: "Would not write: the result is empty"
  - `calculations.fillError`: "Would not write: the formula failed — {{error}}"
  - `calculations.runCardsFilled_one`: "{{count}} card filled by fill-when-empty rules"
  - `calculations.runCardsFilled_other`: "{{count}} cards filled by fill-when-empty rules"

- [ ] **Step 1: Write the failing tests** — checkbox toggles and the save payload carries `only_when_empty: true`; the list shows the chip only on fill rules; the Test dialog renders each `fill_outcome` message (five reasons); the Run report shows the filled count only when `cards_filled > 0` (`calculationRunReport` test); `TODAY` and `YEAR` appear in the reference list, the autocomplete and are highlighted as functions.
- [ ] **Step 2: Run** — `cd frontend && npx vitest run src/features/admin/CalculationsAdmin.test.tsx src/features/admin/formulaHighlight.test.ts` → FAIL.
- [ ] **Step 3: Implement** with MUI components already used on the page; no hex colours (tokens); `useTranslation("admin")`.
- [ ] **Step 4: Run** → PASS; `npm run lint:biome`; `npx tsc --noEmit`.
- [ ] **Step 5: Commit** — `feat(calculations): admin option, chip, Test outcome and TODAY/YEAR in the editor`.

### Task 7: Documentation, changelog, version

**Files:**
- Modify: `docs/admin/calculations.md`, `dev/ARCHITECTURE.md` and `README.md` (only where they list formula functions), `CHANGELOG.md`, `VERSION`

- [ ] **Step 1:** `docs/admin/calculations.md` — `TODAY()` and `YEAR()` rows in the function table; section *Fill only when empty* (spec §8 content: what it does, field stays editable unless an ordinary calculation also targets it, runs when a card is created (one by one or in bulk, e.g. the Excel import) or saved — surveys and extensions included — on Run and nightly at 00:15 UTC; not on relation, PPM, TurboLens or bulk-edit writes nor on workspace import, which the nightly pass catches up; empty results and invalid options not written, approvals and notifications untouched, the Test outcome); *When Calculations Run* gains the nightly pass and notes that an ordinary formula using `TODAY()` refreshes only when it runs.
- [ ] **Step 2:** `VERSION` → next minor above `main`'s at PR time (2.223.0 if `main` is still 2.222.x); `CHANGELOG.md` `## [x.y.0] - <date>` with an **Added** line for the option, `TODAY()`/`YEAR()` and the nightly fill, and a **Fixed** line: workspace transfer now carries a calculation's *Treat blank numbers as zero*.
- [ ] **Step 3:** `scripts/docs/docker-docs.sh all` via `docs-keeper` (after `/translate`, see Finish).
- [ ] **Step 4: Commit** — `docs(calculations): fill only when empty, TODAY and YEAR`.

### Task 8: Browser e2e of the Calculations admin page

**Files:**
- Create: `frontend/e2e/calculations-fill-when-empty.spec.ts`

- [ ] **Step 1:** `e2e-tester` writes a spec: create a fill rule on Initiative Priority with the checkbox ticked, Run, open an Initiative without Priority → Priority is "Low" and its field is editable (no calculated badge); the list shows the chip.
- [ ] **Step 2:** Run only this spec: `scripts/e2e/docker-e2e.sh all frontend/e2e/calculations-fill-when-empty.spec.ts` → PASS.
- [ ] **Step 3: Commit** — `test(e2e): calculations fill only when empty`.

---

## Finish (CLAUDE.md, *Before opening a PR*, in order)

1. `/translate` (new `admin.json` keys, `docs/admin/calculations.md`).
2. `docs-keeper`: `scripts/docs/docker-docs.sh all`.
3. Tests of the diff only (backend paths from the tasks + guard tests; frontend files from Task 6; `python -m mypy app/` after `pip install -e ".[dev]" --upgrade --upgrade-strategy eager`).
4. Review chain with fresh agents: `code-simplifier` → re-run touched tests → `code-reviewer` → fixes (every Minor too) → `security-reviewer` → fixes.
5. Rules follow the code: drafts for `.claude/rules/*.md` whose `paths:` the diff touches, shown one file at a time, edited only on the owner's yes.
6. Ask the owner about learnings (`trail note` only after a yes).
7. `vapt` agent on the isolated stack (the PR adds migration 207).
8. Push, open the PR with the template; mutation scores from CI into the Test Plan.

## After merge (owner's instance, not in the PR)

Configure the three Initiative calculations and the three help texts exactly as in the spec's *Configuration after deploy*; Run once on Initiative; check `cards_filled`.
