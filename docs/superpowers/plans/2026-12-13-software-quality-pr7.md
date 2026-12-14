# Software quality PR 7 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ruff rules S101 and S608 are at zero and enforced by CI in `backend/` and `mcp-server/`.

**Architecture:** S101 has 30 `assert`s in `backend/app/`, every one of them there to tell mypy that a value is not `None`. Seven guard a dry-run savepoint and become the test the codebase already uses elsewhere (`if dry_run_savepoint is not None:`). The other 23 go through one new four-line helper, `not_none(value)`, which narrows the type and still fails loudly on `None`; its single `raise` is covered by its own unit test, so no call site gains an unreachable branch. S608 has 32 strings, none of them a query that input reaches: 12 in historical migrations (exempt by decision 2), 2 in `app/` that are not SQL and 18 in three migration tests (`noqa` with the reason, decision 1, after each is read). Then both codes join `select`, `tests/**` is exempt from S101 in the configuration, and the post-edit hook stops carrying that exemption on its own command line.

**Tech Stack:** Ruff 0.17.6 (Python 3.12), pytest, mypy, Node test runner (`scripts/quality/*.test.cjs`).

**Spec:** `docs/superpowers/specs/2026-12-11-software-quality-zero-lint-warnings-design.md` (PR 7: E24, E25; decisions 1 and 2).

## Global Constraints

- Recounted on 2026-12-13, Ruff 0.17.6: S101 30 in `backend/app/`, 0 in `mcp-server/turbo_ea_mcp/` (about 43,800 in `backend/tests/`, 3,216 in `mcp-server/tests/`); S608 32, all backend: 12 in `alembic/versions/`, 2 in `app/`, 18 in `tests/services/test_alembic_{128,156,158}_*.py`.
- Each Ruff code goes into `select` in `backend/pyproject.toml` **and** `mcp-server/pyproject.toml`, in the same order (the mirror test `mcp-server/tests/test_vulture_gate.py`).
- `tests/**` in `per-file-ignores` of both files becomes `["S101", "S105", "S106", "S107", "S603", "S607"]` (the spec's E24 list plus the two codes PR 6 added). No test file is edited for S101.
- The seven migrations with S608 strings are exempt by name, `alembic/versions/{061,083,114,147,152,175}_*.py` plus `156_rename_objective_to_bizctx.py` (prefix 156 has two migrations), not through the `alembic/versions/*.py` glob: a new migration stays checked (owner, 2026-12-14, after the security review). No migration is edited.
- A `noqa` carries its reason on the line Ruff reports and is listed in the PR description (decision 1). It is used only on a proven false positive; a string that input reaches is rewritten with bound parameters instead, and that stops the task and is reported to the owner.
- No new `if x is None: raise` at a call site, no `# pragma: no cover`, no `cast` added. `not_none` is the only new branch and it is tested.
- Each `assert` is replaced **in place**, on the line where it stood, so the check runs at the same moment as today: `x = not_none(x)`, or `not_none(...)` around the expression on that line. Never later, at a first use that a `continue` or a short-circuit could skip.
- No behaviour change: same status codes, same payloads. A value that was never `None` still is not; if one is, the failure is a `RuntimeError` from `not_none` where it was an `AssertionError` (both a 500). No `/VERSION` bump, no changelog entry, no route or OpenAPI change. A real bug found on the way follows the spec's rule (fixed here with a test, patch bump, changelog) after telling the owner.
- Mutation gate: a survivor on a changed line is answered with a test. A reasoned `# pragma: no mutate, <reason>` only for an equivalent mutant, listed in the Test Plan. One touched file is listed under `[modules]` in `scripts/mutation/floors.toml`: `backend/app/services/card_costs.py = 85`, so its changed line answers to that floor. The seven savepoint sites, `card_logos.py` and the `stakeholders.py` sites are in decorated route handlers, which mutmut does not mutate; everything under `services/` and `settings.py::_lock_general_settings_row` is mutated.
- Proof: `ruff format --check . && ruff check .` clean in `backend/` and `mcp-server/`; `ruff check --select S101,S608 app` and `turbo_ea_mcp` report 0; `python -m mypy app/` clean; `node --test scripts/quality/*.test.cjs` green.
- Board after the merge: L9 and L8 move to `DONE`.

## Review Focus

1. A savepoint site must roll back in exactly the cases it did: `dry_run_savepoint` is assigned once as `await db.begin_nested() if body.dry_run else None`, so `dry_run_savepoint is not None` equals `body.dry_run`. Confirm for each of the seven that neither name is reassigned between the assignment and the test, and that any `elif` that followed `if body.dry_run:` still follows.
2. `not_none` must pass falsy values through: `0`, `""`, `[]` and `False` are values, only `None` raises. `license_import.py:310` is the one site that tested truthiness (`assert cat_metric and cat_type`); both are catalogue objects with no `__bool__` / `__len__`, to be confirmed before the swap.
3. `stakeholders.py:354` sits inside `try ... except ValueError`: the `RuntimeError` must not be caught there (it is not a `ValueError`), as the `AssertionError` was not.
4. `relations.py:678` is the read-scope check of a relation write. The new condition must hide a card in exactly the same cases as today (`check_ids` already implies `read_scope is not None`, line 613); the 404 test for a hidden endpoint must still pass.
5. Each `noqa: S608` is on a string whose interpolated parts are constants, identifiers or `:param` placeholders written in the same file. One that carries a value from outside is a finding, not a `noqa`.

---

### Task 1: `not_none`, the one narrowing helper

**Files:**
- Create: `backend/app/core/narrow.py`
- Test: `backend/tests/core/test_narrow.py`

**Interfaces:**
- Produces: `def not_none[T](value: T | None) -> T` — returns `value`; raises `RuntimeError("expected a value, got None")` when it is `None`.

- [ ] **Step 1:** Write the tests: `test_returns_the_value_unchanged` (parametrized over `0`, `""`, `[]`, `False` and an object; asserts `not_none(v) is v`) and `test_none_raises` (`pytest.raises(RuntimeError, match=r"^expected a value, got None$")`; the anchors kill the string mutant).
- [ ] **Step 2:** `./scripts/test.sh tests/core/test_narrow.py`. Expected: FAIL, module not found.
- [ ] **Step 3:** Write the helper with a one-line docstring saying it replaces `assert x is not None` (Ruff S101).
- [ ] **Step 4:** Same command. Expected: PASS.
- [ ] **Step 5:** Commit.

### Task 2: S101, the 30 asserts (E24)

**Files (line numbers of the `assert`, on `main` at `57d4449da`):**

| Site | Replacement |
|---|---|
| `api/v1/bpm.py:200`, `cards.py:1194`, `diagrams.py:723`, `diagrams.py:1203`, `relations.py:506`, `risks.py:561`, `stakeholders.py:701` | delete the `assert`; the `if body.dry_run:` above it becomes `if dry_run_savepoint is not None:` (as `adr.py:578`, `metamodel.py:2529`) |
| `api/v1/relations.py:678` | delete; `if check_ids:` stays and the call becomes `readable = await not_none(read_scope).readable_card_ids(...)` (an `and read_scope is not None` would leave an equivalent `and`→`or` mutant: the function is not a route handler) |
| `api/v1/card_logos.py:269` | `file = not_none(file)`, keeping the comment |
| `api/v1/settings.py:298` | `assert row is not None` / `return row` become `return not_none(row)` |
| `api/v1/stakeholders.py:354` | `uuid.UUID(not_none(op.card_id))` |
| `api/v1/stakeholders.py:512` | `card_uuid = uuid.UUID(not_none(op.card_id))` and, on the next line, `role = not_none(op.role)`; the uses of `op.role` below that mypy needs narrowed (`labels.get`, about line 586) read `role` |
| `services/bo_relationship.py:668` | `link = not_none(link)` |
| `services/bo_relationship.py:960`, `document_discussion_service.py:1139`, `bo_relationship_writes.py:86`, `extension_store_check.py:330`, `update_check.py:212` | the `assert x is not None` line becomes `x = not_none(x)`; where the next line is `return x`, the two become `return not_none(x)` |
| `services/card_costs.py:246` | delete; pass `not_none(read_scope)` to `cost_providers.resolve_write` (the `ValueError` at the top of the function stays) |
| `services/dashboard_query.py:1192` | `relation = not_none(resolved.relation)`, keeping the comment |
| `services/extensions/bridges.py:1181-1182` | delete both; the query already filters on the function's non-optional `entity_type` and `entity_id` parameters (`bridges.py:1133-1134`), so `AuditEvent` takes `entity_type=entity_type, entity_id=entity_id`. If the filter turns out not to be an equality on both, use `not_none(row.…)` in place instead |
| `services/license_import.py:310` | `cat_metric, cat_type = not_none(catalogue.metric(metric)), not_none(catalogue.type(metric, key))`, keeping the comment (Review Focus 2) |
| `services/mention_service.py:322,332` | `user = not_none(user)` on each of the two lines |
| `services/soaw_service.py:201` | `chain = not_none(chain)` |
| `services/workspace_io/entities.py:819` | `current_bo = not_none(await _bo_diagram(db, lock=True))`, then `rewrite = not_none(rewrite)` and `remap = not_none(remap)` on the next two lines |
| `services/workspace_io/entities.py:892,935` | `pml_config = not_none(pml_config)` and `cost_config = not_none(cost_config)` on the line of the first `assert`; the second `assert` (line 935) was redundant, since the first one covers every path to it, and is dropped |
| `services/yearly_rows.py:139` | `assert r is not None` / `return cast("T", r)` become `return cast("T", not_none(r))`: `locked()` is unannotated, so `r` is `Any` and `warn_return_any` refuses a bare `not_none(r)`. The existing `cast` stays (not an added one) |

Where the table's form does not type-check, use the nearest form that does and keep to the Global Constraints.

- [ ] **Step 0:** Read the rule files Task 5 Step 3 lists for the features touched (feature map, "Where to look").
- [ ] **Step 1:** Before editing, run the tests that reach the sites and keep the log as the baseline: `tests/api/test_bpm.py`, the bulk and dry-run tests of cards, diagrams, relations, risks and stakeholders, `test_card_logos*.py`, and the service tests of the thirteen service files (find them with `trail callers` / `grep -l` on the function names). Expected: green.
- [ ] **Step 2:** Apply the table, the seven savepoint sites first, then the API files, then the services. One commit per group.
- [ ] **Step 3:** `ruff check --select S101 app` → 0; `ruff format . && ruff check .`; `python -m mypy app/` → no issues.
- [ ] **Step 4:** Re-run the Step 1 tests unchanged. Expected: green, same count (a refactor: no test edited).
- [ ] **Step 5:** For each changed line not reached by a Step 1 test (check with the coverage of that run), add the missing test of the existing behaviour in the file that owns the function; diff coverage must hold 80% on the changed lines.

### Task 3: S608, 32 strings read one by one (E25)

**Files:** `backend/app/services/migration/sources/leanix/ldif_exporter.py:507`, `backend/app/services/turbolens_architect.py:1415`, `backend/tests/services/test_alembic_128_extension_sdk_bridges.py` (3), `test_alembic_156_rename_objective_relation.py` (10), `test_alembic_158_archimate_foundation.py` (5), `backend/pyproject.toml`.

- [ ] **Step 1:** The two in `app/`: `# noqa: S608 -- a README in Markdown, not SQL` and `# noqa: S608 -- an AI prompt, not SQL`, placed **after the closing `"""`** of each triple-quoted f-string: on the opening line the comment would sit inside the string, become part of the README or the prompt, and suppress nothing (checked with Ruff 0.17.6).
- [ ] **Step 2:** The 18 in tests: read each string and what it interpolates. Constants, table or column names and `:param` placeholders of the same file → `# noqa: S608 -- <what is interpolated>, built in this test`, on the first line of the string, which is the line Ruff reports for these single-line and concatenated strings. Anything else → bound parameters, and report it.
- [ ] **Step 3:** The 12 in migrations (`061`, `083`, `114`, `147`, `152`, `156`, `175`): no edit; a per-file entry for these seven files ignores `S608`. Record in the PR description that all 12 interpolate module constants or identifiers (read on 2026-12-13).
- [ ] **Step 4:** `ruff check --select S608 .` in `backend/` → 0; `./scripts/test.sh` on the three test files. Expected: green. Commit.

### Task 4: enforce the two rules; the hook follows the configuration

**Files:** `backend/pyproject.toml`, `mcp-server/pyproject.toml`, `scripts/quality/python-check.cjs:47`, `scripts/quality/python-check.test.cjs`, `SETUP.md:351-354`, the spec.

- [ ] **Step 1:** Both `pyproject.toml`: append `"S101", "S608",` to `select`; `tests/**` as in the Global Constraints, its comment gaining "and assert, as pytest asks". `ruff check .` clean in both packages; `python -m pytest tests/test_vulture_gate.py` in `mcp-server/` green.
- [ ] **Step 2:** `python-check.cjs`: remove `'--extend-per-file-ignores', 'tests/**:S101'` (the configuration now says it; spec, "The hook exempts S101 under `tests/**`").
- [ ] **Step 3:** `python-check.test.cjs`: S101 in a file under `app/` is now a CI rule, so the hook prints it as `Error:` where the tests expect `Warning:`; update those expectations. The "promoted" case (it adds `extend-select = ["S101"]` to show a warning becoming an error) moves to a rule CI does not enforce, `S102` with the source `exec("1")\n`, and first asserts `Warning: … S102` before the promotion, so it cannot pass trivially the day S102 is enforced. The expectations that change are at lines 101 and 121. Keep at least one expectation of a `Warning:` line (`B011` already is one) and the test that a pytest file's asserts stay silent.
- [ ] **Step 4:** `node --test scripts/quality/*.test.cjs`. Expected: all pass.
- [ ] **Step 5:** `SETUP.md:351-354`: the sentence on the hook ignoring S101 in pytest files now says the configuration does, and the example `Warning:` rule becomes one CI does not enforce.
- [ ] **Step 6:** Spec: PR 3 row gains `(#159)`, PR 6 row `(#163)`; the line on the hook's own S101 exemption is marked as closed by this PR; the migrations sentence already lists PR 7 S608. Commit.

### Task 5: the chain before the PR

- [ ] **Step 1:** `code-simplifier`, then the tests of the files it touched.
- [ ] **Step 2:** `code-reviewer`; every finding fixed, Minor included, each with its test.
- [ ] **Step 3:** Fresh agent: final diff against `.claude/rules/` (`card-read-scope.md`, `relations.md`, `db-sessions-events-audit.md`, `bpm.md`, `diagrams.md`, `risk-register.md`, `data-modeller.md`, `cost-items.md`, `licensing-items.md`, `dashboards.md`, `extensions-sdk-bridges.md`, `settings-and-seed.md`, `workspace-transfer.md`, `platform-migration.md`, `turbolens-grc.md`, `testing-ci.md`, `public-access.md`, `cost-fiscal-year.md`, `extensions-backend.md`, `uploads.md`, `ai-and-integrations.md`, `mcp-server.md`, `api-contracts.md`), the feature map rows below, Trail learnings, and `CLAUDE.md` = `AGENTS.md`. The Ruff list in `CLAUDE.md` / `AGENTS.md` (Backend Conventions) gains `S101`, `S608`, and the hook sentence after it still holds: propose the exact line to the owner, one file at a time.
- [ ] **Step 4:** Ask the owner about learnings and about VAPT (`.claude/rules/vapt.md`: the PR edits the read-scope check in `relations.py` and `mention_service.py`, with no route or table added); the answer goes in the PR description.
- [ ] **Step 5:** `node .claude/hooks/security-review.cjs snapshot`, `security-reviewer`, fixes, `record`; `trail check`; push; open the PR with the template.

## Feature map coverage

No row changes what a user or a caller sees; every touched line trades an `assert` for an equivalent narrowing.

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 1 Cards & inventory | 1→10, 27, 8, 6, 17, 12, 29, 42, 4, 9, 35; 4→1, 6→1, 9→1, 12→1, 15→1, 17→1, 25→1, 22→1, 28→1, 41→1, 42→1, 30→1 | Nothing: the bulk-create dry run rolls back on the same condition; the logo upload branch reads the same file; the write path is untouched | 2 |
| 4 Relations | 4→27, 8, 10, 17, 1; 1→4, 2→4, 12→4, 13→4, 17→4, 25→4, 27→4, 10→4 | Nothing: bulk dry run as above; the hidden-endpoint 404 keeps its condition (Review Focus 4) | 2 |
| 5 Stakeholders | 5→8, 6, 33; 2→5, 3→5, 8→5, 28→5, 32→5 | Nothing: bulk assignment parses the same ids and rolls a dry run back as before | 2 |
| 13 BPM | 13→4, 3, 28, 29, 21, 10; 2→13, 14→13, 32→13, 46→13 | Nothing: the import dry run | 2 |
| 18 Diagrams | 18→16, 32; 16→18, 21→18, 23→18, 42→18 | Nothing: the create and update dry-run previews | 2 |
| 24 Risk Register | 24→25, 28, 29; 2→24, 12→24, 42→24 | Nothing: the bulk-create dry run | 2 |
| 17 Data Modeller | 17→4, 1, 16; 1→17, 4→17, 30→17 | Nothing: three narrowings in the BO services; workspace import of the BO diagram narrows the same three values | 2 |
| 10 Costs | 10→2, 32, 11, 36, 4; 1→10, 2→10, 3→10, 4→10, 11→10, 12→10, 13→10, 22→10, 27→10, 28→10, 32→10, 34→10, 37→10, 41→10 | Nothing: `card_costs` passes the same read scope; `yearly_rows` returns the same row | 2 |
| 11 Licensing | 11→10, 42; 2→11, 10→11, 21→11, 28→11 | Nothing: the import resolves the same catalogue entries | 2 |
| 22 Dashboards | 22→8, 10, 1; 21→22 | Nothing: the sankey query reads the same relation type | 2 |
| 23 ADR & SoAW | 23→28, 29, 18, 12; 2→23, 21→23, 25→23, 42→23, 46→23 | Nothing: discussion thread parent, mention checks and the SoAW revise refusal narrow the same values | 2 |
| 34 Settings | 34→10, 41, 29, 42; 6→34, 12→34 | Nothing: the locked settings row is returned as before; the update and store checks read the same row | 2 |
| 42 Extensions | 42→1, 36, 23, 24, 28, 18, 43; 1→42, 2→42, 3→42, 11→42, 29→42, 31→42, 34→42, 41→42 | Nothing: the audit bridge builds the same events | 2 |
| 36 Workspace transfer | 10→36, 42→36 | Nothing: the applier narrows the same configuration objects; no model or sheet changes | 2 |
| 37 Platform migration | 37→10, 12 | Nothing: one `noqa` on the exporter's README text | 3 |
| 25 TurboLens & Compliance | 25→23, 1, 4, 15, 3, 41, 29, 21; 2→25, 24→25, 46→25 | Nothing: one `noqa` on a prompt | 3 |
| 43 MCP server | 30→43, 42→43 | Nothing: configuration only (`select`, `tests/**`) | 4 |
| 38 Excel import/export | - | Nothing: the bulk imports (cards, risks, stakeholders, licences) parse and roll back as before | 2 |
| 39 REST / OpenAPI | - | Nothing: no route or schema changes, the spec is not regenerated | 2 |
