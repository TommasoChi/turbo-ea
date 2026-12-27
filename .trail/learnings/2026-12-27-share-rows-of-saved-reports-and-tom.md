---
title: Share rows of saved reports and inventory views exist only while the item is shared
author: Tom
date: 2026-12-27
branch: fix/mutation-permission-service
cost: { minutes: 150, tokens: 633420 }
id: l-d3ca72f4
scope: repo
status: active
src: agent
touches:
  - mcp-server/tests/test_write_tools.py
  - mcp-server/turbo_ea_mcp/server.py
  - CHANGELOG.md
  - backend/app/api/v1/bookmarks.py
  - backend/app/api/v1/saved_reports.py
  - backend/tests/api/test_bookmarks.py
  - backend/alembic/versions/234_drop_unshared_report_shares.py
  - backend/tests/api/test_bookmarks_sharing.py
  - backend/tests/services/legacy_archimate_schema.py
  - backend/tests/services/test_alembic_234_unshared_report_shares.py
---

## Decided

The PATCH routes delete the share rows when the item is not shared, whether or not the caller sends a list (the web dialog sends null, the MCP tool omits it), because a share row grants access by itself: the read paths do not look at the visibility. A new writer of `visibility` must do the same.

In the code: `backend/app/api/v1/saved_reports.py` and `backend/app/api/v1/bookmarks.py` (update routes), migration 234.
