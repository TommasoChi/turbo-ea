# Calculations that fill a field only when it is empty — design

**Status:** draft (builder check pending)
**Owner decisions:** 2026-11-29, in conversation with the repository owner.

## Intent

The Initiative cards are loaded from a master list where some values are missing (priority,
status, fiscal year). The owner wants those gaps closed automatically, **once**, with a written
rule, while people stay free to set or change the value by hand. Today a calculation cannot do
this:

1. calculations run only when a card is saved, a relation changes, or an admin runs them by
   hand: nothing runs on a schedule;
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
- The first three uses (configured on the owner's instance after deploy, not shipped as seed):
  Initiative Priority, Status and Fiscal Year (see *Configuration after deploy*).

## Non-goals

- No general job scheduler, no per-calculation schedule, no cron syntax.
- No default-value feature on fields.
- No re-evaluation of a value once it is set: a filled field is never touched again by the rule
  (owner: "tutte le regole riempiono i campi vuoti una volta sola, e poi non li cambiano più").
- No change to how ordinary (non-fill) calculations behave, read, write or lock fields.

## Anti-goals (a failure even if it works)

- A fill rule that overwrites a value a person typed.
- A fill rule that writes a value the field does not accept (an option key that does not
  exist), so the card shows a raw key or breaks a report.
- A field that silently becomes read-only for its users because a fill rule targets it.
- Nightly writes that change cards without a trace in the card history.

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
- Fiscal Year is the **calendar year of the planned Start Date** (the same rule used for the
  import: "l'anno di previsto inizio, non quello reale").
- Every rule fills once and never changes the value afterwards.
- Each field's help text states its rule, in English.

## Design

### 1. The option

- New column `calculations.only_when_empty` — `Boolean`, `nullable=False`,
  `server_default=sa.false()` — via a new Alembic migration (next number after `206`).
- `CalculationCreate`, `CalculationUpdate`, `CalculationResponse`
  (`backend/app/api/v1/calculations.py`) carry `only_when_empty: bool` (default `False`), next
  to `blanks_as_zero`, which is the model to copy end to end (model, schemas, `_to_response`,
  admin form, list, workspace transfer).
- Workspace transfer: `calculations` is a bundle sheet (`schema.SHEET_CALCULATIONS`, exporter,
  applier). The new column is exported and imported; a bundle without it imports as `False`.
  Follow `.claude/rules/workspace-transfer.md` — its checklist is mandatory on this migration.

### 2. Engine

In `apply_calculation` (`backend/app/services/calculation_engine.py`), when the calculation is
`only_when_empty`:

- the target counts as **empty** when the key is absent, `None`, `""` or `[]`;
- target **not empty** → the formula is not evaluated, nothing is written, the run counts as a
  success;
- result `None` → nothing is written (a fill rule never removes a value, unlike an ordinary
  calculation, where `None` pops the field);
- target field of type `single_select` → the result is written only when it is the key of an
  option of that field; `multiple_select` → only when every element is such a key. Otherwise
  nothing is written and the run counts as a success (see *Agent's calls*).

Ordinary calculations keep their current behaviour bit for bit.

### 3. The field stays editable

`GET /calculations/calculated-fields` lists only active calculations that are **not**
`only_when_empty`. The card page therefore neither locks nor badges a field that only a fill
rule targets. (`useCalculatedFields` needs no change.)

### 4. Formula functions

Added to the evaluator's function table and to everything that knows the function names
(lint, validation, the docs' function table):

- `TODAY()` — today's date as an ISO string `YYYY-MM-DD`, **UTC**. Card date fields are stored
  as ISO strings, so `data.actualStart > TODAY()` compares correctly.
- `YEAR(value)` — the year of an ISO date string (or a date/datetime) as an `int`; `None` for
  `None`, empty or unparseable input.

### 5. When a fill rule runs

- **On save** and on every other existing trigger, exactly like any calculation (it runs inside
  `run_calculations_for_card`, in `execution_order`). A person who clears the field and saves
  sees it refilled at once; that is the rule working, and the help text says so.
- **Nightly**: a new loop in `backend/app/main.py`, beside `_cost_rollover_loop`, at
  **00:15 UTC** (after the cost rollover at 00:05). For each card type with at least one active
  `only_when_empty` calculation, it selects the active, non-archived cards of that type where at
  least one of those targets is empty, and for each such card does what a save does: runs the
  card's calculations, rescoring data quality, and — when the attributes changed — publishes a
  card event with `changes` as `{field: {"old": None, "new": value}}`
  (`event_bus.publish(..., db=db, card_id=...)`), so the card's History shows the fill. These
  are new user-visible values, not derived maintenance: do **not** wrap them in
  `derived_maintenance`.
- Database sessions follow `.claude/rules/db-sessions-events-audit.md`: read the ids, commit,
  then process in short sessions (one per card or per small batch). A failure on one card is
  logged and does not stop the run.
- One summary log line per run (cards examined, cards changed, failures).

### 6. Admin UI

`CalculationsAdmin.tsx`: a checkbox **Only fill when empty** with a one-line help under it,
beside *Treat blanks as zero*; the list shows a small chip on such calculations. English keys
only in `en/admin.json`; the other nine locales through `/translate`.

### 7. Documentation

`docs/admin/calculations.md`: `TODAY()` and `YEAR()` in the function table; a section *Fill
only when empty* (what it does, that the field stays editable, the nightly run at 00:15 UTC,
that `None` and invalid options are not written); *When Calculations Run* gains the nightly
run. Siblings through `/translate`.

## Configuration after deploy (owner's instance, not in the PR)

Three active calculations on **Initiative**, all *Only fill when empty*:

| Target | Formula |
|---|---|
| `Priority` | `"low"` |
| `status` | `IF(data.actualStart is None, "notYetStarted", IF(data.actualStart > TODAY(), "notYetStarted", "onTrack"))` |
| `fiscalYear` | `IF(YEAR(data.startDate) is None, None, CONCAT("fy", YEAR(data.startDate) % 100))` |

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

- `tests/services/`: fill rule skips a non-empty target; writes into an absent / `None` / `""` /
  `[]` target; `None` result writes nothing; invalid option for single and multiple select
  writes nothing; ordinary calculations unchanged (`None` still removes); `TODAY()` and `YEAR()`
  including bad input; the nightly pass fills, publishes one event per changed card, skips
  archived cards and cards already filled, survives one failing card.
- `tests/api/`: create / update / read `only_when_empty`; `calculated-fields` excludes fill
  rules; permission denial (403) and a rejected input on the changed endpoints.
- Migration and workspace transfer round trip of the new column (rule file's guard tests).
- Frontend: Vitest for the checkbox and the chip in `CalculationsAdmin`.
- Browser e2e of the changed admin page, per CLAUDE.md step 3a.

## Release

- OpenAPI regenerated (schemas change).
- Minor version bump (feature) and a `CHANGELOG.md` entry.
- VAPT agent: the PR adds a migration (CLAUDE.md step 8).

## What is left to the builder

- Where exactly the nightly pass lives (a service function called by the `main.py` loop, so it
  carries a mutation score) and how it batches.
- The event's actor/origin for nightly writes, following how other system writers publish.
- Copy of the admin checkbox help and chip.

## Agent's calls (to check while reading)

- `TODAY()` is the **UTC** date, like the nightly loops; in Italy, between 00:00 and 01:00/02:00
  local time it is still the previous day.
- The nightly run is at **00:15 UTC**, ten minutes after the cost rollover.
- A fill result that is not a valid option is **silently not written** (not an error), so an
  out-of-range year (e.g. a Start Date in 2030 with options fy24–fy27) leaves the field empty
  without turning the calculation red every night.
- All active fill rules run nightly; there is no separate "daily" flag.
- The three calculations and help texts are instance configuration, done after deploy, not seed
  data in the PR.
