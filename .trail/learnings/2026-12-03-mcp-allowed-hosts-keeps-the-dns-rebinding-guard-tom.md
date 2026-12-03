---
title: "MCP_ALLOWED_HOSTS adds Host names to the DNS-rebinding guard without trusting X-Forwarded-Host, and every MCP env var must be listed in docker-compose.yml"
author: Tom
date: 2026-12-03
branch: sync/upstream-2.229.0
cost: { minutes: 5, tokens: 5000 }
id: l-8e07d5dc
scope: repo
status: active
replaces: l-6950ed9d
src: agent
touches:
  - mcp-server/turbo_ea_mcp/server.py
  - mcp-server/turbo_ea_mcp/config.py
  - mcp-server/tests/test_server_entrypoints.py
  - docker-compose.yml
  - docs/admin/mcp.md
---

## Decided
`MCP_ALLOWED_HOSTS` (discussion #1323) admits extra `Host` names through FastMCP's DNS-rebinding guard (`_build_transport_security()` in `mcp-server/turbo_ea_mcp/server.py`, parsed by `parse_hosts` in `config.py`). The guard stays on. `X-Forwarded-Host` is not trusted: a DNS-rebound page is same-origin and can set any header. An extra host is never turned into an origin.

## Watch out
- A POST to `/mcp` meets the bearer gate (401) before the transport guard. To test the Host check, call `TransportSecurityMiddleware.validate_request(request, is_post=True)` directly on `server._build_transport_security()` (see `mcp-server/tests/test_server_entrypoints.py`).
- Every MCP env var has to be listed in `docker-compose.yml` explicitly, as `NAME: ${NAME:-}`. `MCP_ALLOWED_ORIGINS` and `MCP_OAUTH_ALLOWED_REDIRECT_URIS` were silently unset on compose installs until 2.179.0; `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS` and `MCP_OAUTH_ALLOWED_REDIRECT_URIS` are all there now.
