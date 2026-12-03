---
title: "An open event stream re-validates its user every 60 seconds in a fresh short session, because a check at open lets a revoked token keep reading"
author: Tom
date: 2026-12-03
branch: sync/upstream-2.229.0
cost: { minutes: 5, tokens: 5000 }
id: l-5e0c9a21
scope: repo
status: active
src: agent
touches:
  - backend/app/api/v1/events.py
  - backend/app/services/card_watch.py
---

## Decided
VAPT on the 2.229 sync showed that `GET /events/stream` checked the token, the active user, the MCP `msid` liveness and `admin.events` only when the stream opened. After `DELETE /auth/mcp/sessions/{id}` an open stream kept receiving `card.updated`, and with `admin.events` the full audit. `generate()` now runs a background re-check every `STREAM_RECHECK_SECONDS` (60). Each pass opens a fresh `async_session()` and checks token expiry, active user, account expiry and `msid`, plus `admin.events` for `scope=all`; a failure ends the stream. The same pass drops watched cards the user can no longer read. `generate()` itself never touches the database (`.claude/rules/db-sessions-events-audit.md`).

## Tried and ruled out
- Re-checking on every message: one DB round trip per event per subscriber, for a 60-second gain.
- Holding the request's session for the stream's life: it would take one of the 30 pooled connections per open tab.

## Watch out
A re-check that errors is logged and retried; it does not close the stream, so a database outage does not disconnect everyone. A lost `costs.view` keeps the old redaction until the client reconnects.
