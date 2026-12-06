# Calculations load only the data their formulas read — design

**Status:** approved by the owner on 2026-12-06, after four builder checks by a fresh
`spec-plan-reviewer` (see *Review*). Next step: the implementation plan.
**Owner decisions:** 2026-12-05 and 2026-12-06, in conversation with the repository owner.

## Intent

Every time something triggers the calculations of a card, the engine loads **everything** around
that card, whatever its formulas read: every relation of every type, every related card (one
database read per related card), the children, the parent and the hierarchy level. The owner's
concern is the ordinary case of adding a relation, a lineage link or a parent to a card with
thousands of related cards: the recalculation of that one card then costs thousands of reads.

The formulas themselves say what they need: they name the relation types, `children`, `parent`
and `hierarchy_level` in their text. The engine should read the formulas first, work out what
they need, and load only that.

## Facts this design starts from (read on `main`, 2026-12-05)

- The entry point is `run_calculations_for_card` (`backend/app/services/calculation_engine.py`).
  It runs for **one card at a time**; a trigger that touches several cards calls it once per
  card.
- Triggers and the cards they recalculate:

  | Trigger | Cards recalculated |
  |---|---|
  | A card is created or saved (also surveys, the extension bridge and catalogue imports, which go through the same write path) | That card; when its parent changed, also each descendant whose level moved |
  | A parent card is archived or deleted | Each descendant whose level moved |
  | Bulk create, bulk edit | Each card written |
  | A relation is created, changed or deleted | Both end cards |
  | A cost line is written | That card |
  | A PPM write on an Initiative | The Initiative and its ancestors |
  | A TurboLens AI verdict | That card |
  | Workspace import | Every imported card |
  | Admin **Run** | Every card of the type the admin can read |
  | Nightly, 00:05 UTC: relations that start or end today | Both end cards |
  | Nightly, 00:15 UTC: calculations marked "recalculate every night" | Cards of the types that have one |
  | Nightly fill pass | Cards whose target field is still empty |

- Formulas run only on the card that is written. A change made on another card does not rerun
  the formulas of the cards that read it:

  | What the user changes | Cards whose formulas run |
  |---|---|
  | A field of the card | That card only |
  | A relation (create, change, delete) | The two end cards |
  | The card's parent (the card is moved) | The card and each descendant whose level moved; **not** the old parent, **not** the new one |
  | A field of the parent | The parent only; **not** the children |
  | A field of a child | The child only; **not** the parent |
  | A field of a related card | That card only; **not** the cards related to it |
  | A parent is archived or deleted | Each descendant whose level moved |

  So a formula that reads a field of the parent, of the children or of a related card keeps its
  old value until its own card is saved again, an admin presses Run, or the night passes (only
  for calculations marked "recalculate every night"). On the owner's test instance none of the 7
  stored calculations has that switch on (read 2026-12-05). The owner knows and left it for
  later: this design does not change it.

- On every run the engine takes the active calculations of the card's type and drops: the ones not
  marked "recalculate every night" on a nightly run; the "only fill when empty" ones unless the
  caller asks for fill rules; the ones whose target is a PPM-managed field the caller excludes;
  a legacy one that targets the derived cost total. It never looks at what changed. Then
  `build_shared_context` loads:
  1. one query: the relation types touching the card type;
  2. one query: every relation of the card in effect today, of every type;
  3. **one query per related card** (name, type, attributes, lifecycle);
  4. one query: all ACTIVE children;
  5. one query: the parent, when the card has one;
  6. the hierarchy level, computed live by walking up the parents, **one query per ancestor**
     (none for a root card);
  7. the PPM aggregates, only when a formula names `ppm` (`needs_ppm`).
- Measured read-only on the owner's test instance: card SAP ERP (Application, 38 relations, 6
  calculations) spends under 2 ms evaluating formulas and 30-100 ms building the context. The
  time is in the database reads, not in the formulas.
- An extension content pack may ship a `Calculations` sheet (`CONTENT_ALLOWED_SHEETS`,
  `services/extensions/content_pack.py`). Its preview and its install both call the workspace
  applier (`apply_selected`, `dry_run` true or false), so a calculation enters from an
  extension through the same code as a workspace import. Extensions have no bridge or grant for
  calculations: this is the only way in.
- Measured on 2026-12-06. Read-only on the owner's test instance (largest card: 38 relations):
  a card with no relation 4 reads and 6 ms; SAP ERP and TeamSystem HR (38 relations) 42 reads
  and 30 ms. On a throwaway test database, one card and 6 simple calculations:

  | Relations | Reads today | Time today | One read of all the related cards |
  |---|---|---|---|
  | 0 | 4 | 6 ms | 1 ms |
  | 38 | 42 | 40-47 ms | 1.5 ms |
  | 500 | 504 | 440-510 ms | 5 ms |
  | 2000 | 2004 | 2.0-2.3 s | 66 ms |

  Measured again on 2026-12-06 once the loading was built (plan, Part A), same throwaway
  database, one Application and the six calculations the plan names, median of five runs. The
  reads count the calculations query too.

  | Relations | Reads before | Reads after | Time before | Time after |
  |---|---|---|---|---|
  | 0 | 5 | 4 | 12 ms | 19 ms |
  | 38 | 43 | 5 | 60 ms | 29 ms |
  | 500 | 505 | 5 | 942 ms | 90 ms |
  | 2000 | 2005 | 5 | 2.3 s | 339 ms |

  The reads no longer grow with the relations. The time at 2000 relations is about 7 times
  lower, not the 30 times expected below: what the remaining 339 ms is spent on (building 2000
  cards in memory, three formulas walking them) has not been measured.

  Today's cost grows by about 1 ms per relation (one read per related card). Expected after
  this design: the time of the card with no relation plus the single read, about 70 ms at 2000
  relations. To be measured again once built, on the same cases.
- "Re-reads the card's fields" before each formula (`card_data`) is **not** a database read: it
  copies the fields of the card already in memory, so a formula sees what an earlier one wrote.
- A formula can read `parent` but not `parent.parent`: the parent entry carries `id`, `name`,
  `type`, `subtype`, `attributes`, `lifecycle` only. The same holds for children of children.
- Nothing prevents two calculations from targeting the same field; they run in execution order
  and the last one wins.

## Goals

- The engine works out, from the active formulas of the card's type, which relation types,
  whether `children`, whether `parent` and whether `hierarchy_level` are needed.
- It loads only the relations of the needed types.
- It loads all the related cards of those relations **in one query**, not one per card.
- It loads the children (all in one query, as today) only when a formula uses them.
- It loads the parent only when a formula uses it.
- It computes the hierarchy level (live, as today) only when a formula uses it.
- When a formula that stays allowed runs, its result is the same as today. What changes is when
  it runs (see *Fewer triggers*).
- A formula names every relation type it reads; `relations` without a type is refused.
- A formula calls only the functions of one closed list; method calls and comprehensions are
  refused.
- A card save, a relation write and a level move call the engine only when a calculation of the
  card reads what changed, with two cases that always call it: a fill rule on the type, and a
  hand-written value in a calculation's target field (see *Fewer triggers*).

## Non-goals

- Taking the hierarchy level from the card's stored `hierarchyLevel` field instead of computing
  it live. The owner chose to keep the live computation for now ("let us see if this works, then
  we think about this further optimisation"). The code computes it live on purpose: immune to
  sync/backfill ordering, and defined (as 1) for types without a hierarchy.
- Choosing calculation by calculation, or field by field, what runs: when the engine is called
  it runs every calculation it runs today (owner, 2026-12-06).
- Limiting how many calculations may target one field (owner: left as it is).
- Changing the in-memory handling of the card's own fields between formulas.

## Anti-goals (a failure even if it works)

- A formula that gets a different result than today because something it reads was not loaded.
- A relation that is not in effect today, or a related card that is not ACTIVE, appearing in the
  context.

## Flow

Steps marked **NEW** or **CHANGED** are this design; every other step is today's behaviour.

| # | Step | Database | Status |
|---|---|---|---|
| 1 | A trigger puts one or more cards on the list (see the trigger table) | | as today |
| 2 | Take the next card of the list | | as today |
| 2a | **Does the change concern a calculation of this card?** (see *Fewer triggers*). No: the engine is not called, go to step 19 | read | **NEW** |
| 3 | Read the active calculations of the card's type, in execution order | read | as today |
| 4 | Drop the calculations this run does not apply (nightly run: only "recalculate every night"; fill rules only when asked; PPM-managed targets; the derived cost total) | | as today |
| 5 | **Find what the remaining formulas need**: relation types, children, parent, hierarchy level, PPM | | **NEW** |
| 6 | No calculation left? Go to step 19 | | as today |
| 7 | Read **only the relations of the needed types**, in effect today | read | **CHANGED** (was: every type) |
| 8 | Read **all the related cards of those relations in one query** | read | **CHANGED** (was: one read per related card) |
| 9 | Read all the children in one query, **only if a formula uses them** | read | **CHANGED** (was: always) |
| 10 | Read the parent, **only if a formula uses it** | read | **CHANGED** (was: always) |
| 11 | Compute the hierarchy level live, **only if a formula uses it** | read | **CHANGED** (was: always) |
| 12 | Read the PPM data, only if a formula names `ppm` | read | as today |
| 13 | Take the next calculation | | as today |
| 14 | Fill-when-empty rule and the field is already set? Skip to step 18 | | as today |
| 15 | Re-read the card's fields from memory, including what earlier formulas wrote | | as today |
| 16 | Evaluate the formula line by line; the last line is the result | | as today |
| 17 | One of three: on error the field stays as it was and the error is stored on the calculation and logged; an empty result removes the field; otherwise the value is written to the target field. Then store run time and outcome on the calculation | | as today |
| 18 | More calculations for this card? Back to step 13 | | as today |
| 19 | The caller re-scores the card's data quality (every caller except the admin Run, whether or not a calculation ran) | | as today |
| 20 | More cards on the list? Back to step 2 | | as today |
| 21 | The trigger's caller saves to the database | write | as today |

```mermaid
flowchart TD
  T["Trigger: puts one or more cards on the list"] --> K0["Take the next card of the list"]
  K0 --> N0{"NEW - Does the change concern<br/>a calculation of this card?"}
  N0 -- no: the engine is not called --> Z1
  N0 -- yes --> P1[("Read the active calculations of the card's type")]
  P1 --> P2["Nightly run: keep only the 'every night' calculations"]
  P2 --> N1["NEW - Find what the formulas need:<br/>relation types, children, parent, level, PPM"]
  N1 --> Q2{"At least one<br/>calculation left?"}
  Q2 -- no --> Z1
  Q2 -- yes --> C1[("CHANGED - Read only the relations<br/>of the needed types, in effect today")]
  C1 --> C2[("CHANGED - Read all their related cards<br/>in one query")]
  C2 --> C3[("CHANGED - Read all the children in one query,<br/>only if a formula uses them")]
  C3 --> C4[("CHANGED - Read the parent,<br/>only if a formula uses it")]
  C4 --> C5[("CHANGED - Compute the hierarchy level live,<br/>only if a formula uses it")]
  C5 --> C6[("Read the PPM data,<br/>only if a formula names ppm")]
  C6 --> F0["Take the next calculation"]
  F0 --> Q4{"Fill-when-empty rule<br/>and field already set?"}
  Q4 -- yes: skip --> Q7
  Q4 -- no --> F1["Re-read the card's fields from memory"]
  F1 --> F2["Evaluate the formula, line by line"]
  F2 --> F3["Error: field unchanged, error stored<br/>Empty result: field removed<br/>Otherwise: value written to the target field"]
  F3 --> F4["Store run time and outcome on the calculation"]
  F4 --> Q7{"More calculations<br/>for this card?"}
  Q7 -- yes --> F0
  Q7 -- no --> Z1["Re-score the card's data quality"]
  Z1 --> K1{"More cards<br/>on the list?"}
  K1 -- yes --> K0
  K1 -- no --> Z2[("Save to the database")]
```

## Design

### Step 5: what the formulas need

Read from the calculations left after step 4 (the final list the run evaluates, so a nightly run
looks only at the nightly calculations):

| The formula names | Needed |
|---|---|
| `relations.<key>`, `relations["<key>"]`, `relation_count.<key>`, `relation_count["<key>"]` | That relation type, and its related cards |
| `children` or `children_count` | The children |
| `parent` | The parent |
| `hierarchy_level` | The hierarchy level |
| `ppm` | The PPM data (`needs_ppm`, unchanged) |
| only `data.<field>` | Nothing beyond the card itself |

`relation_count.<key>` counts the related cards that are ACTIVE, so it needs the related cards of
that type, not only the relation rows.

**How the names are found** (owner, 2026-12-05: "analyse it carefully, no bad surprises"). The
formula is parsed as code, never matched as text, and **parsed the way the evaluator parses it**.
Verified on simpleeval 1.0.8 on 2026-12-05:

- The evaluator resolves a root only through a name node, so a root inside a string literal
  (`PLUCK(x, "parent.name")`) reads nothing: key paths walk inside one entry, and an entry
  carries no `relations`, `children` or `parent`. `ppm` is the exception (an Initiative entry
  carries `ppm`), which is why `needs_ppm` stays a text match.
- `calculation_lint.data_refs` is **not** a safe model as it stands. It parses each line with
  `ast.parse(mode="eval")` and skips a line that does not parse; the evaluator parses with
  `ast.parse(expr.strip())` and evaluates the first statement. `relations.relA; 1` and
  `a = b = relations.relA` fail the first parse and are evaluated all the same, reading
  `relations.relA`. Step 5 must parse like the evaluator and walk every node of the line.
- A line that step 5 cannot parse at all cannot be evaluated either (the formula fails with a
  syntax error and the field stays as it was).
- `relations.<attr>` reads a dict method before a relation type of that name: `relations.values`,
  `relations.get("relA")`, `sum(relation_count.values())`, `len(relations)` and
  `[k for k in relations]` all run today and reach every relation type.

**`relations` without an explicit relation type is forbidden** (owner, 2026-12-05). The only
allowed uses of `relations` and `relation_count` are `<root>.<key>` and `<root>["<key>"]` with a
literal key. Anything else (the bare name, a computed key, a dict method such as `values`,
`get`, `items`, `keys`) is refused:

- **On save and on activate.** `POST /calculations`, `PATCH` with a changed formula (active
  calculation or not) and `POST /calculations/{id}/activate` reject such a formula with a message that says to write the relation type.
  `POST /calculations/validate` answers `valid=false` with the same message.
- **Calculations already stored and active** with such a formula are switched off (owner's
  choice "C": disabled, and an attempt to switch one back on fails with the same message).
  Each one switched off leaves an entry in the Security & admin log and the message on the
  calculation. This needs the application (`audit_log.record`), so it is a pass at startup,
  not a migration; it reuses the existing `admin.calculation.deactivated` action with no user
  and the message under the existing `error` key of `context` (already labelled in the log
  drawer, so no new label in ten languages), and stores the same message in `last_error`.
- **A workspace import** stores an imported active calculation with such a formula switched
  off, writes no admin-log entry and reports it among the errors of its section. An extension
  content pack carries calculations through the same applier: same rule, and the error shows in
  the install preview.
- **Safety net in the engine.** If an active formula with such a use still reaches a run (a
  row changed directly in the database), step 5 marks every relation type
  as needed for that run. A false positive costs reads; a false negative would be a wrong value.

A key that is not a relation type touching the card type needs nothing and reads as today
(`None` for `relations.typo`, an error for `relations["typo"]`).

**A formula with a syntax error is not saved and not activated** (owner, 2026-12-06, after the
security review of the loading). Creating a calculation, changing its formula and activating it
check that every line of the formula parses, with a new `validate_syntax`; a formula that does
not is refused with a 400 that names the line. This is not today's `validate_formula`, which
evaluates the formula on dummy data (no relations, fields at 1) and would refuse a formula that
is right on a real card, such as `relations.relAppToITC[0].name`. In Part A a calculation already
stored and active with a syntax error is left as it is (it fails at each run and says so); Part B
switches it off like a forbidden one (see *One treatment* below).
An empty formula (blank or comments only) and a line whose expression is empty are refused the
same way: the evaluator can never run them. The read of the needs never fails a card save: a
line that does not parse contributes nothing, and if reading a line fails after it parsed the
formula counts as reading everything. "Does not parse" includes an expression nested too deeply
for the parser: on Python 3.12 `ast.parse` raises `MemoryError` for it, not only
`RecursionError` (found by the security review of Part A; caught in `calculation_needs.py` and
in `calculation_lint._parse`).

**One treatment for a formula that cannot run** (owner, 2026-12-06, after Part A). A formula
with a syntax error and a formula with a forbidden form (`relations` without a type, a method
call, a comprehension) are treated the same at every point:

| Point | What happens |
|---|---|
| Create, and `PATCH` with a changed formula (active calculation or not) | Refused with a 400, nothing stored |
| Activate | Refused with a 400, the calculation stays inactive |
| Startup, calculation stored and active | Switched off, message on the calculation and entry in the Security & admin log |
| Workspace import and extension content pack | Stored switched off, reported among the section's errors |

One function gives the message (`formula_error`): the syntax message when a line does not
parse, else the first forbidden form. A `PATCH` that does not change the formula (not sent, or sent
unchanged: the editor always sends it) is not checked, so a calculation that was switched off
can be renamed, retargeted or deleted from the editor. This replaces two earlier statements: that an inactive
calculation could be saved with a forbidden form, and that a stored active calculation with a
syntax error was left as it was. `/validate` keeps the same order: a syntax error is reported
through its own evaluation, as today, and a forbidden form only when every line parses. An
import reports and switches off only a calculation that would end up active; one imported
inactive with a refused formula stays inactive, without an error line, and cannot be activated
until it is corrected.

### Steps 7 and 8: relations and related cards

- The relation query keeps today's conditions (the card at either end, `lifecycle_in_effect_sql`)
  and adds the needed relation types.
- The related cards are read with one query over the ids collected from those relations, and only
  ACTIVE ones produce an entry, as today.
- One entry per relation, with the same keys as today: `id`, `name`, `type`, `attributes`,
  `lifecycle`, `rel_attributes`, `rel_lifecycle` (and `ppm` for an Initiative when PPM data is
  loaded). The entries are built by walking the relation rows and looking each related card up
  by id, so the order of a list and the number of its entries stay as today: a card reached
  through two relations is two entries.
- A function that reads `Relation` applies `lifecycle_in_effect_sql` itself or is listed in
  `test_relation_lifecycle_guard.py` with its reason (`.claude/rules/relations.md`).
- Every relation type that touches the card type and is not hidden still gets an empty list and a
  zero count, as today, so a formula that names a type with no relations reads `[]` and `0`.
- When no relation type is needed, no relation and no related card is read.

### Steps 9 to 11: children, parent, hierarchy level

Same queries and same entries as today, each run only when step 5 found the name. When not
loaded, the root keeps the inert value of `base_context_roots`: `children` `[]`,
`children_count` `0`, `parent` `None`, `hierarchy_level` `1`. No formula reads them in that case,
by construction of step 5.

### Test and fill preview

`POST /calculations/{id}/test` and the fill preview build the context for their one formula the
same way (owner, 2026-12-05: "obviously"), so a Test shows what a save will store. Any other
caller of `build_shared_context` that passes no formula keeps loading everything.

### A closed list of what a formula may call

Owner's decision, 2026-12-05. The owner's indication was "formulas that run at save are more
restrictive, batch formulas may do more"; since he excluded a "nightly only" option, every
calculation also runs at save, so there is **one list for every formula**.

Verified on the engine on 2026-12-05 (`_evaluate_formula`, simpleeval 1.0.8): beyond the function
table a formula can today call a method on a value (`data.name.lower()`, `str.upper("a")`) and
use a comprehension or a generator (`[e.name for e in relations.relA]`,
`SUM(e.attributes.c for e in relations.relA)`). A call by name always goes to the function
table: a variable cannot be called (`f = data.name.lower` then `f()` fails) and cannot shadow a
function.

- **Allowed calls:** a call by plain name to one of the 34 entries of `SAFE_FUNCTIONS`: the 24
  formula functions (`IF`, `SUM`, `AVG`, `MIN`, `MAX`, `COUNT`, `ROUND`, `ABS`, `LN`, `COALESCE`,
  `LOWER`, `UPPER`, `CONCAT`, `CONTAINS`, `PLUCK`, `FILTER`, `MAP_SCORE`, `TODAY`,
  `DAYS_BETWEEN`, `YEAR`, `MONTH`, `DAY`, `EARLIEST`, `LATEST`) and the ten Python built-ins
  (`len`, `str`, `int`, `float`, `bool`, `abs`, `round`, `min`, `max`, `sum`).
- **Forbidden:** any call that is not a call by plain name (so every method call), and every
  comprehension and generator expression.
- **Unchanged:** operators, comparisons, `x if c else y`, `in`, literals (numbers, strings,
  lists, tuples, dicts), attribute and subscript reads (`data.x`, `parent.attributes.y`,
  `relations.relA[0]`, slices), intermediate variables.
- **Where it is enforced:** the same places and the same way as the rule on `relations` (step
  5): refused on create, on `PATCH` with a changed formula and on activate, reported by `/validate`;
  calculations already stored and active are switched off and cannot be switched back on until
  corrected (choice "C"); and a calculation run refuses the forbidden forms, so a formula
  that goes around the API fails with a formula error instead of running.
- **PPM custom fields are left as they are** (owner, 2026-12-06). Their expressions go through
  the same `_evaluate_formula` (`ppm_fields.py`), so the refusal must sit on the calculations
  path only (the calculations API and the calculation run), not in the shared evaluator. The
  lazy `IF` of the evaluator stays.
- **What this list does not close**, still open on `main`: very large numbers; simpleeval's error
  message quoting operand values; the size of a result; wide padding through `%` formatting and
  f-strings (`"%5d" % n`, `f"{x:>8}"` both run today).

### Fewer triggers: the engine is called only when the change concerns a calculation

Decided by the owner on 2026-12-06. Today every trigger calls the engine whatever changed. The
check sits **at the trigger points, outside the engine**: each of them does
`if <the change concerns a calculation of this card>: run the calculations`. The question is one
function (card, kinds of change → yes or no) so that every trigger point asks it the same way.

| What changed | The engine is called |
|---|---|
| A field of the card | Only if a calculation of the card reads the card's fields (`data`) |
| A relation is created, changed or deleted | For each end card: only if a calculation of that card reads that relation type (`relations.<key>`, `relation_count.<key>`) |
| The target field of a calculation is written by hand | Always (owner, 2026-12-06) |
| The card's parent | Only if a calculation of the card reads `parent`, `hierarchy_level`, `children` or `data` |
| The level of a descendant moved | Only if a calculation of the descendant reads `parent`, `hierarchy_level`, `children` or `data` |

- A parent change and a level move also count as a field change, because they write fields of
  the card: `hierarchyLevel`, `capabilityLevel` and, when approval breaks, `approval_status`
  (`_sync_hierarchy_levels`, `break_approval`).
- The function looks at the active calculations of the card's type and at what they name, found
  as in *Step 5*. It does not look at which field changed. It may answer yes too often (it need
  not rebuild the drops of step 4): an extra yes only costs a run, a wrong no leaves a stale
  value. A formula that still uses `relations` without a type answers yes to every relation
  type.
- One write can be several kinds at once (a field and the parent): the engine is called when any
  kind answers yes.
- On yes the engine runs as in the flow above: every calculation it would run today, not only
  the ones that read what changed.
- A parent change and a level move also count for `children`: the level sync rewrites the
  children's level fields before the moved card is calculated.
- **A hand-written value in a calculated field is recalculated at once, as today** (owner,
  2026-12-06). A calculated field can be written from outside the editor (`PATCH`, the Excel
  import, the extension bridge). When a card save changes the value of an attribute that is the
  target field of an active calculation of the card's type, the engine is called whatever that
  calculation reads. This is the one place where the check looks at a field: only "is a target
  field among the attributes whose value changed", never which field a formula reads.
- A fill rule (`only_when_empty`) always counts as reading the card's fields: it reads its own
  target to know whether it is empty. Among the trigger points that ask first, only the card
  save applies fill rules; bulk create and the two fill passes apply them too and always call
  the engine.
- On no, nothing of the engine runs. Everything else the caller does stays: the data-quality
  re-score, the events, the commit. `recalculate_and_rescore` does three things (derived cost
  totals, calculations, re-score): on no it still does the first and the third. In
  `update_card` the derived-cost recompute (`recompute_derived`) and the fiscal-year history
  (`sync_current_fy_history`) sit in the same block as the engine call: on no they still run.
- **Activating or editing a calculation runs nothing, as today.** With this rule the next card
  save no longer computes a calculation that does not read `data`, so after activating or editing
  one the admin presses **Recalculate** (the admin Run of the trigger table,
  `POST /calculations/recalculate/{type_key}`), which runs every card of the type the admin can
  read, without asking. The manual says so.

Trigger points, one by one (names as on this branch):

| Trigger point | Asks first? | Kinds it passes |
|---|---|---|
| `card_write_service.update_card` | yes | field; parent when `parent_id` changed; target field when the value of a calculation's target changed |
| `_recalc_changed_descendants` (from `update_card`, `create_card`, the bulk routes in `api/v1/cards.py`, `card_lifecycle`) | yes, per descendant | level move |
| Relation create, update and delete: `card_write_service` (incl. `delete_relation`), `api/v1/relations.py` single routes | yes, per end card | that relation type |
| `POST /relations/bulk` (`api/v1/relations.py`) | yes, per impacted card | the relation types written on that card (today it keeps only the card ids: it must keep the types too) |
| Survey apply (`survey_apply.py`): the card, and the peer card of a relation answer | yes | field and/or the relation types written |
| Data Modeller relation writes (`bo_relationship.py`) | yes, per end card | that relation type |
| `card_write_service.create_card` | no, always | A new card has nothing to load, and today's run writes its zero counts |
| Bulk create and bulk edit of cards (`api/v1/cards.py`) | no, always | |
| PPM card-reference fields (`ppm_field_relations.py`, through `card_write_service.upsert_relation`) | yes, per end card | that relation type |
| Cost lines (`card_costs.py`), the other PPM writes (`api/v1/ppm.py`, `recalculate_and_rescore`), TurboLens, workspace import | no, always | |
| Admin Recalculate, nightly relation sweep, nightly calculation run, fill pass | no, always | |

### What does not change

Which calculations run once the engine is called, the three outcomes, the fill rules, the
data-quality re-score, the events, and who commits.

## To be analysed (not part of this design)

Noted here so they are not lost. Each needs its own analysis and the owner's decision before any
code.

1. ~~Run a formula only when it is needed.~~ **Decided by the owner on 2026-12-06: by kind of
   change, not by field.** Now part of the design, see *Fewer triggers*.
2. ~~Stricter formulas at save.~~ **Decided by the owner on 2026-12-05: one closed list for
   every formula.** Now part of the design, see *A closed list of what a formula may call*.
3. **One calculation per target field. Decided by the owner on 2026-12-05: left as it is**, no
   check is added; several calculations may target one field and the last one in execution order
   wins. Kept here for the record. Two calculations on one field can always be merged into
   one formula with `IF` and intermediate variables. Cases where the merge is not identical,
   because the switch belongs to the calculation and not to the formula: "only fill when empty",
   "treat blank numbers as zero", "recalculate every night", and what stays in the field when the
   second one fails. The owner says the case is rare and none exists on his instance.
4. ~~`relations` written without a relation type.~~ **Decided by the owner on 2026-12-05:
   forbidden.** Now part of the design, see *Step 5*.

Known limit that exists today and that this design does not change: when a field of a related
card changes (for example the cost of an IT Component), the cards whose formulas read it are not
recalculated until their own next trigger.

## Tests (CLAUDE.md, *Testing Conventions*)

To be detailed in the plan. At least:

- for each row of the step 5 table, a formula that names it gets the same context entries as on
  `main`, and a formula that does not name it causes no read for it;
- a card with many related cards issues one query for them, whatever their number;
- a relation not in effect today and a related card that is not ACTIVE stay out;
- for each row of the *Fewer triggers* table: the engine is called when a calculation reads what
  changed and is not called when none does; the data-quality re-score happens in both cases;
- a parent change and a level move call the engine for a calculation that reads `data`;
- a save that writes a value into the target field of a calculation that reads only a relation
  type calls the engine and the calculated value replaces it; a fill rule that reads only a
  relation type still fills on a card save;
- an extension content pack whose `Calculations` sheet carries an active calculation with a
  forbidden formula: the install preview reports it among the section's errors, and after the
  install the calculation is stored switched off;
- a stored active calculation with a syntax error is switched off at startup and an imported one
  is stored switched off, each like a forbidden one;
- create, `PATCH` with a changed formula (active calculation or not), activate and `/validate`
  refuse `relations` without a type
  and each forbidden call form; a stored active one is switched off, cannot be switched back on,
  and leaves its admin-log entry; an imported one is stored switched off; a calculation run
  refuses the forbidden forms;
- a PPM custom-field expression that uses a method call or a comprehension still evaluates;
- create, `PATCH` with a changed formula and activate refuse a formula with a syntax error and
  store nothing; a formula that is valid but fails on dummy data (`relations.<type>[0].name`) is
  saved and activated;
- the existing calculation tests pass unchanged.

## What is left to the builder

How the calculations already
stored are switched off is a pass at startup (see *Step 5*); its details are for the plan, and
so is how the trigger points and the engine share one read of the calculations instead of two,
and whether `recalculate_and_rescore` takes the kinds of change as a parameter or is split. The
plan also
covers the admin manual (`docs/admin/calculations.md`: the two refusals, Recalculate after
activating or editing) and the `CHANGELOG.md` entry.

## Agent's calls (to check while reading)

- `relations["<key>"]` with a literal key counts as an explicit relation type, like
  `relations.<key>`.
- The engine keeps a safety net (load every relation type) for a forbidden formula that reaches a
  run without passing through the API.
- A relation type that is not needed still gets its empty list and zero count.
- `children`, `parent` and `hierarchy_level` are found as name nodes of the parsed formula; a
  formula variable that happens to carry one of those names only causes an extra read.

- *Fewer triggers*: a calculation that names none of `data`, `relations`, `relation_count`,
  `children`, `children_count`, `parent`, `hierarchy_level`, `ppm` (a constant, `TODAY()`) counts
  as reading the card's fields, or no save would ever run it.
- *Fewer triggers*: a parent change also counts for `hierarchy_level` and for `data`, because
  moving a card rewrites its level and can break its approval.
- *Fewer triggers*: creating a card always calls the engine.
- *Fewer triggers*: a fill rule counts as reading the card's fields; a parent change and a level
  move also count for `children`.
- *Fewer triggers*: survey answers, Data Modeller relation writes and `POST /relations/bulk` ask
  first like the other card and relation writes; bulk card writes, cost lines, PPM (except its
  card-reference fields, which write a relation and ask first), TurboLens, import, Recalculate
  and the nightly passes call the engine as today.
- A calculation switched off for a refused formula (syntax error or forbidden form) leaves an admin-log entry; an imported one
  is stored switched off; `/validate` answers `valid=false`.

## Review

Builder check by a fresh `spec-plan-reviewer` on commit `605bec8b2` (2026-12-05). Its findings
are folded in above: three facts corrected (which calculations a run keeps, who re-scores, the
archive-a-parent trigger), the forms of naming a relation type, the Test and preview callers,
the order of entries, the relation lifecycle guard.

Second builder check by a fresh `spec-plan-reviewer` on commit `479ca0736` (2026-12-06), on the
three later decisions. Folded in above: where the check sits and the trigger points one by one,
the parent change as a field change, card creation, activation and Recalculate (owner), PPM
custom fields left as they are (owner), the admin-log entry and the import, the missing tests,
the manual and changelog, the mermaid, the feature-map rows.

Third builder check by a fresh `spec-plan-reviewer` on commit `6e95067de` (2026-12-06). It
confirmed that every caller of the engine is in the trigger-point table. Folded in above: fill
rules, `children` on a move, `recalculate_and_rescore` on a no, PPM card-reference fields, the
startup pass and the import, the button's name, the feature-map rows. Decided by the owner
afterwards: a value written by hand into a calculated field is recalculated at once.

Fourth builder check by a fresh `spec-plan-reviewer` on commit `4766bbf04` (2026-12-06). It
confirmed in code that a card write can set a calculation's target field (`PATCH`, the
extension bridge, MCP; the Excel import skips it only in the client), so the owner's last
decision covers a real case. Nothing of design; folded in above: the Goals wording, the PPM
exception, the `error` key of the log entry, what `update_card` still does on a "no", fill rules
on bulk create, content packs, and the missing feature-map rows.

Plan review by a fresh `spec-plan-reviewer` on commit `b73e2d38d` (2026-12-06): nothing of
design. It noted that the content-pack import makes Extensions a feature this design touches;
the owner asked for its rows (2026-12-06). Added: the eleven remaining Extensions rows and the
Extensions -> Workspace transfer row in *Feature map coverage*, the content-pack test in *Tests*,
and the Extensions line in *Facts*.

Security review of the loading (2026-12-06): no finding above Low. The owner decided that a
formula with a syntax error must not be saved or activated, with a syntax-only check (see *Step
5*). The reviewer's other proposal, to load everything when a line cannot be read, is not taken:
such a formula fails at evaluation and stores nothing.

After Part A (PR TommasoChi/turbo-ea#128, 2026-12-06): the last security pass found the
`MemoryError` of the parser (fixed in that PR, see *Step 5*), and the owner decided one treatment
for syntax errors and forbidden forms (*One treatment for a formula that cannot run*).

## Feature map coverage

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| Cards & inventory | Calculations | A card save asks first and calls the engine only when a calculation reads the card's fields, or `parent` / `hierarchy_level` / `children` when the parent changed; always when the type has a fill rule or a calculation's target field was written by hand; descendants whose level moved ask the same; card creation and bulk writes call it as today; the engine loads less. |
| Cards & inventory | Costs | Nothing: on a "no" `update_card` still recomputes the derived cost total and records the fiscal-year history. |
| Cards & inventory | Org chart & cones | Nothing: the organization and cone checks of a card write are untouched. |
| Cards & inventory | Data Modeller | Nothing: archiving or deleting a card removes its business-object rows as today. |
| Cards & inventory | PPM / Initiatives | Nothing: the refusal of direct edits to mapped Initiative dates is untouched. |
| Cards & inventory | Notifications | Nothing: notifications are decided from what the person changed, not from the calculations. |
| Cards & inventory | Extensions | Nothing: lifecycle locks and extension fields are handled before the trigger check. |
| Cards & inventory | Global search | Nothing: no search code is touched. |
| Org chart & cones | Cards & inventory | Nothing: cone changes rewrite cards through the write path, which asks first like any save. |
| Global search | Cards & inventory | Nothing: read only. |
| Dashboards | Cards & inventory | Nothing: read only. |
| Live updates | Cards & inventory | Nothing: the card event is published whether or not the engine is called. |
| AI & ServiceNow | Cards & inventory | Nothing: the ServiceNow sync does not call the engine. |
| Relations | Costs | Nothing: cost attributes on relations are kept on write as today. |
| Relations | Data Modeller | Nothing: relation attribute rules are untouched. |
| Costs | Relations | Nothing: provider candidates are read as today. |
| Surveys & Todos | Stakeholders | Nothing: survey targeting by role is untouched. |
| Surveys & Todos | Costs | Nothing: the cost-field filter of survey apply is untouched. |
| Surveys & Todos | Data quality & flags | Nothing: survey targeting by stale flag is untouched. |
| Surveys & Todos | Notifications | Nothing. |
| PPM / Initiatives | Surveys & Todos | Nothing: task to-dos are untouched. |
| BPM | Surveys & Todos | Nothing: approver to-dos are untouched. |
| ADR & SoAW | Surveys & Todos | Nothing: signer to-dos are untouched. |
| Risk Register | Surveys & Todos | Nothing: risk to-dos are untouched. |
| Extensions | Surveys & Todos | Nothing: the todos and surveys bridges are untouched. |
| Data Modeller | ArchiMate | Nothing: shared UI components only. |
| Live updates | Data Modeller | Nothing: the change-feed filter is untouched. |
| Relations | Cards & inventory | Nothing: the daily relation-lifecycle sweep calls the engine as today. |
| Surveys & Todos | Cards & inventory | Applying a survey answer asks first, for the card and for the peer card of a relation answer. |
| Extensions | Cards & inventory | Nothing of its own: the data bridge writes through `card_write_service`, so it asks first exactly as a person's write does. |
| Data Modeller | Relations | Data Modeller relation writes ask first, per end card, with that relation type. |
| Card page | Calculations | Nothing: the calculated-field list endpoint is untouched. |
| Relations | Calculations | A relation write asks the new function for each end card and calls the engine only when a calculation of that card reads that relation type; each run reads only the relation types its formulas name. |
| PPM / Initiatives | Calculations | Nothing: PPM custom fields call `_evaluate_formula` directly and build no shared context; the two refusals sit on the calculations path only, so their expressions evaluate as today; the lint is untouched. |
| Calculations | Costs | Nothing: formulas read the same cost keys on the same entries. |
| Calculations | PPM / Initiatives | Nothing: `needs_ppm` and the PPM aggregates are unchanged; a related Initiative's `ppm` is attached to the related cards that are loaded. |
| Calculations | Relations | The relation readers in the formula context keep `lifecycle_in_effect_sql` and add a filter on relation type; the daily sweep is untouched. |
| Calculations | Data quality & flags | Nothing: the caller re-scores as today, also when the engine is not called. |
| Cards & inventory | Data quality & flags | Nothing: every card write still re-scores, also when the engine is not called. |
| Relations | Data quality & flags | Nothing: every relation write still re-scores, also when the engine is not called. |
| Cards & inventory | Relations | Nothing: bulk create and hierarchy writes create relations as today; the trigger check follows the relation write. |
| Cards & inventory | Audit & history | Nothing: the card events are published as today whether or not the engine is called. |
| PPM / Initiatives | Relations | PPM card-reference fields write relations through `upsert_relation`, so they ask first, per end card. |
| PPM / Initiatives | Cards & inventory | Nothing: the other PPM writes call `recalculate_and_rescore` as today. |
| Data Modeller | Cards & inventory | Nothing: it creates cards through `create_card`, which always calls the engine. |
| Catalogues & principles | Cards & inventory | Nothing: catalogue imports create cards through `create_card`. |
| TurboLens & Compliance | Cards & inventory | Nothing: the architect commit creates cards through `create_card` and calls the engine as today. |
| TurboLens & Compliance | Relations | Nothing: the relations it creates are followed by its own run, as today. |
| BPM | Relations | Nothing: a BPM-minted relation reruns no calculation today and none after. |
| Costs | Workspace transfer | Nothing: the cost import's size check is untouched; the workspace import of calculations stores one with a refused formula (syntax error or forbidden form) switched off. |
| Calculations | Audit & history | Fill runs and their mutation batch are untouched. New: each stored calculation switched off for a refused formula (syntax error or forbidden form) leaves an entry in the Security & admin log. |
| Card page | Extensions | Nothing: extension tabs and the card header slot are untouched. |
| Metamodel admin | Extensions | Nothing: extension field sections, subtypes and field types are merged as today. |
| Licensing | Extensions | Nothing: the migration from the licensing extension is untouched. |
| Notifications | Extensions | Nothing: extension channels and declared types are untouched. |
| Documents & resources | Extensions | Nothing: `ext.` rows are untouched. |
| Settings | Extensions | Nothing: the store check and announcements are untouched. |
| AI & ServiceNow | Extensions | Nothing: the lifecycle lock is untouched. |
| Extensions | Diagrams | Nothing: the diagram gateway is untouched. |
| Extensions | ADR & SoAW | Nothing: the decisions bridge is untouched. |
| Extensions | Risk Register | Nothing: the risks bridge is untouched. |
| Extensions | MCP server | Nothing: agent tools are untouched. |
| Extensions | Workspace transfer | A content pack's `Calculations` sheet goes through the same applier (`content_pack.py` -> `apply_selected`): an active calculation with a refused formula (syntax error or forbidden form) is stored switched off, and the line shows among the section's errors in the install preview (the dry run) and in the apply result. |
