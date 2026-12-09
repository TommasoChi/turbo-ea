# Surveys ask for a card's cost items and licenses

**Status:** draft, builder check done on 2026-12-09 and its one question answered by the owner; waiting for the owner's approval. Choices below marked *owner* were made by the owner on 2026-12-09; the rest are listed under "Agent's calls".
**Baseline:** `bf3488028`, version 2.238.0. Branch `feat/survey-cost-items-licenses`.

## Intent

The owner reported that a survey cannot be used to maintain a card's running costs and licenses. Today a survey asks only about card attributes, relations, lifecycle dates and stakeholders. For Application and IT Component, running costs and licenses are not attributes: they are yearly rows in `card_costs` and `card_licenses`. The only cost-related thing the builder offers for these types is `costTotalAnnual`, a derived read-only total: an answer to it is overwritten by `recompute_derived` on apply and silently lost.

After this change a survey on Application or IT Component cards can ask the card's people to review its cost items and its licenses, and the survey manager applies the answers to the card as with every other field.

## Goals

- Two new survey questions, **Cost items** and **Licenses**, for target types in `COST_ITEM_TYPES` / `LICENSE_TYPES`.
- A respondent changes values of existing rows, adds rows from the catalogue and removes rows (*owner*).
- One question covers the current fiscal year and the Forecast year together (*owner*).
- An answer records only the rows the respondent touched; apply writes only those, through the existing cost and license write rules (*owner*).
- The existing access rules hold inside the survey (*owner*): no view right on that card means the respondent sees nothing of the question; no edit right means no action.
- The builder stops offering `costTotalAnnual` on cost-item types.

## Non-goals

- No change of behaviour in `card_costs.py`, `card_licenses.py`, `yearly_rows.py`, `item_catalogue.py`, their routes, or the permission rules. The survey calls them (the only edit there is the validator extraction described under Submitting).
- No database migration, no new permission key, no new route.
- A cost item's Provider cannot be chosen in a survey; the stored provider is kept (`provider_id` UNSET).
- Past fiscal years, "confirm year" and "copy to forecast" stay on the card page.
- Extensions and content packs cannot create surveys with the new questions (`survey_service.expand_fields` stays attribute-only). No MCP tool.
- Initiative and Provider keep answering their plain `cost` fields as today.

## Anti-goals

- A survey must never show a cost amount, renewal date, license count, or the list of rows a card holds to someone who could not read them on the card page.
- A survey must never write a cost or license row for someone who could not write it on the card page, neither as respondent nor as applier.
- An apply must never remove or overwrite a row the respondent did not touch.

## Approaches

1. **New field kinds, answers as per-row operations, applied through the existing services** (chosen by the owner). Rows changed by someone else between answer and apply, and rows the respondent did not touch, stay as they are.
2. The answer replaces the whole year. Simpler form, but it wipes what changed after the answer. Not chosen.
3. The respondent edits the card directly from the survey. No review step by the survey manager, which is what a survey is for. Not chosen.

## Design

### Field rows

`survey_apply.FIELD_KINDS` gains `"cost_items"` and `"licenses"`. The builder writes one row each, following the lifecycle and stakeholder rows (`SurveyBuilder.tsx`, `toggleLifecycle`):

```json
{"key": "costs:items", "section": "", "label": "Cost items", "type": "cost_items", "kind": "cost_items", "action": "maintain"}
{"key": "licenses:items", "section": "", "label": "Licenses",   "type": "licenses",   "kind": "licenses",   "action": "maintain"}
```

- The builder offers them only when the target type is in `COST_ITEM_TYPES` / `LICENSE_TYPES` (frontend constants in `lib/costItems.ts`, `lib/licenses.ts`). `validate_field_rows` refuses either kind on any other target type and refuses a second row of the same kind.
- The keys carry a prefix like `lifecycle:` and `sh:` do, so a custom attribute named `licenses` cannot collide; `validate_field_rows` also requires exactly these keys for these kinds.
- `is_cost_items_field` / `is_licenses_field` sit beside the other kind predicates. The label shown everywhere comes from a translation key through `lib/surveyFieldLabel.ts`, not from the stored `label`.
- Both actions exist as for other fields: `confirm` starts with "this is right" ticked, `maintain` starts open. A confirmed answer writes nothing.
- **`costTotalAnnual`**: the builder leaves the derived key (`DERIVED_KEY` in the backend, `DERIVED_COST_FIELD` in `lib/costItems.ts`) out of the field list for cost-item types, unless a draft already holds it (so it can still be unticked). Existing surveys that hold it keep working as today; the backend does not refuse it.

### Years

"Current" is `current_fiscal_year(start_month)`, "Forecast" is current + `FISCAL_YEAR_LOOKAHEAD`, both computed when the form is read. An answer names fiscal years as numbers, so it still points at the same years if it is applied after the fiscal year rolls over (the write window `current-5 … current+1` accepts them). `delete_item` does not check the window, so the survey apply checks `yearly_rows.in_window` itself for every year of an answer and raises `SurveyFieldError` outside it. If the fiscal year rolls over between reading the form and submitting it, the submit is refused with 422 and the form is reloaded.

### Reading the form (`GET /surveys/{id}/respond/{card_id}`)

For each of the two kinds the route asks `PermissionService.cost_permissions` / `license_permissions` for the respondent on that card.

- **Cannot view:** the field is left out of the returned `fields` for this card. Nothing about it reaches the client.
- **Can view:** the field carries `current_value` and `can_edit`:

```json
// cost_items
{"years": [{"fiscal_year": 2026, "forecast": false, "confirmed": true,
            "items": [{"key": "licenses", "amount": 1200.0, "renewal_date": "2027-01-31", "provider_name": "Acme"}]},
           {"fiscal_year": 2027, "forecast": true, "confirmed": false, "items": []}]}
// licenses
{"years": [{"fiscal_year": 2026, "forecast": false, "confirmed": true,
            "items": [{"metric": "users", "key": "prod", "licensed": 100, "actual": 80}]},
           {"fiscal_year": 2027, "forecast": true, "confirmed": true,
            "items": [{"metric": "users", "key": "prod", "licensed": 120, "actual": null}]}]}
```

  Values come from `card_costs.get_year_row` and `card_licenses.get_year` (so the current-year fallback and its `confirmed=false` apply), built by `survey_apply.current_value`, which gains the reading `user` as a parameter (the form and `submit_response` both pass it). `provider_name` is added by the form route only, live, with the card page's rule (blank for a provider the reader cannot see); **it is never stored in a response's snapshot**, so no card name reaches a later reader outside `CardReadScope`. Labels are resolved on the client from the catalogues, as the card sections do.
- `existing_responses` for these fields goes through the same redaction as below.

### Answer shape (`new_value`)

Per fiscal year, the rows to set and the rows to remove. A year or list with nothing in it is omitted; an answer with no operation at all is stored as `null`.

```json
// cost_items
{"2026": {"set": {"licenses": {"amount": 1500.0, "renewal_date": "2027-01-31"}}, "remove": ["maintenance"]},
 "2027": {"set": {"hosting": {"amount": 300.0, "renewal_date": null}}}}
// licenses: rows are named by the pair key metric:type (lib/licenses.ts pairKey)
{"2026": {"set": {"users:prod": {"licensed": 120, "actual": 95}}, "remove": ["installations:test"]},
 "2027": {"set": {"users:prod": {"licensed": 150}}}}
```

- A cost `set` always carries `amount` and `renewal_date` (the row as the respondent leaves it). A license `set` carries `licensed` and/or `actual`; an absent one is left as stored, `actual: null` clears it; the Forecast year takes `licensed` only. A license `set` with neither value is valid for a new pair (the licensing rule: a pair added without values is `{licensed: 0, actual: null}`).
- The form sends a `set` only for a row whose values differ from what it was shown, or a new row.

### Submitting (`POST /surveys/{id}/respond/{card_id}`)

For each of the two kinds, in `submit_response`:

- Respondent cannot view: whatever was sent for the field is discarded; the stored entry is `{"current_value": null, "new_value": null, "confirmed": false}`.
- Respondent can view but not edit: a non-null `new_value` is refused with 403; `confirmed` is stored as sent.
- Respondent can edit: `new_value` is validated by `survey_apply.normalise_cost_answer` / `normalise_license_answer` and refused with 422 (`SurveyFieldError`) when: it is not the shape above; a year is neither current nor Forecast; a cost key or `metric:type` pair is not in the catalogue; a NEW row names an archived item, metric or type; an amount is not a finite non-negative number; a count fails `card_licenses.check_count`; a Forecast row carries `actual`; a key is both set and removed. These are the checks the services make at write time, made early because the respondent is no longer there at apply. Today only `check_count`, `archived_keys` and `load_catalogue` are callable without writing; the amount, archived-row and Forecast-`actual` checks sit inline in `upsert_item` and `merge_cell`. Extract them into small pure functions in the same two service files, called by the write functions and by the survey normalisers, with no change of behaviour (both services' suites must pass unchanged). Do not copy the rules.
- `current_value` stored with the response is the snapshot the form shows, without `provider_name`.

### Who reads a stored answer

The snapshot and the answer hold amounts and counts, so they follow the card's rule wherever a response is returned (`list_responses`, the form's `existing_responses`):

- `_survey_cost_keys` already withholds `cost`-typed keys for readers without `can_view_costs`. The `cost_items` field key joins that set.
- The `licenses` field key is withheld the same way for readers without `can_view_licenses` on the card (`card_ids_with_license_access` for the list).
- As today, `current_value` is always blanked for a withheld key and `new_value` too, except on the respondent's own answer. For the two new keys a blanked entry also carries `"withheld": true`, so the results page can say the answer exists but is hidden.

### Applying (`POST /surveys/{id}/apply`)

`apply_response` gains `can_edit_licenses` beside `can_edit_costs`; the route computes both once per card.

- *Owner, 2026-12-09:* a `cost_items` answer is written only when the applier has `can_edit_costs` on the card, a `licenses` answer only with `can_edit_licenses`. Without the right that answer is not written, the rest of the response still applies and the response is marked applied. The owner accepted that the skipped cost or license answer cannot be applied afterwards (an applied response is refused as "Already applied").
- The route reports it in `skipped`: every entry keeps `phases` (an empty list when none, because `SurveyResults.tsx` and the `phases: string[]` type read it unconditionally) and gains `fields`, the skipped field keys (`["costs:items"]`). The results page shows a new translated notice for `fields` (the cost items / licenses of the card were not applied because the applier may not edit them); the existing `surveyResults.lifecycleSkipped` text stays for phases only.
- With the right, each fiscal year of the answer is one call to the service's `apply_write`, whose `op` runs the year's removals (`delete_item` / `delete_cell`) and then its sets (`upsert_item` with `provider_id` UNSET / `merge_cell`), and returns `False` only when nothing was written. `card_costs.apply_write` locks the card, refreshes the derived total and publishes one event per card-year; `card_licenses.apply_write` does not lock the card or touch the total, hands its `op` the catalogue (pass it on to `merge_cell`) and publishes its own event. Removing a row that is no longer there is the services' silent no-op.
- On an unconfirmed current year (shown from the earlier year's rows), the first write stores the inherited rows as that year's own, as on the card page: the year becomes confirmed. The manual says so.
- `CostError` and `LicenseError` become `SurveyFieldError` with the error's message, so the response's savepoint rolls back and it is reported like any refused answer.
- Order inside one response: attributes, relations, stakeholders and lifecycle as today, then cost items, then licenses. A response whose only content is one of the new answers still counts as applied.
- Live-update messages of the cost and license events are collected per response (a list like the route's `mine`, passed as `deferred_messages`), added to the request's list only after that response's savepoint commits, and sent after `db.commit()`. A response that rolls back announces nothing.
- Cost and license writes are not rollbackable today and stay so: rolling back the apply's change batch does not undo them. The manual says it.

### Builder (`SurveyBuilder.tsx`)

A "Costs & licenses" group with the two rows (checkbox + maintain/confirm), shown only for the two card types, built like the lifecycle group. Preview lists them through `surveyFieldLabel`.

### Respond page (`SurveyRespond.tsx`)

Two new components next to it, `SurveyCostItemsField` and `SurveyLicensesField`. Each shows the current year and the Forecast year as two blocks, one table per block:

```
Cost items                                   [x] Everything is correct
  FY 2026 (current)
    Licenses        [ 1.200,00 ]  renewal [ 31/01/2027 ]   (remove)
    Maintenance     [   400,00 ]  renewal [            ]   (remove)
    + Add cost item  (catalogue items not yet in this year)
  FY 2027 (forecast)
    ...
```

- Licenses rows are `Metric: Type` (`pairLabel`) with `Licensed` and `Actual` (no `Actual` on the Forecast), grouped by metric; "Add" picks a metric then a type from `addableCatalogue`.
- A removed row stays visible struck through with an undo, so the respondent sees what the answer says.
- With `can_edit` false the tables are read-only, no add or remove; the respondent can only leave the question confirmed or unanswered.
- Catalogues come from the existing hooks (`useLicenseCatalogue`, the cost item types hook the Costs section uses); amounts and dates use the inputs and formatters the card sections use. No new dependency, MUI only.
- The component turns its rows into the answer shape; ticking "correct" clears it (existing `setConfirmed` behaviour).

### Results page (`SurveyResults.tsx`)

A cost or license answer is listed per year as its operations: `Licenses: 1.200 → 1.500`, `Hosting: added 300`, `Maintenance: removed`. Old values come from the response's snapshot. A `withheld` answer shows a new translated line saying the answer is hidden because the reader cannot see this card's costs or licenses, and counts as a change (`hasChanges`), so the row is not shown as unchanged.

### Texts and docs

English keys in `admin.json` / the surveys namespace used by the respond page; `/translate` fills the others. The surveys page of the manual gets a "Cost items and licenses" part (who sees the question, that applying needs the cost or license edit right, that these writes are not undone by a rollback) and a screenshot entry in `scripts/screenshots/pages.ts`. `CHANGELOG.md` and a minor `/VERSION` bump.

## Tests

- `backend/tests/services/test_survey_apply_cost_items.py`, `..._licenses.py`: normalisers (every refusal above), apply set / add / remove per year, untouched rows kept, a row changed after the answer is kept unless touched, archived catalogue entry, provider kept, event published once per card-year, derived total refreshed.
- `backend/tests/api/test_surveys_cost_items.py`, `..._licenses.py`: form omits the field without view; read-only with view and no edit; submit 403 without edit; 422 on a bad answer; list and form redaction for a manager without view; apply without the applier's edit right skips that answer, applies the other fields, marks the response applied and reports `skipped` with `phases: []` and `fields`; a rolled-back response sends no live message; `validate_field_rows` refuses the kinds on another card type.
- Frontend: `SurveyCostItemsField.test.tsx`, `SurveyLicensesField.test.tsx` (answer shape from edits, add, remove, undo, read-only), `SurveyBuilder` (rows offered only for the two types; `costTotalAnnual` hidden unless already selected), `SurveyResults` (operations listed, hidden line, the skipped-fields notice, an entry with empty `phases` does not show the lifecycle notice), `surveyFieldLabel`.
- Workspace transfer: one round-trip case with a survey and a response holding the new kinds (JSONB passes through; the test proves it).
- e2e: one spec, builder → respond → apply for cost items and licenses on the isolated stack.

## Agent's calls

- Field keys `costs:items` / `licenses:items` and the answer shape above.
- A respondent without the view right gets the form without the question; if that leaves no question for the card, the form shows a "nothing to answer for this card" line and can be submitted.
- The respondent's edit right is checked when the answer is submitted, the applier's when it is applied; the respondent's is not re-checked at apply.
- Small pure validators are extracted inside `card_costs.py` and `card_licenses.py` so the survey checks an answer with the services' own rules; no behaviour change there.
- A provider's name is shown live in the form and never stored in a response.
- Provider not editable in a survey.
- `costTotalAnnual` is hidden in the builder, not refused by the server, so surveys already sent keep working.
- The VAPT run is required by the pre-PR rule only for new routes, tables or permission code; this change has none, so the plan does not schedule one unless the owner asks.

## Feature map coverage

Feature changed: 28 Surveys & Todos (surveys only). Features 10 and 11 are called, not changed.

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| 28 Surveys & Todos | 10 Costs | Changes. Beside filtering `cost` fields, a survey now reads year rows and writes cost items through `card_costs.apply_write`; reads follow `cost_permissions`. The map row needs rewording (owner's yes required). |
| 28 Surveys & Todos | 11 Licensing | New relation. A survey reads year rows and writes cells through `card_licenses.apply_write` / `merge_cell`; reads follow `license_permissions`. A new map row is proposed (owner's yes required). |
| 28 Surveys & Todos | 1 Cards & inventory | Nothing in the card write path. `costTotalAnnual` is no longer offered by the builder; cost writes recompute it through the cost service as on the card page. |
| 28 Surveys & Todos | 5 Stakeholders | Nothing: targeting and stakeholder answers unchanged. The cost and license rights a stakeholder role grants are read through `PermissionService`. |
| 28 Surveys & Todos | 8 Data quality & flags | Nothing: stale targeting unchanged. Cost writes rescore through the existing `recalculate_and_rescore` call in `apply_write`. |
| 28 Surveys & Todos | 29 Notifications | Nothing: `survey_request` unchanged, no new notification type. |
| 12 PPM / Initiatives | 28 Surveys & Todos | Nothing: to-dos untouched. |
| 13 BPM | 28 Surveys & Todos | Nothing: to-dos untouched. |
| 23 ADR & SoAW | 28 Surveys & Todos | Nothing: to-dos untouched. |
| 24 Risk Register | 28 Surveys & Todos | Nothing: to-dos untouched. |
| 42 Extensions | 28 Surveys & Todos | Nothing: the surveys bridge and `expand_fields` stay attribute-only; an extension cannot create the new questions (non-goal). |
| 2 Card page | 28 Surveys & Todos | Nothing: the card's Todos tab is untouched. |
| 36 Workspace transfer (covers surveys + responses) | 28 Surveys & Todos | No code change: `Survey.fields` and `SurveyResponse.responses` are JSONB and travel as they are; cost item types and licence metrics/types already travel. One round-trip test proves it. |
| 35 Audit / rollback (covers "survey sent") | 28 Surveys & Todos | Nothing new: cost and licence writes stay not rollbackable, so an apply's batch rollback leaves them; the manual says so. |
| 46 Demo data (covers surveys) | 28 Surveys & Todos | Nothing: no demo survey with the new questions. The e2e spec builds its own. |
| 43 MCP, 38 Excel, 37 Platform migration (none covers surveys) | 28 Surveys & Todos | Nothing: still not covered. |
| 45 User manual | 28 Surveys & Todos | Changes: the surveys guide page and one screenshot entry. |
