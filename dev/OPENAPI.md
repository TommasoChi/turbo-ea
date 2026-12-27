# OpenAPI checks

Use this checklist when changing an HTTP contract or a caller that depends on one. Start with the [API contract rule](../.claude/rules/api-contracts.md). The [Spectral ruleset](../.spectral.yaml) owns the exact exceptions and their rationale. The generated [OpenAPI document](../docs/api/openapi.json) describes the running API.

## Responsibilities

| Stage | What to establish |
| --- | --- |
| Specification and plan | Identify the method, path, callers, access model, storage or parser limit, accepted representations, error responses and backward compatibility. Include public pages, the MCP server and bulk operations where relevant. |
| Backend | Model requests and responses, enforce access in the handler or service and keep the OpenAPI generation code in sync. Add boundary and permission tests. |
| Frontend and MCP | Check URL construction, chunking, optional values and clearing fields. Verify login, anonymous publications, cookies and bearer credentials for affected surfaces. Follow the [MCP guidelines](MCP_GUIDELINES.md) for tools. |
| Browser tests and docs | Exercise changed flows with synthetic data on the isolated stack. Keep the manual, examples and generated schema consistent. |
| Simplification and review | Compare actual validation, authorization order and error behaviour with the generated operations. Check every new exception and prove that nearby cases remain covered. |

## Access and sensitive data

- Trace the route dependencies and any checks performed manually. [OpenAPI generation](../backend/app/openapi.py) describes them. It cannot grant or enforce access. Separate security objects represent alternatives. Credentials in the same object are required together.
- Check authenticated, unauthenticated and insufficient-permission cases. Preserve row visibility, workspace boundaries and the existing 401, 403 or concealed 404 semantics. Admin authorization uses RBAC with the same credentials as other users. Verify it in the [admin guard](../backend/tests/services/test_admin_rbac_guard.py).
- For public or optional access, document the minimum fields needed before sign-in. Test the response with and without a valid publication session. A published portal can show only its own permitted cards and logos. Keep SSO-protected names behind the session check.
- Keep credentials out of query strings, paths, logs and examples. Invitation and reset pages consume the fragment, scrub the browser history entry and submit the token in the request body. Test expiry, reuse and invalidation on the isolated Mailpit stack.

## Limits and compatibility

1. Establish the source of each bound. Check parsers, normalization, column types, existing data, frontend input, imports and clients. Count bytes where a protocol uses bytes. A JSON Schema character limit alone cannot enforce a UTF-8 byte limit.
2. Use Pydantic constraints for early validation when a request-wide 422 is appropriate. Use [documented_length](../backend/app/schemas/string_limits.py) only with evidence from a serializer, storage or an explicit runtime check. Metadata alone does not reject input. Test the runtime path separately.
3. For UUID strings, distinguish 45-character input including URNs from 36-character canonical output. Use the [shared types](../backend/app/schemas/uuid_path.py). Preserve existing null, empty string and omitted-field semantics. Check the original length before parsing since the UUID parser tolerates extra hyphens.
4. Distinguish item length, item count and total query size. Bound array items individually. Preserve per-row failures in partial-success batches. For shared update fields, validate once at request level. Exercise a mixed batch and check the successful rows. Do not truncate input.
5. Keep checks after authorization where the route requires that order. Cover the exact boundary, one over, a valid alternative form, an ignored or conflicting filter and a denied caller as applicable.
6. Only infer bounds from proven formats or finite patterns. Keep input and output limits separate. For file uploads the byte cap must correspond to the actual handler. Never infer a generic limit for arbitrary strings to quiet a linter.

## Reproduce the checks

From the repository root in an isolated worktree with the backend development environment active, regenerate the file twice and verify stable output. CI checks schema drift. Run Spectral separately with the local CLI and OWASP package available on the Node module path.

```powershell
python scripts/dump_openapi.py
$first = (Get-FileHash docs/api/openapi.json).Hash
python scripts/dump_openapi.py
if ($first -ne (Get-FileHash docs/api/openapi.json).Hash) { throw "OpenAPI drift" }
node --test scripts/spectral/noNumericIds.test.cjs scripts/spectral/stringLimit.test.cjs scripts/spectral/httpResponses.test.cjs
$report = Join-Path $env:TEMP 'turbo-ea-spectral.json'
node (node -p "require.resolve('@stoplight/spectral-cli')") lint docs/api/openapi.json --ruleset .spectral.yaml --format json --output $report --quiet
if ($LASTEXITCODE -gt 1) { throw "Spectral execution failed" }
Get-Content $report -Raw | ConvertFrom-Json | Group-Object severity,code | Sort-Object Count -Descending
```

The measured versions are CLI 6.17.1 and OWASP ruleset 2.0.1. See the [handover](../docs/superpowers/specs/2026-12-24-openapi-spectral-handover.md) for an isolated installation and the baseline. Lint the canonical file in place so file-specific overrides match. Keep reports outside Git. Verify fresh, parseable output and compare the rule, severity and JSON Pointer before and after each change. An exit code of 1 can reflect outstanding findings.

Run the affected API tests and the matching OpenAPI guards through [the test runner](../scripts/test.sh). A schema assertion proves what the client sees. A request test proves what the server does. When an exception is necessary, record the reason beside an exact method or field pointer in the ruleset and test the policy it depends on.
