# Software quality PR 6 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ruff rules B904, S105, S603 and S607 are at zero and enforced by CI in `backend/` and `mcp-server/`.

**Architecture:** 22 places in product code and one configuration line. B904 (13, all backend) chains each exception raised inside an `except` to the one it answers, with `from exc`; no response changes. S105 (6 backend, 3 MCP) is nine false positives read one by one: two disappear by naming the ServiceNow mask, seven take a `noqa` with the reason. S603 (19) and S607 (9) are all in `backend/tests/`, where a test starts git, bash or docker on arguments it builds itself: the owner exempted `tests/**` from both (2026-12-13), as decision 3 did for S105/S106. Then the four codes join `select`.

**Tech Stack:** Ruff 0.17.6 (Python 3.12), pytest, mypy.

**Spec:** `docs/superpowers/specs/2026-12-11-software-quality-zero-lint-warnings-design.md` (PR 6: E22, E28, E29, E26).

## Global Constraints

- Recounted on 2026-12-13, Ruff 0.17.6: backend B904 13, S105 6, S603 19, S607 9 (S603/S607 on 20 lines, all under `tests/`); MCP S105 3 (`turbo_ea_mcp/oauth.py:263,266,269`), nothing else. The spec counted 18 S603 and 8 S607 on 2026-12-11.
- Each Ruff code goes into `select` in `backend/pyproject.toml` **and** `mcp-server/pyproject.toml`, in the same order (the mirror test).
- `tests/**` gains `S603` and `S607` in `per-file-ignores` of both `pyproject.toml` files (owner, 2026-12-13). No test file is edited for these two rules.
- A `noqa` carries its reason on the line and is listed in the PR description (owner's decision 1). It is used only on a proven false positive.
- No behaviour change: every status code and every `detail` text stays byte-identical. No `/VERSION` bump, no changelog entry. A behaviour change stops and asks the owner.
- No route, schema or OpenAPI change: `token_type: str = "bearer"` keeps its default, so `docs/api/openapi.json` is not regenerated.
- A mutation survivor is answered with a test. A reasoned `# pragma: no mutate, <reason>` only for an equivalent mutant, listed in the Test Plan (testing-ci.md).
- Proof: `ruff format --check . && ruff check .` clean in `backend/` and `mcp-server/`; `python -m mypy app/` clean.
- Board after the merge: L11, L12, L14 and L7 move to `DONE`.

## Review Focus

1. B904 must not change what a client sees: `HTTPException(...) from exc` carries the same status and detail; only `__cause__` is set, and FastAPI never serialises it.
2. `from exc`, never `from None`: the cause stays in the server log. No `detail` gains the text of `exc`. One already carries it, `sso_service.py:239` (`f"SSO provider misconfigured: {exc}"`): pre-existing, not a B904 line, not changed here.
3. The ServiceNow mask: the constant holds exactly `"--------"` (eight hyphens), byte-identical to the literal the route compares with today (no other file in `backend/app` or `frontend/src` holds it, checked 2026-12-13). A different value would let a client's mask overwrite a stored password.
4. Each `noqa: S105` sits on the line Ruff reports, after `ruff format`: a line the formatter splits moves the comment.
5. The tests exemption is `tests/**` only: S603 and S607 stay active on `app/` and `turbo_ea_mcp/`, where a finding would be real.

---

### Task 1: B904, chain the exceptions raised in an `except` (E22)

**Files:**
- `backend/app/api/v1/auth.py:1287,1584` (`except ValueError:` around `_validate_password_strength`)
- `backend/app/api/v1/bpm.py:351`
- `backend/app/api/v1/capability_catalogue.py:124`, `process_catalogue.py:107`, `value_stream_catalogue.py:104`
- `backend/app/services/sso_service.py:238,254,279,288,309-344` (seven `raise HTTPException` in `except` blocks)
- `backend/tests/services/test_sso_service.py` (new tests, Step 1)

- [ ] **Step 1:** Tests first.
  - `tests/services/test_sso_service.py:279-370` already drives all seven branches to their `raise` (`test_provider_misconfiguration_is_500` … `test_any_other_verification_error_is_401`): add `assert isinstance(exc.value.__cause__, <the caught type>)` to each of the seven (`ValueError`, the discovery error the test injects, `httpx.ConnectError`, `httpx.HTTPError`, `jwt.InvalidIssuerError`, `jwt.InvalidAudienceError`, the error the last test injects).
  - `POST /bpm/processes/{id}/diagram/import` (`bpm.py:336`) has no test at all. In `tests/api/test_bpm.py` add `test_import_rejects_a_file_that_is_not_bpmn` (upload `b"<not-bpmn"` → 400, `detail == "Invalid BPMN 2.0 XML file"`) and `test_import_is_refused_without_the_permission` (a viewer → 403, or 404 if `CardReadScope` hides the process), on the pattern of the file's tests of `PUT …/diagram`.
  - The two weak-password 400s (`auth.py:1287,1584`) are reached by `tests/api/test_auth_extended.py` and `tests/api/test_password_reset.py:278`; add to each the assertion that `detail` starts with `"Password does not meet strength requirements"` if it is not there.
- [ ] **Step 2:** `./scripts/test.sh tests/services/test_sso_service.py tests/api/test_bpm.py` → the seven `__cause__` assertions FAIL (`__cause__` is `None`); the two BPM tests PASS (they pin a route that had no test; nothing about them changes with the fix).
- [ ] **Step 3:** In every listed `except`, bind the exception (`except ValueError as exc:`, `except Exception as exc:`, …; `sso_service.py:238` already binds it) and end the `raise HTTPException(...)` with `from exc`. Change nothing else on those lines.
- [ ] **Step 4:** `cd backend && ruff check --select B904 .` → no findings. `./scripts/test.sh tests/services/test_sso_service.py tests/services/test_sso_service_exact.py tests/api/test_auth_sso_callback.py tests/api/test_auth.py tests/api/test_auth_extended.py tests/api/test_password_reset.py tests/api/test_bpm.py tests/api/test_catalogue_update_routes.py` → PASS.
- [ ] **Step 5:** Commit "Chain exceptions raised inside an except block (B904)".

### Task 2: S105, nine false positives read one by one (E26)

**Files:** `backend/app/api/v1/servicenow.py:515-527`, `backend/app/api/v1/auth.py:167`, `backend/app/api/v1/mcp_sessions.py:52`, `backend/app/schemas/auth.py:34`, `backend/app/services/proxy_auth_service.py:64`, `mcp-server/turbo_ea_mcp/oauth.py:263,266,269`.

None is a secret. What each is, and what it gets:

| Line | What the string is | Fix |
|---|---|---|
| `servicenow.py:521,526` | `"--------"`, a placeholder a client may send back for a secret it never received (the API never returns credentials); the route ignores it | module constant `_SECRET_MASK = "--------"`, used in both comparisons |
| `auth.py:167` | an error message | `# noqa: S105 -- an error message, not a secret` |
| `mcp_sessions.py:52`, `schemas/auth.py:34` | the OAuth token type `"bearer"` | `# noqa: S105 -- the OAuth token type, not a secret` |
| `proxy_auth_service.py:64` | an HTTP header name | `# noqa: S105 -- a header name, not a secret` |
| `oauth.py:263,266` | public token prefixes `tea1a.` / `tea1r.` | `# noqa: S105 -- a public token prefix, not a secret` |
| `oauth.py:269` | the token kind `"access"` | `# noqa: S105 -- a token kind, not a secret` |

- [ ] **Step 1:** Write `test_update_keeps_a_stored_secret_when_the_mask_comes_back` in `backend/tests/api/test_servicenow.py`, beside the tests of the connection update route: create a basic-auth connection with a password, PATCH it with `password="--------"`, decrypt the stored credentials and assert the original password. Write its OAuth twin, `test_update_keeps_a_stored_client_secret_when_the_mask_comes_back` (`client_secret="--------"` on an oauth2 connection): line 526 has no test today, and a `!=` → `==` mutant on it would survive.
- [ ] **Step 2:** Run both → PASS (they pin behaviour before the refactor).
- [ ] **Step 3:** Add `_SECRET_MASK` and use it; if Ruff still reports S105 on a comparison against the constant, keep the constant and add `# noqa: S105 -- compares with the mask, not a secret` on that line. Add the seven `noqa` comments of the table. Write the reason after ` -- `, as the `S104` one does in `mcp-server/turbo_ea_mcp/server.py:10273`.
- [ ] **Step 4:** `ruff format . && ruff check --select S105 .` in `backend/` and `mcp-server/` → no findings; the Step 1 test and `cd mcp-server && python -m pytest tests -q -k oauth` → PASS.
- [ ] **Step 5:** Commit "Answer the nine S105 false positives".

### Task 3: enforce the four rules, exempt the tests from S603/S607 (E28, E29)

**Files:** `backend/pyproject.toml`, `mcp-server/pyproject.toml`, the spec.

- [ ] **Step 1:** In both `pyproject.toml` files append a `select` line `"B904", "S105", "S603", "S607",` after the PR 5 line, and change the tests entry to:

```toml
# Tests use fake credentials as arguments and defaults, and start git, bash and
# docker on arguments the test builds itself.
"tests/**" = ["S105", "S106", "S107", "S603", "S607"]
```

- [ ] **Step 2:** `ruff format --check . && ruff check .` in `backend/` and in `mcp-server/` → clean. `ruff check --select S603,S607 app` (backend) and `ruff check --select S603,S607 turbo_ea_mcp` (MCP) → no findings: the rules are live on product code.
- [ ] **Step 3:** `cd mcp-server && python -m pytest tests/test_vulture_gate.py -q` (the mirror test) → PASS. `cd backend && python -m mypy app/` → Success.
- [ ] **Step 4:** In the spec: add `(#161)` to the PR 5 row of *Order of work*; add owner's decision 8, "**Subprocess calls in tests are exempt** (2026-12-13): `tests/**` ignores S603 and S607 in both `pyproject.toml` files; the rules stay on product code."; correct E28 to 19 and E29 to 9 with "configuration only (decision 8)"; correct the PR 6 row of *Order of work* to 19 backend, 3 MCP, 22 places; add this plan's feature-map rows (33, 13, 15, 41, 43) to the spec's `## Feature map coverage`; and reword the sentence at spec:238 so it says what happens (the Ruff list in `CLAUDE.md` / `AGENTS.md` is updated by each PR, after the owner's yes).
- [ ] **Step 5:** Commit "Enforce Ruff B904, S105, S603 and S607 (quality PR 6)".

### Task 4: the chain before the PR

- [ ] **Step 1:** `code-simplifier`, then the tests of the files it touched.
- [ ] **Step 2:** `code-reviewer`; every finding fixed, Minor included, each with its test.
- [ ] **Step 3:** `node .claude/hooks/security-review.cjs snapshot`, `security-reviewer`, fixes, `record`.
- [ ] **Step 4:** Fresh agent: final diff against `.claude/rules/` (`public-access.md`, `card-read-scope.md`, `bpm.md`, `settings-and-seed.md`, `value-chain.md`, `ai-and-integrations.md`, `mcp-server.md`, `testing-ci.md`, `api-contracts.md`, `vapt.md`), the feature map rows below, Trail learnings, and `CLAUDE.md` = `AGENTS.md`. The Ruff list in `CLAUDE.md` / `AGENTS.md` (Backend Conventions) gains the four codes: propose the exact line to the owner, one file at a time.
- [ ] **Step 5:** Ask the owner about learnings; `trail check`; push; open the PR with the template. VAPT: `.claude/rules/vapt.md` asks for it when a PR touches auth or session code, and this one edits `auth.py`, `sso_service.py`, `mcp_sessions.py`, `schemas/auth.py` and `proxy_auth_service.py` (`from exc` and comments only). The owner decides before the PR whether to run the `vapt` agent or waive it; the answer goes in the PR description.

## Feature map coverage

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 33 Users, roles, auth, SSO | 33→40, 33→8; 5→33, 32→33 | Nothing a caller sees: the portal SSO gate and callback get the same `HTTPException` status and detail, now with `__cause__` set; language validation, rescore and permission keys are not on the touched lines | 1 |
| 13 BPM | 13→4, 3, 28, 29, 21, 10; 2→13, 14→13, 32→13, 46→13 | Review finding: a BPMN upload that is not UTF-8 is now a 400 instead of a 500 (regression test in `test_bpm.py`); the 400 also gains a cause. The parser is untouched | 1 |
| 15 Reference catalogues | 15→1; 3→15, 25→15 | Nothing: the three catalogue fetch routes keep their 502; import, principles and regulations are untouched | 1 |
| 41 AI & ServiceNow | 41→10, 1, 12, 42; 25→41, 34→41, 40→41 | Nothing: the sync and the AI provider layer are untouched; the connection update compares with a named constant instead of a literal | 2 |
| 43 MCP server | 30→43, 42→43 | Nothing: three comments in `oauth.py` | 2 |
| 39 REST / OpenAPI | - | Nothing: no route or schema changes, the spec is not regenerated | 2 |
