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
2. `from exc`, never `from None`: the cause stays in the server log. No `detail` gains the text of `exc` (an SSO or catalogue error text must not leak to the client).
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

- [ ] **Step 1:** In `test_sso_service.py`, one test per `except` branch of `exchange_code_for_claims` (or the function that holds lines 232-348) that the file does not already drive to its `raise`: assert the status code, the exact `detail`, and `isinstance(excinfo.value.__cause__, <the caught type>)`. The cause assertion is what fails before the change. Branches: provider misconfigured (`ValueError`, 500), discovery failure (502), `httpx.ConnectError` (502), `httpx.HTTPError` (502), `jwt.InvalidIssuerError` (401), `jwt.InvalidAudienceError` (401), any other verification error (401). Reuse the file's existing fakes for the HTTP client and `jwt`.
- [ ] **Step 2:** `./scripts/test.sh tests/services/test_sso_service.py` → the new `__cause__` assertions FAIL (`__cause__` is `None`).
- [ ] **Step 3:** In every listed `except`, bind the exception (`except ValueError as exc:`, `except Exception as exc:`, …; `sso_service.py:238` already binds it) and end the `raise HTTPException(...)` with `from exc`. Change nothing else on those lines.
- [ ] **Step 4:** `cd backend && ruff check --select B904 .` → no findings. `./scripts/test.sh tests/services/test_sso_service.py tests/services/test_sso_service_exact.py tests/api/test_auth_sso_callback.py tests/api/test_auth.py tests/api/test_auth_extended.py tests/api/test_bpm.py tests/api/test_catalogue_update_routes.py` → PASS.
- [ ] **Step 5:** Commit "Chain exceptions raised inside an except block (B904)".

### Task 2: S105, nine false positives read one by one (E26)

**Files:** `backend/app/api/v1/servicenow.py:515-527`, `backend/app/api/v1/auth.py:167`, `backend/app/api/v1/mcp_sessions.py:52`, `backend/app/schemas/auth.py:34`, `backend/app/services/proxy_auth_service.py:64`, `mcp-server/turbo_ea_mcp/oauth.py:263,266,269`.

None is a secret. What each is, and what it gets:

| Line | What the string is | Fix |
|---|---|---|
| `servicenow.py:521,526` | `"--------"`, the mask the API returns for a stored secret | module constant `_SECRET_MASK = "--------"`, used in both comparisons |
| `auth.py:167` | an error message | `# noqa: S105 -- an error message, not a secret` |
| `mcp_sessions.py:52`, `schemas/auth.py:34` | the OAuth token type `"bearer"` | `# noqa: S105 -- the OAuth token type, not a secret` |
| `proxy_auth_service.py:64` | an HTTP header name | `# noqa: S105 -- a header name, not a secret` |
| `oauth.py:263,266` | public token prefixes `tea1a.` / `tea1r.` | `# noqa: S105 -- a public token prefix, not a secret` |
| `oauth.py:269` | the token kind `"access"` | `# noqa: S105 -- a token kind, not a secret` |

- [ ] **Step 1:** Write `test_update_keeps_a_stored_secret_when_the_mask_comes_back` in `backend/tests/api/test_servicenow.py`, beside the tests of the connection update route: create a basic-auth connection with a password, PATCH it with `password="--------"`, decrypt the stored credentials and assert the original password.
- [ ] **Step 2:** Run it → PASS (it pins behaviour before the refactor).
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
- [ ] **Step 4:** In the spec: add `(#161)` to the PR 5 row of *Order of work*; add owner's decision 8, "**Subprocess calls in tests are exempt** (2026-12-13): `tests/**` ignores S603 and S607 in both `pyproject.toml` files; the rules stay on product code."; correct E28 to 19 and E29 to 9 with "configuration only (decision 8)".
- [ ] **Step 5:** Commit "Enforce Ruff B904, S105, S603 and S607 (quality PR 6)".

### Task 4: the chain before the PR

- [ ] **Step 1:** `code-simplifier`, then the tests of the files it touched.
- [ ] **Step 2:** `code-reviewer`; every finding fixed, Minor included, each with its test.
- [ ] **Step 3:** `node .claude/hooks/security-review.cjs snapshot`, `security-reviewer`, fixes, `record`.
- [ ] **Step 4:** Fresh agent: final diff against `.claude/rules/` (`public-access.md`, `ai-and-integrations.md`, `mcp-server.md`, `testing-ci.md`, `api-contracts.md`), the feature map rows below, Trail learnings, and `CLAUDE.md` = `AGENTS.md`. The Ruff list in `CLAUDE.md` / `AGENTS.md` (Backend Conventions) gains the four codes: propose the exact line to the owner, one file at a time.
- [ ] **Step 5:** Ask the owner about learnings; `trail check`; push; open the PR with the template. No VAPT: no route, table, permission or session code changes (B904 in `auth.py` and `sso_service.py` adds `from exc` only; say so in the PR).

## Feature map coverage

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 33 Users, roles, auth, SSO | 32 Web portals (portal SSO gate and callback call the SSO service) | Nothing a caller sees: the same `HTTPException` status and detail, now with `__cause__` set | 1 |
| 33 Users, roles, auth, SSO | 40 Custom locales, 8 Data quality | Nothing: the language validation and the rescore paths are not on the touched lines | - |
| 5 Stakeholders | 33 Users & auth | Nothing: permission keys untouched | - |
| 13 BPM | 4, 3, 28, 29, 21, 10 | Nothing: only the BPMN upload's 400 gains a cause | 1 |
| 15 Reference catalogues | 1 Cards & inventory | Nothing: the three catalogue fetch routes keep their 502; the import path is untouched | 1 |
| 41 AI & ServiceNow | 10, 1, 12, 42 | Nothing: the sync is untouched; the connection update compares with a named mask instead of a literal | 2 |
| 43 MCP server | 30 Live updates, 42 Extensions | Nothing: three comments in `oauth.py` | 2 |
| 39 REST / OpenAPI | - | Nothing: no route or schema changes, the spec is not regenerated | 2 |
