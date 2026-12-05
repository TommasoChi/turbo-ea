# Calculations load only the data their formulas read — design

**Status:** draft. Written with the owner on 2026-12-05; not yet read by the `spec-plan-reviewer`,
not yet approved. No code before the owner approves.
**Owner decisions:** 2026-12-05, in conversation with the repository owner.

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
- No formula result changes for a formula that stays allowed.
- A formula names every relation type it reads; `relations` without a type is refused.
- A formula calls only the functions of one closed list; method calls and comprehensions are
  refused.
- A card save, a relation write and a level move call the engine only when a calculation of the
  card reads what changed (see *Fewer triggers*).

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
  Q2 -- no --> K1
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

- **On save and on activate.** `POST /calculations/{id}/activate`, and `PATCH` on an active
  calculation, reject such a formula with a message that says to write the relation type.
  `POST /calculations/validate` reports it.
- **Calculations already stored and active** with such a formula are switched off (owner's
  choice "C": disabled, and an attempt to switch one back on fails with the same message).
- **Safety net in the engine.** If an active formula with such a use still reaches a run (a
  writer that goes around the API, such as a workspace import), step 5 marks every relation type
  as needed for that run. A false positive costs reads; a false negative would be a wrong value.

A key that is not a relation type touching the card type needs nothing and reads as today
(`None` for `relations.typo`, an error for `relations["typo"]`).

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
  5): refused on activate and on `PATCH` of an active calculation, reported by `/validate`;
  calculations already stored and active are switched off and cannot be switched back on until
  corrected (choice "C"); and the evaluator refuses the forbidden forms at run time, so a formula
  that goes around the API fails with a formula error instead of running.
- **What this list does not close**, still open on `main`: very large numbers; simpleeval's error
  message quoting operand values; the size of a result; wide padding through `%` formatting and
  f-strings (`"%5d" % n`, `f"{x:>8}"` both run today).

### Fewer triggers: the engine is called only when the change concerns a calculation

Decided by the owner on 2026-12-06. Today every trigger calls the engine whatever changed. A
dedicated function is asked first: it receives the card and the kind of change and answers yes
or no; the caller runs the calculations only on yes.

| What changed | The engine is called |
|---|---|
| A field of the card (also: the card is created) | Only if a calculation of the card reads the card's fields (`data`) |
| A relation is created, changed or deleted | For each end card: only if a calculation of that card reads that relation type (`relations.<key>`, `relation_count.<key>`) |
| The card's parent | Only if a calculation of the card reads `parent` or `hierarchy_level` |
| The level of a descendant moved | Only if a calculation of the descendant reads `parent` or `hierarchy_level` |

- Where it sits: one function in `calculation_engine.py`, called just before
  `run_calculations_for_card` by the callers of the four rows: the card create and save
  (`card_write_service.py`, and the same calls in `api/v1/cards.py`), the relation writes
  (`card_write_service.py`, `api/v1/relations.py`), and `_recalc_changed_descendants`.
- The function looks at the calculations the run would keep (step 4) and at what they name, found
  as in *Step 5*. It does not look at which field changed.
- One save can be several kinds at once (a field and the parent): the engine is called when any
  kind answers yes.
- On yes the engine runs as in the flow above: every calculation it would run today, not only
  the ones that read what changed.
- On no, nothing of the engine runs. Everything else the caller does stays: the data-quality
  re-score, the events, the commit.
- Every other trigger of the trigger table calls the engine as today, without asking: bulk
  writes, cost lines, PPM writes, TurboLens, workspace import, admin Run, the three nightly
  passes.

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
- the existing calculation tests pass unchanged.

## What is left to the builder

Nothing may be built yet: the owner has not approved this spec. How the calculations already
stored are switched off (a migration, or a pass at startup) is for the plan.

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
- *Fewer triggers*: a parent change also counts for `hierarchy_level`, because moving a card
  changes its level.
- *Fewer triggers*: the triggers the owner did not name keep calling the engine as today.

## Review

Builder check by a fresh `spec-plan-reviewer` on commit `605bec8b2` (2026-12-05). Its findings
are folded in above: three facts corrected (which calculations a run keeps, who re-scores, the
archive-a-parent trigger), the forms of naming a relation type, the Test and preview callers,
the order of entries, the relation lifecycle guard.

## Feature map coverage

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| Cards & inventory | Calculations | A card save asks the new function first and calls the engine only when a calculation reads the card's fields, or the parent when the parent changed; the engine loads less. |
| Card page | Calculations | Nothing: the calculated-field list endpoint is untouched. |
| Relations | Calculations | A relation write asks the new function for each end card and calls the engine only when a calculation of that card reads that relation type; each run reads only the relation types its formulas name. |
| PPM / Initiatives | Calculations | Nothing: PPM custom fields call `_evaluate_formula` directly and build no shared context; the lint is untouched. |
| Calculations | Costs | Nothing: formulas read the same cost keys on the same entries. |
| Calculations | PPM / Initiatives | Nothing: `needs_ppm` and the PPM aggregates are unchanged; a related Initiative's `ppm` is attached to the related cards that are loaded. |
| Calculations | Relations | The relation readers in the formula context keep `lifecycle_in_effect_sql` and add a filter on relation type; the daily sweep is untouched. |
| Calculations | Data quality & flags | Nothing: the caller re-scores as today, also when the engine is not called. |
| Calculations | Audit & history | Nothing: fill runs and their mutation batch are untouched. |
