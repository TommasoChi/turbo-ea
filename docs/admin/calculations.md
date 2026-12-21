# Calculations

The **Calculations** feature (**Admin > Metamodel > Calculations** tab) lets you define **formulas that automatically compute field values** when cards are saved. This is powerful for deriving metrics, scores, and aggregations from your architecture data.

## How It Works

1. An admin defines a formula targeting a specific card type and field
2. When any card of that type is created or updated, the formula runs automatically
3. The result is written to the target field
4. The target field is marked as **read-only** on the card detail page (users see a "calculated" badge), unless the calculation is an [*Only fill when empty*](#fill-only-when-empty) rule

Application Owner is created inactive: activate it only if every role that reads Applications may also read Organizations, because the value shows the owning Organization's name.

## Creating a Calculation

![The calculation editor](../assets/img/en/83_admin_calculation_editor.png)

Click **+ New Calculation** and configure:

| Field | Description |
|-------|-------------|
| **Name** | Descriptive name for the calculation |
| **Target Type** | The card type this calculation applies to |
| **Target Field** | The field where the result is stored. It can be a number, cost, percentage, text, single select or boolean field of the target type (see [What a Calculation Can Target](#what-a-calculation-can-target)) |
| **Formula** | The expression to evaluate (see syntax below) |
| **Execution Order** | Order of execution when multiple calculations exist for the same type (lower runs first) |
| **Active** | Enable or disable the calculation |
| **Only fill when empty** | Write the result only while the target field has no value, and never change it afterwards. See [Fill Only When Empty](#fill-only-when-empty) |
| **Treat blank numbers as zero** | An empty numeric field evaluates as `0` instead of failing (see [Handling Empty Values](#handling-empty-values)) |
| **Recalculate every night** | Re-runs the calculation once a day on every active card of the type, for a formula that reads the date (see [Working with Dates](#working-with-dates)) |

A new calculation is saved inactive. Switch it on with the **Active** toggle in the list.
Until then it computes nothing: its target field stays editable, saving a card does not run
it, and **Recalculate** is unavailable on its row.

### What a Calculation Can Target

The **Target Field** list offers the fields of the selected card type whose type is one of:

| Field type | What the formula should return |
|------------|--------------------------------|
| **Number**, **Cost**, **Percentage** | A number |
| **Text** | A text |
| **Single Select** | The key of one of the field's options |
| **Boolean** | `True` or `False` |

Everything else is left out of the list and cannot be calculated:

* **Multi-line text**, **date**, **URL** and **multiple select** fields;
* **tags**. A tag group is not a field of a card type, so a calculation can neither set a
  card's tags nor read them. To derive a label from other values, add a single select field
  to the card type and target that.

## Formula Syntax

Formulas use a safe, sandboxed expression language. You can reference the current card's fields, related and child cards, the parent card, and lifecycle dates.

!!! warning "Use the field key, not the field label"
    Fields are referenced by their **key**, which is usually camelCase (`costTotalAnnual`),
    not by the label shown on the card (`Total Annual Cost`). A name that does not exist
    resolves to `None`, and arithmetic on `None` fails with a generic **Evaluation error**.

    You can look the key up in **Admin > Metamodel >** *(card type)* by opening the field
    and reading its **Key**. Easier: in the formula editor, the chips underneath the formula
    box list `data.<key>` for every field of the selected type, and typing `data.` opens
    autocomplete.

### Context Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `data.<fieldKey>` | Any custom field of the current card, by key | `data.costTotalAnnual` |
| `data.name`, `data.description`, `data.status`, `data.subtype`, `data.approval_status`, `data.reference` | Built-in card properties | `data.subtype` |
| `data.lifecycle.<phase>` | Lifecycle dates, where phase is one of `plan`, `phaseIn`, `active`, `phaseOut`, `endOfLife` | `data.lifecycle.endOfLife` |
| `relations.<relationTypeKey>` | Array of cards linked by that relation type, in either direction | `relations.relAppToITC` |
| `relation_count.<relationTypeKey>` | Number of cards linked by that relation type | `relation_count.relAppToITC` |
| `children` | Array of direct child cards (hierarchical types) | `SUM(PLUCK(children, "attributes.costTotalAnnual"))` |
| `children_count` | Number of direct children | `children_count` |
| `parent` | The parent card (object with `id`, `name`, `type`, `subtype`, `attributes`, `lifecycle`), or `None` for a root card | `IF(parent, parent.attributes.businessCriticality, data.businessCriticality)` |
| `parent.lifecycle.<phase>` | A lifecycle date of the parent card, with the same phases as `data.lifecycle` | `IF(parent, parent.lifecycle.endOfLife, None)` |
| `hierarchy_level` | Depth of the current card in its parent-child hierarchy (`1` = root, not capped). `1` for non-hierarchical card types | `hierarchy_level * 10` |

The relation type key is the key from **Admin > Metamodel > Relations**, for example
`relAppToITC` or `relInitiativeToApp`. Direction does not matter: a card finds a relation
type under the same key whether it sits at the source or the target end of it. Archived
cards are excluded from `relations`, `relation_count` and `children`.

### Reading Fields off a Related Card

Each entry in `relations.<relationTypeKey>` and in `children` is a wrapper object, not the
related card's fields directly:

```json
{
  "id": "8f1c…",
  "name": "NexaCore ERP",
  "type": "Application",
  "attributes":     { "costTotalAnnual": 45000, "businessCriticality": "missionCritical" },
  "lifecycle":      { "active": "2021-03-01", "endOfLife": "2029-12-31" },
  "rel_attributes": { "costTotalAnnual": 12000 },
  "rel_lifecycle":  { "active": "2024-01-01" }
}
```

* `attributes` holds the related card's own field values.
* `lifecycle` holds the related card's lifecycle dates, under the same phase keys as
  `data.lifecycle` (`plan`, `phaseIn`, `active`, `phaseOut`, `endOfLife`). A card with no
  dates has an empty `lifecycle`.
* `rel_attributes` holds values stored **on the link itself**, if the relation type defines
  an attributes schema. For example, `relAppToITC` carries its own `costTotalAnnual`, so
  you can record what one application spends on one IT component.
* `rel_lifecycle` holds the dates stored **on the link itself**, if the relation has any.
  `relations` lists only the relations in effect today, so these are the start and end of
  a current relation: one that has ended, or has not started yet, is not in the list.

An entry in `children`, and `parent`, carry `lifecycle` too, but no `rel_attributes` or
`rel_lifecycle`: a parent-child link is not a relation.

This matters for `PLUCK` and `FILTER`, which take a key path and therefore need the
`attributes.` prefix to reach a field:

```
# Sum the annual cost of the IT Components this application uses
SUM(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))

# Sum the cost recorded on each application-to-component link instead
SUM(PLUCK(relations.relAppToITC, "rel_attributes.costTotalAnnual"))

# The first end-of-life date among those IT Components
EARLIEST(PLUCK(relations.relAppToITC, "lifecycle.endOfLife"))
```

Plucking a bare key such as `"costTotalAnnual"` looks for it on the wrapper object, finds
nothing, and returns a list of `None`, which `SUM` reports as `0`. A relation formula that
stubbornly returns `0` is almost always a missing `attributes.` prefix.

### Handling Empty Values

A field with no value resolves to `None`, and `None` in an arithmetic expression raises an
error. Wrap every field that may be blank in `COALESCE`:

```
COALESCE(data.licenseCost, 0) + COALESCE(data.supportCost, 0) + COALESCE(data.infraCost, 0)
```

`SUM`, `AVG`, `MIN` and `MAX` already skip non-numeric entries, so they need no guarding.

Where a blank genuinely means zero across a whole formula, switch on **Treat blank numbers as
zero** on the calculation instead. Empty fields then evaluate as `0` in arithmetic and in
`<`, `<=`, `>`, `>=` comparisons, while `==`, `!=` and `is None` keep their normal meaning so
`COALESCE` and `IF(x is None, …)` still behave. It is off by default, and worth two thoughts
before turning it on: the result is *stored*, so a field that used to stay empty now holds a
`0` and counts towards the card's completeness score.

### Working with Dates

A date field, and each lifecycle date, reaches a formula as text in the form `YYYY-MM-DD`.
These functions work with them:

* `TODAY()` returns today's date in that same form.
* `DAYS_BETWEEN(start, end)` returns the whole days from `start` to `end`. It is negative
  when `end` is the earlier date, and `None` when either side is empty or is not a date, so
  an empty date field does not fail the formula.
* `YEAR(date)`, `MONTH(date)` and `DAY(date)` return one part of a date as a number: the
  year, the month (1 to 12) and the day of the month (1 to 31). Each returns `None` for an
  empty value or one that is not a date.
* `EARLIEST(list)` and `LATEST(list)` return the earliest and the latest date in a list,
  such as the one `PLUCK` builds from related cards. Empty entries are skipped, and the
  result is `None` when the list holds no date. `MIN` and `MAX` read numbers only, so they
  cannot do this.

**Days left until a date field:**
```
DAYS_BETWEEN(TODAY(), data.endDate)
```

**Days since a card went active:**
```
DAYS_BETWEEN(data.lifecycle.active, TODAY())
```

**A flag instead of a number:**
```
IF(data.endDate is None, None, IF(data.endDate < TODAY(), "expired", "current"))
```

**Does a date fall in the current year?**
```
YEAR(data.endDate) == YEAR(TODAY())
```

**The quarter (1 to 4) a date falls in:**
```
IF(data.endDate is None, None, (MONTH(data.endDate) + 2) // 3)
```

**Days until the first IT Component an application uses reaches its end of life:**
```
DAYS_BETWEEN(TODAY(), EARLIEST(PLUCK(relations.relAppToITC, "lifecycle.endOfLife")))
```

**Days until the first of those relations itself ends:**
```
DAYS_BETWEEN(TODAY(), EARLIEST(PLUCK(relations.relAppToITC, "rel_lifecycle.endOfLife")))
```

Lifecycle dates work the same way everywhere they appear: `data.lifecycle.<phase>` on the
card itself, `parent.lifecycle.<phase>` on its parent, and `"lifecycle.<phase>"` as a key
path over related cards or children (see
[Reading Fields off a Related Card](#reading-fields-off-a-related-card)). The formula editor
lists the five `data.lifecycle` dates under **Available Fields** and suggests them after
`data.lifecycle.`.

Dates in this form compare correctly with `<`, `<=`, `>`, `>=` and `==`, as in the last
example. Use `DAYS_BETWEEN` for a difference: subtracting one date from another is an error.

!!! warning "A formula that uses TODAY() needs Recalculate every night"
    A calculated value is stored, and by default it is only recomputed when the card is
    saved (see [When Calculations Run](#when-calculations-run)). A countdown would therefore
    stay at the number of the day each card was last saved. Switch on **Recalculate every
    night** on the calculation to keep it current. The list shows a warning on a calculation
    that uses `TODAY()` without it.

"Today" is the server's day in UTC, the same for every user: around midnight it can differ
from the date on your own clock.

### PML Data on Initiative Cards { #ppm-data-on-initiative-cards }

For calculations that belong to individual budget, cost or invoice rows, use [PML financial field settings](settings.md#pml-budget-costs). This page covers calculations on the cards themselves.

The `ppm` root exposes the PML module's data to formulas: the budget and cost lines, split by
capex and opex and broken down by fiscal year — detail the rolled-up `data.costBudget` /
`data.costActual` attributes on the card cannot give you — and the initiative's delivery
figures: its overall completion, its work packages, tasks and risks, and the latest status
report.

| Variable | Description |
|----------|-------------|
| `ppm.capexBudget`, `ppm.opexBudget`, `ppm.totalBudget` | Planned budget, from the PML budget lines |
| `ppm.capexPlanned`, `ppm.opexPlanned`, `ppm.totalPlanned` | Planned amounts on the PML cost lines |
| `ppm.capexActual`, `ppm.opexActual`, `ppm.totalActual` | Actuals on the PML cost lines |
| `ppm.byYear` | The same nine measures per fiscal year, as a list of `{year, capexBudget, …}` |
| `ppm.currentFiscalYear` | The fiscal year today falls in |
| `ppm.unscheduledPlanned`, `ppm.unscheduledActual` | Cost lines with no date, which count towards the totals but belong to no year |
| `ppm.unscheduledCapexActual` | The CapEx actuals of those undated cost lines |
| `ppm.unscheduledOpexActual` | The OpEx actuals of those undated cost lines |
| `ppm.completion` | Overall completion in % — the mean of the top-level work packages, exactly the number the initiative's Overview tab shows |
| `ppm.wbsCount`, `ppm.milestoneCount` | Number of work packages and of milestones |
| `ppm.taskCount`, `ppm.tasksTodo`, `ppm.tasksInProgress`, `ppm.tasksDone`, `ppm.tasksBlocked` | Task counts, in total and by status |
| `ppm.tasksOverdue` | Tasks past their due date that are not done |
| `ppm.riskCount`, `ppm.risksOpen`, `ppm.riskScoreMax` | PML risks: all, still open, and the highest risk score |
| `ppm.reportCount`, `ppm.reportDate` | How many status reports exist, and the date of the latest one (`None` until there is one) |
| `ppm.scheduleHealth`, `ppm.costHealth`, `ppm.scopeHealth` | The latest status report's health flags: `onTrack`, `atRisk` or `offTrack` (`None` until there is one) |

`byYear` is a list rather than a year-keyed object so the ordinary `FILTER` and `PLUCK`
functions work on it:

```
# Total capex budget across all years
ppm.capexBudget

# Just this fiscal year's capex budget
SUM(PLUCK(FILTER(ppm.byYear, "year", ppm.currentFiscalYear), "capexBudget"))

# Capex budget of every Initiative linked to this card
SUM(PLUCK(relations.relInitiativeToApp, "ppm.capexBudget"))

# Overall progress, and a delivery flag from the latest status report
ppm.completion
IF(ppm.tasksOverdue > 0, "At risk", COALESCE(ppm.scheduleHealth, "No report"))
```

A few rules worth knowing:

* **Fiscal years are named after the calendar year they end in.** With the Fiscal Year Start
  set to October, 15 Oct 2025 falls in FY2026 and 30 Sep 2025 in FY2025. With the default
  January start a fiscal year is simply the calendar year.
* **Budget lines and cost lines get their year from different places.** A budget line carries
  the fiscal year you typed into it; a cost line's year is derived from its date. If your
  organisation labels budget lines by the year the period *starts*, the two will disagree.
* `total*` is the sum of every line, not `capex + opex`. A line whose category is neither
  (from an import, say) still counts towards the total.
* A card that is not an Initiative reads every `ppm` measure as `0` with an empty `byYear`, so
  a formula on the wrong card type returns zero rather than failing. The latest-report fields
  read `None` rather than `0` — "no report yet" and "on track" are different facts — so guard
  them with `COALESCE`.

Editing a PML budget or cost line, a work package, a task, a risk or a status report re-runs
the initiative's calculations, so anything derived from this data updates straight away and
the change appears on the card's History tab. Cards that read *another* card's PML data
through a relation are not refreshed — see [When Calculations Run](#when-calculations-run).

#### Show initiative progress on a card or a portal

An initiative's progress lives on its Overview tab; cards and published portals only ever show
attributes. To put the same number on the card and in a [web portal](web-portals.md):

1. In **Admin → Metamodel**, add a field of type **Percentage** to the Initiative type — say
   `progress`, labelled *Progress*. It renders as a progress bar.
2. In **Admin → Calculations**, add a calculation on Initiative with the formula
   `ppm.completion`, target that field, and activate it.
3. In the portal's properties, tick the field for the card list and the detail view.

From then on marking a task done, editing a work package's completion, or deleting one moves
the bar wherever the card is shown.

#### Rolling PML figures up the Initiative hierarchy { #rolling-ppm-figures-up-the-initiative-hierarchy }

The PML portfolio board shows a parent without budget or cost lines of its own the total of the
initiatives beneath it, but that figure lives on the board only. To show on a program — in the
Inventory, reports and portals — the budget of everything beneath it, use one calculation that
reads its children's result:

1. In **Admin → Metamodel**, add a field of type **Cost** to the Initiative type — say
   `rolledUpBudget`, labelled *Rolled-up budget*.
2. In **Admin → Calculations**, add a calculation on Initiative with the formula
   `ppm.totalBudget + SUM(PLUCK(children, "attributes.rolledUpBudget"))`, target that field, and activate it.
3. Run it once from the list to fill in the initiatives that already exist.

The same formula serves every level: a project adds its own budget to nothing, a program adds
its own to its projects' totals, and so on upwards. Because each level reads what its children
hold, the order matters, and Turbo EA takes care of it: a manual run processes the hierarchy
deepest first, and a change to a budget line, cost line, work package, task, risk or status
report re-runs the initiative's ancestors, nearest parent first. Swap `ppm.totalBudget` for
`ppm.totalActual`, `ppm.capexBudget` or any other `ppm` measure to roll up another figure — one
field per figure.

### Built-in Functions

| Function | Description | Example |
|----------|-------------|---------|
| `IF(condition, true_val, false_val)` | Conditional logic. Only the taken branch is evaluated | `IF(data.businessCriticality == "missionCritical", 100, 25)` |
| `SUM(array)` | Sum of numeric values | `SUM(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))` |
| `AVG(array)` | Average of numeric values | `AVG(PLUCK(children, "attributes.numberOfUsers"))` |
| `MIN(array)` | Minimum value | `MIN(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))` |
| `MAX(array)` | Maximum value | `MAX(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))` |
| `COUNT(array)` | Number of items | `COUNT(relations.relAppToInterface)` |
| `ROUND(value, decimals)` | Round a number | `ROUND(data.costTotalAnnual / 12, 2)` |
| `ABS(value)` | Absolute value | `ABS(data.budgetVariance)` |
| `LN(value)` | Natural logarithm. Returns `None` for zero, negative and non-numeric input | `LN(data.numberOfUsers)` |
| `COALESCE(a, b, ...)` | First non-null value | `COALESCE(data.customScore, 0)` |
| `LOWER(text)` | Lowercase text | `LOWER(data.productName)` |
| `UPPER(text)` | Uppercase text | `UPPER(data.subtype)` |
| `CONCAT(a, b, ...)` | Join strings | `CONCAT(data.name, " (", data.subtype, ")")` |
| `CONTAINS(text, search)` | Check if text contains substring | `CONTAINS(data.description, "legacy")` |
| `PLUCK(array, key)` | Extract a key path from each item | `PLUCK(relations.relAppToITC, "attributes.costTotalAnnual")` |
| `FILTER(array, key, value)` | Keep items whose key path equals a value | `FILTER(relations.relOrgToApp, "attributes.hostingType", "onPremise")` |
| `MAP_SCORE(value, mapping)` | Map categorical values to scores | `MAP_SCORE(data.businessCriticality, {"missionCritical": 3, "businessCritical": 2})` |
| `TODAY()` | Today's date in UTC, as an ISO string `YYYY-MM-DD`, the form a date field is stored in. Compares correctly with date fields | `data.endDate < TODAY()` |
| `DAYS_BETWEEN(start, end)` | Whole days from `start` to `end`. Returns `None` when either is empty or not a date | `DAYS_BETWEEN(TODAY(), data.endDate)` |
| `YEAR(value)` | The year of an ISO date text (for example `"2024-09-10"`, or a date-time text) as a number. Returns nothing (`None`) for an empty or unparseable value, and for a value that is not text | `YEAR(data.startDate)` |
| `MONTH(date)` | Month of a date, 1 to 12. Returns `None` when it is empty or not a date | `(MONTH(data.endDate) + 2) // 3` |
| `DAY(date)` | Day of the month of a date, 1 to 31. Returns `None` when it is empty or not a date | `DAY(data.lifecycle.active)` |
| `EARLIEST(array)` | Earliest date in a list, as `YYYY-MM-DD`. Empty entries are skipped; `None` when there is no date | `EARLIEST(PLUCK(relations.relAppToITC, "lifecycle.endOfLife"))` |
| `LATEST(array)` | Latest date in a list, as `YYYY-MM-DD`. Empty entries are skipped; `None` when there is no date | `LATEST(PLUCK(children, "lifecycle.active"))` |

The safe Python builtins `len`, `str`, `int`, `float`, `bool`, `abs`, `round`, `min`, `max`
and `sum` are available too, as are the usual operators and comparisons.

### What a Formula May Contain { #what-a-formula-may-contain }

A formula is refused when it cannot be read, or when it uses one of five forms that are not
allowed:

| Not allowed | Example | Write instead |
|---|---|---|
| `relations` or `relation_count` without a relation type | `len(relations)`, `relations.get("relAppToITC")` | `relations.relAppToITC`, `relation_count.relAppToITC` |
| A method call on a value | `data.name.lower()` | `LOWER(data.name)` |
| A comprehension or generator expression | `[e.name for e in relations.relAppToITC]` | `PLUCK(relations.relAppToITC, "name")` |
| A `key` argument that is not text in quotes | `max(relations.relAppToITC, key=len)` | `MAX(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))` |
| A line that is not one expression or a `name = expression` assignment | `import os`, `x += 1`, `if data.x: 1`, `a; b` | One expression per line: `x = data.a` then `x + 1` |

Only the [built-in functions](#built-in-functions) can be called, and only by their name.
Naming the relation type is what lets Turbo EA load only the relations a formula reads.

A relation type whose key is also the name of a dictionary method (`items`, `keys`, `values`,
`copy`, `get`...) is read with brackets: `relations["items"]`.

A formula with a syntax error or with one of these forms is treated the same everywhere:

* **When you save or activate** a calculation, it is refused and the message says what to
  change. Nothing is stored. You can still rename or retarget a calculation without touching
  its formula.
* **A calculation that was already active** with such a formula is switched off the next time
  Turbo EA starts. The reason is shown on the calculation and recorded in the Security & admin
  log. Correct the formula, then activate it again.
* **A workspace import or an extension content pack** that carries such a calculation as active
  installs it switched off and lists it among the errors of the Calculations section, in the
  preview and after the import.

### Example Formulas { #example-formulas }

**Sum of several cost fields on the same card:**
```
COALESCE(data.licenseCost, 0) + COALESCE(data.supportCost, 0) + COALESCE(data.infraCost, 0)
```

**Total annual cost of the IT Components an application uses:**
```
SUM(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))
```

**Risk score based on criticality:**
```
IF(data.businessCriticality == "missionCritical", 100, IF(data.businessCriticality == "businessCritical", 75, 25))
```

**Count of related interfaces:**
```
relation_count.relAppToInterface
```

**Count of on-premise applications in an organization:**
```
COUNT(FILTER(relations.relOrgToApp, "attributes.hostingType", "onPremise"))
```

**Roll a cost up from child cards:**
```
SUM(PLUCK(children, "attributes.costTotalAnnual"))
```

**TIME Model placement (Tolerate / Invest / Migrate / Eliminate)**, the same example you'll see in the **Formula Reference** panel inside **Admin → Metamodel → Calculations** when creating a new calculation. Target type = `Application`, target field = `timeModel`. It reads the built-in **Functional Suitability** and **Technical Suitability** fields, so it works on a stock install without adding any field:
```
# ── TIME Model (Tolerate / Invest / Migrate / Eliminate) ──
# Target: Application → TIME Model. Uses the built-in fields
# functionalSuitability and technicalSuitability.
#
# Each rating maps to a 1-4 score (4 = best); threshold 2.5:
#   Invest    = high functional + high technical
#   Migrate   = high functional + low technical
#   Tolerate  = low functional  + high technical
#   Eliminate = low functional  + low technical
#
ff = MAP_SCORE(data.functionalSuitability, {"perfect": 4, "appropriate": 3, "insufficient": 2, "unreasonable": 1})
tf = MAP_SCORE(data.technicalSuitability, {"fullyAppropriate": 4, "adequate": 3, "unreasonable": 2, "inappropriate": 1})
IF(ff is None or tf is None, None, IF(ff >= 2.5, IF(tf >= 2.5, "invest", "migrate"), IF(tf >= 2.5, "tolerate", "eliminate")))
```

As the example shows, a formula can span several lines. A line of the form `name = expression`
stores an intermediate value that later lines can reuse, and the value of the last line is
what gets written to the target field.

This is also the worked example referenced by the [EA Beginner's Guide](../beginners-guide/customise-the-metamodel.md#option-derive-a-field-automatically-with-a-calculation).

**Comments** are supported using `#`:
```
# Calculate weighted risk score
IF(data.businessCriticality == "missionCritical", data.riskScore * 2, data.riskScore)
```

## Fill Only When Empty { #fill-only-when-empty }

Switch on **Only fill when empty**, below *Treat blank numbers as zero*, to turn a calculation into a
**fill rule**. A fill rule writes its result only while the target field has no value: the field
is absent, empty text or an empty list. Once the field holds a value, the rule never changes it
again, even if the formula would now give a different answer. Use it for values that should be
set once and then left to people, such as a default priority, or a status derived from a date.

![Only fill when empty in the calculation editor](../assets/img/en/113_admin_calculation_fill_when_empty.png)

The list shows a small **Fills empty** chip on each fill rule.

* **The field stays editable.** A field targeted only by fill rules is not locked and carries
  no "calculated" badge on the card page, so people can set or change it by hand. If an ordinary
  calculation also targets the same field, the field stays locked, because the ordinary
  calculation owns it.
* **When it runs.** A fill rule runs:
    * when a card of its type is **created**, one by one or in bulk (for example the rows that an
      Excel import adds), and when a card is **saved**, including saves made through surveys,
      extensions and catalogue imports;
    * when an admin presses **Run** on the calculation. The run report shows how many cards were
      filled;
    * every night at **00:15 UTC**, for every active fill rule, on the cards whose target field
      is still empty.
* **When it does not run.** Relation changes, PPM, TurboLens and bulk-edit writes do not run fill
  rules, and neither does a workspace import, so an imported workspace stays faithful to its
  source. The nightly pass catches those cards up.
* **Empty and invalid results are skipped.** If the formula gives an empty result, nothing is
  written. For a single-select or multiple-select field, a result that is not an option of that
  field is not written either. Neither case is an error, so the calculation does not turn red.
* **Approvals and notifications are not affected.** A fill never moves an approved card to
  *broken* and never notifies stakeholders.
* **History.** Every fill appears in the card's History. The fills of one nightly run form one
  audit batch, which can be rolled back.
* **Test.** On a saved fill rule, **Test** says whether it would write: the value it would write,
  or the reason it would not: the field is already set, the result is not a valid option, the
  result is empty, or the formula has an error. Nothing is written by Test.

For example, on an Initiative type whose Start Date and Actual Start are date fields, these two
fill rules give a status and a fiscal year once, for cards that have neither:

```
# Target: status
IF(data.actualStart is None, "notYetStarted", IF(data.actualStart > TODAY(), "notYetStarted", "onTrack"))

# Target: fiscalYear
IF(YEAR(data.startDate) is None, None, CONCAT("fy", YEAR(data.startDate) % 100))
```

A Start Date whose year has no matching option, for example 2005 giving `fy5`, is not written,
and the field stays empty.

## Validating and Testing

The formula editor offers two different checks, and they behave differently:

* **Validate** runs the formula against a synthetic card. Every numeric field is seeded with
  a dummy value of `1`, and the card has **no relations, no children and no parent data of
  its own**. It confirms that the syntax parses and that the names you used exist, but a
  formula that aggregates over `relations` or `children` will always preview as `0` or empty
  here. That is expected and not a sign of a broken formula.
* **Test**, available on a saved calculation, runs against a real card that you pick. This
  is the one to use for anything involving relations, children or the parent. Nothing is
  written to the card, the result is only shown to you.

Three more checks run without you asking:

* **A formula that cannot run is refused when you save and when you activate.** A missing
  bracket or an unfinished expression is caught before it reaches a card, and so are the five
  forms listed under [What a formula may contain](#what-a-formula-may-contain). For a syntax
  error the message says which statement of the formula is wrong, counting from 1 and skipping
  blank lines and comments. A formula that is written correctly is saved even when Validate
  cannot preview it.
* **A field key that does not exist is refused when you save.** The error names the key and
  suggests the nearest real one, so `data.LicenseCost` is caught before it reaches a card
  rather than failing on every one of them. Only the formula and target type are checked, and
  only when you change them, so an older calculation can still be renamed or reordered.
* **A `PLUCK` or `FILTER` key that cannot match produces a warning.** Reading a related card's
  field without the `attributes.` prefix raises no error at all — it quietly returns `0`
  forever — so a warning is the only way to find out. Warnings never block saving; they appear
  under the formula and as a chip in the calculations list.

## Reading the Results of a Manual Run

A manual run evaluates active calculations on the cards available to you. An inactive
calculation has no **Recalculate** action. If there are no active cards in scope, the
result tells you that no cards were available. If no formula ran, check whether any
rules are active and whether their target fields still need filling. A rule that only
fills empty fields can skip every card when all those fields already have values.

Only cards changed by a formula need a new Data Quality score. Select **View details**
on the result banner to see the breakdown.

* **One block per calculation**, with the number of cards that computed cleanly and the number
  that failed. Every active calculation on the type runs together, so this is what tells you
  which one is at fault.
* **One row per distinct error**, with the number of cards it was raised on. A formula that is
  wrong is wrong the same way everywhere, so twenty-one failures are usually one fix, not
  twenty-one.
* **The cards themselves**, listed under each error and linked, so you can open one and look at
  the data that broke it. At most ten are listed per error; when more were hit, the rest are
  shown as a count.

**Copy report** puts the whole breakdown on the clipboard as plain text.

The status chip in the calculations list reflects the same run: red when any card failed, green
only when every one of them computed.

## When Calculations Run

Calculations for a card are re-evaluated when:

* the card is created;
* the card is saved, when one of its calculations reads the card's own fields (`data`), is a
  [fill rule](#fill-only-when-empty), or reads nothing from the card (`TODAY()` alone);
* a relation touching the card is created, updated or deleted, when one of the card's
  calculations reads that relation type (`relations.<type>`, `relation_count.<type>`). Each end
  of the relation is checked on its own;
* the card is re-parented, when one of its calculations reads `parent`, `hierarchy_level`,
  `children` or the card's own fields. The same check is made for every card below it whose
  level moved;
* a value is written by hand into a calculated field (from the API, an import or an
  extension): the calculation runs at once and puts its result back;
* you run the calculation manually from the list, which evaluates it for every card of the
  target type and saves the results;
* every night at 00:15 UTC, on each card that still has an empty target of an active
  [fill rule](#fill-only-when-empty); see [When Calculations Run](#nightly-pass) for
  what that pass does.

* a PML budget line, cost line, work package, task, risk or status report on the card
  changes, for an Initiative.
* the change above happens on an Initiative lower in the hierarchy: every Initiative above
  it is re-run as well, nearest parent first, so a [roll-up](#rolling-ppm-figures-up-the-initiative-hierarchy) follows the change;
* the night passes, for a calculation with **Recalculate every night** switched on (see
  [Recalculating Every Night](#recalculating-every-night)).

When a change does run the calculations of a card, all of them run, not only the ones that read
what changed. When it does not, the save or the relation change is otherwise the same: the
data-quality score and the cost totals are still updated.

!!! warning "After you activate or edit a calculation, press Recalculate"
    Activating or editing a calculation runs nothing by itself. A calculation that reads only
    relations, the parent or the children is no longer computed by the next save of a card, so
    its field stays empty or old until you press **Recalculate** for the type.

A manual run evaluates the cards of a hierarchical type deepest first, children before
their parent, so a formula that reads its children's calculated values settles in one run.
A nightly run does the same.

They are **not** re-evaluated when a different card that this formula reads from is edited.
If you change a cost on an IT Component, an application that aggregates it will not move
until a change on that application runs its calculations (see the list above) or you run
the calculation for the type. The same applies to a card reading a *related* Initiative's `ppm` data. For
aggregates over data other people maintain, run the calculation periodically or after a bulk
import, or switch on **Recalculate every night** for it.

A formula that uses `TODAY()` refreshes when the card is saved or the calculation is run. The
nightly pass is the one exception, and it reaches only some cards. For every card that still has
at least one empty fill target, the nightly pass runs all of that card's calculations, ordinary
ones included, and recomputes its derived costs and data-quality score. The card's History shows an
entry only when a fill rule actually writes a value. So an ordinary `TODAY()` formula also refreshes overnight,
but only on those cards. On every other card it stays as it was until one of those events
happens.
{: #nightly-pass }

!!! note
    The same applies to `parent`-derived and `hierarchy_level`-derived values: they refresh
    on re-parenting and on a manual run, not on every edit of the parent card. Always guard
    a `parent` reference with `IF(parent, …)` so root cards, where `parent` is `None`, do
    not error.

### Recalculating Every Night

**Recalculate every night** is a switch on each calculation, off by default. When it is on,
the calculation is re-run once a day, shortly after midnight UTC, on every active card of
its target type. It exists for formulas that read the date, such as a
[countdown to an end date](#working-with-dates), whose result changes although nobody saves
anything.

* **Only the calculations with the switch on are re-run.** Every other calculation of the
  same type keeps the value from its last run. A calculation that reads a nightly
  calculation's result therefore needs the switch too, with a higher
  [execution order](#execution-order).
* **The run is not an edit.** A card's *Modified* date does not move and nothing is added to
  its history. Its data quality score is refreshed, since a calculated field counts towards
  it.
* **Switching it on does not run it.** The values appear with the next nightly run. To have
  them at once, use **Recalculate** in the list.
* **Last Run** in the list shows when the calculation last ran, nightly runs included.

The run covers every card of the type each night, so keep the switch for the calculations
that need it.

## Execution Order

When multiple calculations target the same card type, they run in the order specified by their **execution order** value. This is important when one calculation depends on the result of another: set the dependency to run first (lower number).

Turbo EA rejects a set of calculations that would form a cycle, for example a field A computed from field B while B is computed from A.
