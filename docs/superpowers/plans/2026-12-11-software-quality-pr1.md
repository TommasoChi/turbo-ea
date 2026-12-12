# Software quality PR 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Pin Ruff, make Python 3.12 the minimum, let the hook lint at the project's target, and switch on UP007, UP045, S106, B010 and UP046 in CI with zero findings.

**Architecture:** Configuration first (versions and pins), then the hook, then the five rules. The rules are added to `select` in `backend/pyproject.toml` and `mcp-server/pyproject.toml` together (a test keeps the two lists equal); migrations and tests are exempt through `per-file-ignores`; two product lines change form only.

**Tech Stack:** Ruff 0.17.6, Python 3.12, Node `node:test` for the hook script, pytest.

**Spec:** `docs/superpowers/specs/2026-12-11-software-quality-zero-lint-warnings-design.md` (approved by the owner on 2026-12-11), *Order of work* PR 1 and *E01, the tooling work*, part 1.

## Global Constraints

- Ruff pinned to exactly `0.17.6` everywhere it is installed: `backend/pyproject.toml` and `mcp-server/pyproject.toml` dev extras, `.github/workflows/ci.yml:280`, `.pre-commit-config.yaml` (`rev: v0.17.6`, tag verified to exist).
- `requires-python = ">=3.12"` in both `pyproject.toml`; `target-version = "py312"` in both `[tool.ruff]`.
- The `select` lists of the two `pyproject.toml` stay identical (`mcp-server/tests/test_vulture_gate.py::test_ruff_config_mirrors_the_backend`).
- Migrations are never edited: `alembic/versions/*.py` gains the rules that hit it in `per-file-ignores` (decision 2).
- Fake credentials in tests are exempt: `tests/**` ignores S105, S106 and S107 in both files (decision 3; S105 has no effect until PR 6 selects it (PR 5 before the 2026-12-12 regrouping)).
- No `/VERSION` bump, no `CHANGELOG.md` entry: nothing a user can see changes.
- No change to `CLAUDE.md`, `AGENTS.md`, `.claude/rules/*`, `.codex/*`.
- Commits are made by the calling session, never by a subagent (`CLAUDE.md`).
- Rule files to read before each task: `ppm.md`, `cost-fiscal-year.md`, `calculations.md` (Task 3, `ppm_fields.py`), `bpm.md` (Task 3, `process_lane_orgs.py`), `mcp-server.md` (Tasks 1 and 3), `testing-ci.md` (Task 1, CI and guard tests).
- Ruff `0.17.6` is a deliberate pin, one release behind the latest (`0.17.7`): it is the version every count of the spec was taken with.
- Known limit: `.pre-commit-config.yaml` is in no CI path filter, so a PR that touches only it does not run the pin test of Task 1; PR 2 widens the `mcp` filter when it touches the filters.
- Already on the branch, not part of these tasks: the B6 fix of `scripts/test.sh` (commit `e15ffb2a9`).

## Review Focus

- A contributor with Ruff older than 0.12 or pre-commit not re-installed: pre-commit must install the pinned hook, not fail with "Unknown rule selector" (Task 1 pins the `rev`; Task 3 runs `pre-commit run ruff --all-files` once if pre-commit is available, otherwise says so).
- A new migration generated from `alembic/script.py.mako` with `Optional[...]`/`Union[...]`: CI must stay green (Task 3 proves it by linting the template's output shape: a file under `alembic/versions/` with `Optional[str]` passes `ruff check`).
- The hook on a Python file with PEP 695 syntax (`class C[T]:`): it must not report a syntax error now that the target is py312 (Task 2 test).
- `decimal_value` set on an `ast` node: a numeric PPM formula must still compute with the source digits (Task 3 runs `tests/services/test_ppm_fields*.py`).
- `Inherited` built and compared in BPM lane inheritance: equality and generic use unchanged (Task 3 runs `tests/services/test_process_lane_orgs.py`).

---

### Task 1: Pin Ruff and require Python 3.12

**Files:**
- Modify: `backend/pyproject.toml:6` (`requires-python`), `:75` (`"ruff>=0.8.0"`)
- Modify: `mcp-server/pyproject.toml:10` (`requires-python`), `:50-51` (comment "the same floor as" → "the same pin as"; `"ruff>=0.8.0"`), `:72` (`target-version = "py311"`)
- Modify: `.github/workflows/ci.yml:279-280` (the comment names vulture only; `pip install "ruff>=0.8.0" "vulture==2.16"`)
- Modify: `.pre-commit-config.yaml:25` (`rev: v0.8.6`)
- Modify: `SETUP.md:258` ("The backend requires Python **3.11 or newer**") and `SETUP.md:290-291` ("`mutmut` and `vulture` are pinned on purpose": Ruff is pinned too)
- Modify: `backend/pyproject.toml:75` gets the comment "Pinned exactly: bump ci.yml and .pre-commit-config.yaml together."
- Test: `mcp-server/tests/test_vulture_gate.py`

**Interfaces:**
- Produces: the exact pin `ruff==0.17.6` and `target-version = "py312"` in `mcp-server/pyproject.toml` (the backend is already `py312`).

- [ ] **Step 1: Write the failing tests** in `mcp-server/tests/test_vulture_gate.py`, next to `test_ruff_has_the_backend_floor` (rename that one to `test_ruff_is_pinned_exactly_and_to_the_backend_version`):

```python
def test_ruff_is_pinned_exactly_and_to_the_backend_version():
    pin = _dev_pin("ruff")
    assert re.fullmatch(r"ruff==\d+(\.\d+)+", pin)
    assert pin == _dev_pin("ruff", REPO / "backend")


def test_ci_and_pre_commit_install_the_pinned_ruff():
    version = _dev_pin("ruff").removeprefix("ruff==")
    assert f'"ruff=={version}"' in CI.read_text(encoding="utf-8")
    assert f"rev: v{version}" in (REPO / ".pre-commit-config.yaml").read_text(encoding="utf-8")


def test_both_projects_require_python_312():
    for project in (_pyproject(), _pyproject(REPO / "backend")):
        assert project["project"]["requires-python"] == ">=3.12"
        assert project["tool"]["ruff"]["target-version"] == "py312"
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd mcp-server && python -m pytest tests/test_vulture_gate.py -q`
Expected: the three new tests FAIL (`ruff>=0.8.0` does not match; `py311`; `>=3.11`).

- [ ] **Step 3: Apply the pins and versions** listed under *Files* with the values of *Global Constraints*. `SETUP.md:258` becomes "The backend requires Python **3.12 or newer**." and keeps the rest of the sentence.

- [ ] **Step 4: Run to verify they pass**

Run: `cd mcp-server && python -m pytest tests/test_vulture_gate.py -q`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/pyproject.toml mcp-server/pyproject.toml mcp-server/tests/test_vulture_gate.py .github/workflows/ci.yml .pre-commit-config.yaml SETUP.md
git commit -m "Pin Ruff 0.17.6 and require Python 3.12"
```

### Task 2: The hook lints at the project's target

**Files:**
- Modify: `scripts/quality/python-check.cjs:27` and the three uses of `localTarget` (lines 42, 44, 48)
- Test: `scripts/quality/python-check.test.cjs`

**Interfaces:**
- Consumes: nothing from Task 1: the fixture copies the real `backend/pyproject.toml`, already `py312`.

- [ ] **Step 1: Write the failing test** in `scripts/quality/python-check.test.cjs`:

```js
test('lints at the target of pyproject.toml, so Python 3.12 syntax is valid', t => {
  const { write, check } = fixture(t);
  const file = 'backend/app/generic.py';
  write(file, 'class Box[T]:\n    item: T\n');
  const result = check(file);
  assert.doesNotMatch(result.stdout, /SyntaxError|invalid-syntax/, result.stdout);
  assert.equal(result.status, 0, result.stdout + result.stderr);
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `node --test scripts/quality/python-check.test.cjs`
Expected: the new test FAILS (py311 reports the type-parameter syntax as invalid).

- [ ] **Step 3: Remove `localTarget`** from `runRuff` and its three spreads, so Ruff reads `target-version` from `--config pyproject.toml`.

- [ ] **Step 4: Run the whole file**

Run: `node --test scripts/quality/python-check.test.cjs`
Expected: every test PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/quality/python-check.cjs scripts/quality/python-check.test.cjs
git commit -m "Hook lints at the project's Python target"
```

### Task 3: Switch on UP007, UP045, S106, B010, UP046

**Files:**
- Modify: `backend/pyproject.toml` `[tool.ruff.lint]` and `[tool.ruff.lint.per-file-ignores]` (lines 110-118)
- Modify: `mcp-server/pyproject.toml` `[tool.ruff.lint]` (line 76), new `[tool.ruff.lint.per-file-ignores]`
- Modify: `backend/app/services/ppm_fields.py:411` (B010)
- Modify: `backend/app/services/process_lane_orgs.py:21-29` (UP046)

**Interfaces:**
- Consumes: nothing; run after Tasks 1 and 2 so the local Ruff and hook match CI.
- Produces: `select` = `["E", "F", "I", "N", "W", "RET501", "S110", "S112", "S107", "UP007", "UP045", "S106", "B010", "UP046"]` in both files, the order later PRs append to.

- [ ] **Step 1: Prove the findings exist**

Run, from `backend/` and from `mcp-server/`: `ruff check . --select UP007,UP045,S106,B010,UP046 --statistics`
Expected: backend UP007 513 and UP045 4 (all under `alembic/versions/`), S106 63 (all under `tests/`), B010 1, UP046 1; mcp-server S106 24 (all under `tests/`).

- [ ] **Step 2: Configuration.** Append the five codes to `select` in both files. Backend: `"alembic/versions/*.py" = ["E501", "S110", "S112", "UP007", "UP045"]` (keep the comment) and `"tests/**" = ["S105", "S106", "S107"]` with the comment "Tests use fake credentials as arguments and defaults." mcp-server: add `[tool.ruff.lint.per-file-ignores]` with `"tests/**" = ["S105", "S106", "S107"]` and the same comment.

- [ ] **Step 3a: Test for the line B010 changes** in `backend/tests/services/test_ppm_fields_formula_forms.py`: `test_underscore_decimal_literal_keeps_its_source_digits` evaluates a formula with the literal `1_000.5` and asserts the result is `Decimal("1000.5")` exactly (it kills a mutant of `replace("_", "")`). Run it: PASS before and after Step 3 (behaviour does not change).

- [ ] **Step 3: B010** in `ppm_fields.py:411`: `node.decimal_value = Decimal(literal.replace("_", ""))  # type: ignore[attr-defined]` keeping the comment above it. The reader at line 669 (`getattr(node, "decimal_value", node.value)`) stays.

- [ ] **Step 4: UP046** in `process_lane_orgs.py`: `class Inherited[T]:` (still `@dataclass(frozen=True)`), drop `Generic` from the `typing` import. Keep the module-level `T = TypeVar("T")`: the functions below still use it (UP047 is PR 5).

- [ ] **Step 5: Verify**

Run from `backend/`: `ruff format . && ruff check .` and from `mcp-server/`: `ruff format --check . && ruff check .`
Expected: `All checks passed!` in both.
Run: `./scripts/test.sh tests/services/test_process_lane_orgs.py tests/services/test_ppm_fields.py tests/services/test_ppm_fields_formula_forms.py tests/services/test_bpm_reports.py tests/services/test_web_portals_bpm.py` (the last two cover lane inheritance on the BPM report and the public process pages; if they sit under `tests/api/`, use that path).
Expected: PASS.
Run from `backend/`: `pip install -e ".[dev]" --upgrade --upgrade-strategy eager` then `python -m mypy app/`.
Expected: `Success`.
Run: `cd mcp-server && python -m pytest tests/test_vulture_gate.py -q` → PASS.
From `backend/`: `printf 'from typing import Optional\n\nx: Optional[str] = None\n' | ruff check --stdin-filename alembic/versions/zz_check.py -` → clean (no file is created).
If `pre-commit` is installed: `pre-commit run ruff --all-files` → passes; otherwise note "pre-commit not installed, not run".

- [ ] **Step 6: Commit**

```bash
git add backend/pyproject.toml mcp-server/pyproject.toml backend/app/services/ppm_fields.py backend/app/services/process_lane_orgs.py backend/tests/services/test_ppm_fields_formula_forms.py
git commit -m "Switch on UP007, UP045, S106, B010 and UP046"
```

## Feature map coverage

The spec's rows for 16, 11, 23, 25, 39 and 42 belong to later PRs. PR 1 touches 12 and 27 (`ppm_fields.py`), 13 (`process_lane_orgs.py`), 43 and 44 (versions).

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 12 PPM / Initiatives | 27 Calculations (12→27, 27→12) | `ppm_fields.py` sets the same attribute without `setattr`; formula results unchanged, proved by the PPM field tests and the new `1_000.5` test | 3 |
| 12 PPM / Initiatives | 10, 32, 4, 1, 28, 29, 2, 24, 21, 34 (12→); 1, 2, 3, 23, 32, 37, 41 (→12) | Nothing: only the formula parser's internal attribute changes form | 3 |
| 13 BPM | 4, 3, 28, 29, 21, 10 (13→); 2, 14, 46 (→13) | Nothing: `Inherited` changes declaration form only; `test_process_lane_orgs.py` | 3 |
| 13 BPM | 32 Web portals (32→13) | Nothing: the public process pages read `inherited_organizations` built from `Inherited`; `test_web_portals_bpm.py` | 3 |
| 43 MCP server | 30 Live updates (30→43), 42 Extensions (42→43) | Python 3.12 minimum and the pinned Ruff; no tool, contract, session or extension call changes | 1, 3 |
| 44 Deploy | 30 Live updates (30→44) | Nothing: every image already runs Python 3.12; no dependency, variable or replica change | 1 |
