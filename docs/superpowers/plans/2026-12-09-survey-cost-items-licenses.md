# Surveys: cost items and licenses — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Backend tasks go to `backend-dev`, frontend tasks to `frontend-dev`, the browser spec to `e2e-tester`; the calling session commits. No agent reviews its own code.

**Status:** approved by the owner on 2026-12-09 ("Sì, approvo il piano, parti"), after the `spec-plan-reviewer` pass. Screenshot: text only (no demo survey added).

**Goal:** A survey on Application / IT Component cards shows the card's own Costs and Licensing widgets; what the respondent does in them is a proposal stored in the response and written to the card when the response is applied.

**Architecture:** A proposal is an ordered list of operations mirroring the card's write routes. One backend module replays a list through the existing cost / license service functions: inside a rolled-back savepoint for the draft preview and the submit check, through the services' `apply_write` at apply. The four widget components read and write through a small "source" object; the default source is today's card API, the survey source is the operations list plus the preview route.

**Tech Stack:** FastAPI, SQLAlchemy async, Pydantic v2, pytest; React 19, MUI 6, Vitest + Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-09-survey-cost-items-licenses-design.md` (approved 2026-12-09). Executors read it first.

**Mockups:** `docs/superpowers/specs/2026-12-09-survey-cost-items-licenses-design-assets/mockups.html` — screen 1 is Task 7, screens 2 and 3 are Tasks 5 and 6, screen 4 is Tasks 4 and 8. Frontend executors open it before their task; the spec wins where they differ.

**Rule files to read before the first task** (feature map §3 for features 28, 10, 11, plus the always-on ones): `.claude/rules/cost-items.md`, `licensing-items.md`, `cost-fiscal-year.md`, `card-read-scope.md`, `extensions-sdk-bridges.md`, `db-sessions-events-audit.md`, `api-contracts.md`, `frontend-patterns.md`, `i18n-locales.md`, `testing-ci.md`, `docs.md`, `workspace-transfer.md`, `vapt.md`.

## Global Constraints

- No change of behaviour in `card_costs.py`, `card_licenses.py`, `yearly_rows.py`, `item_catalogue.py`, their routes, the card page. Their existing tests pass unchanged. No migration, no new permission key.
- Never touch `backend/app/api/v1/cards.py` or `backend/app/schemas/card.py` (another PR is open on them).
- Field keys are exactly `costs:items` (kind `cost_items`) and `licenses:items` (kind `licenses`).
- A proposal holds at most 200 operations.
- No provider id or name is ever stored in a survey response.
- The replay never commits, never publishes an event and is always rolled back in preview and submit.
- English only: `frontend/src/i18n/locales/en/admin.json`, `en/common.json` and the English manual pages. Other locales come from `/translate` before the PR.
- Tests: backend `./scripts/test.sh <path without backend/ prefix>` (shared test Postgres: one run at a time; a run broken by `relation "roles" does not exist` or a deadlock means another session used it — wait and retry). Frontend, from `frontend/`: `npm run test:run -- <paths>`. Before each backend commit: `cd backend && ruff format . && ruff check .`.
- Commits end with `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.

## Review Focus

1. The card changed between proposal and apply (an item archived, a row removed by someone else): only that response fails, with the service's message; nothing of it is written. → Task 4.
2. The respondent lost the view right between opening the form and submitting: the proposal is discarded, not stored. → Task 3.
3. A proposal holds a `set` or `confirm` on a fiscal year that has left the write window by the time it is applied: refused by the service, response reported as failed. (A cost `remove` or a copy from such a year is not window-checked by the services, on the card page either; the survey adds no rule.) → Task 4.
4. Two widget actions fired in quick succession: neither operation is lost and the list order is the click order. → Task 6.
5. A list of 201 operations, or an amount above the card route's cap (`1e15`): 422, nothing replayed. → Task 2.

## File map

| File | Responsibility |
|---|---|
| `backend/app/schemas/survey_yearly_items.py` (new) | Pydantic models of the operations and of the preview bodies |
| `backend/app/services/survey_yearly_items.py` (new) | Replay: preview (rolled back), old values, apply |
| `backend/app/services/survey_apply.py` | New kinds, `validate_field_rows`, `apply_response` |
| `backend/app/api/v1/surveys.py` | Preview routes, form, submit, redaction, apply report |
| `backend/app/api/v1/card_costs.py`, `card_licenses.py` | Only: expose the existing response shaping under a public name |
| `frontend/src/features/cards/sections/yearlySource.ts` (new) | The source interfaces and the two default (card API) hooks |
| `frontend/src/features/cards/sections/{CostsSection,CostItemDialog,LicensingSection,LicenseItemDialog}.tsx` | Read / write through a source |
| `frontend/src/features/surveys/useSurveyYearlyDraft.ts` (new) | The two survey sources |
| `frontend/src/features/surveys/SurveyRespond.tsx` | Renders the widgets for the two kinds |
| `frontend/src/features/admin/SurveyBuilder.tsx`, `SurveyResults.tsx`, `frontend/src/lib/surveyFieldLabel.ts`, `frontend/src/types/index.ts` | Builder rows, results wording, labels, types |

---

### Task 1: Operation models and the replay service

**Files:**
- Create: `backend/app/schemas/survey_yearly_items.py`, `backend/app/services/survey_yearly_items.py`
- Test: `backend/tests/services/test_survey_yearly_items.py`

**Interfaces — Produces:**

```python
# schemas/survey_yearly_items.py  (pydantic default extra="ignore": a client-sent "old" is dropped)
class CostSetOp(BaseModel):      op: Literal["set"]; year: FiscalYear; key: ItemKey; amount: <as CostItemWrite.amount>; renewal_date: <as CostItemWrite.renewal_date>
class CostRemoveOp(BaseModel):   op: Literal["remove"]; year: FiscalYear; key: ItemKey
class CostConfirmOp(BaseModel):  op: Literal["confirm"]; year: FiscalYear
class CostCopyOp(BaseModel):     op: Literal["copy_to_forecast"]; year: FiscalYear; key: ItemKey
CostOp = Annotated[CostSetOp | CostRemoveOp | CostConfirmOp | CostCopyOp, Field(discriminator="op")]
class CostOpsBody(BaseModel):    ops: list[CostOp] = Field(default_factory=list, max_length=200)

class LicenseSetOp(BaseModel):     op: Literal["set"]; year; metric: ItemKey; key: ItemKey; licensed: <as LicenseCellWrite.licensed>; actual: <as LicenseCellWrite.actual>
class LicenseRemoveOp(BaseModel):  op: Literal["remove"]; year; metric; key
class LicenseConfirmOp(BaseModel): op: Literal["confirm"]; year
class LicenseCopyOp(BaseModel):    op: Literal["copy_to_forecast"]; year; metric; key
LicenseOp = Annotated[..., Field(discriminator="op")]
class LicenseOpsBody(BaseModel):   ops: list[LicenseOp] = Field(default_factory=list, max_length=200)
```

`FiscalYear` = `int` with `ge=MIN_FISCAL_YEAR, le=MAX_FISCAL_YEAR` (`services/fiscal_year.py`); `ItemKey` = `str` with `pattern=KEY_PATTERN` (the constant the card routes' `_KEY` uses). Field limits are taken from `CostItemWrite` / `LicenseCellWrite` by reusing their `Field(...)` definitions (import the models and copy the `FieldInfo` via `CostItemWrite.model_fields[...]`, or lift the limits into module constants in those schema files and use them in both — no behaviour change either way).

```python
# services/survey_yearly_items.py
class ReplayError(Exception):
    index: int      # position of the refused operation
    code: str       # the service's error code (CostError.code / LicenseError.code)
    message: str

async def preview_costs(db: AsyncSession, card: Card, ops: list[CostOp]) -> tuple[list[YearCosts], list[dict | None]]
async def preview_licenses(db: AsyncSession, card: Card, ops: list[LicenseOp]) -> tuple[list[YearLicenses], list[dict | None]]
async def apply_costs(db: AsyncSession, card: Card, user_id: uuid.UUID, ops: list[CostOp], *, deferred_messages: list[dict]) -> bool
async def apply_licenses(db: AsyncSession, card: Card, user_id: uuid.UUID, ops: list[LicenseOp], *, deferred_messages: list[dict]) -> bool
```

- `preview_*`: `sp = await db.begin_nested()`; lock the card row (`select(Card.id).where(Card.id == card.id).with_for_update()`); for each op read its `old`, then run it; read the window (`card_costs.get_window(db, card.id, sm)` / `card_licenses.get_window(db, card, sm)`); **`await sp.rollback()` in a `finally`** (never `async with`: leaving the block commits the savepoint). Returns the window and one `old` per op. A `CostError` / `LicenseError` becomes `ReplayError(index, e.code, str(e))`, raised after the rollback.
- An op runs through exactly these calls: `set` → `card_costs.upsert_item(db, card.id, year, key, amount, renewal_date)` (provider left UNSET) / `card_licenses.merge_cell(db, card.id, year, metric, key, licensed=..., actual=..., catalogue=cat)`; `remove` → `delete_item` / `delete_cell`; `confirm` → `confirm_year`; `copy_to_forecast` → `copy_to_forecast` (licenses: pass `catalogue`). The licenses catalogue is loaded once per replay with `license_catalogue.load_catalogue`.
- `old`: for `set` / `remove` the row `(year, key)` before the op, for `copy_to_forecast` the Forecast-year row of that key before the op, read from `get_year_row` / `get_year`; `{"amount": float, "renewal_date": str | None}` for costs, `{"licensed": int, "actual": int | None}` for licenses, `None` when the row is absent; always `None` for `confirm`.
- `apply_*`: split `ops` into runs of consecutive operations that write the same fiscal year (`copy_to_forecast` writes `current_fiscal_year(sm) + FISCAL_YEAR_LOOKAHEAD`, every other op writes `op.year`). For licenses lock the card row first (costs: `card_costs.apply_write` does). Each run is one `card_costs.apply_write(db, card, user_id, written_year, op, deferred_messages=deferred_messages)` / `card_licenses.apply_write(...)` whose `op` runs the run's operations in order and returns `False` only if every one returned `False`. Service errors propagate unchanged. Returns `True` if any run wrote.

- [ ] **Step 1: Write the failing tests** in `test_survey_yearly_items.py` (factories from `tests/conftest.py`; cost item types and license metrics/types as the existing `tests/services/test_card_costs.py` / `test_card_licenses.py` set them up):

  - `test_preview_costs_with_no_ops_is_the_card_as_it_is` — window equals `card_costs.get_window`.
  - `test_preview_costs_returns_the_draft_and_writes_nothing` — ops `[set licenses 1500 FY cur, remove maintenance FY cur]`; returned current year holds `licenses=1500` and no `maintenance`; afterwards `get_window` on a fresh read equals the window before; `olds == [{"amount": 1200.0, "renewal_date": None}, {"amount": 400.0, "renewal_date": None}]`.
  - `test_preview_costs_order_matters` — `[set X 10 cur, copy_to_forecast cur X]` gives Forecast `X=10`; reversed order raises `ReplayError` with `index == 0`, `code == "unknown_item"`.
  - `test_preview_costs_publishes_no_event` — no `Event` row and nothing in a patched `event_bus.fanout`.
  - `test_preview_costs_surfaces_the_service_error` — archived item added → `ReplayError(index=0, code="archived_item")`.
  - `test_apply_costs_writes_and_groups_runs` — `[set A cur, set B cur, copy_to_forecast cur A, confirm cur]` → rows written; `card.costs_updated` events: 3 (cur, forecast, cur); `attributes.costTotalAnnual` refreshed.
  - `test_apply_costs_keeps_the_stored_provider` — a row with a provider, `set` on it → `provider_id` unchanged.
  - `test_apply_costs_noop_remove_publishes_nothing` — `[remove absent]` → returns `False`, no event.
  - The same eight for licenses (`merge_cell` semantics: `licensed` required; `actual` absent → `None`; Forecast `actual` → `ReplayError(code="forecast_actual")`; event `card.licenses_updated`).
  - `test_ops_body_rejects_201_ops`, `test_cost_set_rejects_amount_above_card_cap` (`1e16`), `test_license_set_requires_licensed`, `test_client_sent_old_is_dropped` — pure Pydantic, no database.

- [ ] **Step 2: Run** `./scripts/test.sh tests/services/test_survey_yearly_items.py` — expected: fails on import.
- [ ] **Step 3: Implement** the two files to the interfaces above.
- [ ] **Step 4: Run** the same command — expected: all pass. Then `./scripts/test.sh tests/services/test_card_costs.py tests/services/test_card_licenses.py` — unchanged, pass.
- [ ] **Step 5: Commit** `feat(surveys): replay cost and license operations for survey proposals`.

### Task 2: Draft preview routes

**Files:**
- Modify: `backend/app/api/v1/surveys.py`, `backend/app/api/v1/card_costs.py` (rename `_outs` → `years_out`, extract the `CardCostsOut(...)` construction of `get_card_costs` into `async def costs_payload(db, user, years, can_edit) -> CardCostsOut`), `backend/app/api/v1/card_licenses.py` (same: `licenses_payload(years, can_edit) -> CardLicensesOut`; `_STATUS` of both files exported as `COST_ERROR_STATUS` / `LICENSE_ERROR_STATUS`)
- Modify: `docs/api/openapi.json` (regenerated with `scripts/dump_openapi.py`)
- Test: `backend/tests/api/test_surveys_costs_preview.py`, `backend/tests/api/test_surveys_licenses_preview.py`

**Interfaces — Consumes:** Task 1. **Produces:**

```
POST /api/v1/surveys/{survey_id}/respond/{card_id}/costs/preview     body CostOpsBody     → CardCostsOut
POST /api/v1/surveys/{survey_id}/respond/{card_id}/licenses/preview  body LicenseOpsBody  → CardLicensesOut
```

Order of checks, each route: `surveys.respond`; the caller's `SurveyResponse` for `(survey, card)` exists else 404; survey exists and holds a field row of the kind (`costs:items` / `licenses:items`) else 404; survey `active` else 400; `require_card_readable(db, user, card_id, mode="module")` (404); `PermissionService.can_view_costs` / `can_view_licenses` else 403. Then `preview_*`; a `ReplayError` is `HTTPException(COST_ERROR_STATUS.get(code, 422), code)` (same status and detail the card route gives). Response: `costs_payload(db, user, years, can_edit=True)` / `licenses_payload(years, can_edit=True)`. Both routes carry `@limiter.limit("120/minute")` (`app.core.rate_limit.limiter`, `request: Request` parameter as in `auth.py`). The handler never commits.

- [ ] **Step 1: Failing tests** (per kind; a helper creates a sent survey holding the field row, with a response row for the caller):
  - `test_empty_ops_equals_the_card_route` — body `{"ops": []}` JSON-equals `GET /cards/{id}/costs` except `can_edit == True`.
  - `test_ops_return_the_draft_and_write_nothing` — draft in the response; `GET /cards/{id}/costs` afterwards unchanged.
  - `test_no_response_row_is_404`, `test_survey_without_the_field_is_404`, `test_inactive_survey_is_400`.
  - `test_hidden_card_is_404` (a card the caller's read scope hides), `test_no_cost_view_is_403` (respondent whose role lacks `costs.view` and `card.view_costs`).
  - `test_view_without_edit_may_preview` — respondent with view only gets 200 with ops.
  - `test_201_ops_is_422`, `test_amount_over_cap_is_422`, `test_archived_item_is_409_with_code` (`detail == "archived_item"`), licenses: `test_forecast_actual_is_422_with_code`.
- [ ] **Step 2: Run** `./scripts/test.sh tests/api/test_surveys_costs_preview.py tests/api/test_surveys_licenses_preview.py` — fail (404 route not found).
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the two files plus `tests/api/test_card_costs_api.py tests/api/test_card_licenses_api.py tests/services/test_card_read_scope_guard.py` — pass.
- [ ] **Step 5:** `python scripts/dump_openapi.py`; `cd backend && python -m mypy app/`.
- [ ] **Step 6: Commit** `feat(surveys): draft preview routes for cost and license proposals`.

### Task 3: The two field kinds — builder validation, form, submit, redaction

**Files:**
- Modify: `backend/app/services/survey_apply.py` (`FIELD_KINDS`, predicates, `validate_field_rows`), `backend/app/api/v1/surveys.py` (`get_response_form`, `submit_response`, `_survey_cost_keys`, `_cost_keys_withheld`, `_without_cost_snapshots`, `list_responses`)
- Test: `backend/tests/api/test_surveys_cost_items.py`, `backend/tests/api/test_surveys_licenses.py`, `backend/tests/services/test_survey_apply_kinds.py`

**Interfaces — Produces:**

```python
COST_ITEMS_KEY = "costs:items"; LICENSES_KEY = "licenses:items"          # survey_apply.py
def is_cost_items_field(field_def: object) -> bool    # kind == "cost_items" and key == COST_ITEMS_KEY
def is_licenses_field(field_def: object) -> bool      # kind == "licenses" and key == LICENSES_KEY
```

Stored response entry for the two keys: `{"current_value": None, "new_value": {"ops": [<op dict + "old">, ...]} | None, "confirmed": False}`. A redacted entry is `{"current_value": None, "new_value": None, "confirmed": False, "withheld": True}`.

- `validate_field_rows`: raises `SurveyFieldError` for either kind when the target type is not in `card_costs.COST_ITEM_TYPES` / `card_licenses.LICENSE_TYPES`, when the row's key is not the constant, when the kind appears twice.
- `get_response_form`: for the two kinds, leave the field out of `fields` unless the card is readable in module mode and the respondent has `can_view_costs` / `can_view_licenses`; otherwise return the row with `current_value: None` and no enrichment. `existing_responses` passes through the redaction.
- `submit_response`: for the two kinds — respondent without view: store the empty entry whatever was sent. With view: validate `new_value` with `CostOpsBody` / `LicenseOpsBody` (a `ValidationError` → 422); empty list → `new_value: None`; otherwise `preview_*` (a `ReplayError` → `HTTPException(422, {"code": code, "index": index})`) and store `{"ops": [op.model_dump(mode="json") | {"old": old} ...]}`. `survey_apply.current_value` is not called for these kinds.
- Redaction: a response's `costs:items` entry is withheld from a reader without `can_view_costs` on the card, `licenses:items` from a reader without `can_view_licenses` (`card_ids_with_license_access` in `list_responses`, one query per request, as `card_ids_with_cost_access` is used today); `new_value` survives only on the respondent's own answer (the existing `keep_new_value` path), and then no `withheld` flag.

- [ ] **Step 1: Failing tests:**
  - services: `test_validate_refuses_cost_items_on_other_type`, `..._wrong_key`, `..._twice`; the same three for licenses; `test_predicates`.
  - api (per kind): `test_form_omits_the_field_without_view`; `test_form_lists_the_field_with_view_and_no_current_value`; `test_submit_without_view_discards_the_ops` (stored `new_value is None`); `test_submit_stores_ops_with_old` (exact stored dict for `[set licenses 1500]` over a stored 1200: `"old": {"amount": 1200.0, "renewal_date": None}`); `test_submit_empty_ops_stores_null`; `test_submit_refused_op_is_422_with_index` (`detail == {"code": "archived_item", "index": 1}`) and nothing is stored (`status` still `pending`); `test_submit_malformed_ops_is_422`; `test_responses_list_withholds_from_manager_without_view` (`withheld is True`, `new_value is None`); `test_responses_list_shows_ops_to_manager_with_view`; `test_view_lost_before_submit_discards` (Review Focus 2: revoke the stakeholder role, then submit).
- [ ] **Step 2: Run** the three files — fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the three files plus `tests/api/test_surveys.py tests/api/test_surveys_extended.py tests/api/test_surveys_lifecycle_stakeholders.py tests/api/test_surveys_dict_helpers.py` — pass.
- [ ] **Step 5: Commit** `feat(surveys): cost items and licenses as survey field kinds`.

### Task 4: Applying a proposal

**Files:**
- Modify: `backend/app/services/survey_apply.py` (`apply_response`), `backend/app/api/v1/surveys.py` (`apply_responses`)
- Test: extend `backend/tests/api/test_surveys_cost_items.py`, `test_surveys_licenses.py`

**Interfaces — Produces:** `apply_response(..., can_edit_costs: bool, can_edit_licenses: bool = False, deferred_messages: list[dict] | None = None, skipped_fields: list[str] | None = None)`. The route's `skipped` entries become `{"response_id", "card_id", "phases": [...], "fields": [...]}` — both lists always present.

- In `apply_response`'s loop over the answers (`survey_apply.py`, the `if is_relation_field … else: attr_updates[field_key] = new_value` chain) add a branch for the two kinds **before** the final `else`, so a proposal is never copied into `card.attributes`; the branch only remembers the ops for the step below.
- After the existing attribute / relation / stakeholder / lifecycle work: for a `costs:items` entry with ops, if `can_edit_costs` call `survey_yearly_items.apply_costs(db, card, actor.id, ops, deferred_messages=...)`, else append `"costs:items"` to `skipped_fields`; same for licenses with `can_edit_licenses`. Ops are re-validated from the stored dicts with the Task 1 models. `CostError` / `LicenseError` → `SurveyFieldError(str(e))`. A response whose only content is a written proposal returns "changed".
- In `apply_responses`: compute `can_edit_licenses` once per card (`PermissionService.can_edit_licenses`) beside `can_edit_costs`; a per-response `messages: list[dict]` passed as `deferred_messages`, extended into a request-level list only after `savepoint.commit()`; after `db.commit()` each message goes to `event_bus.fanout`. A response is added to `skipped` when it has skipped phases or skipped fields.

- [ ] **Step 1: Failing tests** (per kind unless noted):
  - `test_apply_writes_the_proposal` — rows on the card match; one `card.costs_updated` event per run; `"costs:items" not in card.attributes` (and `"licenses:items"` in the licenses file).
  - `test_apply_without_edit_right_skips_and_applies_the_rest` — applier with `surveys.manage` and `inventory.edit` but no cost edit; the response also changes a text attribute: attribute written, cost rows unchanged, `resp.applied is True`, `skipped == [{"response_id": ..., "card_id": ..., "phases": [], "fields": ["costs:items"]}]`.
  - `test_apply_proposal_only_counts_as_applied`.
  - `test_apply_card_changed_meanwhile_fails_only_that_response` (Review Focus 1) — archive the item after submit; two responses selected, the other one applies; the failed one is in `errors`, `applied is False`, its attribute change not written.
  - `test_apply_year_out_of_window_fails_the_response` (Review Focus 3) — a stored `set` op with a year older than `current-5`.
  - `test_rolled_back_response_sends_no_cost_or_license_message` — patch `event_bus.fanout`; among the fanned-out messages, those of type `card.costs_updated` / `card.licenses_updated` belong only to the applied response and are sent after the commit. (Other messages are not counted: `update_card` sends its `card.updated` at once today and this plan does not change that.)
  - `test_lifecycle_skip_still_reports_fields_empty` — an existing lifecycle-skip case now returns `"fields": []`.
- [ ] **Step 2: Run** the two files — the new tests fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the two files plus the four existing survey API files and `tests/services/test_survey_apply.py tests/services/test_survey_apply_exact.py` (they call `apply_response` directly; the default keeps them unedited) — pass.
- [ ] **Step 5: Commit** `feat(surveys): apply cost and license proposals`.

### Task 5: The widgets read and write through a source

**Files:**
- Create: `frontend/src/features/cards/sections/yearlySource.ts`
- Modify: `CostsSection.tsx`, `CostItemDialog.tsx`, `LicensingSection.tsx`, `LicenseItemDialog.tsx` (same folder)
- Test: `yearlySource.test.tsx` (new); the existing `CostsSection.test.tsx`, `CostItemDialog.test.tsx`, `LicensingSection.test.tsx`, `LicensingSection.catalogue.test.tsx`, `LicenseItemDialog.test.tsx` must pass **without edits**

**Interfaces — Produces:**

```ts
export interface CostsSource {
  data: CardCostsResponse | undefined;
  error: unknown;
  /** false: the dialog shows no provider picker and never asks for candidates. */
  providers: boolean;
  /** true while a write is in flight: the section disables its add / edit / confirm controls. */
  busy?: boolean;
  reload(): void;
  setItem(fiscalYear: number, key: string, body: { amount: number; renewal_date: string | null; provider_id?: string | null }): Promise<void>;
  removeItem(fiscalYear: number, key: string): Promise<void>;
  confirmYear(fiscalYear: number): Promise<void>;
  copyToForecast(fiscalYear: number, key: string): Promise<void>;
}
export interface LicensesSource {
  data: CardLicensesResponse | undefined;
  error: unknown;
  busy?: boolean;
  reload(): void;
  setCell(fiscalYear: number, metric: string, key: string, body: { licensed: number; actual: number | null }): Promise<void>;
  removeCell(fiscalYear: number, metric: string, key: string): Promise<void>;
  confirmYear(fiscalYear: number): Promise<void>;
  copyToForecast(fiscalYear: number, metric: string, key: string): Promise<void>;
}
export function useCardCostsSource(cardId: string | null, refreshKey?: number): CostsSource;      // today's /cards/{id}/costs calls; null = idle
export function useCardLicensesSource(cardId: string | null, refreshKey?: number): LicensesSource;
```

- Sections gain `source?: CostsSource` / `source?: LicensesSource`: `const own = useCardCostsSource(source ? null : cardId, refreshKey); const src = source ?? own;`. `reload` of the section calls `src.reload()` then `onChanged?.()`.
- Dialogs gain an **optional** `source` prop (the section always passes its own); when absent the dialog uses the default card source's writers for its `cardId` (`useCardCostsSource` / `useCardLicensesSource` expose them without issuing the GET when asked for writers only — e.g. a second argument `{ read: false }`), with `providers: true`. This is what keeps `CostItemDialog.test.tsx` and `LicenseItemDialog.test.tsx`, which mount the dialogs alone, passing unedited. Dialogs call `source.setItem` / `removeItem` / `copyToForecast` where they call `api.put` / `api.delete` / `api.post` today; rejections are the same `ApiError`, so the existing error handling stays. `CostItemDialog` passes `source.providers ? \`/cards/${cardId}/cost-providers\` : null` to `useApiQuery` and renders the provider field only when `source.providers`.
- The section's "confirm year" button is disabled while its `confirmYear` promise is pending (new local `confirming` state) — the one visible change on the card page. The section's add, edit and confirm controls are also disabled while `src.busy` is true (never true for the default source).
- The default hooks send byte-identical requests to today's (same URLs, bodies, order), which is what lets the existing tests pass untouched.

- [ ] **Step 1: Failing tests** in `yearlySource.test.tsx` (`vi.mock("@/api/client")`): `useCardCostsSource` `setItem` → `api.put("/cards/c1/costs/2026/items/licenses", {amount, renewal_date})`; `removeItem` → `api.delete`; `confirmYear` → `api.post(".../confirm")`; `copyToForecast` → `api.post(".../items/licenses/copy-to-forecast")`; `cardId = null` → no request; the four licenses equivalents. In `CostsSection.test.tsx` add (new tests only): `renders from a passed source and never calls the card API`; `hides the provider field when source.providers is false`; `disables confirm while it is pending`; `disables add and edit while source.busy`. Same first, third and fourth for `LicensingSection.test.tsx`.
- [ ] **Step 2: Run** `npm run test:run -- src/features/cards/sections` — new tests fail, old pass.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the same command, then `npm run test:race -- src/features/cards/sections/CostsSection.test.tsx src/features/cards/sections/LicensingSection.test.tsx`, `npm run lint:biome`, `npx tsc --noEmit` — pass.
- [ ] **Step 5: Commit** `refactor(cards): Costs and Licensing sections take a data source`.

### Task 6: Survey sources and the respond page

**Files:**
- Create: `frontend/src/features/surveys/useSurveyYearlyDraft.ts`
- Modify: `frontend/src/features/surveys/SurveyRespond.tsx`, `frontend/src/types/index.ts`
- Test: `useSurveyYearlyDraft.test.tsx` (new), `SurveyRespond.test.tsx`

**Interfaces — Consumes:** Task 2 routes, Task 5 sources. **Produces:**

```ts
// types/index.ts
export type SurveyCostOp =
  | { op: "set"; year: number; key: string; amount: number; renewal_date: string | null; old?: { amount: number; renewal_date: string | null } | null }
  | { op: "remove"; year: number; key: string; old?: { amount: number; renewal_date: string | null } | null }
  | { op: "confirm"; year: number }
  | { op: "copy_to_forecast"; year: number; key: string; old?: { amount: number; renewal_date: string | null } | null };
export type SurveyLicenseOp = /* same four, with metric and { licensed: number; actual: number | null } */;
// SurveyField["kind"] gains "cost_items" | "licenses"

// useSurveyYearlyDraft.ts
export function useSurveyCostsDraft(surveyId: string, cardId: string, ops: SurveyCostOp[], onOps: (ops: SurveyCostOp[]) => void): CostsSource & { busy: boolean };
export function useSurveyLicensesDraft(surveyId: string, cardId: string, ops: SurveyLicenseOp[], onOps: (ops: SurveyLicenseOp[]) => void): LicensesSource & { busy: boolean };
```

- The hook loads `POST /surveys/{s}/respond/{c}/costs/preview` with the current `ops` on mount and on `reload`. Loads and writes share one sequence number kept in a ref: an answer is applied only if no later request (load or write) has started since it was sent, so a slow first load can never overwrite the draft a write produced. A write builds `next = [...acceptedOps, op]`, posts it, and on success calls `onOps(next)` and replaces `data`; on failure it rethrows and keeps `acceptedOps`. Writes are serialized through one promise chain kept in a ref, so a second write always starts from the list the first one left; `busy` is true while the chain is not empty (the section then disables its controls, Task 5, which is what the spec asks; the chain is the safety net for a click that slips through). `providers` is `false`.
- `SurveyRespond.tsx`: for a field with `kind === "cost_items"` / `"licenses"` render `<CostsSection cardId source={...} initialExpanded />` / `<LicensingSection ... />` instead of the confirm / maintain controls, the ops kept in `fieldResponses[field.key].new_value` as `{ ops }` (`null` when empty), `confirmed: false`. Under the widget, when `ops.length > 0`: the line `t("surveys.respond.yearly.pending", { count: ops.length })` (`pending_one` = "{{count}} change in your answer. Nothing changes on the card until this survey is applied.", `pending_other` = "{{count}} changes in your answer. Nothing changes on the card until this survey is applied.") and a text button "Undo my changes" (`t("surveys.respond.yearly.undo")`) that sets the ops to `[]` and reloads. The page's submit button is disabled while either hook is `busy`. A 422 from submit whose detail carries `{code, index}` shows `t("surveys.respond.yearly.refused")` in the page's existing error alert. These fields are skipped by the number/cost clearing logic. The starting ops are `existing_responses[field.key].new_value.ops` when the form carries one (the page already restores `existing_responses` for other fields), else `[]`. When the form comes back with no field at all (the server left the only questions out), the page shows `t("surveys.respond.nothingToAnswer")` = "There is nothing for you to answer on this card." and the submit button stays enabled (test: `a form with no fields shows the nothing-to-answer line and can be submitted`).

- [ ] **Step 1: Failing tests:**
  - hook: `loads the preview with the starting ops`; `a write appends and reports the new list` (`onOps` called with `[op]`, `data` replaced); `a refused write keeps the list and rethrows`; `two writes in a row are both kept, in order` (Review Focus 4: fire `setItem` twice without awaiting; second POST body holds both ops; `onOps` last called with both); `busy while a write is pending`; `undo: reload with [] shows the card's data`.
  - page: `renders the Costs widget for a cost_items field` (mock the preview answer; assert the section's title and a row amount with `findBy*`); `submits { ops } for the field`; `submits null when nothing was changed`; `shows Undo only after a change and clears the ops`; `a field the server left out renders nothing`; `submit disabled while a write is pending`; `starts from the ops an existing response holds`.
  - hook: `a slow first load does not overwrite a later write`.
- [ ] **Step 2: Run** `npm run test:run -- src/features/surveys` — new tests fail.
- [ ] **Step 3: Implement.** Add the English keys under `surveys.respond` in `locales/en/admin.json` (where the page's other texts live): `nothingToAnswer` as above, and under `surveys.respond.yearly`: `undo` = "Undo my changes", `refused` = "The card changed while you were answering. Undo your changes and try again."
- [ ] **Step 4: Run** the same command, `npm run test:race -- src/features/surveys/SurveyRespond.test.tsx src/features/surveys/useSurveyYearlyDraft.test.tsx`, `npm run lint:biome`, `npx tsc --noEmit` — pass.
- [ ] **Step 5: Commit** `feat(surveys): Costs and Licensing widgets on the respond page`.

### Task 7: Builder rows and labels

**Files:**
- Modify: `frontend/src/features/admin/SurveyBuilder.tsx`, `frontend/src/lib/surveyFieldLabel.ts`, `frontend/src/i18n/locales/en/admin.json`, `frontend/src/i18n/locales/en/common.json` (the namespace `surveyFieldLabel.ts` reads)
- Test: `SurveyBuilder.test.tsx`, `frontend/src/lib/surveyFieldLabel.test.tsx`

- A group titled `t("surveyBuilder.yearly.group")` = "Costs & licensing" (`admin.json`, beside the builder's other `surveyBuilder.*` keys) after the lifecycle group, with up to two checkbox rows built like `toggleLifecycle`'s: `{key: "costs:items", section: "", label: "Costs", type: "cost_items", kind: "cost_items", action: "maintain"}` shown when `COST_ITEM_TYPES` (`lib/costItems.ts`) has the target type, `{key: "licenses:items", ..., label: "Licensing", type: "licenses", kind: "licenses", action: "maintain"}` when `LICENSE_TYPES` (`lib/licenses.ts`) has it. No maintain/confirm control on these rows. Changing the target type drops a selected row the new type does not offer (as lifecycle rows do when hidden).
- `allFields` leaves out `DERIVED_COST_FIELD` (`lib/costItems.ts`) when the target type is in `COST_ITEM_TYPES`, unless `selectedFields` already holds it.
- `surveyFieldLabel` returns `t("surveyField.costItems")` = "Costs" / `t("surveyField.licenses")` = "Licensing" for the two kinds, ignoring the stored `label`.

- [ ] **Step 1: Failing tests:** `offers Costs and Licensing rows for Application`; `offers neither for Initiative`; `a ticked row is saved with the exact field object`; `hides Total Annual Cost for Application`; `keeps Total Annual Cost listed when a draft already selected it`; `still lists it for Initiative`; `changing the target type to Initiative drops a ticked Costs row`; label tests for the two kinds.
- [ ] **Step 2: Run** `npm run test:run -- src/features/admin/SurveyBuilder.test.tsx src/lib/surveyFieldLabel.test.tsx` — fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npm run test:run -- src/features/admin/SurveyBuilder src/lib/surveyFieldLabel.test.tsx` (all builder test files), `npm run lint:biome`, `npx tsc --noEmit` — pass.
- [ ] **Step 5: Commit** `feat(surveys): builder offers the Costs and Licensing questions`.

### Task 8: Results page

**Files:**
- Modify: `frontend/src/features/admin/SurveyResults.tsx`, `frontend/src/types/index.ts` (`SurveyApplyResult.skipped[].fields: string[]`), `frontend/src/i18n/locales/en/admin.json`
- Create: `frontend/src/features/admin/surveyYearlyOps.ts` (pure: an op → its line), with `surveyYearlyOps.test.ts`
- Test: `SurveyResults.test.tsx`

**Interfaces — Produces:** `describeCostOp(op: SurveyCostOp, ctx: { t; labelOf: (key: string) => string; fmt: (n: number) => string }): string` and `describeLicenseOp(op: SurveyLicenseOp, ctx: { t; labelOf: (metric: string, key: string) => string }): string`. The page builds `labelOf` for licenses from `useLicenseCatalogue()` and `pairLabel(metricItem, typeItem, locale)` (`lib/licenses.ts`), falling back to the raw `metric:key` only when the catalogue has no such pair.

English texts (`admin.json`, under `surveyResults.yearly`): `set` = "{{year}} · {{item}}: {{old}} → {{new}}", `added` = "{{year}} · {{item}}: added {{new}}", `removed` = "{{year}} · {{item}}: removed (was {{old}})", `confirmed` = "{{year}}: year confirmed", `copied` = "{{year}} · {{item}}: copied to Forecast", `hidden` = "Hidden: you cannot see this card's costs or licenses", `fieldsSkipped_one` = "The costs or licenses of {{count}} card were not applied because you may not edit them.", `fieldsSkipped_other` = "The costs or licenses of {{count}} cards were not applied because you may not edit them." (plural keys like the sibling `surveyResults.lifecycleSkipped_one/_other`). `{{year}}` is `shortFiscalYear(op.year)`; a license value is written `licensed / actual` with "—" for a null actual.

- The cell for a `costs:items` / `licenses:items` answer lists one line per op (cost item labels from `GET /metamodel/cost-item-types` through `useApiQuery`, as `CostReport.tsx` reads it, resolved with `useFieldLabel`; license labels as above). An entry with `withheld` shows `hidden`. `hasChanges` is true for an entry with ops or with `withheld`.
- After an apply: the lifecycle notice only for entries with `phases.length > 0`; the new `fieldsSkipped` notice (count = entries with `fields.length > 0`).

- [ ] **Step 1: Failing tests:** `surveyYearlyOps.test.ts` — one test per text above with exact strings (set with old, set with `old: null` → `added`, remove, confirm, copy; licenses set `100 / 80 → 120 / 95`, null actual → "—"). `SurveyResults.test.tsx` — `lists a cost proposal as lines`; `shows the hidden line for a withheld answer and counts it as a change`; `shows the fields-skipped notice`; `an entry with only fields shows no lifecycle notice` (it passes before the change only if the entry also has `phases: []`; assert both notices' presence and absence in one apply result holding one entry of each kind).
- [ ] **Step 2: Run** `npm run test:run -- src/features/admin/surveyYearlyOps.test.ts src/features/admin/SurveyResults.test.tsx` — fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the same, `npm run lint:biome`, `npx tsc --noEmit` — pass.
- [ ] **Step 5: Commit** `feat(surveys): results show cost and license proposals`.

### Task 9: Workspace transfer keeps a proposal intact

**Files:**
- Test: `backend/tests/services/test_workspace_io_id_remap.py` (add one case beside the existing `SurveyResponse` one; no product code expected)

- [ ] **Step 1: Add** `test_survey_yearly_proposals_pass_through_the_remap`, modelled on the file's existing survey-response case: a response whose `costs:items` and `licenses:items` entries hold ops (with `old`), next to an entry that does hold card ids; after the remap the two proposal entries are equal to the input, and the id-bearing entry is remapped as before.
- [ ] **Step 2: Run** `./scripts/test.sh tests/services/test_workspace_io_id_remap.py` — expected: pass at once (`rewrite_survey_response_row` leaves a dict `new_value` alone). If it fails, stop and report to the session: the spec's "no code change" would be wrong.
- [ ] **Step 3: Commit** `test(workspace): survey cost and license proposals survive the id remap`.

### Task 10: Manual, changelog, version

**Files:**
- Modify: `docs/admin/surveys.md`, `docs/guide/tasks.md` (its "My Surveys" part), `CHANGELOG.md`, `VERSION`

- [ ] **Step 1:** In `docs/admin/surveys.md` add a "Costs and licensing" subsection covering, in this order: which card types offer the two questions; that only people who can see the card's costs / licenses get the question; that changes are a proposal and reach the card only when applied; that applying needs the cost / license edit right and a proposal skipped for that reason cannot be applied later; that the first change on an unconfirmed current year confirms it; that a Provider cannot be proposed; that rolling back an apply does not undo cost and license changes; that "Total Annual Cost" is no longer offered for these types. In `docs/guide/tasks.md` add three sentences for the respondent: the survey may show the card's Costs and Licensing sections, they work as on the card, nothing changes on the card until the survey's owner applies the answer.
- [ ] **Step 2:** Screenshot: see "Open point for the owner" below. Until it is answered, add no `pages.ts` entry and no image reference.
- [ ] **Step 3:** `VERSION`: the next minor after `main`'s at PR time (read `origin/main:VERSION` then; two other PRs are bumping it). `CHANGELOG.md`: a heading for that version with **Added** "Surveys on Applications and IT Components can ask for the card's costs and licenses: the respondent works in the card's own Costs and Licensing sections and the changes are applied with the response." and **Changed** "The survey builder no longer offers Total Annual Cost for Applications and IT Components (it is calculated from the cost items)."
- [ ] **Step 4: Commit** `docs: costs and licensing in surveys`.

### Task 11: Browser spec

**Files:**
- Create: `frontend/e2e/survey-costs-licenses.spec.ts` (by `e2e-tester`, on the isolated `tea-e2e` stack: `scripts/e2e/docker-e2e.sh all survey-costs-licenses.spec.ts`)

- [ ] **Step 1:** One spec, three steps on a demo Application that has cost items and licenses: (a) as admin, create a survey targeting that card with both questions and send it to a role the admin holds on the card; (b) open the respond page: the Costs widget shows the card's current total; change one amount, add one license pair, submit; the card page still shows the old values; (c) apply the response on the results page: the result lists the two changes in words; the card page shows the new amount and the new pair.
- [ ] **Step 2: Run** the command above — pass.
- [ ] **Step 3: Commit** `test(e2e): survey cost and license proposals`.

---

## Open point for the owner

The spec asks for one screenshot of the respond page with the widgets. The demo data has no survey with the new questions, and the spec says none is added. Either (a) the manual gets text only, or (b) a demo survey with the two questions is added to `seed_demo` (a twelfth task, with `test_seed_demo.py`) and the screenshot with it.

## Before the PR (the session, in the order of `CLAUDE.md`)

`/translate` → `docs-keeper` (`scripts/docs/docker-docs.sh all`) → tests of the diff (the files named in the tasks, plus `tests/api/test_card_costs_api.py`, `test_card_licenses_api.py`, `test_card_costs_permissions.py`, `tests/services/test_card_costs.py`, `test_card_licenses.py`, `test_cost_derived_sync.py`; `python -m mypy app/`) → Task 11's spec → `code-simplifier` → `code-reviewer` → `security-reviewer` → `vapt` (two new routes) → rule files: propose to the owner, and edit only after an explicit yes per file, `feature-map.md` (reword row 28→10; add row 28→11: "A survey embeds the Licensing widget, previews a draft and writes cells through the licence services") and one sentence each in `cost-items.md` / `licensing-items.md` on the survey as a writer → ask the owner about learnings → PR with the template. Mutation jobs' scores are reported to the owner in chat after CI.

## Feature map coverage

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 28 Surveys & Todos | 10 Costs | Survey embeds the Costs widget, previews a draft, writes through the cost services | 1, 2, 3, 4, 5, 6 |
| 28 Surveys & Todos | 11 Licensing | New relation, same for licenses | 1, 2, 3, 4, 5, 6 |
| 28 Surveys & Todos | 1 Cards & inventory | `costTotalAnnual` no longer offered; preview routes check card readability | 2, 7 |
| 28 Surveys & Todos | 5 Stakeholders | Nothing | — (existing survey suites re-run in 3, 4) |
| 28 Surveys & Todos | 8 Data quality & flags | Nothing (rescore inside `apply_write`) | — (asserted by 1's derived-total test) |
| 28 Surveys & Todos | 29 Notifications | Nothing | — |
| 12 PPM / Initiatives | 28 Surveys & Todos | Nothing (to-dos) | — |
| 13 BPM | 28 Surveys & Todos | Nothing (to-dos) | — |
| 23 ADR & SoAW | 28 Surveys & Todos | Nothing (to-dos) | — |
| 24 Risk Register | 28 Surveys & Todos | Nothing (to-dos) | — |
| 42 Extensions | 28 Surveys & Todos | Nothing (bridge stays attribute-only) | — |
| 2 Card page | 28 Surveys & Todos | Nothing | — |
| 2 Card page | 10 Costs | No behaviour change; section takes a source | 5 (existing tests unchanged) |
| 2 Card page | 11 Licensing | Same | 5 |
| 1 Cards & inventory | 10 Costs | Nothing | — |
| 3 Metamodel admin | 10 Costs | Nothing | — |
| 4 Relations | 10 Costs | Nothing | — |
| 10 Costs | 4 Relations | Nothing; survey never sets a provider | 1 (provider-kept test), 5 (picker hidden) |
| 10 Costs | 11 Licensing | Nothing; shared helpers called, not changed | 1 (both service suites re-run) |
| 11 Licensing | 10 Costs | Nothing | — |
| 10 Costs | 32 Web portals | Nothing | — |
| 10 Costs | 36 Workspace transfer | Nothing | — |
| 11 Licensing | 42 Extensions | Nothing | — |
| 21 Reports | 11 Licensing | Nothing | — |
| 12 PPM / Initiatives | 10 Costs | Nothing | — |
| 13 BPM | 10 Costs | Nothing | — |
| 22 Dashboards | 10 Costs | Nothing | — |
| 27 Calculations | 10 Costs | Nothing | — |
| 32 Web portals | 10 Costs | Nothing | — |
| 34 Settings | 10 Costs | Nothing; a year outside the window at apply is refused | 4 |
| 37 Platform migration | 10 Costs | Nothing | — |
| 41 AI & ServiceNow | 10 Costs | Nothing | — |
| 36 Workspace transfer | 28, 10, 11 | No code change; round trip proved | 9 |
| 35 Audit / rollback | 28, 10, 11 | Nothing new; manual states the rollback limit | 10 |
| 39 REST / OpenAPI | 28 | Two routes, spec regenerated | 2 |
| 30 Live updates | 10, 11 | Existing events, sent after the commit | 4 |
| 46 Demo data, 43 MCP, 38 Excel, 40 Custom locales | 28 | Nothing | — |
| 34 Settings / module flags | 28, 10, 11 | Nothing | — |
| 38 Excel import/export | 10, 11 | Nothing | — |
| 40 Custom locales | 10, 11 | Nothing; catalogue labels shown as on the card | 8 |
| 42 Extensions (grants) | 10, 11 | Nothing | — |
| 43 MCP server | 10, 11 | Nothing | — |
| 45 User manual | 28, 10, 11 | Surveys part of `docs/guide/tasks.md` | 10 |
| 46 Demo data | 10, 11 | Nothing; e2e uses demo costs and licences | 11 |
