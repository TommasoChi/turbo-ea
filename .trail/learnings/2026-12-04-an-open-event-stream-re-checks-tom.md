---
title: "An open event stream re-checks its user every 60 seconds and ends after three failed checks in a row, because a check made only at open lets a revoked token ke…"
author: Tom
date: 2026-12-04
branch: sync/upstream-2.229.0
cost: { minutes: 372, tokens: 1596885 }
id: l-fdd6d20e
scope: repo
status: active
replaces: l-5e0c9a21
src: agent
touches:
  - backend/app/api/v1/events.py
  - backend/app/services/card_watch.py
---

## Decided
VAPT on the 2.229 sync showed that `GET /events/stream` checked the token, the active user, MCP `msid` liveness and `admin.events` only when it opened. After `DELETE /auth/mcp/sessions/{id}` an open stream kept getting `card.updated`, and with `admin.events` the full audit. Now a background task re-checks every `STREAM_RECHECK_SECONDS` (60) in a fresh short session: token expiry, active user, account expiry, `msid`, and `admin.events` for `scope=all`. Any of these failing ends the stream. The same pass drops watched cards the user can no longer read (`_watchable_ids`, the watch PUT's gate). It also recomputes the cost / licence redaction keys in place, so losing `costs.view` or `licenses.view` takes effect within a minute. If the check itself errors, it is retried at the next interval. After `STREAM_RECHECK_MAX_FAILURES` (3) errors in a row the stream ends, and one success resets the count. `generate()` itself never touches the database.

## Tried and ruled out
- Re-checking on every message: one database round trip per event per subscriber, for a 60-second gain.
- Holding the request's session for the life of the stream: it takes one of the 30 pooled connections per open tab.
- Retrying a failing check forever (the first version): a check that cannot run kept a revoked caller connected until the token expired.
- Keeping the redaction computed at open: a reader who lost `costs.view` kept seeing amounts until reconnecting.

## Watch out
A database outage ends every open stream after about three minutes. `EventSource` reconnects and the new stream is checked at open, so nobody stays connected unchecked. The redaction set is shared by `generate()` and the re-check task and is changed in place. Pass a frozen copy to `strip_change_keys`, and never rebind the variable, or the task updates a set nobody reads.

In the code:
- `backend/app/api/v1/events.py`: `_recheck_stream`, `STREAM_RECHECK_SECONDS`, `STREAM_RECHECK_MAX_FAILURES`, `_watchable_ids`, `_drop_unreadable_watches`, `redact_keys` in `event_stream`.
- `backend/tests/api/test_events.py::TestEventStreamRecheck`.
