# Software quality PR 3 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ruff rules B017, S108, S324, UP041, UP018, UP034 and UP031 are at zero in `backend/` and `mcp-server/` and enforced by CI.

**Architecture:** Eight findings, seven in tests and one in product code (`xlsx_parser.py`, S324). Each finding is fixed by hand or by Ruff's safe autofix; then the seven codes join `select` in both `pyproject.toml`. The S324 line keeps the same digest, so the comment ids the LeanIX importer stores do not move.

**Tech Stack:** Ruff 0.17.6, pytest.

**Spec:** `docs/superpowers/specs/2026-12-11-software-quality-zero-lint-warnings-design.md` (PR 3: E17, E18, E19, E08, E10).

## Global Constraints

- Counted on 2026-12-12 with Ruff 0.17.6, `--target-version py312`: backend 8, MCP 0.
- Each rule code goes into `select` in `backend/pyproject.toml` **and** `mcp-server/pyproject.toml`, same order (the mirror).
- Proof: `ruff check` clean in `backend/` and `mcp-server/`, and 0 findings for the seven codes.
- No `/VERSION` bump, no `CHANGELOG.md` entry: no behaviour change.
- A mutation survivor is answered with a test, never with a pragma.
- Board: L22, L24, L25, L26, L33 move to `DONE` after the merge.

## Review Focus

1. `_synth_comment_id` is the `source_id` of an imported comment, the identity-map key (`platform-migration.md`): the digest must be byte-identical, or a re-upload duplicates every comment.
2. A mutant that turns `usedforsecurity=False` into `True` or drops it changes no output on CI; only a test that looks at the call kills it.
3. `pytest.raises(Exception)` in the BPMN test also passes on a bug that raises `TypeError`; the parser raises `xml.etree.ElementTree.ParseError` (via defusedxml).
4. UP034 autofix on `list((await …))` must leave the call intact.
5. UP031: the body in `test_cost_history_api.py` is raw JSON text with `{}`; an f-string needs doubled braces.

---

### Task 1: S324, the one product line

**Files:**
- Modify: `backend/app/services/migration/sources/leanix/xlsx_parser.py:678`
- Test: `backend/tests/services/test_migration_leanix_xlsx_parser_exact.py`

- [ ] **Step 1:** Add two tests.
  - `test_comment_id_digest_is_stable`: `_synth_comment_id("fs-app-1", datetime(2024, 5, 1, 9, 30, tzinfo=UTC), "Ada", "Looks good", 2) == "fs-app-1:2024-05-01T09:30:00+00:00:msg:a29f5595cbe6"` and `_synth_comment_id("fs-app-1", None, "", "A", 3, reply=True) == "fs-app-1:na:reply:e76689408543"` (values computed from the code before the change).
  - `test_comment_id_hash_is_not_for_security`: `monkeypatch` `hashlib.md5` in the module with a wrapper that records its kwargs and delegates; assert `usedforsecurity is False`.
- [ ] **Step 2:** Run both: the first PASSES, the second FAILS (no kwarg).
- [ ] **Step 3:** `hashlib.md5(digest_input.encode("utf-8"), usedforsecurity=False)`; add one line to the docstring: the hash only builds an id.
- [ ] **Step 4:** `./scripts/test.sh tests/services/test_migration_leanix_xlsx_parser_exact.py tests/services/test_migration_leanix_xlsx_parser.py` → PASS.

### Task 2: the seven test findings

**Files:**
- `backend/tests/services/test_bpmn_parser.py:364` (B017): `pytest.raises(ET.ParseError)`, `ET` from `xml.etree.ElementTree`.
- `backend/tests/services/test_seams.py:153` (S108): `src.parse(str(tmp_path / "x.json"))`, `tmp_path` fixture added to the test.
- `backend/tests/api/test_auth_extended.py:199` (UP018), `backend/tests/api/test_bo_relationship_api.py:1636` (UP034), `backend/tests/core/test_idle_stream_release.py:127,231` (UP041 ×2): `ruff check --select UP018,UP034,UP041 --fix` on the three files; read the diff.
- `backend/tests/api/test_cost_history_api.py:150` (UP031): an f-string with doubled braces, same text.

- [ ] **Step 1:** Apply the fixes.
- [ ] **Step 2:** `./scripts/test.sh tests/services/test_bpmn_parser.py tests/services/test_seams.py tests/api/test_auth_extended.py tests/api/test_bo_relationship_api.py tests/core/test_idle_stream_release.py tests/api/test_cost_history_api.py` → PASS.

### Task 3: enforce

**Files:** `backend/pyproject.toml:112-115`, `mcp-server/pyproject.toml:76-79`

- [ ] **Step 1:** Add `"B017", "S108", "S324", "UP041", "UP018", "UP034", "UP031"` to both `select` lists.
- [ ] **Step 2:** `ruff format --check . && ruff check .` in `backend/` and `mcp-server/` → clean; `cd mcp-server && venv/Scripts/python -m pytest tests/test_vulture_gate.py -q` → PASS (mirror).
- [ ] **Step 3:** One commit per task, in order: "Mark the LeanIX comment-id hash as not for security", "Fix the B017, S108 and UP findings in the backend tests", "Enforce B017, S108, S324, UP041, UP018, UP034 and UP031".

## Feature map coverage

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 37 Platform migration | 10 Costs | Nothing: cost fields of an import are recomputed as before | 1 |
| 37 Platform migration | 12 PPM / Initiatives | Nothing: the timeline mapping is not touched | 1 |
| 37 Platform migration (comments) | identity map | Same digest, pinned by a test, so `source_id` of every comment is unchanged | 1 |
| Tests of 10, 13, 17, 30, 33, 37 | - | Test code only; no product behaviour moves | 2 |
| Ruff configuration | - | Seven codes enforced in both projects | 3 |

Rule files read: `platform-migration.md`, `testing-ci.md`.

## Agent's calls

- S324 is fixed with `usedforsecurity=False`, not by changing the hash: a new hash would change every stored comment `source_id`.
- The mutation-killing test patches `hashlib.md5`: it is the only way to see the kwarg on a non-FIPS runner.
- B017 names `ParseError` from the standard library: defusedxml re-raises the stdlib class.
