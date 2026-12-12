---
title: The guard-change-approved label only covers the commits it was applied on; a push after approval needs it re-applied
author: Tom
date: 2026-12-11
branch: fix/software-quality-1
cost: { minutes: 100, tokens: 757182 }
id: l-d31e2cf2
scope: repo
status: active
replaces: l-389e7d5b
src: agent
touches:
  - AGENTS.md
  - CHANGELOG.md
  - CLAUDE.md
  - VERSION
  - backend/app/api/v1/ops.py
  - backend/app/api/v1/settings.py
  - backend/app/api/v1/workspace.py
  - backend/app/services/attachment_validation.py
  - backend/app/services/email_backends/runtime.py
  - backend/app/services/workspace_io/applier.py
---

## Decided
The Guard Ratchet's override label is honoured only when its last application is later than the head commit's committer date. Without that, a maintainer labels once and every later push passes with warnings, which defeats the point of a check meant to stop an agent loosening a guard when stuck. The cost is that any new head commit, including an "Update branch" merge or a rebase, invalidates the label and the maintainer removes and re-applies it. That is the conservative side and was chosen deliberately.

A `--fail-under=0` entry in the CI workflow is an informational report, not a bar, so the ratchet no longer reports its removal (or a job rename that drops it) as a lowered floor.

## Tried and ruled out
Binding the approval to a head SHA stored somewhere: GitHub labels carry no payload, and a comment would mean an agent writing on GitHub. Comparing timestamps against the PR's event log needs nothing new.

## Watch out
The ratchet compares the merge of the PR into its base with the base, so a stale branch does not change its findings; "needs rebase" is only the branch-protection up-to-date rule.

Python 3.12 is now the minimum for the backend and the MCP server (it was 3.11 when this was written), so a backslash inside an f-string expression (PEP 701) is valid everywhere. The comment about 3.11 in `scripts/guard_ratchet.py` (`_cell()`) is stale, but editing that file is a change to the ratchet itself and needs the label.

Detecting a guard test by the `source_scan` substring pulls in whole files that mention the marker once (an API test with two marked tests, a 43-test theme test with one source-scan block), so deleting an unrelated test there needs the label. Accepted noise; tightening it to the real marker is a follow-up.

In the code:
- `.github/workflows/guard-ratchet.yml`, step "Who applied the approval label": `applied_at` from the event log's `created_at` vs `git log -1 --format=%ct "$HEAD_SHA"`.
- `scripts/guard_ratchet.py`: `compare_floors` skips a removed floor when `old == 0`; `_cell()` holds the `|` escape.
- `backend/tests/core/test_guard_ratchet.py::test_removing_an_informational_zero_floor_passes`.
- Local run without the DB fixtures: `pytest tests/core/test_guard_ratchet.py --noconftest -p no:cacheprovider`.
