---
title: "Security review last: anything that changes the diff goes before it"
author: Tom
date: 2026-12-14
branch: fix/dev-chain-audit
cost: { minutes: 1, tokens: 1006 }
id: l-e76fc1df
scope: repo
status: active
src: agent
touches:
  - CLAUDE.md
  - AGENTS.md
  - ".claude/hooks/security-review.cjs"
---

## Decided
VAPT, version/changelog and learnings run before the review chain; the guidance check runs before security-reviewer, which is the last step before the PR.
## Tried and ruled out
Keeping the old order and adding "re-run security-reviewer if the diff changed": it works, but it makes running the security review twice the normal case.
## Watch out
The receipt covers HEAD, index, working tree and new files, and expires after 30 minutes: even a learning committed after the review invalidates it.
