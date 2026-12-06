# Calculations load only what their formulas read — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** approved by the owner on 2026-12-06, after the review by a fresh `spec-plan-reviewer` (see *Review*).

**Goal:** The calculation engine loads only the relations, related cards, children, parent and level its formulas name, in one read for the related cards; formulas may only name relation types explicitly and call the closed function list; the engine is called only when the change concerns a calculation of the card.

**Architecture:** One new pure module, `calculation_needs.py`, parses a formula the way the evaluator does and answers two questions: what it reads (`FormulaNeeds`) and which forbidden forms it uses (`forbidden_forms`). `build_shared_context` takes the needs and skips what is not named. The calculations API, a startup pass and the workspace import refuse a formula with a syntax error or a forbidden form in the same way (`formula_error`); the calculation run refuses the forbidden forms. The trigger points ask one function, `change_concerns_calculations`, before calling the engine.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy async, simpleeval 1.0.8, pytest (`./scripts/test.sh`).

**Spec:** `docs/superpowers/specs/2026-12-05-calculation-context-loading-design.md` (approved 2026-12-06). Read it with this plan.

## Three pull requests, in this order

Each part is one PR against `main` of the fork, built, reviewed, merged and measured before the next starts (owner: one change at a time, so a problem is attributable).

| Part | PR | Branch | Version |
|---|---|---|---|
| A | Load only what is named, one read for the related cards; a formula with a syntax error is not saved or activated (task A4, owner 2026-12-06) | `feat/formula-engine-analysis` (this branch; ships the spec and this plan too) | minor |
| B | `relations` without a type and the closed call list; one treatment for syntax errors and forbidden forms (owner 2026-12-06) | `feat/calculation-formula-rules`, from `main` after A is merged | minor |
| C | Fewer triggers | `feat/calculation-fewer-triggers`, from `main` after B is merged | minor |

## Global Constraints

- No formula that stays allowed gets a different result than on `main` (spec, *Anti-goals*).
- A relation not in effect today and a related card that is not ACTIVE never enter the context; `build_shared_context` keeps `lifecycle_in_effect_sql` (`.claude/rules/relations.md`).
- PPM custom fields are untouched: nothing is refused inside `_evaluate_formula` (owner, 2026-12-06).
- When the engine is called it runs every calculation it runs today; the trigger check is by kind of change, never by which field a formula reads (owner, 2026-12-06). The one field check is "a calculation's target field was written".
- The trigger check sits at the trigger points, outside `run_calculations_for_card` (owner, 2026-12-06).
- English only in code, messages, `docs/admin/calculations.md` and `CHANGELOG.md`; the nine locales through `/translate`.
- `SDK_VERSION` and `UI_SDK_VERSION` are frozen: do not touch them.
- Backend work is done by the `backend-dev` agent; agents never commit, push or touch GitHub; the session owns git. Before every commit: `cd backend && ruff format . && ruff check .`. Before the push: `python -m mypy app/` from `backend/`.
- Tests: only the files named in each task, one run at a time, `./scripts/test.sh tests/<path>` from the repo root (no `backend/` prefix). Never the whole suite, never mutation testing locally.
- Before each PR: the chain of `CLAUDE.md` (*Before opening a PR*): `/translate` (B and C only), `docs-keeper` (B and C only), tests, `code-simplifier`, `code-reviewer`, `security-reviewer`, rules follow the code (each rule file only after the owner's yes), learnings on the owner's yes, version and changelog, PR from the template. No route, table or permission changes in any part, so no OpenAPI regeneration and no VAPT run is owed.
- Mutation floors per module (`scripts/mutation/floors.toml`), checked by CI on the changed lines: `calculation_engine.py` 98, `card_write_service.py` 97, `workspace_io/applier.py` 97, `survey_apply.py` 87. Every branch a task adds needs a test that fails when the branch is mutated away (both sides of each `if`).
- Before a task, read the rule files of its area: every task `.claude/rules/calculations.md` and `testing-ci.md`; A2 also `relations.md`; B4 `db-sessions-events-audit.md`; B5 `workspace-transfer.md` and `extensions-backend.md`; C2 `card-read-scope.md`, `db-sessions-events-audit.md`, `extensions-sdk-bridges.md`; C3 `relations.md`, `data-modeller.md`.
- Stop and tell the owner when a review finds a problem of design, or a task grows beyond what is written here (`feedback-fermarsi-e-avvisare`).

## Review Focus

Inputs the spec implies and that are most likely to bite; each has its test in the task named.

1. A card with more related cards than one `IN` list can carry (asyncpg: 32,767 parameters): the related cards are read in chunks of 10,000 ids and every entry is still there. Test in A2.
2. A related card reached through two relations, and a relation whose two ends are the same card: one entry per relation, in the order of today. Test in A2.
3. A formula variable named like a root (`parent = 1`): only an extra read, same result. Test in A1.
4. The startup pass run twice: the second run switches nothing off and writes no second log entry. Test in B4.
5. One bulk relation write that touches a card with several relation types, only one of which a calculation reads: the engine is called once for that card, and not at all for a card none of whose calculations reads the types written. Test in C3.

---

## Part A — load only what is named

### Task A1: what a formula reads

**Files:**
- Create: `backend/app/services/calculation_needs.py`
- Test: `backend/tests/services/test_calculation_needs.py`

**Interfaces:**
- Consumes: `calculation_lint.split_formula_lines(formula) -> list[tuple[str | None, str]]`.
- Produces:

```python
@dataclass(frozen=True)
class FormulaNeeds:
    relation_types: frozenset[str] = frozenset()
    all_relation_types: bool = False   # `relations` / `relation_count` used without a literal type
    data: bool = False
    children: bool = False             # `children` or `children_count`
    parent: bool = False
    hierarchy_level: bool = False
    ppm: bool = False                  # the name node `ppm` (needs_ppm stays the loader's test)

    @property
    def reads_nothing(self) -> bool: ...   # no root at all: a constant, TODAY()

def formula_needs(formula: str) -> FormulaNeeds      # lru_cache(maxsize=256), pure
def combined_needs(formulas: Iterable[str]) -> FormulaNeeds   # union; all_relation_types if any
```

Parsing rule (spec, *Step 5*): for each `(target, expression)` of `split_formula_lines`, `ast.parse(expression.strip())` (statement mode, as simpleeval does), and walk **every** node of the module. A line that does not parse contributes nothing. A `Name` node `relations` or `relation_count` counts as a relation type only when it is the value of an `Attribute` whose `attr` is not an attribute of `dict` (`hasattr(dict, attr)` is false), or of a `Subscript` whose slice is a string `Constant`; any other occurrence of those two names sets `all_relation_types`. The other roots are found as `Name` nodes.

- [ ] **Step 1: Write the failing tests** in `test_calculation_needs.py` (no database):

```python
import pytest
from app.services.calculation_needs import FormulaNeeds, combined_needs, formula_needs

@pytest.mark.parametrize("formula,types", [
    ("COUNT(relations.relA)", {"relA"}),
    ('relations["relA"]', {"relA"}),
    ("relation_count.relA + relation_count['relB']", {"relA", "relB"}),
    ("x = relations.relA\nPLUCK(x, 'name')", {"relA"}),
    ("relations.relA; 1", {"relA"}),             # evaluated by simpleeval, missed by data_refs
    ("a = b = relations.relA", {"relA"}),
])
def test_explicit_relation_types(formula, types):
    n = formula_needs(formula)
    assert n.relation_types == frozenset(types) and not n.all_relation_types

@pytest.mark.parametrize("formula", [
    "len(relations)", "relations.values()", 'relations.get("relA")',
    "sum(relation_count.values())", "k = 'relA'\nrelations[k]", "x = relations\nx.relA",
])
def test_relations_without_a_literal_type_needs_every_type(formula):
    assert formula_needs(formula).all_relation_types

def test_other_roots():
    n = formula_needs("IF(parent, parent.attributes.x, children_count + hierarchy_level)")
    assert (n.parent, n.children, n.hierarchy_level, n.data) == (True, True, True, False)
    assert formula_needs("data.cost * 2") == FormulaNeeds(data=True)
    assert formula_needs("len(children)").children

def test_a_root_inside_a_string_reads_nothing():
    assert formula_needs('PLUCK(relations.relA, "parent.name")').parent is False

def test_reads_nothing():
    assert formula_needs('"low"').reads_nothing and formula_needs("TODAY()").reads_nothing
    assert not formula_needs("data.x").reads_nothing

def test_a_variable_named_like_a_root_only_adds_a_need():
    assert formula_needs("parent = 1\nparent + 1").parent        # extra read, never a missing one

def test_unparsable_line_contributes_nothing():
    assert formula_needs("relations.relA +") == FormulaNeeds()

def test_combined_needs_is_the_union():
    n = combined_needs(["relations.relA", "data.x", "len(relations)"])
    assert n.relation_types == {"relA"} and n.data and n.all_relation_types
    assert combined_needs([]) == FormulaNeeds()
```

- [ ] **Step 2: Run** `./scripts/test.sh tests/services/test_calculation_needs.py`. Expected: FAIL, `ModuleNotFoundError: app.services.calculation_needs`.
- [ ] **Step 3: Implement** `calculation_needs.py` with the interface and the parsing rule above. No database import.
- [ ] **Step 4: Run** the same command. Expected: all pass.
- [ ] **Step 5: Commit** (the session): `feat(calculations): work out what a formula reads`.

### Task A2: the context loads only what is needed

**Files:**
- Modify: `backend/app/services/calculation_engine.py` (`build_shared_context`, `_build_context`, `run_calculations_for_card`, `execute_calculation`, `preview_fill_for_card`)
- Test: `backend/tests/services/test_calculation_context_loading.py` (new)

**Interfaces:**
- Consumes: `formula_needs`, `combined_needs`, `FormulaNeeds` (A1).
- Produces: `build_shared_context(db, card, *, needs_ppm_data=False, fiscal_year_start=None, needs: FormulaNeeds | None = None)`. `needs=None` loads everything, exactly as today. `_build_context(db, card, *, needs_ppm_data, needs=None)`.

Behaviour (spec, *Steps 7 to 11*):
- The relation-type query stays. Wanted types = every listed type when `needs is None` or `needs.all_relation_types`, else `needs.relation_types` ∩ listed types. Every listed type still gets `[]` and `0`.
- No wanted type: no relation query and no related-card query.
- Else the relation query adds `Relation.type.in_(wanted)` beside `lifecycle_in_effect_sql(Relation)`.
- Related cards: collect the other-end ids from the rows, read them with `select(Card).where(Card.id.in_(chunk))` in chunks of `_RELATED_CHUNK = 10_000` ids, keep them by id, then walk the relation rows **in their order** and build one entry per row whose card is ACTIVE (same keys as today).
- Children, parent and `compute_hierarchy_level` run only when `needs is None` or the matching flag is set; otherwise the root keeps `[]` / `0` / `None` / `1`.
- `run_calculations_for_card` passes `needs=combined_needs(c.formula for c in calcs)` (the final list after the drops). `execute_calculation` and `preview_fill_for_card` pass `needs=formula_needs(calc.formula)`.

- [ ] **Step 1: Write the failing tests** in `test_calculation_context_loading.py`. Use the factories of `tests/conftest.py` (`create_card_type`, `create_card`, `create_relation_type`, `create_relation`) and a query counter:

```python
@contextmanager
def count_queries(db):
    """Statements sent on the test connection inside the block."""
    seen: list[str] = []
    conn = db.bind.sync_connection
    def _on(_c, _cur, statement, *_a): seen.append(statement)
    event.listen(conn, "before_cursor_execute", _on)
    try: yield seen
    finally: event.remove(conn, "before_cursor_execute", _on)
```

Tests (each builds an Application `card`, relation types `app_to_itc` and `app_to_org`, and flushes before counting):

- `test_everything_is_loaded_without_needs`: with 3 ITC and 2 Org relations, a parent and a child, `build_shared_context(db, card)` and `build_shared_context(db, card, needs=<all flags, all_relation_types>)` return equal dicts.
- `test_only_named_relation_types_are_read`: `needs=FormulaNeeds(relation_types=frozenset({"app_to_itc"}))` gives 3 entries under `app_to_itc`, `relations["app_to_org"] == []`, `relation_count["app_to_org"] == 0`, and `children == []`, `parent is None`, `hierarchy_level == 1`.
- `test_related_cards_are_read_in_one_query`: with 40 relations of one type, `len(queries) == 3` (relation types, relations, related cards) for that `needs`; with 2 relations it is also 3.
- `test_no_relation_type_named_reads_no_relation`: `needs=FormulaNeeds(data=True)` gives `len(queries) == 1` (relation types only) and no statement contains `FROM relations`.
- `test_children_parent_level_only_when_named`: three cases, one flag each; the named root equals what `needs=None` returns for it and the other two keep their inert value.
- `test_inactive_and_out_of_effect_stay_out`: a related card with `status="ARCHIVED"` and a relation with `lifecycle={"endOfLife": "2000-01-01"}` produce no entry and are not counted.
- `test_one_entry_per_relation_in_row_order`: the same ITC reached through `app_to_itc` twice (two relation types on the same pair) and a self-relation; the list of entry ids equals the list `needs=None` returns.
- `test_related_cards_in_chunks`: `monkeypatch.setattr(calculation_engine, "_RELATED_CHUNK", 2)` with 5 relations: 5 entries, and 3 related-card statements.
- `test_run_passes_the_needs_of_its_calculations`: two active calculations (`relation_count.app_to_itc`, `data.x`) on a card that also has Org relations, a parent and children: `run_calculations_for_card` issues no statement selecting cards by `parent_id`, and both results are `success`.
- `test_safety_net_loads_every_type`: `build_shared_context(db, card, needs=formula_needs("len(relations)"))` holds the 3 ITC and the 2 Org entries (not through a run: Part B makes a run refuse that formula).
- `test_related_chunk_size`: `calculation_engine._RELATED_CHUNK == 10_000`.
- `test_test_endpoint_context_uses_the_formula`: `execute_calculation` for a calculation `data.x` issues one context statement (relation types).

- [ ] **Step 2: Run** `./scripts/test.sh tests/services/test_calculation_context_loading.py`. Expected: FAIL (`needs` is an unexpected keyword).
- [ ] **Step 3: Implement** the behaviour above in `calculation_engine.py`. Update the docstring of `build_shared_context` to say what `needs` does.
- [ ] **Step 4: Run** the new file, then, one at a time, the files that cover the engine and must pass **unchanged**: `tests/services/test_calculation_engine_exact.py`, `test_calculation_engine_ppm_context.py`, `test_calculation_related_dates.py`, `test_calculation_fill_engine.py`, `test_relation_lifecycle_guard.py`, `tests/api/test_calculations.py`. Expected: all pass.
- [ ] **Step 5: Commit**: `perf(calculations): load only the relations and cards the formulas name`.

### Task A3: measure, version, PR

**Files:**
- Modify: `VERSION`, `CHANGELOG.md`
- Modify: `docs/superpowers/specs/2026-12-05-calculation-context-loading-design.md` (the "after" numbers, in *Facts*)

- [ ] **Step 1: Measure** (the session, not an agent). Recreate the temporary test of 2026-12-06 (one Application with 0 / 38 / 500 / 2000 `app_to_itc` relations, query count and median of 5 timed runs of `run_calculations_for_card`, with these six active calculations: `relation_count.app_to_itc`, `COUNT(relations.app_to_itc)`, `SUM(PLUCK(relations.app_to_itc, "attributes.cost"))`, `relation_count.app_to_org`, `data.x * 2`, `IF(data.x, "yes", "no")`). Run it first on `main` (the "before" of this exact file), then on the branch as `backend/tests/services/test_zz_measure_tmp.py`, run it with `./scripts/test.sh tests/services/test_zz_measure_tmp.py -s --serial`, **delete the file**, and check `git status` is clean of it. Expected: 5 reads or fewer at every size; the time at 2000 relations near 70 ms (2.0-2.3 s today).
- [ ] **Step 2: Report the numbers to the owner** and add them to the spec's table as a fifth column "Measured after". If the gain is not there, stop here and tell the owner before anything else.
- [ ] **Step 3: Version and changelog**: bump `VERSION` (patch) and add under its heading, `### Changed`: `Calculations: a card's calculated fields now load only the relations, related cards, children and parent their formulas read, and read all related cards at once. Saving a card with many relations is faster.`
- [ ] **Step 4: The review chain** of `CLAUDE.md` on the branch diff, then the PR from the template. Test Plan: the files of A1 and A2, the six existing files that pass unchanged, the measured numbers, mutation `Pending CI`.

### Task A4: a formula with a syntax error is not saved and not activated

Asked by the owner on 2026-12-06, after the security review of Part A: a calculation whose formula is not valid must not be saved or active. The check is syntax only, a new function, **not** today's `validate_formula`: that one evaluates the formula on dummy data (no relations, fields at 1) and would refuse a formula that is right on a real card, such as `relations.app_to_itc[0].name`.

**Files:**
- Modify: `backend/app/services/calculation_needs.py`, `backend/app/api/v1/calculations.py` (`create_calculation`, `update_calculation`, `activate_calculation`)
- Test: `backend/tests/services/test_calculation_needs.py`, `backend/tests/api/test_calculations.py`

**Interfaces:**
- Produces: `validate_syntax(formula: str) -> str | None` in `calculation_needs.py` (pure, no cache needed): `None` when every line parses, else `"Formula has a syntax error on line <n>: <parser message>"` for the first line that does not, `<n>` counted from 1 over the lines `split_formula_lines` returns. Same parse as `formula_needs` (`ast.parse(expression.strip())`, same caught exceptions; a `RecursionError` reads `"Formula has a syntax error on line <n>: the expression is nested too deeply"`).
- Changes: `formula_needs` catches every `Exception` around its parse and walk of a line (a line it cannot read contributes nothing, as today), so that the read of the needs can never fail a card save.

Behaviour, each a `HTTPException(400, <message>)` and nothing stored:
- `POST /calculations`: when `validate_syntax(body.formula)` is not `None`, before the unknown-fields check.
- `PATCH /calculations/{id}`: when the formula changed and the new one has a syntax error, before the unknown-fields check and before anything is assigned.
- `POST /calculations/{id}/activate`: when the stored formula has a syntax error, before the cycle check; the calculation stays inactive.
- A stored active calculation with a syntax error is left as it is (it fails at each run and says so in `last_error`, as today); an import is not changed here.

Put the decision in a plain function the three handlers call (route handlers are decorated, so the mutation gate does not see their bodies).

- [ ] **Step 1: Write the failing tests.** `test_calculation_needs.py`: `validate_syntax` is `None` for `"data.x * 2"`, `'IF(data.x, "a", "b")'`, `"x = data.a\nx + 1"`, `"relations.app_to_itc[0].name"`; names line 1 for `"data.x +"`, line 2 for `"x = 1\n(data.y"`, and "nested too deeply" for `"-" * 4900 + "1"`; `formula_needs` returns `FormulaNeeds()` when `ast.walk` is patched to raise `RuntimeError`. `tests/api/test_calculations.py`: create with `"data.x +"` answers 400 with a detail starting `"Formula has a syntax error on line 1"` and no calculation exists; PATCH of an existing calculation with it answers 400 and the stored formula is unchanged; a PATCH that does not send the formula still works on a calculation whose stored formula is broken; activate of a calculation stored directly with a broken formula answers 400 and it stays inactive; `relations.<an existing relation type>[0].name` is created and activated (200).
- [ ] **Step 2: Run** the two files, one at a time. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the two files again. Expected: pass, the existing tests unchanged.
- [ ] **Step 5: Manual, version, changelog** (the session): one paragraph in `docs/admin/calculations.md`, `/translate`, `docs-keeper`; `VERSION` minor instead of patch; `### Changed`: `Calculations: a formula with a syntax error can no longer be saved or activated; the message names the line.`
- [ ] **Step 6: Commit**: `feat(calculations): refuse a formula with a syntax error on save and activate`.

**As built (PR TommasoChi/turbo-ea#128), where it differs from the text above:**
- An empty formula (blank or comments only) and a line whose expression is empty are refused too: `"Formula is empty"`, `"Formula has a syntax error on line <n>: the expression is empty"`.
- On Python 3.12 `ast.parse` raises `MemoryError` for a deeply nested expression (`"-" * 100000 + "1"`, `"(" * 199 + "-" * 4500 + "1" + ")" * 199`). `formula_needs`, `validate_syntax` and `calculation_lint._parse` catch `(SyntaxError, ValueError, RecursionError, MemoryError)`; the message is "nested too deeply".
- `formula_needs`: a line that does not parse contributes nothing; a failure **after** a good parse (`_read_tree`) returns `_READS_EVERYTHING`, not nothing as the *Changes* line above says.
- The route helper is `_reject_syntax_error(formula)` in `api/v1/calculations.py`.
- A parametrized test over a very long formula needs explicit short `ids=` (Windows caps an environment variable at 32,767 characters).

---

## Part B — the two refusals

### Task B1: which forbidden forms a formula uses

**Files:**
- Modify: `backend/app/services/calculation_needs.py`
- Test: `backend/tests/services/test_calculation_needs.py`

**Interfaces:**
- Produces:

```python
RELATIONS_WITHOUT_TYPE = (
    "Name the relation type: write relations.<type> or relation_count.<type>, for example "
    "relations.relAppToITC. 'relations' without a relation type is not allowed."
)
METHOD_CALL = (
    "Only formula functions can be called, by name, for example LOWER(data.name). "
    "Method calls such as data.name.lower() are not allowed."
)
COMPREHENSION = (
    "Comprehensions and generator expressions are not allowed. "
    "Use PLUCK, FILTER, SUM and the other list functions."
)

def forbidden_forms(formula: str) -> tuple[str, ...]   # lru_cache, pure; () when the formula is allowed
def formula_error(formula: str) -> str | None          # validate_syntax(formula), else forbidden_forms(formula)[0], else None
```

`formula_error` is the one message every refusal point of Part B uses (spec, *One treatment for a formula that cannot run*): the syntax message first, so an admin fixes the parse before the form.

Rules (spec, *Step 5* and *A closed list*), on the same parse as `formula_needs`: `RELATIONS_WITHOUT_TYPE` when a line's own walk finds `relations` / `relation_count` used without a literal type (not from `formula_needs(formula).all_relation_types`, which is also true when reading a line failed after it parsed, task A4); `METHOD_CALL` for any `ast.Call` whose `func` is not an `ast.Name`; `COMPREHENSION` for any `ListComp`, `SetComp`, `DictComp` or `GeneratorExp`. Each message at most once, in that order. A call by a name that is not in `SAFE_FUNCTIONS` is left to the evaluator, which already refuses it. Each line is parsed as `formula_needs` parses it, catching `(SyntaxError, ValueError, RecursionError, MemoryError)`: a line that does not parse adds no message here (`validate_syntax` reports it), and if the walk of a parsed line fails it adds no message either (the evaluator decides). Test for that branch, as A4 did for `formula_needs`: with the walk helper patched to raise `RuntimeError`, `forbidden_forms("len(relations)") == ()`.

- [ ] **Step 1: Write the failing tests** (append to `test_calculation_needs.py`):

```python
@pytest.mark.parametrize("formula,message", [
    ("len(relations)", RELATIONS_WITHOUT_TYPE),
    ('relations.get("relA")', RELATIONS_WITHOUT_TYPE),
    ("data.name.lower()", METHOD_CALL),
    ('str.upper("a")', METHOD_CALL),
    ("[e.name for e in relations.relA]", COMPREHENSION),
    ("SUM(e.attributes.c for e in relations.relA)", COMPREHENSION),
    ("{k: 1 for k in data.tags}", COMPREHENSION),
])
def test_forbidden_forms(formula, message):
    assert message in forbidden_forms(formula)

@pytest.mark.parametrize("formula", [
    'IF(COUNT(relations.relA) > 0, "yes", "no")', 'relations["relA"][0].name',
    "PLUCK(FILTER(relations.relA, 'type', 'x'), 'attributes.cost')",
    "round(data.cost / 3, 2) if data.cost else None", "x = data.a\nmax(x, 1)", '"%5d" % data.n',
])
def test_allowed_forms(formula):
    assert forbidden_forms(formula) == ()

def test_each_message_once_and_in_order():
    assert forbidden_forms("len(relations) + len(relations)\n[x.a() for x in data.l]") == (
        RELATIONS_WITHOUT_TYPE, METHOD_CALL, COMPREHENSION)

def test_the_built_in_formula_is_allowed():
    from app.services.default_calculations import APPLICATION_OWNER_FORMULA
    assert forbidden_forms(APPLICATION_OWNER_FORMULA) == ()

def test_formula_error_is_the_syntax_message_first_then_the_forbidden_form():
    assert formula_error("data.x * 2") is None
    assert formula_error("data.name.lower()") == METHOD_CALL
    assert formula_error("len(relations)\n[x for x in data.l]") == RELATIONS_WITHOUT_TYPE
    assert formula_error("data.x +").startswith("Formula has a syntax error on line 1")
    assert formula_error("data.name.lower()\ndata.x +").startswith("Formula has a syntax error on line 2")
    assert formula_error("") == "Formula is empty"

def test_forbidden_forms_adds_nothing_for_a_line_the_parser_cannot_read():
    assert forbidden_forms("-" * 100000 + "1") == ()
    assert forbidden_forms("data.x +") == ()
```

Also add to `backend/tests/services/test_calculation_example_formulas.py` one assertion per example formula that file already evaluates: `forbidden_forms(<formula>) == ()`.

- [ ] **Step 2: Run** `./scripts/test.sh tests/services/test_calculation_needs.py`. Expected: FAIL, `ImportError: forbidden_forms`.
- [ ] **Step 3: Implement** `forbidden_forms`, `formula_error` and the three constants.
- [ ] **Step 4: Run** again. Expected: pass.
- [ ] **Step 5: Commit**: `feat(calculations): detect relations without a type and forbidden call forms`.

### Task B2: the calculations API refuses them

**Files:**
- Modify: `backend/app/api/v1/calculations.py` (`_reject_syntax_error`, called by `create_calculation`, `update_calculation`, `activate_calculation`), `backend/app/services/calculation_engine.py` (`validate_formula`)
- Test: `backend/tests/api/test_calculations.py`, `backend/tests/services/test_calculation_engine_validate.py`

**Interfaces:**
- Consumes: `forbidden_forms`, `formula_error` (B1); the three call sites of `_reject_syntax_error` (A4).

Behaviour (spec, *One treatment for a formula that cannot run*):
- `_reject_syntax_error(formula)` is renamed `_reject_formula_error(formula)` and raises `HTTPException(400, formula_error(formula))` when that is not `None`. Its three call sites stay where A4 put them: `POST /calculations` and `PATCH /calculations/{id}` with a changed formula (active calculation or not), before the unknown-fields check and before anything is assigned; `POST /calculations/{id}/activate`, before the cycle check. So a forbidden form is refused at the same three points as a syntax error.
- A `PATCH` that does not change the formula (not sent, or sent unchanged: the editor always sends it) is not checked, as in A4 (`formula_changed` in `update_calculation`).
- `validate_formula`: when `validate_syntax(formula) is None` and `forbidden_forms(formula)` is not empty, return `{"valid": False, "error": <first message>, "warnings": warnings}` before evaluating. A formula with a syntax error goes on to the evaluation and keeps the answer `/validate` gives today, so save and `/validate` agree on the order: syntax first.

- [ ] **Step 1: Write the failing tests.** In `tests/api/test_calculations.py`, for each of `len(relations)`, `data.name.lower()`, `[e.name for e in relations.relA]`: create answers 400 with the matching constant as `detail` and no calculation exists; PATCH with that formula answers 400 and the stored formula is unchanged, once on an active calculation and once on an inactive one; activate of a calculation stored directly (not through the API) with that formula answers 400 and `is_active` stays false; a PATCH of that stored calculation that changes only its name answers 200, once without `formula` in the body and once with the stored formula sent unchanged; `POST /calculations/validate` answers `valid == False` with the constant as `error`. A formula with both (`data.name.lower()\ndata.x +`): create, PATCH and activate answer the syntax message, and `/validate` answers `valid == False` with an `error` that is not `METHOD_CALL`. One success test: an allowed formula is created and activated (200). In `test_calculation_engine_validate.py`: `validate_formula("data.name.lower()", "Application", db)["error"] == METHOD_CALL`.
- [ ] **Step 2: Run** the two files, one at a time. Expected: the new tests FAIL (200 or 201 instead of 400, `valid` true).
- [ ] **Step 3: Implement** the rename and the `validate_formula` check.
- [ ] **Step 4: Run** the two files again. Expected: pass, the existing tests unchanged (A4's syntax tests included).
- [ ] **Step 5: Commit**: `feat(calculations): refuse forbidden formulas on save, activate and validate`.

### Task B3: a calculation run refuses them, PPM does not

**Files:**
- Modify: `backend/app/services/calculation_engine.py` (`apply_calculation`, `preview_fill`)
- Test: `backend/tests/services/test_calculation_engine_exact.py`, `backend/tests/services/test_ppm_fields_formula_forms.py` (new)

**Interfaces:**
- Consumes: `forbidden_forms` (B1).
- Produces: `class ForbiddenFormula(InvalidExpression)` in `calculation_engine.py`; `describe_error` already passes an `InvalidExpression` through verbatim.

Behaviour: in `apply_calculation` and `preview_fill`, before `_evaluate_formula`, when `forbidden_forms(calc.formula)` is not empty the calculation fails as a formula error with the first message (`_failed(calc, card, ForbiddenFormula(msg), context)` / the `error` outcome). `_evaluate_formula` itself is **not** changed.

- [ ] **Step 1: Write the failing tests.** `test_calculation_engine_exact.py`: an active calculation `data.name.lower()` stored directly (not through the API) on a card: `run_calculations_for_card` returns `success is False`, `error == METHOD_CALL`, the target field keeps its previous value and `calc.last_error == METHOD_CALL`; the same for a fill rule through `preview_fill` (`reason == "error"`). `test_ppm_fields_formula_forms.py`: `_evaluate_formula('"abc".upper()', base_context_roots(), decimal_numbers=True) == "ABC"` and `_evaluate_formula("[x * 2 for x in [1, 2]]", base_context_roots()) == [2, 4]`.
- [ ] **Step 2: Run** the two files. Expected: the engine tests FAIL (the formula evaluates), the PPM ones pass already.
- [ ] **Step 3: Implement** `ForbiddenFormula` and the two checks.
- [ ] **Step 4: Run** the two files, then `tests/services/test_calculation_fill_engine.py`. Expected: pass.
- [ ] **Step 5: Commit**: `feat(calculations): a calculation run refuses forbidden formulas`.

### Task B4: stored active calculations are switched off at startup

**Files:**
- Create: `backend/app/services/calculation_rules_startup.py`
- Modify: `backend/app/main.py` (`_migrate_and_seed`)
- Test: `backend/tests/services/test_calculation_rules_startup.py` (new)

**Interfaces:**
- Consumes: `formula_error` (B1), `audit_log.record`.
- Produces: `async def deactivate_forbidden_calculations(db: AsyncSession) -> int` — for every active calculation for which `formula_error(calc.formula)` is not `None` (a syntax error or a forbidden form): `is_active = False`, `last_error = <that message>`, and `audit_log.record(db, action="admin.calculation.deactivated", category="admin", actor=None, target=("calculation", str(calc.id), calc.name), context={"error": <that message>})`. Flushes, does not commit; returns how many it switched off.

`_migrate_and_seed` in `main.py` calls it once, after `seed_metamodel` and before `initialize_extensions`, so it runs under the existing `startup_lock` (two backends starting together write one log entry, not two). Its own short session (`async with async_session() as db: ...; await db.commit()`), inside a `try` that logs and continues: a failure here must not stop the application.

- [ ] **Step 1: Write the failing tests**: three active calculations (`len(relations)`, `data.x +`, `data.x`) and one inactive forbidden one: the function returns 2; the forbidden active one is now inactive with `last_error == RELATIONS_WITHOUT_TYPE`, the one with the syntax error is inactive with a `last_error` starting `"Formula has a syntax error on line 1"`; the other two are untouched; exactly two audit entries with action `admin.calculation.deactivated`, no actor, and `details["context"]["error"]` equal to each calculation's `last_error`. A second call returns 0 and adds no entry. `test_audit_log_guard.py` still passes (the context value is a scalar string).
- [ ] **Step 2: Run** `./scripts/test.sh tests/services/test_calculation_rules_startup.py`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement** the function and the call in `_migrate_and_seed`.
- [ ] **Step 4: Run** the new file and `tests/services/test_audit_log_guard.py`. Expected: pass.
- [ ] **Step 5: Commit**: `feat(calculations): switch off stored calculations with a refused formula at startup`.

### Task B5: an import stores a calculation with a refused formula switched off

**Files:**
- Modify: `backend/app/services/workspace_io/applier.py` (the `Calculation` branch)
- Test: `backend/tests/services/test_workspace_io_roundtrip.py`, `backend/tests/services/test_extension_content_pack.py`

Behaviour: when the calculation would end up active (the row's `is_active` when the bundle carries it, otherwise the value of the calculation already on the target) and `formula_error(<the formula it ends up with>)` is not `None` (a syntax error or a forbidden form), it is stored with `is_active = False` and one line is added to the errors of its section, in the same way the applier already reports an invalid relation lifecycle: `Calculation '<name>' was imported switched off: <that message>`. No audit entry. Extension content packs (`services/extensions/content_pack.py`: `preview_content` and `apply_content` call `apply_selected`) go through the same applier and need no code of their own, only their test.

- [ ] **Step 1: Write the failing test**: a bundle with three active calculations, `len(relations)`, `data.x +` and `data.x`: after apply, the first two are inactive, the third active, and the section's errors (`sr.errors`) hold one line above for each of the two, each with its own message. Second test: the target already has that calculation active and the bundle row carries a forbidden formula and no `is_active`: it ends up inactive. A bundle row with `is_active` false and a refused formula stays inactive and adds **no** error line (it was not going to run; it is refused when someone activates it). A new calculation whose row has no `is_active` takes the model default, inactive: nothing to check, no line. Third test, in `test_extension_content_pack.py`: sheets `{"Calculations": [<one active row with formula len(relations)>]}` (plus the card type it targets): `preview_content` returns the error line for that section and stores nothing; `apply_content` stores the calculation inactive and returns the same line.
- [ ] **Step 2: Run** the two test files, one at a time. Expected: FAIL (the calculations are active, no error line).
- [ ] **Step 3: Implement** it beside the existing flag coercion of the `Calculation` branch, on the row's `data` after the blank cells are filtered out, so that "would end up active" is read from what will be stored; read `.claude/rules/workspace-transfer.md` first (`Calculation.is_active` is otherwise copied as is).
- [ ] **Step 4: Run** the two files again. Expected: pass.
- [ ] **Step 5: Commit**: `feat(workspace): import a calculation with a refused formula switched off`.

### Task B6: manual, version, PR

**Files:**
- Modify: `docs/admin/calculations.md`, `CHANGELOG.md`, `VERSION`
- Propose (owner's yes, one file at a time): `.claude/rules/calculations.md`

- [ ] **Step 1: Manual (English)**: in `docs/admin/calculations.md`, a section "What a formula may contain": relation types are always named (`relations.<type>`, `relation_count.<type>`); only the listed functions can be called, by name; no method calls, no comprehensions; what the admin sees (the three messages) and that a calculation written before this version with such a formula was switched off and says why; a workspace import or an extension content pack that carries such a calculation installs it switched off and lists it among the errors of the preview. The section takes in the bullet Part A wrote under *Three more checks run without you asking* ("A formula with a syntax error is refused when you save and when you activate"): one list of what is refused and where, and it says that a syntax error is treated the same at startup and on import.
- [ ] **Step 2: `/translate`**, then `docs-keeper` (`scripts/docs/docker-docs.sh all`).
- [ ] **Step 3: Version and changelog**: `VERSION` minor; `### Changed`: `Calculations: a formula must name the relation type it reads (relations.<type>) and may only call the built-in functions by name. Method calls and comprehensions are refused. An active calculation that used them, or whose formula has a syntax error, is switched off at startup, with the reason shown on it and in the Security & admin log; an import stores such a calculation switched off.`
- [ ] **Step 4: The review chain**, the rule proposal (`calculations.md`: the two refusals and where they are enforced; the bullet Part A added, *A formula with a syntax error is refused on save and on activate*, is rewritten because its sentence "Imports and calculations already stored are not checked" stops being true), learnings on the owner's yes, then the PR.

---

## Part C — fewer triggers

### Task C1: does a change concern a calculation of this card

**Files:**
- Modify: `backend/app/services/calculation_engine.py`
- Test: `backend/tests/services/test_calculation_triggers.py` (new)

**Interfaces:**
- Consumes: `formula_needs`, `combined_needs` (A1).
- Produces:

```python
@dataclass(frozen=True)
class Change:
    field: bool = False                                  # a field of the card was written
    parent: bool = False                                 # the card's parent changed
    level_move: bool = False                             # the card is a descendant whose level moved
    relation_types: frozenset[str] = frozenset()         # relation types written on this card
    written_attributes: frozenset[str] = frozenset()     # attribute keys whose value changed

def concerns(calcs: Sequence[Calculation], change: Change) -> bool      # pure
async def change_concerns_calculations(db: AsyncSession, card: Card, change: Change) -> bool
```

`change_concerns_calculations` reads the active calculations of `card.type` (one query) and returns `concerns(calcs, change)`. `concerns` (spec, *Fewer triggers*), with `needs = combined_needs(formulas)` and `reads_fields = needs.data or any(c.only_when_empty) or any(formula_needs(c.formula).reads_nothing)`:
- no calculation: `False`;
- a `target_field_key` in `change.written_attributes`: `True`;
- `change.field and reads_fields`: `True`;
- `(change.parent or change.level_move)` and `(needs.parent or needs.hierarchy_level or needs.children or reads_fields)`: `True`;
- `change.relation_types` and `(needs.all_relation_types or needs.relation_types & change.relation_types)`: `True`;
- otherwise `False`.

As built in Part A, and relied on here: a line that does not parse reads nothing, so such a formula has `reads_nothing` true and counts as reading the fields; a formula whose read failed after the parse has every root set; `FormulaNeeds.ppm` exists but PPM loading is still decided by `needs_ppm` (`calculation_ppm.py`), which this task does not touch.

The trigger points ask this and then call `run_calculations_for_card`, which reads the calculations again: one extra small read on a yes, accepted so that the check stays outside the engine as the owner decided (spec, *What is left to the builder*).

- [ ] **Step 1: Write the failing tests** in `test_calculation_triggers.py`. Pure `concerns` cases with unsaved `Calculation(formula=..., target_field_key=..., only_when_empty=...)` objects, one per line of the rule above and its negation, among them: `field` with only `relation_count.relA` → False; `field` with a fill rule reading only `relations.relA` → True; `field` with `TODAY()` → True; `field` with only `ppm.capexBudget` → False; `parent` with `children_count` → True; `level_move` with `data.x` → True; `parent` with only `relation_count.relA` → False; `relation_types={"relA"}` with `relations.relB` → False, with `relations.relA` → True, with `len(relations)` → True; `written_attributes={"score"}` with a calculation targeting `score` that reads only `relations.relA` → True; `Change()` → False; no calculation → False. One database test: `change_concerns_calculations` ignores inactive calculations and calculations of another type.
- [ ] **Step 2: Run** `./scripts/test.sh tests/services/test_calculation_triggers.py`. Expected: FAIL, `ImportError: Change`.
- [ ] **Step 3: Implement** `Change`, `concerns`, `change_concerns_calculations`.
- [ ] **Step 4: Run** again. Expected: pass.
- [ ] **Step 5: Commit**: `feat(calculations): tell whether a change concerns a card's calculations`.

### Task C2: card writes ask first

**Files:**
- Modify: `backend/app/services/card_write_service.py` (`update_card`, `_recalc_changed_descendants`, `recalculate_and_rescore`)
- Test: `backend/tests/services/test_card_write_service.py`, `backend/tests/services/test_card_write_fill_rules.py`, `backend/tests/api/test_cards_hierarchy_level.py`

**Interfaces:**
- Consumes: `Change`, `change_concerns_calculations` (C1).
- Produces: `recalculate_and_rescore(db, card, *, daily_only=False, change: Change | None = None)`: `change=None` runs the calculations as today; with a `change` it asks first. `recompute_derived` and the data-quality re-score always run.

Behaviour:
- `update_card`, in the non-stage branch: build `Change(field=True, parent="parent_id" in changes, written_attributes=<attribute keys whose value differs between attrs_before and the card's attributes>)`, computed right after the `setattr` loop and before `_sync_hierarchy_levels` and `recompute_derived`, so that the level fields and the derived cost total the service writes itself do not count as written; call `run_calculations_for_card` only when `change_concerns_calculations` says yes. `recompute_derived`, `sync_current_fy_history`, the fill folding (with an empty result list on a no) and everything after stay.
- `_recalc_changed_descendants`: per descendant, ask with `Change(level_move=True)`.
- `create_card`, the bulk routes of `api/v1/cards.py`, `card_costs.py`, `api/v1/ppm.py`, TurboLens, the workspace applier, the admin Recalculate and the nightly passes are **not** changed.

- [ ] **Step 1: Write the failing tests.** Each uses a spy (`monkeypatch.setattr` on the name `run_calculations_for_card` in `card_write_service`, wrapping the real function) and asserts on the stored result too:
  - a card whose only calculation is `relation_count.app_to_itc`: a name change does not call the engine; `data_quality` is still re-scored and, on a cost-bearing type, the derived cost total is still recomputed;
  - the same card with a calculation `data.x * 2`: a change of `x` calls it and the target holds the new value;
  - a `PATCH` that writes `99` into the target of the `relation_count.app_to_itc` calculation calls the engine and the stored value is the calculated one;
  - a fill rule reading only `relations.app_to_itc` still fills on a save of another field;
  - a parent change calls the engine for a calculation reading `hierarchy_level`, for one reading `children_count`, and for one reading `data.x`; not for one reading only `relation_count.app_to_itc`;
  - a re-parented subtree: a descendant with a `parent.name` calculation is recalculated, a descendant whose only calculation reads a relation type is not;
  - a save that changes only a cost field on a cost-bearing type whose calculation targets nothing derived and reads only a relation type: the derived total changes and the engine is not called (the derived key is not "written");
  - archiving a parent (`card_lifecycle.py`, through `_recalc_changed_descendants`): a child whose calculation reads `hierarchy_level` is recalculated, one whose only calculation reads a relation type is not;
  - `recalculate_and_rescore(db, card)` (no `change`) always calls the engine.
- [ ] **Step 2: Run** the three files, one at a time. Expected: the "does not call" tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the two files, then `tests/services/test_updated_at_invariant.py` and `tests/api/test_calculations.py`. Expected: pass; an existing test that relied on a save recalculating a formula that reads no field is a finding to report, not to rewrite silently.
- [ ] **Step 5: Commit**: `perf(calculations): a card save runs the calculations only when it concerns them`.

### Task C3: relation writes ask first

**Files:**
- Modify: `backend/app/services/card_write_service.py` (`upsert_relation`, `delete_relation`), `backend/app/api/v1/relations.py` (the update route and `POST /relations/bulk`), `backend/app/services/survey_apply.py`, `backend/app/services/bo_relationship.py`
- Test: `backend/tests/api/test_relations.py`, `backend/tests/api/test_relations_bulk.py`, `backend/tests/services/test_survey_apply.py`, `backend/tests/api/test_bo_relationship_api.py`

**Interfaces:**
- Consumes: `Change`, `change_concerns_calculations` (C1), `recalculate_and_rescore(..., change=)` (C2).

Behaviour: every place that today calls the engine for the two ends of a relation asks first, per end card, with `Change(relation_types=frozenset({<the relation's type>}))`; the data-quality re-score beside it stays unconditional.
- `upsert_relation`, `delete_relation`, the `PATCH /relations/{id}` route: both end cards.
- `POST /relations/bulk`: `impacted_cards` becomes `dict[uuid.UUID, set[str]]` (card id → relation types written on it); one ask per card with all its types.
- `survey_apply.py` (the relation answer): the card and each peer, with the relation type of the field being applied.
- `bo_relationship.py`: `recalculate_and_rescore(db, card, change=Change(relation_types=frozenset({rel.type})))` for each changed link and for the target.
- PPM card-reference fields go through `upsert_relation` and need no change of their own.

- [ ] **Step 1: Write the failing tests** (spy as in C2, on the module under test):
  - create, update and delete of an `app_to_itc` relation: the Application whose calculation reads `relation_count.app_to_itc` is recalculated and its value is right; the IT Component whose only calculation reads `data.x` is not; both are re-scored;
  - a relation of a type no calculation reads: neither end is recalculated;
  - an end whose calculation is `len(relations)` stored directly: the engine is called for any relation type (assert the call, not the value: the run refuses that formula since Part B);
  - bulk: one batch writes `app_to_itc` and `app_to_org` on the same Application whose calculation reads only `app_to_org`: the engine is called once for it; a card none of whose calculations reads the written types is not recalculated;
  - survey relation answer: the peer card is recalculated only when one of its calculations reads that relation type;
  - Data Modeller Master switch: the target is recalculated only when a calculation of its type reads that relation type; its data quality is re-scored either way.
- [ ] **Step 2: Run** the four files, one at a time. Expected: the "is not recalculated" tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the four files, then `tests/services/test_relation_lifecycle_sweep.py` (the sweep must still recalculate without asking). Expected: pass.
- [ ] **Step 5: Commit**: `perf(calculations): a relation write runs the calculations only when it concerns them`.

### Task C4: manual, measure, version, PR

**Files:**
- Modify: `docs/admin/calculations.md`, `CHANGELOG.md`, `VERSION`
- Propose (owner's yes, one file at a time): `.claude/rules/calculations.md`, `.claude/rules/feature-map.md` (rows 1→27 and 4→27)

- [ ] **Step 1: Manual (English)**: a section "When a calculation runs": the table of the spec's *Fewer triggers* in plain words; "after you activate or edit a calculation, press Recalculate: saving a card no longer runs a calculation that does not read the card's own fields"; a value typed into a calculated field from the API or an import is recalculated at once.
- [ ] **Step 2: `/translate`**, then `docs-keeper`.
- [ ] **Step 3: Measure** as in A3, against the numbers measured after Part A (spec, *Facts*: 5 reads and 339 ms at 2000 relations), adding one case: a name change on the 2000-relation card whose calculations read only relation types. Expected: 1 read for the calculations of the type and no run. Report the numbers to the owner.
- [ ] **Step 4: Version and changelog**: `VERSION` minor; `### Changed`: `Calculations now run only when the change concerns them: a card save runs them when a formula reads the card's fields, a relation change when a formula reads that relation type, a move when a formula reads the parent, the children or the level. After activating or editing a calculation, use Recalculate.`
- [ ] **Step 5: The review chain**, the two rule proposals, learnings on the owner's yes, then the PR.

---

## Review

Read against the spec by a fresh `spec-plan-reviewer` on commit `b73e2d38d` (2026-12-06). Nothing of design. Folded in: the safety-net test of A2, the mutation floors and rule files per task, where the startup pass is called, when `written_attributes` is computed, the effective `is_active` on import, the order of the PATCH check, the six formulas of the measurement, the archive test of C2. Asked by the owner afterwards: the Extensions rows of the feature map and the content-pack test of B5.

Updated on 2026-12-06 after Part A (PR TommasoChi/turbo-ea#128): A4 as built, and one treatment for syntax errors and forbidden forms in B1, B2, B4, B5 and B6 (owner's decision). The update (commit `d1f4f937e`) was read by two fresh `spec-plan-reviewer`s, one on the spec and one on the plan. Nothing of design. Folded in: `PATCH` with the formula sent unchanged, the order of `/validate`, the import of an inactive calculation, the test of the walk-failure branch of `forbidden_forms`.

## Agent's calls (to check while reading)

- One plan, three PRs; the spec and this plan ship with PR A.
- `forbidden_forms` returns English messages; the three texts are fixed above.
- A call by a name outside `SAFE_FUNCTIONS` is left to the evaluator, which already refuses it.
- The related cards are read in chunks of 10,000 ids.
- The trigger points call `change_concerns_calculations` and then the engine: one extra small read on a yes, instead of a shared read that would move the check into the engine.
- `recalculate_and_rescore` takes `change=` as an optional parameter; it is not split.
- A syntax error and a forbidden form are treated the same at every point (owner, 2026-12-06): `formula_error` gives the message, syntax first. This replaces "an inactive calculation may be saved with a forbidden formula".
- `forbidden_forms` adds no message for a line it cannot parse or walk: `validate_syntax` and the evaluator report those.
- The startup function keeps its name `deactivate_forbidden_calculations` although it also switches off syntax errors.
- `/validate` reports a forbidden form only when every line parses, so it and the save agree: syntax first.
- An import switches off and reports only a calculation that would end up active; one imported inactive with a refused formula stays inactive without an error line.
- "Not changed" on `PATCH` means not sent or sent unchanged, as A4 built it.
- The startup pass runs in `_migrate_and_seed` under the startup lock, logs and continues on failure.
- No VAPT run and no OpenAPI regeneration: no route, table, permission or response shape changes.

## Feature map coverage

The rows of the spec's table. For a row that changes nothing, the task named is the one whose
code sits on that coupling and whose existing tests must pass unchanged.

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| Cards & inventory | Calculations | A card save asks first and calls the engine only when a calculation reads the card's fields, or `parent` / `hierarchy_level` / `children` when the parent changed; always when the type has a fill rule or a calculation's target field was written by hand; descendants whose level moved ask the same; card creation and bulk writes call it as today; the engine loads less. | A2, C2 |
| Cards & inventory | Costs | Nothing: on a "no" `update_card` still recomputes the derived cost total and records the fiscal-year history. | C2 |
| Cards & inventory | Org chart & cones | Nothing: the organization and cone checks of a card write are untouched. | C2 |
| Cards & inventory | Data Modeller | Nothing: archiving or deleting a card removes its business-object rows as today. | C2 |
| Cards & inventory | PPM / Initiatives | Nothing: the refusal of direct edits to mapped Initiative dates is untouched. | C2 |
| Cards & inventory | Notifications | Nothing: notifications are decided from what the person changed, not from the calculations. | C2 |
| Cards & inventory | Extensions | Nothing: lifecycle locks and extension fields are handled before the trigger check. | C2 |
| Cards & inventory | Global search | Nothing: no search code is touched. | C2 |
| Org chart & cones | Cards & inventory | Nothing: cone changes rewrite cards through the write path, which asks first like any save. | C2 |
| Global search | Cards & inventory | Nothing: read only. | C2 |
| Dashboards | Cards & inventory | Nothing: read only. | C2 |
| Live updates | Cards & inventory | Nothing: the card event is published whether or not the engine is called. | C2 |
| AI & ServiceNow | Cards & inventory | Nothing: the ServiceNow sync does not call the engine. | C2 |
| Relations | Costs | Nothing: cost attributes on relations are kept on write as today. | C3 |
| Relations | Data Modeller | Nothing: relation attribute rules are untouched. | C3 |
| Costs | Relations | Nothing: provider candidates are read as today. | A2 |
| Surveys & Todos | Stakeholders | Nothing: survey targeting by role is untouched. | C3 |
| Surveys & Todos | Costs | Nothing: the cost-field filter of survey apply is untouched. | C3 |
| Surveys & Todos | Data quality & flags | Nothing: survey targeting by stale flag is untouched. | C3 |
| Surveys & Todos | Notifications | Nothing. | C3 |
| PPM / Initiatives | Surveys & Todos | Nothing: task to-dos are untouched. | C3 |
| BPM | Surveys & Todos | Nothing: approver to-dos are untouched. | C3 |
| ADR & SoAW | Surveys & Todos | Nothing: signer to-dos are untouched. | C3 |
| Risk Register | Surveys & Todos | Nothing: risk to-dos are untouched. | C3 |
| Extensions | Surveys & Todos | Nothing: the todos and surveys bridges are untouched. | C3 |
| Data Modeller | ArchiMate | Nothing: shared UI components only. | C3 |
| Live updates | Data Modeller | Nothing: the change-feed filter is untouched. | C3 |
| Relations | Cards & inventory | Nothing: the daily relation-lifecycle sweep calls the engine as today. | C3 |
| Surveys & Todos | Cards & inventory | Applying a survey answer asks first, for the card and for the peer card of a relation answer. | C3 |
| Extensions | Cards & inventory | Nothing of its own: the data bridge writes through `card_write_service`, so it asks first exactly as a person's write does. | C2, C3 |
| Data Modeller | Relations | Data Modeller relation writes ask first, per end card, with that relation type. | C3 |
| Card page | Calculations | Nothing: the calculated-field list endpoint is untouched. | A2 |
| Relations | Calculations | A relation write asks the new function for each end card and calls the engine only when a calculation of that card reads that relation type; each run reads only the relation types its formulas name. | A2, C3 |
| PPM / Initiatives | Calculations | Nothing: PPM custom fields call `_evaluate_formula` directly and build no shared context; the two refusals sit on the calculations path only, so their expressions evaluate as today; the lint is untouched. | B3 |
| Calculations | Costs | Nothing: formulas read the same cost keys on the same entries. | A2 |
| Calculations | PPM / Initiatives | Nothing: `needs_ppm` and the PPM aggregates are unchanged; a related Initiative's `ppm` is attached to the related cards that are loaded. | A2 |
| Calculations | Relations | The relation readers in the formula context keep `lifecycle_in_effect_sql` and add a filter on relation type; the daily sweep is untouched. | A2 |
| Calculations | Data quality & flags | Nothing: the caller re-scores as today, also when the engine is not called. | C2, C3 |
| Cards & inventory | Data quality & flags | Nothing: every card write still re-scores, also when the engine is not called. | C2 |
| Relations | Data quality & flags | Nothing: every relation write still re-scores, also when the engine is not called. | C3 |
| Cards & inventory | Relations | Nothing: bulk create and hierarchy writes create relations as today; the trigger check follows the relation write. | C2 |
| Cards & inventory | Audit & history | Nothing: the card events are published as today whether or not the engine is called. | C2 |
| PPM / Initiatives | Relations | PPM card-reference fields write relations through `upsert_relation`, so they ask first, per end card. | C3 |
| PPM / Initiatives | Cards & inventory | Nothing: the other PPM writes call `recalculate_and_rescore` as today. | C2 |
| Data Modeller | Cards & inventory | Nothing: it creates cards through `create_card`, which always calls the engine. | C2 |
| Catalogues & principles | Cards & inventory | Nothing: catalogue imports create cards through `create_card`. | C2 |
| TurboLens & Compliance | Cards & inventory | Nothing: the architect commit creates cards through `create_card` and calls the engine as today. | C2 |
| TurboLens & Compliance | Relations | Nothing: the relations it creates are followed by its own run, as today. | C3 |
| BPM | Relations | Nothing: a BPM-minted relation reruns no calculation today and none after. | C3 |
| Costs | Workspace transfer | Nothing: the cost import's size check is untouched; the workspace import of calculations stores one with a refused formula (syntax error or forbidden form) switched off. | B5 |
| Calculations | Audit & history | Fill runs and their mutation batch are untouched. New: each stored calculation switched off for a refused formula (syntax error or forbidden form) leaves an entry in the Security & admin log. | B4 |
| Card page | Extensions | Nothing: extension tabs and the card header slot are untouched. | B5 |
| Metamodel admin | Extensions | Nothing: extension field sections, subtypes and field types are merged as today. | B5 |
| Licensing | Extensions | Nothing: the migration from the licensing extension is untouched. | B5 |
| Notifications | Extensions | Nothing: extension channels and declared types are untouched. | B5 |
| Documents & resources | Extensions | Nothing: `ext.` rows are untouched. | B5 |
| Settings | Extensions | Nothing: the store check and announcements are untouched. | B5 |
| AI & ServiceNow | Extensions | Nothing: the lifecycle lock is untouched. | B5 |
| Extensions | Diagrams | Nothing: the diagram gateway is untouched. | B5 |
| Extensions | ADR & SoAW | Nothing: the decisions bridge is untouched. | B5 |
| Extensions | Risk Register | Nothing: the risks bridge is untouched. | B5 |
| Extensions | MCP server | Nothing: agent tools are untouched. | B5 |
| Extensions | Workspace transfer | A content pack's `Calculations` sheet goes through the same applier (`content_pack.py` -> `apply_selected`): an active calculation with a refused formula (syntax error or forbidden form) is stored switched off, and the line shows among the section's errors in the install preview (the dry run) and in the apply result. | B5 |
