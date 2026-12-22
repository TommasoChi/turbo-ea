# AREA · Upstream 2.247.2 — MCP sign-in and consent

**22 December 2026 · Design for owner review.** The owner chose upstream's MCP sign-in flow, a permission-aware explanation and the existing AREA ZAP policy. This document defines the sync. Implementation and release are separate steps.

| Baseline | Scope |
| --- | --- |
| AREA 2.251.0 | [9499749fa](https://github.com/TommasoChi/turbo-ea/commit/9499749fad7ee72be751d646b99201f4f5dc2392) on `origin/main` |
| Upstream 2.247.1 → 2.247.2 | [c9145875a through 34f1a17ba](https://github.com/vincentmakes/turbo-ea/compare/c9145875a...34f1a17ba) |

## 1. What the user approves

When someone connects an AI tool over HTTP, they should be able to answer three questions before corporate sign-in. Which address will receive access? What can this server do with my account? How do I decline? This is a browser decision during connection, with no MCP tool call, chat approval or new tool. See [the sign-in diagram](../../admin/mcp.md#connecting-an-ai-tool-through-sso).

Adopt [#1550](https://github.com/vincentmakes/turbo-ea/pull/1550) as the single HTTP consent flow. AREA already asks for consent. Replace the old form and its private POST handler together. Keep the public authorization, callback, discovery, registration and token URLs, registered clients and existing sessions. Local stdio, the normal web login, portal SSO, identity provider configuration and database schema stay unchanged.

1. Validate the client, registered destination, response type and PKCE as today. For a valid request with SSO enabled, show the upstream server-rendered page before redirecting to the identity provider. Show the destination prominently, distinguish local, app and unreadable addresses and label any supplied name as self-declared. Keep the warnings, escaping and protection against framing, caching and scripts.
2. Use the upstream browser cookie and a separate one-use request ID per page. Store the browser binding as upstream does. Keep HTTPS host-only protection, local HTTP support and public URL prefixes. Two tools connecting in the same browser must be able to finish independently.
3. Accept the decision at `POST /oauth/authorize/decision`. Only an explicit Allow from the bound browser proceeds. Consume the request once and create fresh internal SSO state. A repeated click cannot start another sign-in. If SSO becomes unavailable, return the upstream unavailable response without granting access.
4. Cancel consumes the request. Notify a loopback client with `access_denied` and its original state. Otherwise stay on the local cancellation page. Neither path opens a session or issues a code. A malformed, missing, expired or mismatched decision cannot grant access or consume another browser's valid request.
5. On callback require approval and the same browser within the existing ten-minute request lifetime. Reject a skipped, foreign, expired or reused approval. An interrupted pre-upgrade sign-in can restart from the tool. Exchange the code using existing client, redirect and PKCE checks. Keep backend session creation, refresh rotation, revocation, expiry and the existing fallback without a shared secret. A normal token refresh requires no new consent.

## 2. What the page promises

The page appears before the user's identity is known. Show the server's maximum capability, conditional on that person's permissions. Each call still uses current authorization. Never infer rights from the client name, requested scope (including `mcp:read`) or the user's click. This change only affects the explanation.

| Effective server setting | English copy under “What it will be able to do” |
| --- | --- |
| `MCP_WRITES_ENABLED=false` | Read only the Turbo EA data you are allowed to see, until the connection is revoked or expires. |
| `MCP_WRITES_ENABLED=true` (current default) | Read and change Turbo EA data within your permissions, until the connection is revoked or expires. |

Use the same parsed setting as the write guard. Keep upstream's `grant` for the write-enabled variant and add `grant_read_only` to the MCP consent catalogue. Select the key before resolving language. Missing text falls back to English for that same key. Package both texts in all ten locale files in the installed MCP distribution. Preserve browser negotiation, Arabic right-to-left layout and the upstream cancellation and error messages. This page precedes user and workspace locale selection.

## 3. Sync boundaries

- Merge the pinned upstream tip into the sync branch with ancestry intact. Include [#1549](https://github.com/vincentmakes/turbo-ea/pull/1549) in history while retaining AREA's versions of `.github/zap-rules.tsv` and `.github/SECURITY_PIPELINE.md`. Keep the DAST workflow, thresholds and both scans intact. Rule 10111 stays active. No new exception or pipeline relaxation.
- Resolve OAuth implementation and route conflicts around the upstream flow. Carry forward AREA-specific server registrations, lint conventions and tests. Port existing assertions to the new form and decision contract. Retain all 55 read and 39 write tools, extension operations, PPM and ArchiMate behavior, per-card and subtype visibility, independent cost and licence controls, file access defaults, write limits, previews and audit. When writes are off, keep all writes and extension POST operations blocked. Enabling writes never overrides an individual denial.
- Keep the fork's version sequence and changelog history. Preserve the local agent and MCP rules. Propose only the consent and catalogue updates needed for protected guidance for separate owner approval. Reconcile upstream's manual changes with the diagram once. English is the source for translation before the PR.

## 4. Acceptance evidence for implementation

| Area | Expected result |
| --- | --- |
| HTTP authorization and callback | Upstream OAuth, consent, client, bearer and entrypoint tests plus the fork's regressions cover successful sign-in, denial, bad input, disabled SSO, restart, duplicate submission, expiry, foreign browser and two simultaneous tools. Only the decision handler is registered for the consent form. |
| Copy and package | Exercise both switch values with the same client and scope. Check ten complete catalogues in the built package, fallback by key, browser language and RTL. Review rendered Allow, Cancel and refusal pages with synthetic data, including both permission messages. |
| Permissions | In read-only mode verify a permitted read, blocked built-in write and blocked extension POST. With writes enabled verify a permitted preview, a denied write for a viewer and no disclosure of a restricted card or sensitive fields. Existing session and extension suites still pass. |
| Manual and release | Verify the diagram and connection instructions in the rendered manual, locale parity, strict build and internal links. Check the upstream tip is an ancestor after integration and compare the three ZAP files with the AREA baseline. Use isolated fixtures throughout. |

## Agent's calls

Reuse the upstream layout and verify it visually. No custom mockup or React page is needed. Retire the private `/oauth/authorize/consent` POST to keep a single acceptance path. Use the existing product name in the shared manual and consent catalogues. No new switch or dependency is required.

## Feature map coverage

The changed capability is MCP (43). The rows for authentication (33) make its unchanged integration boundaries explicit.

| Feature | Related feature | What changes, or why nothing |
| --- | --- | --- |
| 30 Live updates | 43 MCP server | Existing bearer sessions and stream revalidation stay unchanged. |
| 42 Extensions | 43 MCP server | Preserve tool grants and the extension POST guard in both modes. |
| 5 Stakeholders | 33 Users & auth | Consent grants no card, cost or licence rights. |
| 32 Web portals | 33 Users & auth | The MCP decision route is separate from portal SSO. |
| 33 Users & auth | 40 Custom locales | The pre-login catalogue uses browser language independently of stored preferences. |
| 33 Users & auth | 8 Data quality & flags | No account lifecycle or stakeholder rescoring changes. |
