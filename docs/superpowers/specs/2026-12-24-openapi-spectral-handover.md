# OpenAPI, API access and delivery checks — engineering handover

**Checkpoint on 24 December 2026.** This is a record of work and evidence for the next session. It does not approve any new feature, release or change of permissions.

## Start here

The owner requested a local commit and a handover. Stop before publishing. The work belongs to `fix/weekly-docker-scout` in the Codex clone. Locate its existing worktree with `git worktree list`. Do not start a parallel implementation on a new branch. No PR, push, deployment, merge to main, Trail note or mutation run was requested for this checkpoint. The owner wants a single PR when work resumes.

| Reference | What it contains |
| --- | --- |
| `4e3d72769` | Historical branch point, merge of PR 205. |
| `652cd0182` | Docker Scout scheduling, GeoNames, quality documentation and dependency automation. |
| `73aba1d41` | API authentication documentation, invitation and password reset flow, Mailpit and related tests. |
| `e4158d8b7` | Settings, logo and publication access, request limits, generated API, local Spectral rules, regression tests and the scoped Gitleaks exception. |
| `864abfb6f` | Last observed `origin/main` after PR 214. At fetch the branch was missing 47 commits. The owner paused publication before integration. Fetch again before using this comparison. |

The branch was tested on its own base. Run `git log --oneline origin/main..HEAD` to locate the handover commit itself. Integrating main, rechecking behaviour and the complete pre-PR reviews remain separate tasks. Keep other checkouts and the protected local instance untouched. Do not copy secrets, test journals, real mail, raw reports or environment configuration into Git.

## Decisions and implementation

### Delivery tooling

- Docker Scout supplements Trivy. [Docker publish](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/.github/workflows/docker-publish.yml) runs Scout on the Monday 06:00 UTC scheduled rebuild for the verified image digests of db, backend, frontend, nginx and mcp-server. HIGH and CRITICAL findings go to GitHub code scanning. Scout is advisory, requires the two Docker Hub secrets and is absent from the separate published-image scan to avoid duplicate reports. Keep the existing signing and Trivy gates. No Docker Hub repository migration or Scout dashboard enrollment was requested.
- The [monthly dependency workflow](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/.github/workflows/dependency-bump.yml) includes [GeoNames](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/scripts/update_geonames.py) with bpmn-js and the other dependency updates. Keep the pinned source version, deterministic offline asset generation and the updater tests. The owner chose to retain world-atlas and its Natural Earth geography. The project still serves maps without a GIS server.
- The [README](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/README.md#software-quality-and-security) groups static analysis, dependency and image checks, automated tests with thresholds, and dynamic testing. Preserve newer lint tables from main. The exact Spectral exceptions live in the ruleset.

### Authentication and publication boundaries

1. FastAPI could not infer credentials read directly from the request. This explained the initial report of 800 operations without declared authentication. [The generator](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/backend/app/openapi.py) now expresses bearer and cookie alternatives, optional users, publication sessions, the MCP service credential, signed operations and the event stream. See [schema tests](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/backend/tests/services/test_openapi_security.py). Documentation alone never authenticates a caller.
2. The 58 admin-scheme findings assumed an admin-specific credential. The application uses the same credentials and checks roles and permissions separately. Only the admin-scheme rule is disabled globally for this reason. Keep the [RBAC guard](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/backend/tests/services/test_admin_rbac_guard.py) and [route guard](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/backend/tests/services/test_route_auth_guard.py). Keep the 11 pre-login write exceptions and 11 read exceptions confined to their documented operations. Two extension reads remain flagged.
3. Two credential-in-URL findings led to a real contract change. Email links carry the token in a fragment. The client removes the token from browser history and sends it in a POST body. The backend stores digests and enforces single use. Setup expires after 24 hours and reset after one hour. The owner confirmed no outstanding invitations required migration. Old query-string links may need reissuing. No database migration was introduced. See [password links](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/backend/app/core/password_links.py), [browser handling](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/frontend/src/features/auth/usePasswordLink.ts) and [API tests](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/backend/tests/api/test_password_links.py).
4. Of the original 23 settings reads, 18 were moved behind authentication. The login page uses a minimal branding response. Application title, date format, favicon, login branding and logo remain available where needed without signing in. The full bootstrap requires a session. Verify anonymous and signed-in page loading separately.
5. The ordinary card logo route checks access. A public portal uses its own scoped logo route with publication and card visibility checks. A bundled brand icon is a different public resource. The owner explicitly retained the existing five-minute cache policy. See [logo access](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/backend/app/services/card_logo_access.py). The MCP client still reads the card through its authorized API.
6. SSO-protected diagram and portal gates expose sign-in information while withholding names until the protected content is accessible. Browser tests use a simulated provider. A live enterprise identity provider has not been validated by these tests.
7. Health remains public for availability probes. MCP status remains public for pre-authentication compatibility and only exposes flags. No assumption that the standard MCP protocol requires this endpoint was made. At the end of the Spectral work, **remind the owner to test the MCP switch** against both a new connection and an existing session, then restore the original state. Do not change the protected instance to perform that check.

### How string limits were selected

Read [OpenAPI checks](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/dev/OPENAPI.md) and [the contract rule](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/.claude/rules/api-contracts.md). Generated JSON is disposable. Durable changes belong in request and response models, route validation, or explicit generation helpers.

| Case | Decision and reason |
| --- | --- |
| Existing validator or column | Document proven bounds. Use metadata only when the actual parser, storage or serializer already guarantees the claim. Inspect normalized and composite values separately. |
| Nullable or nested identifiers | Local Spectral logic traverses alternatives and array items. It keeps numeric identifiers visible while removing 28 incorrect findings on optional fields. |
| Binary upload | The local string limit rule accepts an explicit positive byte cap only for binary files. The corresponding handler must enforce the same cap. |
| Sensitive fields | The owner chose precise schema exceptions for 4 password, 3 invitation/reset token, 3 SSO code and 3 SSO return URL findings. The exceptions do not establish runtime limits. |
| Email | Enforce 254 UTF-8 bytes where agreed. Keep normalization, tests for non-ASCII input and the original database schema. |
| Public reads | The 12 public findings included brand icon lookup and portal filters, card logos and BPM flow paths. Four of these 12 also belong to the 433-ID inventory. Count them once. |
| UUID | Accept up to 45 input characters including the URN prefix. Canonical serialization uses 36. A parser can discard extra hyphens, so check the original length first. Preserve existing status codes and authorization order. |
| Other IDs | Stream ID uses 43. BPMN element IDs use 200 across the URL, drafts and XML import. Catalogue codes use 100 and ArchiMate operation digests 64. TurboLens proposed card keys may be provisional strings, bounded at 500. |
| Filters and batches | The 14 single filters use the existing 400, concealed 404 or 422 conventions. Normalize dependency-report URNs before lookup. CSV accepts 65,535 characters total, with a separate per-ID check and an existing 500-item cap for relations. The frontend and MCP fetch cards in chunks of 200. A proxy may have a smaller URL budget. |

The last 87 are **42 single fields + 7 bulk fields + 35 lists + 3 CSV filters**. All seven bulk fields were included. Card creation validates the parent per row. Tag operations check the card and each tag. Stakeholder operations check the card, user and assignment. Relation references check each endpoint. The shared parent in a bulk update applies to every row, so an invalid update fails the request. Keep item-level error handling where partial success is supported. Preserve ignored invalid risk card links without dropping the valid links.

### Size decisions for diagrams, previews and migration

The original 13 Spectral findings cover the first five rows. DrawIO uses a nested XML field in a generic object and was checked separately.

| Request fields | Limit | Behaviour |
|---|---|---|
| ArchiMate sync preview and apply `snapshot_xml`, validation `xml` (3) | 10 MiB UTF-8 | Keep HTTP 200 with `valid=false` and `too_large` for oversized input on the validation endpoint. |
| BPMN save, draft create and update `bpmn_xml`, import `file` (4) | 10 MiB UTF-8 | Apply the same cap to the uploaded file and the XML in JSON. |
| BPMN save, draft create and update `svg_thumbnail` (3) | 10 MiB UTF-8 | Skip an oversized preview and keep the flow. |
| Saved report create and update `thumbnail` (2) | 2 MiB | Count the full encoded PNG data URL. Keep the report if the new preview is too large. |
| LeanIX migration upload `file` (1) | 40 MiB | Bound the uploaded XLSX bytes. This does not cap the size of expanded workbook data. |
| DrawIO `data.xml` | 10 MiB UTF-8 | Check XML at write time for both standard and ArchiMate notation. |

The default Nginx request limit remains 21 MiB. Both HTTP and HTTPS allow 41 MiB for the migration upload and 32 MiB for BPMN diagram saves and draft writes. Check any external ingress separately.

The 10 MiB ArchiMate decision follows 18 isolated browser trials on synthetic XML at 5, 10 and 20 MiB with 100 or 500 nodes visible. The 20 MiB cases opened in 3.37–5.17 seconds and used 541–607 MiB of additional renderer memory (medians per scenario). These measurements predate the change to parse import warnings and the model together. They exclude the network, database and card synchronization.

After the single-pass parser change, an offline Chrome run per case measured the editor engine on synthetic models. Memory is the increase in peak renderer working set relative to the empty editor.

| XML | Visible nodes | Time to open | Open peak | Full cycle peak |
| --- | ---: | ---: | ---: | ---: |
| 5 MiB | 100 | 994 ms | +96 MiB | +172 MiB |
| 10 MiB | 100 | 1448 ms | +146 MiB | +327 MiB |
| 10 MiB | 500 | 1727 ms | +212 MiB | +367 MiB |

Zoom, rename, undo, redo, export and reopen worked in all three cases. Export matched the original XML byte for byte except for a same-length rename. A larger edit can exceed the cap on save. The 20 MiB file exceeded the input limit before parsing. These are individual observations, not timing guarantees or database tests.

The post-integration scan (620 paths) closed all 13 size findings. Input string limits fell from 225 to 212. Another 557 concern responses. Overall, Spectral went from 7,744 to 7,738 findings (3,959 errors and 3,779 warnings). Documenting five HTTP 413 responses exposed five rate-limit findings. Declaring the two DrawIO XML inputs exposed two string-restricted warnings. Both rules remain active. Check actual response headers and accepted XML before adding any constraints to the contract.

## Evidence and open findings

These measurements refer to the branch before integration with main. The generated schema had 618 paths and 801 operations. Two consecutive exports were byte-identical. Use a new scan after any merge, generator change or package update. Spectral reports schema findings, not a count of confirmed vulnerabilities.

| Checkpoint | Open string-limit findings |
| --- | ---: |
| After numeric ID rule correction | 2,535 |
| Existing evidence and explicit exceptions | 1,474 |
| Email | 1,473 |
| Public reads | 1,461 |
| 151 UUIDs | 1,310 |
| 175 path UUIDs and the stream ID | 1,134 |
| BPMN element | 1,133 |
| 14 query UUIDs | 1,119 |
| Final 87 | 1,032 |

The last comparison removed 87 errors and 3 warnings, with no added findings. Only the 87 selected schema locations changed. The previous total was 10,654. The latest count is **10,564 findings, comprising 3,590 errors and 6,974 warnings**.

| Error rule | Count | Warning rule | Count |
| --- | ---: | --- | ---: |
| rate-limit | 1,482 | string-restricted | 2,020 |
| string-limit | 1,032 | rate-limit-responses-429 | 1,604 |
| array-limit | 392 | define-error-responses-500 | 1,604 |
| integer-format | 392 | define-error-responses-401 | 1,600 |
| integer-limit | 292 | define-error-validation | 144 |
| | | read-restricted | 2 |

[Portable inventory of remaining string findings](2026-12-24-openapi-spectral-assets/string-limits.csv) contains one row per outstanding JSON Pointer, with the classification used during this analysis. For three metamodel 422 responses Spectral reports a path through `anyOf` while the source uses `oneOf`. Both paths are recorded and the source pointers were checked against the generated file. This is a dated snapshot. Match the method, parameter name and schema when an array index or generated model name moves. Never apply an exception from this inventory automatically.

| Group | Count | Next check |
| --- | ---: | --- |
| Other path keys | 11 | Start here after publication. Inspect five relation-type key paths, cost history field key, EOL product, ServiceNow table, BPM and automation templates and calculation type. A relation type key is stored as text. The 100-character card type key bound cannot be assumed for it. |
| Text, names and translations | 125 | Compare UI, imports, normalization and storage. Avoid truncating existing data. |
| Query filters | 122 | Separate searches from metamodel keys, sort choices and serialized filters. |
| Structured values | 83 | Establish allowed values and deployment-specific options. |
| Dates and times | 57 | Preserve supported precision, offsets and alternate input formats. |
| Accounts, URLs and integrations | 52 | Verify provider-specific constraints without disclosing credentials. |
| Files, XML and previews | 13 | Distinguish parser limits, encoded size and decoded bytes. |
| Responses | 459 | Require serializer or storage evidence, including legacy values. |
| Extensions | 110 | Owner deferred these while extensions are disabled. |

The two outstanding read warnings are the extension asset route and MCP extension manifest. Keep them visible until extensions are revisited. Rate limiting and 429 behaviour require a separate design, including proxy behaviour and shared state across replicas. Do not document 429 responses before establishing actual behaviour.

## Verification so far

- The final 87 passed 131 targeted API and guard tests plus 7 model tests. One model test initially expected the original URN instead of the canonical parent ID. Its corrected file passed. Line coverage was **148 of 148 changed executable lines**, across 30 files with executable changes. One further file changed only type annotations. This is coverage against the snapshot directly before these 87, not coverage of all files, the full branch or all branches of control flow.
- The previous 14-filter work passed 104 distinct tests after fixing a hidden-card fixture. An unrestricted administrator bypasses the visibility lookup. Use a restricted reader and a real hidden card in regression tests.
- Backend Mypy passed on 558 source files. Ruff passed on the updated Python files. Both local Spectral rule tests passed. Gitleaks detected the public OWASP numeric-ID rule suffix as a credential. The owner approved the exact-value exception in [the scanner configuration](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/.gitleaks.toml), restricted to the ruleset and one test. The three-file Gitleaks check passed. The maintainer must approve the corresponding Guard Ratchet change on the future PR.
- Earlier isolated Playwright runs passed for password links and Mailpit, settings, portal logos and simulated diagram and portal SSO. Targeted Vitest runs covered the client, login and public surfaces. These are historical results from this branch. The later ID work did not rerun every browser flow. No live mail, deployment, full suite, mutation score or final PR result is claimed.

The application commit passed the full configured commit hooks including ESLint, TypeScript, Biome, Ruff and Gitleaks. After adding the handover, 45 targeted static checks passed for agent instructions and rule reachability. All ten updated shared roles resolve from the corresponding Codex configuration. The static subset ran without the normal pytest fixtures and reported one unregistered source scan marker warning.

### Reproduce locally

Run from the branch worktree with its backend development environment active. Use the supported tools in [SETUP](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/SETUP.md). The following PowerShell commands install pinned lint tools into a temporary directory, outside the project. If already installed, point the process at their existing module directory. Keep both the generated file and the lint working directory at the documented paths so file-specific overrides work.

```powershell
$tools = Join-Path $env:TEMP ('api-review-' + [guid]::NewGuid().ToString('N'))
npm install --prefix $tools --no-save --ignore-scripts @stoplight/spectral-cli@6.17.1 @stoplight/spectral-owasp-ruleset@2.0.1
if ($LASTEXITCODE) { throw 'Spectral tools missing' }
$env:NODE_PATH = Join-Path $tools 'node_modules'
```

Run the commands in [OpenAPI checks](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/dev/OPENAPI.md#reproduce-the-checks). Compare the new report with the baseline using rule, severity and JSON Pointer. Investigate both newly added and removed findings. Do not commit the temporary toolchain. Spectral is local. The CI OpenAPI check detects drift.

For the last increment, these are the primary regression files. Use Git Bash on Windows and the repository's isolated PostgreSQL runner. The original 131-test run included additional permission guards and existing batch selectors. This shorter command is a starting point for the next run.

```bash
./scripts/test.sh --serial tests/api/test_request_id_limits.py tests/api/test_uuid_query_limits.py tests/api/test_uuid_path_limits.py tests/services/test_openapi_id_limits.py tests/services/test_request_id_validation.py tests/services/test_openapi_request_limits.py
```

Before recalculating coverage, choose the correct comparison. For the last 87 only, take the snapshot before that increment if still available locally. Git records them together with earlier API work. For a PR claim, measure the complete diff against the updated merge base. Include all changed executable Python statements and show uncovered lines. The owner's target is at least 95% of changed lines.

## Resume in this order

1. Confirm the owner wants publication. Inspect the branch, working tree and the unmerged commits on both sides. Preserve changes from other sessions. Re-read current project instructions. Do not reapply the changes from this handover to another checkout.
2. Fetch origin and integrate its main into the feature worktree once. Retain the current README quality tables, the new dependency pins, MCP consent flow and the branch's isolated Mailpit service. Inspect the merged Compose and shell files even on a clean textual merge. Check that the normal mail tests and the explicit synthetic consent mode remain distinct.
3. Refresh the worktree backend environment as documented in SETUP. Verify Ruff and the current dependency pins. Do not run npm ci through a worktree junction. Regenerate the API, inspect incoming operations and compare the scan again. Check the two short malformed-ID cases in tag assignment and TurboLens assessment commit. The code calls the UUID parser directly. An unhandled 500 is a hypothesis, not a confirmed test result.
4. Rerun affected guards, API, MCP and frontend tests sequentially. Review permissions on the actual merged diff. Check the manual and translations. Use only the [isolated E2E runner](https://github.com/TommasoChi/turbo-ea/blob/cd7b3d89477cdae943c96fd17aa0330cf354cac9/scripts/e2e/README.md) with synthetic data for changed pages. Mailpit is private to the Compose project. Do not connect E2E to a shared mailbox. Confirm visual acceptance if the merged UI changes. The owner declined VAPT in this session. Flag that gap explicitly before release.
5. For the eventual PR, bump VERSION and CHANGELOG once against the then-current main. Complete simplification, independent code review, guidance review and final defensive security review according to the current project instructions. No review receipt from this checkpoint exists. The owner declined a Trail note. Review results must match the final commit.
6. Only after publication is authorized, push the branch, open one PR with the repository template and ask the maintainer to apply `guard-change-approved` after inspecting the exact Gitleaks exception. Never apply the label on the owner's behalf. Monitor the checks and report results separately. The current handover does not authorize merging.
