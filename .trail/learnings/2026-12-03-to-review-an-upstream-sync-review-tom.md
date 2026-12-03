---
title: "To review an upstream sync, review only what the merge decided: diff git's own automatic merge against the staged result"
author: Tom
date: 2026-12-03
branch: sync/upstream-2.229.0
cost: { minutes: 7, tokens: 8931 }
id: l-2a75b9bd
scope: repo
status: active
src: agent
touches:
  - ".claude/agents/code-reviewer.md"
  - ".claude/agents/security-reviewer.md"
  - ".claude/agents/code-simplifier.md"
---

## Decided
The review chain of an upstream sync (code-simplifier, code-reviewer, security-reviewer) gets one scope: `T=$(git merge-tree --write-tree <fork-head> upstream/main | head -1); git diff $T $(git write-tree)`. That diff holds only what the session wrote — the conflict resolutions (git's tree keeps the conflict markers, so each hunk shows both sides) and the fixes made after — and leaves out code that came in unchanged from either parent. On the 2.229 sync it was 242 files instead of the 2,579 that differ from upstream, and the reviewers found the real merge bugs there (a dropped `isinstance` guard, a test still patching what the resolved code no longer reads).

## Tried and ruled out
Reviewing the diff against either parent: thousands of files of upstream's or the fork's own already-reviewed work, and the resolutions drown in it.

## Watch out
Hunks git merged on its own are outside that scope. A clean auto-merge can still break behaviour (the fork test `test_today_is_utc_iso_date` broke because the resolved `_TODAY` no longer read what it patched), so the full test suites still have to run after a sync. Exclude non-English locales, translated doc siblings and `openapi.json` from the diff given to reviewers.
