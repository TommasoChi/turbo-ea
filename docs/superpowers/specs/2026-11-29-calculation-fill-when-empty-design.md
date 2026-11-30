# Calculations that fill a field only when it is empty — design

**Status:** approved by the owner on 2026-11-29.
**Owner decisions:** 2026-11-29, in conversation with the repository owner.

## Intent

The Initiative cards are loaded from a master list where some values are missing (priority,
status, fiscal year). The owner wants those gaps closed automatically, **once**, with a written
rule, while people stay free to set or change the value by hand. Today a calculation cannot do
this:

1. calculations run only when something writes the card (a save, a relation change, a PPM or
   survey or TurboLens write, a workspace import) or when an admin presses *Run*: nothing runs
   on a schedule;
2. a formula cannot read today's date;
3. a calculated field becomes read-only on the card page (`/calculations/calculated-fields`
   drives the "calculated" badge and the lock), so a rule that only fills gaps would also take
   the field away from its users.

## Goals

- A calculation can be marked **Only fill when empty**: it writes its result only when the
  target field has no value, and the field stays editable on the card page.
- Formulas can read today's date (`TODAY()`) and the year of a date (`YEAR()`).
- Every night, every active "only fill when empty" calculation is applied to the cards of its
  type whose target field is empty.
- Every fill leaves a trace in the card's History.
- The first three uses (configured on the owner's instance after deploy, not shipped as seed):
  Initiative Priority, Status and Fiscal Year (see *Configuration after deploy*).

## Non-goals

- No general job scheduler, no per-calculation schedule, no cron syntax.
- No default-value feature on fields.
- No re-evaluation of a value once it is set: a filled field is never touched again by the rule
  (owner: "tutte le regole riempiono i campi vuoti una volta sola, e poi non li cambiano più").
- No change to how ordinary (non-fill) calculations behave, read, write, lock fields or appear
  in History.

## Anti-goals (a failure even if it works)

- A fill rule that overwrites a value a person typed, including in a race with a save.
- A fill rule that writes a value the field does not accept (an option key that does not
  exist), so the card shows a raw key or breaks a report.
- A field that silently becomes read-only for its users because a fill rule targets it.
- A fill that changes a card without a trace in its History.
- A fill that breaks an approval or notifies stakeholders.

## Approaches considered

1. **Generic "only fill when empty" option on calculations + `TODAY()`/`YEAR()` + a nightly
   run of those calculations** — *chosen by the owner.* Admin-configurable, reuses the formula
   engine, the validation and the run report; useful for other fields and types later.
2. **A dedicated nightly job with the three rules written in code.** Smaller, but the rules are
   not configurable, invisible to admins, and every new rule is a code change. Rejected.
3. **Per-field default values in the metamodel.** Covers Priority, not the date-dependent
   Status or the derived Fiscal Year. Rejected.

## Owner decisions (as decided)

- Approach 1.
- Status compares **Actual Start** with today; an empty Actual Start gives **Not Yet Started**.
- Fiscal Year is the **calendar year of the planned Start Date** (as for the import: "l'anno di
  previsto inizio, non quello reale").
- Every rule fills once and never changes the value afterwards.
- Each field's help text states its rule, in English.
- The admin's manual **Run** fills like the nightly pass, with a History event per card; a
  **workspace import** does not apply fill rules (the clone stays faithful to its source; the
  nightly pass fills later).
- A fill **does not** break an approval and **does not** notify anyone: it only appears in
  History.
- On a save, the History entry **shows the value the fill rule wrote** (fill rules only;
  ordinary calculations keep today's History).

## Design

### 1. The option

- New column `calculations.only_when_empty` — `Boolean`, `nullable=False`,
  `server_default=sa.false()` — via migration `207_…`.
- `CalculationCreate`, `CalculationUpdate`, `CalculationResponse`
  (`backend/app/api/v1/calculations.py`) carry `only_when_empty: bool` (default `False`), next
  to `blanks_as_zero` (model, schemas, `_to_response`, admin form, list).
- Workspace transfer: add `only_when_empty` **explicitly** to the `columns` of the Calculations
  `ConfigSection` (`workspace_io/schema.py`); `blanks_as_zero` is missing there today and is
  added in the same change. A bundle without the column leaves an existing row's value as it is
  (`_coerce` skips absent columns) and creates a new row with `False`. Follow
  `.claude/rules/workspace-transfer.md` — its checklist is mandatory on this migration.

### 2. Engine

`apply_calculation` (`backend/app/services/calculation_engine.py`) gains, for
`only_when_empty` calculations:

- the target counts as **empty** when the key is absent, `None`, `""` or `[]`;
- target **not empty** → the formula is not evaluated, nothing is written, success;
- result `None`, `""` or `[]` → nothing is written (a fill rule never removes a value and never
  writes an empty one; an ordinary calculation still removes the field on `None`);
- target `single_select` → written only when the result is an option key of that field;
  `multiple_select` → only when every element is. Otherwise nothing is written, success.
  `apply_calculation` has no database access, so the target field definition is loaded once
  per type by its callers (`run_calculations_for_card`, the bulk run, the nightly pass) and
  passed down. `multiple_select` is not offered by the admin form's field list today; the
  engine supports it for API-created calculations.

Ordinary calculations keep their current behaviour bit for bit.

### 3. The field stays editable

`GET /calculations/calculated-fields` lists only active calculations that are **not**
`only_when_empty`. The card page then neither locks nor badges a field only a fill rule
targets (this also unlocks the Excel import and the field-type change for it, consistently).
A field targeted by both an ordinary calculation and a fill rule stays locked, because the
ordinary one owns it. `useCalculatedFields` needs no change.

### 4. Formula functions

- `TODAY()` — today's date as an ISO string `YYYY-MM-DD`, **UTC**. Card date fields are stored
  as ISO strings, so `data.actualStart > TODAY()` compares correctly.
- `YEAR(value)` — the year of an ISO date string (or a date/datetime) as an `int`; `None` for
  `None`, empty or unparseable input.
- Registered in the evaluator's function table and in every list of function names:
  `CalculationsAdmin.tsx` (reference panel), `FormulaEditor.tsx` (autocomplete),
  `formulaHighlight.ts` (highlighting), `docs/admin/calculations.md` (function table),
  `dev/ARCHITECTURE.md` and `README.md` where they list the functions.
- **Validate**: `validate_formula` seeds `date` fields with an **ISO date string** instead of
  `1`, so `data.actualStart > TODAY()` validates.
- An ordinary calculation that uses `TODAY()` still refreshes only when it runs (save, Run); the
  nightly pass touches only cards with an empty fill target. The docs say so.

### 5. When a fill rule runs, and what it leaves behind

| Path | Fill rules | History |
|---|---|---|
| Card create (one by one and bulk create, i.e. the Excel import's new rows and MCP) and card save — including survey answers, the extension bridge and catalogue imports, which save through the same service | yes | the create/save event carries the filled fields (below) |
| Admin **Run** | yes | one event per card a fill changed |
| **Nightly** pass (new) | yes | one event per card a fill changed |
| Relation, PPM, TurboLens and bulk-edit writes; **workspace import** | **no** — they publish no `attributes` event, so a fill there would leave no trace; the nightly pass catches up | — |

(Narrowed during planning, 2026-11-29: the first draft said "every other write that runs
calculations".)

- **Event shape** (all paths): `changes = {"attributes": {"old": <whole attributes dict before>,
  "new": <whole attributes dict after>}}`, per `.claude/rules/db-sessions-events-audit.md`; the
  pattern to copy is `emit_hierarchy_cascade_events` (`card_write_service.py`). Never per-field
  keys: the rollback service `setattr`s every non-`attributes` key onto the card.
- **Save**: `update_card` builds `changes["attributes"]["new"]` before the calculations run.
  For fields written by a fill rule in this save, the event's `new` carries the filled value;
  ordinary calculated fields are left as today.
- **No approval break, no notification**: a fill never moves a card from APPROVED to BROKEN and
  never notifies stakeholders, on any path. On a save, the approval and notifications follow
  what the person changed, as today.
- **Run and nightly**: the ordinary calculations of the type keep running inside
  `derived_maintenance` as today; a card whose attributes a fill changed gets the event above
  and its `updated_at` moves; a card where nothing a fill wrote changed keeps `updated_at`
  pinned (`pin_updated_at`, `derived_writes.py`), so `test_updated_at_invariant.py` holds.
- **No overwrite in a race**: the nightly pass and Run load each card `with_for_update()` and
  re-check the target is still empty under the lock before writing (pattern:
  `card_write_service.py`, the locked card read).
- **Nightly loop**: in `backend/app/main.py`, beside `_cost_rollover_loop`, at **00:15 UTC**.
  It calls a service function (so the logic carries a mutation score) that, for each card type
  with an active `only_when_empty` calculation, selects the ids of active, non-archived cards
  with at least one such target empty, commits, then processes them in short sessions (one per
  card or small batch), rescoring data quality where it changed. A failure on one card is
  logged and does not stop the run. One summary log line per run (cards examined, changed,
  failed). Database sessions follow `.claude/rules/db-sessions-events-audit.md`.

### 6. Test button

`POST /calculations/{id}/test` on a fill rule evaluates the formula regardless of the target's
current value and reports whether it **would write**: "field already set", "not a valid
option", "result is empty", or the value.

### 7. Admin UI

`CalculationsAdmin.tsx`: a checkbox **Only fill when empty** with a one-line help under it,
beside *Treat blanks as zero*; the list shows a small chip on such calculations; the test
result shows the "would write" outcome. English keys only in `en/admin.json`; the other nine
locales through `/translate`.

### 8. Documentation

`docs/admin/calculations.md`: `TODAY()` and `YEAR()` in the function table; a section *Fill
only when empty* (what it does, that the field stays editable unless an ordinary calculation
also targets it, the nightly run at 00:15 UTC, that a `None` or invalid option is not written,
that Run fills and a workspace import does not, that approvals and notifications are not
touched); *When Calculations Run* gains the nightly run. Siblings through `/translate`.

## Configuration after deploy (owner's instance, not in the PR)

Three active calculations on **Initiative**, all *Only fill when empty*. `actualStart` and
`startDate` are the Initiative's built-in date fields (the PML Timeline maps its actual start to
`actualStart` on this instance; re-check the mapping before saving the formula). The options
`fy24`–`fy27` exist on this instance's `fiscalYear` field.

| Target | Formula |
|---|---|
| `Priority` | `"low"` |
| `status` | `IF(data.actualStart is None, "notYetStarted", IF(data.actualStart > TODAY(), "notYetStarted", "onTrack"))` |
| `fiscalYear` | `IF(YEAR(data.startDate) is None, None, CONCAT("fy", YEAR(data.startDate) % 100))` |

(A Start Date outside 2024–2027 gives a key that is not an option — e.g. `fy5` for 2005 — and is
not written.)

Help text (`help`, English) on the three fields:

- **Project Priority:** "If left empty, it is set automatically once to *Low*, when the card is
  saved or overnight. After that it is never changed automatically."
- **Project Status:** "If left empty, it is set automatically once, when the card is saved or
  overnight: *Not Yet Started* when Actual Start is empty or later than that day, otherwise
  *On Track*. After that it is never changed automatically."
- **Fiscal Year:** "If left empty, it is set automatically once to the year of the planned
  Start Date (e.g. 10/09/2024 → FY-24), when the card is saved or overnight. It stays empty
  when there is no Start Date or that year is not in the list. After that it is never changed
  automatically."

## Tests (CLAUDE.md, *Testing Conventions*)

- `tests/services/`: fill skips a non-empty target; writes into an absent / `None` / `""` / `[]`
  target; `None` result writes nothing; invalid option (single and multiple select) writes
  nothing; ordinary calculations unchanged (`None` still removes); `TODAY()` and `YEAR()`
  including bad input; Validate accepts a date comparison with `TODAY()`; nightly pass fills,
  publishes one whole-`attributes` event per changed card, pins `updated_at` on unchanged cards,
  skips archived and already-filled cards, re-checks under the lock, survives one failing card,
  never changes approval status, sends no notification; Run fills with events; workspace import
  does not fill; a save's event `new` carries the filled value; rollback of a nightly fill
  restores the empty field.
- `tests/api/`: create / update / read `only_when_empty`; `calculated-fields` excludes fill
  rules and keeps a field targeted by both kinds; Test endpoint "would write" outcomes;
  permission denial (403) and a rejected input on the changed endpoints.
- Migration, `test_updated_at_invariant.py`, and the workspace transfer round trip of
  `only_when_empty` and `blanks_as_zero`.
- Frontend: Vitest for the checkbox, the chip, the test outcome and the new function names in
  autocomplete / highlighting.
- Browser e2e of the changed admin page, per CLAUDE.md step 3a.

## Release

- OpenAPI regenerated (schemas change).
- Minor version bump (feature) and a `CHANGELOG.md` entry.
- VAPT agent: the PR adds a migration (CLAUDE.md step 8).

## What is left to the builder

- Batching of the nightly pass and the exact service-module split.
- The actor/origin of nightly and Run events, following how other system writers publish.
- How the save path passes "fields filled in this save" from the engine back to the event.
- Copy of the admin checkbox help, chip and "would write" messages.

## Agent's calls (to check while reading)

- `TODAY()` is the **UTC** date, like the nightly loops; in Italy, between midnight and 01:00 /
  02:00 local time it is still the previous day.
- The nightly run is at **00:15 UTC**, ten minutes after the cost rollover.
- A fill result that is not a valid option is **silently not written** (not an error), so an
  out-of-range year leaves the field empty without turning the calculation red every night.
- All active fill rules run nightly; there is no separate "daily" flag.
- `blanks_as_zero`'s missing workspace-transfer column is fixed in the same change.
- The Test button on a fill rule ignores the current value and says whether it would write.
- The three calculations and help texts are instance configuration, done after deploy, not seed
  data in the PR.
