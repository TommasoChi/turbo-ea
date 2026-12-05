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

- On every run the engine takes **all** active calculations of the card's type (only the nightly
  run keeps a subset), then `build_shared_context` loads, always:
  1. one query: the relation types touching the card type;
  2. one query: every relation of the card in effect today, of every type;
  3. **one query per related card** (name, type, attributes, lifecycle);
  4. one query: all ACTIVE children;
  5. one query: the parent;
  6. the hierarchy level, computed live by walking up the parents, **one query per ancestor**;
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
- No formula result changes.

## Non-goals

- Taking the hierarchy level from the card's stored `hierarchyLevel` field instead of computing
  it live. The owner chose to keep the live computation for now ("let us see if this works, then
  we think about this further optimisation"). The code computes it live on purpose: immune to
  sync/backfill ordering, and defined (as 1) for types without a hierarchy.
- Changing which calculations run on a trigger, what a formula may contain, or how many
  calculations may target one field: see *To be analysed*.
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
| 3 | Read the active calculations of the card's type, in execution order | read | as today |
| 4 | Nightly run: keep only the calculations marked "recalculate every night"; otherwise keep all | | as today |
| 5 | **Find what the formulas need**: relation types, children, parent, hierarchy level, PPM | | **NEW** |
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
| 19 | Re-score the card's data quality (only when calculations ran) | | as today |
| 20 | More cards on the list? Back to step 2 | | as today |
| 21 | The trigger's caller saves to the database | write | as today |

```mermaid
flowchart TD
  T["Trigger: puts one or more cards on the list"] --> K0["Take the next card of the list"]
  K0 --> P1[("Read the active calculations of the card's type")]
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

Read from the text of the calculations kept at step 4 (so a nightly run looks only at the
nightly calculations):

| The formula names | Needed |
|---|---|
| `relations.<relationTypeKey>` or `relation_count.<relationTypeKey>` | That relation type, and its related cards |
| `children` or `children_count` | The children |
| `parent` | The parent |
| `hierarchy_level` | The hierarchy level |
| `ppm` | The PPM data (`needs_ppm`, unchanged) |
| only `data.<field>` | Nothing beyond the card itself |

The existing `needs_ppm` (`backend/app/services/calculation_ppm.py`) is the model: a token match
on the formula text that errs wide, because a false positive costs a read and a false negative
is a wrong value.

`relation_count.<key>` counts the related cards that are ACTIVE, so it needs the related cards of
that type, not only the relation rows.

### Steps 7 and 8: relations and related cards

- The relation query keeps today's conditions (the card at either end, `lifecycle_in_effect_sql`)
  and adds the needed relation types.
- The related cards are read with one query over the ids collected from those relations, and only
  ACTIVE ones produce an entry, as today.
- One entry per relation, with the same keys as today: `id`, `name`, `type`, `attributes`,
  `lifecycle`, `rel_attributes`, `rel_lifecycle` (and `ppm` for an Initiative when PPM data is
  loaded).
- Every relation type that touches the card type and is not hidden still gets an empty list and a
  zero count, as today, so a formula that names a type with no relations reads `[]` and `0`.
- When no relation type is needed, no relation and no related card is read.

### Steps 9 to 11: children, parent, hierarchy level

Same queries and same entries as today, each run only when step 5 found the name. When not
loaded, the root keeps the inert value of `base_context_roots`: `children` `[]`,
`children_count` `0`, `parent` `None`, `hierarchy_level` `1`. No formula reads them in that case,
by construction of step 5.

### What does not change

The trigger list, which calculations run, the evaluation, the three outcomes, the fill rules, the
data-quality re-score, the events, and who commits.

## To be analysed (not part of this design)

Noted here so they are not lost. Each needs its own analysis and the owner's decision before any
code.

1. **Run a formula only when it is needed.** The owner's first indication: when a change touches
   nothing a formula reads, that formula should not run (his example: a formula that derives the
   department owner from a relation should not re-run when a field of a child card changes).
   Today every trigger runs every active calculation of the card's type. The list built at step 5
   is the same information this would need. Concern to bring with data: a wrong dependency list
   leaves a value silently stale.
2. **Stricter formulas at save.** The owner's second indication: formulas that run inside a save
   may use only a set of allowed functions; batch runs (nightly, admin Run) may do more. Today
   the engine also allows methods on values, comprehensions and ten Python built-ins. The owner's
   seven stored formulas use only `PLUCK`, `IF`, `FILTER` and `COUNT`, and the manual documents no
   method and no comprehension. Open point: the owner excluded a "nightly only" option, so every
   calculation also runs at save and there is no "batch only" calculation to treat differently.
3. **One calculation per target field.** Two calculations on one field can always be merged into
   one formula with `IF` and intermediate variables. Cases where the merge is not identical,
   because the switch belongs to the calculation and not to the formula: "only fill when empty",
   "treat blank numbers as zero", "recalculate every night", and what stays in the field when the
   second one fails. The owner says the case is rare and none exists on his instance.
4. **`relations` written without a relation type.** A formula that uses `relations` or
   `relation_count` without the type attached (for example it puts `relations` in a variable and
   picks the type later) does not show which type it needs. Proposed by the agent, **not
   confirmed by the owner**: in that case load every relation type, as today. The owner's seven
   formulas and the manual's examples always write the type in full.

Known limit that exists today and that this design does not change: when a field of a related
card changes (for example the cost of an IT Component), the cards whose formulas read it are not
recalculated until their own next trigger.

## Tests (CLAUDE.md, *Testing Conventions*)

To be detailed in the plan. At least:

- for each row of the step 5 table, a formula that names it gets the same context entries as on
  `main`, and a formula that does not name it causes no read for it;
- a card with many related cards issues one query for them, whatever their number;
- a relation not in effect today and a related card that is not ACTIVE stay out;
- the existing calculation tests pass unchanged.

## What is left to the builder

Nothing may be built yet: the owner has not approved this spec, and point 4 of *To be analysed*
decides the behaviour of step 5 for a formula that does not write the relation type.

## Agent's calls (to check while reading)

- Step 5 is a text match like `needs_ppm`, not a parse of the formula.
- Step 5 reads the calculations kept at step 4, not every calculation of the type.
- A relation type that is not needed still gets its empty list and zero count.

## Feature map coverage

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| Cards & inventory | Calculations | Nothing for the caller: every card write still re-runs the calculated fields through the same entry point; the engine loads less. |
| Card page | Calculations | Nothing: the calculated-field list endpoint is untouched. |
| Relations | Calculations | Nothing for the caller: relation writes still re-run both end cards; each run reads only the relation types its formulas name. |
| PPM / Initiatives | Calculations | Nothing: PPM custom fields call `_evaluate_formula` directly and build no shared context; the lint is untouched. |
| Calculations | Costs | Nothing: formulas read the same cost keys on the same entries. |
| Calculations | PPM / Initiatives | Nothing: `needs_ppm` and the PPM aggregates are unchanged; a related Initiative's `ppm` is attached to the related cards that are loaded. |
| Calculations | Relations | The relation readers in the formula context keep `lifecycle_in_effect_sql` and add a filter on relation type; the daily sweep is untouched. |
| Calculations | Data quality & flags | Nothing: the re-score runs after the calculations as today. |
| Calculations | Audit & history | Nothing: fill runs and their mutation batch are untouched. |
