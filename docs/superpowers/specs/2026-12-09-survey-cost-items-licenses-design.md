# Surveys ask for a card's cost items and licenses

**Shipped:** [TommasoChi/turbo-ea#144](https://github.com/TommasoChi/turbo-ea/pull/144)

**Status:** approved, second design (2026-12-09). The first design (a survey-only form for two years) was dropped by the owner: the survey must show the card's own Costs and Licensing widgets. Choices marked *owner* were made by the owner on 2026-12-09; the rest are under "Agent's calls". Builder check of this design done on 2026-12-09 and folded in. **Approved by the owner on 2026-12-09** ("Sì, approvo").
**Baseline:** `bf3488028`, version 2.238.0. Branch `feat/survey-cost-items-licenses`.

Indicative mockups of the four screens (builder, respond page with the Costs widget, respond page with the Licensing widget, results page): [`2026-12-09-survey-cost-items-licenses-design-assets/mockups.html`](2026-12-09-survey-cost-items-licenses-design-assets/mockups.html). Where they and this text differ, the text wins.

## Intent

The owner reported that a survey cannot be used to maintain a card's running costs and licenses. Today a survey asks only about card attributes, relations, lifecycle dates and stakeholders. For Application and IT Component, running costs and licenses are not attributes: they are yearly rows in `card_costs` and `card_licenses`. The only cost-related thing the builder offers for these types is `costTotalAnnual`, a derived read-only total: an answer to it is overwritten by `recompute_derived` on apply and silently lost.

After this change a survey on Application or IT Component cards can show the card's **Costs** and **Licensing** widgets, exactly as on the card page, filled with the card's current data. What the respondent does in them is a **proposal** kept in the survey response, like every other survey answer, and reaches the card only when the survey manager applies the response.

## Goals

- *Owner:* the survey shows the same widget as the card page: same charts, same years, same dialogs, same operations (add, edit, remove, confirm year, copy to Forecast). One code path draws both.
- *Owner:* the widget starts from the card's data as it is and the respondent's changes stay in the survey as a proposal until applied.
- *Owner:* one permission rule for the respondent: whoever may **see** the card's costs (or licenses) sees the widget and may propose; whoever may not see them gets no widget and so proposes nothing. No separate "edit" check for proposing.
- *Owner:* at apply, the applier needs the edit right on the card's costs / licenses. Without it that proposal is not written, the rest of the response still applies and the response is marked applied; the owner accepted that the skipped proposal cannot be applied afterwards.
- The builder stops offering `costTotalAnnual` on cost-item types.

## Non-goals

- No change of behaviour of the card page, of `card_costs.py`, `card_licenses.py`, `yearly_rows.py`, `item_catalogue.py`, their routes or the permission rules.
- No database migration, no new permission key.
- Proposing a cost item's Provider (see Agent's calls). The stored provider is kept.
- The past-year cost history section (`CostHistorySection`) is not part of the survey.
- Extensions and content packs cannot create surveys with the new questions (`survey_service.expand_fields` stays attribute-only). No MCP tool.
- Initiative and Provider keep answering their plain `cost` fields as today.

## Anti-goals

- A survey must never show a cost amount, renewal date, license count, or which rows a card holds to someone who could not read them on the card page.
- A proposal must never reach the card without an applier who holds the edit right.
- A second implementation of TCO, the current-year fallback, a license status, the year window or any write rule. The survey reuses the services; it does not re-derive anything on the client or in survey code.

## Approaches

1. **The card's widgets with a swappable data source; a proposal is the ordered list of operations the respondent performed; the server computes the draft by replaying the list through the real services in a transaction it rolls back** (chosen). The widget and every rule stay single; the draft the respondent sees is what an apply would produce.
2. The widgets with a client-side draft (the browser applies edits to a copy of the data). Rejected: it re-implements totals, fallback, confirmation and license statuses in TypeScript, which `licensing-items.md` forbids ("never recompute a status in TSX").
3. A survey-only form for the current and Forecast year (the first design). Dropped by the owner: not the same experience.
4. The widgets writing straight to the card from the survey. Dropped by the owner: a survey is a proposal.

## Design

### Field rows

`survey_apply.FIELD_KINDS` gains `"cost_items"` and `"licenses"`. The builder writes one row each, like the lifecycle and stakeholder rows (`SurveyBuilder.tsx`, `toggleLifecycle`):

```json
{"key": "costs:items",    "section": "", "label": "Costs",     "type": "cost_items", "kind": "cost_items", "action": "maintain"}
{"key": "licenses:items", "section": "", "label": "Licensing", "type": "licenses",   "kind": "licenses",   "action": "maintain"}
```

- Offered only when the target type is in `COST_ITEM_TYPES` / `LICENSE_TYPES` (frontend constants in `lib/costItems.ts`, `lib/licenses.ts`). `validate_field_rows` refuses either kind on another target type, a second row of the same kind, and any key other than these two for these kinds (the prefix keeps them clear of a custom attribute named `licenses`).
- `is_cost_items_field` / `is_licenses_field` sit beside the other kind predicates. The label shown comes from a translation key through `lib/surveyFieldLabel.ts`, not from the stored `label`.
- The row's `action` is always `maintain`; the builder shows no maintain/confirm choice for these two rows and the respond page no "this is correct" toggle. An untouched widget is simply no proposal.
- **`costTotalAnnual`**: the builder leaves the derived key (`DERIVED_KEY` in the backend, `DERIVED_COST_FIELD` in `lib/costItems.ts`) out of the field list for cost-item types, unless a draft already holds it (so it can be unticked). The backend does not refuse it, so surveys already sent keep working.

### A proposal is an ordered list of operations

`new_value` for the two fields is `{"ops": [...]}`, the operations in the order the respondent performed them; `null` when there are none. Each operation mirrors one of the card page's write routes:

```json
// costs:items
{"ops": [
  {"op": "set", "year": 2026, "key": "licenses", "amount": 1500.0, "renewal_date": "2027-01-31"},
  {"op": "remove", "year": 2026, "key": "maintenance"},
  {"op": "confirm", "year": 2026},
  {"op": "copy_to_forecast", "year": 2026, "key": "licenses"}
]}
// licenses:items   (as the card route: licensed required, actual absent or null = no data)
{"ops": [
  {"op": "set", "year": 2026, "metric": "users", "key": "prod", "licensed": 120, "actual": 95},
  {"op": "remove", "year": 2026, "metric": "users", "key": "prod"},
  {"op": "confirm", "year": 2025},
  {"op": "copy_to_forecast", "year": 2026, "metric": "users", "key": "prod"}
]}
```

A list holds at most 200 operations. The Pydantic models of the operations reuse the fields and limits of the card routes' own request models and path parameters (`CostItemWrite`: amount cap, renewal-date range; `LicenseCellWrite`: `licensed` required, count cap, `actual` absent = null; the routes' fiscal-year and key constraints), so an operation accepts exactly what the matching card route accepts; anything else is a 422. Every business rule beyond that is the services'.

When a response is submitted the server adds to each `set`, `remove` and `copy_to_forecast` operation an `old` entry: the row as it was just before that operation in the replay (`null` when absent). `old` is written by the server only (one sent by a client is dropped), is ignored at apply and exists so the results page can show "old → new" without simulating anything.

### One replay function

New module `backend/app/services/survey_yearly_items.py` with, per kind, one function that runs a list of operations on a card through the existing service functions, in order:

| op | costs | licenses |
|---|---|---|
| `set` | `card_costs.upsert_item` (`provider_id` UNSET) | `card_licenses.merge_cell` (catalogue passed) |
| `remove` | `card_costs.delete_item` (as the card route: no extra check) | `card_licenses.delete_cell` |
| `confirm` | `card_costs.confirm_year` | `card_licenses.confirm_year` |
| `copy_to_forecast` | `card_costs.copy_to_forecast` | `card_licenses.copy_to_forecast` |

It calls the plain service functions (flush only, no event, no derived-total refresh, never a commit) and lets `CostError` / `LicenseError` out. It is used three ways:

1. **Draft preview** (below): open a savepoint (`sp = await db.begin_nested()`), lock the card row `FOR UPDATE` first (the order `card_costs.apply_write` uses: card, then year rows, so a preview cannot deadlock with an apply or another preview), replay, read the window, then `await sp.rollback()` explicitly (leaving an `async with` block would commit the savepoint). Nothing is written and the locks go with the rollback.
2. **Submit check**: the same replay-and-roll-back, which also yields each operation's `old`; an error refuses the submit with 422 and the service's error code.
3. **Apply**: replay for real through the services' `apply_write` (below), the card row locked first for licenses too.

### Draft preview routes

```
POST /surveys/{survey_id}/respond/{card_id}/costs/preview      body {"ops": [...]}  → CardCostsOut
POST /surveys/{survey_id}/respond/{card_id}/licenses/preview   body {"ops": [...]}  → CardLicensesOut
```

- Same guards as `get_response_form`: `surveys.respond`, the caller's own `SurveyResponse` for that card must exist, the survey holds a row of that kind (otherwise 404) and is active (otherwise 400, as the form route answers).
- Then the card page's read gate, unchanged: `require_card_readable(mode="module")` and `can_view_costs` / `can_view_licenses`; a miss is the card routes' 404 / 403. The static guard does not constrain these routes (`surveys.py` is in its `NOT_A_USER_READ` list and the sweep covers GETs), so the hidden-card 404 and the no-view 403 are proved by explicit API tests.
- The body is replayed in a savepoint that is **always** rolled back (also on success), then nothing is committed. The response is built from `get_window` with the card routes' own shaping (`card_costs._outs`, the licenses equivalent, moved to a shared helper if they are private to the route file) and read before the rollback. `can_edit` is `true` (the respondent may propose).
- A service error is returned exactly as the card's write routes return it (same status and error code), so the widget's dialogs show their existing messages.
- Pydantic request models in `backend/app/schemas/` for the operations. `docs/api/openapi.json` is regenerated.
- `@limiter.limit` on both routes (no survey route has one today; a preview replays up to 200 operations per call); no audit entry (nothing is written).

With an empty list the preview is the card's data as it is.

### The widgets get a data source

`CostsSection`, `CostItemDialog`, `LicensingSection` and `LicenseItemDialog` talk to the server in ten places (two reads, eight writes, plus the provider candidates read). They are changed to take an optional **source**: an object with the data, the load error, a `reload`, and one function per write (`setItem`, `removeItem`, `confirmYear`, `copyToForecast`), each returning the promise the dialog already awaits and rejecting with the same `ApiError`.

- Default source (no prop): today's calls to `/cards/{id}/costs…` and `/cards/{id}/licenses…`, moved into a hook (`useCardCostsSource`, `useCardLicensesSource`). The card page passes nothing and behaves exactly as today; the existing section and dialog tests pass unchanged.
- Survey source (`useSurveyCostsDraft`, `useSurveyLicensesDraft` in `features/surveys/`): holds the operations list in the respond page's state for that field. A write appends its operation and calls the preview route with the new list; on success the list and the shown data are replaced, on error the operation is dropped and the error is thrown to the dialog. Writes run one at a time: while one is pending the widget's actions are disabled (the section's confirm button has no busy flag today and gets one), and the next list is always built from the last accepted one, so no operation is lost to a superseded request. The first load and `reload` go through the request hooks, never a bare call in an effect.
- In survey mode the cost dialog hides the provider picker and passes `null` to its `/cost-providers` query (it runs unconditionally today); the stored provider's name still shows on the row. `useLicenseCatalogue` and the cost item type catalogue are read as on the card page (open to any signed-in user).
- Nothing else in the widgets changes: charts, year time-travel, tiles, tables, dialogs and texts are the same components.

### Respond page (`SurveyRespond.tsx`)

For a `cost_items` / `licenses` field the page renders `CostsSection` / `LicensingSection` with the survey source, under the other questions, plus, when the list is not empty, a line under the widget saying how many changes the answer holds and that nothing changes on the card until the survey is applied, with an "Undo my changes" button that empties the list (mockups 2 and 3). A response is saved only by submitting, and a submitted response is closed (the page then shows its thank-you state), so there is no saved draft to restore: as for every other survey answer, what was not submitted is lost on reload. If the submit is refused because the card changed meanwhile, the page shows the refusal and the respondent can undo the changes and redo them on the fresh data. If the preview answers 403 / 404 the widget renders nothing, as on the card page.

### Reading the form (`GET /surveys/{id}/respond/{card_id}`)

For the two kinds the route checks the respondent's `can_view_costs` / `can_view_licenses` on the card (and that the card is readable in module mode). Without it the field is **left out** of the returned `fields` for that card. With it the field is returned with no `current_value`: the widget gets its data from the preview route.

### Submitting (`POST /surveys/{id}/respond/{card_id}`)

For each of the two kinds:

- Respondent cannot view: whatever was sent is discarded; the stored entry is `{"current_value": null, "new_value": null, "confirmed": false}`.
- Respondent can view: the list's shape is checked, then replayed and rolled back (the submit check). An error is a 422 carrying the service's error code and the index of the failing operation.
- The stored `new_value` is the list with each operation's `old`; `current_value` is stored `null` (the `old` entries are the snapshot). No provider id or name is stored.
- `confirmed` is stored `false` for these fields.

### Who reads a stored proposal

The operations and their `old` entries hold amounts and counts, so they follow the card's rule wherever a response is returned (`list_responses`, the form's `existing_responses`):

- `_survey_cost_keys` gains the `costs:items` key for readers without `can_view_costs`; the `licenses:items` key is withheld the same way for readers without `can_view_licenses` (`card_ids_with_license_access` for the list).
- As today, `current_value` is always blanked for a withheld key and `new_value` too, except on the respondent's own answer. For the two new keys a blanked entry also carries `"withheld": true`.

### Applying (`POST /surveys/{id}/apply`)

`apply_response` gains `can_edit_licenses` beside `can_edit_costs`; the route computes both once per card.

- A cost proposal is written only with the applier's `can_edit_costs` on the card, a license proposal only with `can_edit_licenses`. Without it the proposal is not written, the rest of the response applies and the response is marked applied (*owner*).
- The route reports that in `skipped`: every entry keeps `phases` (an empty list when none: `SurveyResults.tsx` and the `phases: string[]` type read it unconditionally) and gains `fields` (`["costs:items"]`). The results page shows a new translated notice for `fields`; `surveyResults.lifecycleSkipped` stays for phases only.
- With the right, the list is replayed in order. Consecutive operations that write the same fiscal year (a `copy_to_forecast` writes the Forecast year) form one run, and each run is one call to the service's `apply_write` with an `op` that performs the run and returns `False` only if nothing was written: so events are per written card-year run, the cost total is refreshed and the card locked by `card_costs.apply_write`; `card_licenses.apply_write` hands its `op` the catalogue.
- The card may have changed since the proposal was made. The operations are replayed on the card as it is now; one the services refuse (a year now outside the window, an item archived meanwhile, a copy whose source row is gone) raises `SurveyFieldError` with the service's message, the response's savepoint rolls back and it is reported like any refused answer.
- Order inside one response: attributes, relations, stakeholders and lifecycle as today, then costs, then licenses. A response holding only a proposal still counts as applied.
- Live-update messages of the cost and license events are collected per response (a list like the route's `mine`, passed as `deferred_messages`), added to the request's list only after that response's savepoint commits, and sent after `db.commit()`.
- The cost and license events of an apply do not name the survey (`apply_write` has no `event_extra`, unlike the card events of the same apply); they sit in the apply's change batch, which does. No change to `apply_write` for this.
- Cost and license writes are not rollbackable today and stay so: rolling back the apply's change batch does not undo them. The manual says it.

### Builder (`SurveyBuilder.tsx`)

A "Costs & licensing" group with the two rows (checkbox only), shown only for the two card types, built like the lifecycle group. The preview lists them through `surveyFieldLabel`.

### Results page (`SurveyResults.tsx`)

A proposal is listed as its operations in words, in order: `FY 2026 · Licenses: 1.200 → 1.500`, `FY 2026 · Maintenance: removed`, `FY 2026: year confirmed`, `FY 2026 · Licenses: copied to Forecast`. Old values come from each operation's `old`; item and pair labels from the catalogues (`pairLabel` for licenses). A `withheld` entry shows a new translated line (the answer is hidden because the reader cannot see this card's costs / licenses) and counts as a change (`hasChanges`).

### Texts and docs

English keys only; `/translate` fills the rest. The surveys page of the manual gets a "Costs and licensing" part: the widget is the card's, changes are a proposal, who sees it, that applying needs the edit right and a proposal skipped for that reason is lost, that these writes are not undone by a rollback. One screenshot entry in `scripts/screenshots/pages.ts`. `CHANGELOG.md` and a minor `/VERSION` bump.

## Tests

- `backend/tests/services/test_survey_yearly_items.py`: each operation per kind against the real services; order matters (set then copy to Forecast); the rolled-back replay leaves the database untouched and publishes nothing; a service error surfaces with its code.
- `backend/tests/api/test_surveys_costs_preview.py`, `..._licenses_preview.py`: empty list equals the card route's payload; a list returns the draft and writes nothing; 404 without a response row or without the field in the survey; 403 / 404 by the card's rule; 422 on a malformed list or a value over the card routes' limits; the service's status and code on a refused operation; 400 on an inactive survey; a hidden card is 404.
- `backend/tests/api/test_surveys_cost_items.py`, `..._licenses.py`: form omits the field without view; submit discards a list without view; submit 422 with the failing index; list and form redaction with `withheld`; apply with the right writes and publishes; apply without it skips, applies the rest, marks applied, reports `skipped` with `phases: []` and `fields`; a rolled-back response sends no live message; a proposal the card now refuses fails only its response; `validate_field_rows` refusals.
- Frontend: the existing `CostsSection` / `LicensingSection` / dialog tests unchanged (default source); new tests for the survey sources (append on success, drop on error, undo, actions disabled while a write is pending), for the provider picker hidden in survey mode, `SurveyRespond` (widget rendered, list restored, submitted shape), `SurveyBuilder` (rows only for the two types; `costTotalAnnual` hidden unless already selected), `SurveyResults` (operations in words, hidden line, skipped-fields notice, empty `phases` shows no lifecycle notice), `surveyFieldLabel`.
- Workspace transfer: one round-trip case with a survey and a response holding the new kinds (JSONB passes through, no card id inside).
- e2e: one spec, builder → respond in the widgets → apply, on the isolated stack.
- VAPT: two new routes, so the `vapt` agent runs before the PR.

## Agent's calls

- The proposal is an ordered operations list replayed by the server; the draft is computed by replay-and-roll-back. The owner asked for the same widget and the same behaviour; how the draft is computed is the agent's choice.
- **A Provider cannot be proposed in a survey** (the picker is hidden in survey mode). A proposed provider would put a card id inside a stored answer: it would need remapping in workspace transfer and a read-scope check for every reader of the response. The owner was told "only if the person may list providers"; this is narrower and needs the owner's nod.
- No maintain/confirm choice and no "this is correct" toggle for the two rows; the widget's own "confirm year" is the confirmation.
- A respondent without the view right gets the form without the question; if that leaves no question for the card, the form shows a "nothing to answer for this card" line and can be submitted.
- The respondent's right is checked when reading, previewing and submitting; it is not re-checked at apply (the applier is the gate).
- At most 200 operations per proposal.
- `costTotalAnnual` is hidden in the builder, not refused by the server.
- Field keys `costs:items` / `licenses:items`.
- No saved draft and no "unsaved changes" warning: the two widgets behave like the other survey answers, which are lost if the page is left before submitting.
- The preview and the submit check lock the card row first; the preview routes are rate limited.
- Cost and license events of an apply carry no survey name.

## Feature map coverage

Features changed: 28 Surveys & Todos (surveys only); 10 Costs and 11 Licensing only in their card-section components (a data-source prop, default behaviour unchanged) and by being called from the survey. Feature 2 Card page is not changed: it mounts the two sections exactly as today, so only its rows towards 28, 10 and 11 are listed.

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| 28 Surveys & Todos | 10 Costs | Changes. Beside filtering `cost` fields, a survey embeds the Costs widget, previews a draft and writes cost items through the cost services; reads follow `can_view_costs`, writes `can_edit_costs`. The map row needs rewording (owner's yes required). |
| 28 Surveys & Todos | 11 Licensing | New relation, same as above for licenses. A new map row is proposed (owner's yes required). |
| 28 Surveys & Todos | 1 Cards & inventory | Nothing in the card write path. `costTotalAnnual` is no longer offered by the builder; cost writes refresh it through `card_costs.apply_write`. The preview routes take `CardReadScope`. |
| 28 Surveys & Todos | 5 Stakeholders | Nothing: targeting and stakeholder answers unchanged; cost and license rights granted by a stakeholder role are read through `PermissionService`. |
| 28 Surveys & Todos | 8 Data quality & flags | Nothing: stale targeting unchanged; cost writes rescore through `apply_write` as on the card page. |
| 28 Surveys & Todos | 29 Notifications | Nothing: no new notification type. |
| 12 PPM / Initiatives | 28 Surveys & Todos | Nothing: it creates to-dos, untouched. |
| 13 BPM | 28 Surveys & Todos | Nothing: it creates to-dos, untouched. |
| 23 ADR & SoAW | 28 Surveys & Todos | Nothing: it creates to-dos, untouched. |
| 24 Risk Register | 28 Surveys & Todos | Nothing: it creates to-dos, untouched. |
| 42 Extensions | 28 Surveys & Todos | Nothing: the surveys bridge and `expand_fields` stay attribute-only (non-goal). |
| 2 Card page | 28 Surveys & Todos | Nothing: the card's Todos tab is untouched. |
| 2 Card page | 10 Costs | No behaviour change: the card page mounts `CostsSection` without a source, which is today's behaviour; existing tests unchanged. |
| 2 Card page | 11 Licensing | Same for `LicensingSection`. |
| 1 Cards & inventory | 10 Costs | Nothing: card create/update cost guards and the derived total untouched. |
| 3 Metamodel admin | 10 Costs | Nothing: cost fields of types untouched. |
| 4 Relations | 10 Costs | Nothing: relation cost attributes untouched. |
| 10 Costs | 4 Relations | Nothing: provider candidates untouched; the survey never sets a provider. |
| 10 Costs | 11 Licensing | Nothing: the shared `yearly_rows` / `item_catalogue` helpers are called, not changed. |
| 11 Licensing | 10 Costs | Nothing: the Licensing report's grouping untouched. |
| 10 Costs | 32 Web portals | Nothing: report filters untouched. |
| 10 Costs | 36 Workspace transfer | Nothing: the cost import untouched. |
| 11 Licensing | 42 Extensions | Nothing: past migrations. |
| 21 Reports | 11 Licensing | Nothing: the report route untouched. |
| 12 PPM / Initiatives | 10 Costs | Nothing: Build cost reads cost filters and redaction, unchanged. |
| 13 BPM | 10 Costs | Nothing: the process map reads cost values, unchanged. |
| 22 Dashboards | 10 Costs | Nothing: widgets read cost values, unchanged. |
| 27 Calculations | 10 Costs | Nothing: formulas read the cost total, whose key does not change. |
| 32 Web portals | 10 Costs | Nothing: the cost field filter untouched. |
| 34 Settings | 10 Costs | Nothing: fiscal-year recompute untouched. A proposal names years as numbers; after a fiscal-year start change the services decide at apply. |
| 37 Platform migration | 10 Costs | Nothing: its cost writes untouched. |
| 41 AI & ServiceNow | 10 Costs | Nothing: its cost writes untouched. |
| 36 Workspace transfer (covers surveys + responses, costs, licences) | 28, 10, 11 | No code change: `Survey.fields` and `SurveyResponse.responses` are JSONB, travel as they are and hold no card id. One round-trip test proves it. |
| 35 Audit / rollback | 28, 10, 11 | Nothing new: cost and licence writes stay not rollbackable; the manual says an apply's rollback leaves them. The preview writes nothing and records nothing. |
| 39 REST / OpenAPI | 28 | Changes: two new routes, `docs/api/openapi.json` regenerated. |
| 30 Live updates | 10, 11 | Nothing new: an applied proposal publishes the existing cost and licence events after the commit. |
| 46 Demo data, 43 MCP, 38 Excel, 40 Custom locales | 28 | Nothing: no demo survey with the new questions, no tool, no Excel; labels are UI strings. |
| 34 Settings / module flags | 28, 10, 11 | Nothing: there is still no module switch for Surveys, Costs or Licensing. |
| 38 Excel import/export | 10, 11 | Nothing: the cost and licence imports are untouched. |
| 40 Custom locales | 10, 11 | Nothing changes, and the known limit shows in one more place: cost item types and licence metrics/types cannot be translated by a custom language, so the results page shows their labels as the card page does. |
| 42 Extensions (grants) | 10, 11 | Nothing: still no grant or bridge for Costs or Licensing. |
| 43 MCP server | 10, 11 | Nothing: the cost treemap tool untouched, still no licence tool. |
| 45 User manual | 10, 11 | Nothing beyond the surveys page: Costs and Licensing still have no page of their own. |
| 46 Demo data | 10, 11 | Nothing: demo costs and licences untouched; the e2e spec uses them. |
| 45 User manual | 28 | Changes: the surveys guide page and one screenshot entry. |
