---
title: "Security review last: anything that changes the diff goes before it"
author: Tom
date: 2026-12-14
branch: fix/dev-chain-audit
cost: { minutes: 55, tokens: 67801 }
id: l-e76fc1df
scope: repo
status: active
src: agent
touches:
  - CLAUDE.md
  - AGENTS.md
  - ".claude/hooks/security-review.cjs"
  - ".claude/skills/translate/SKILL.md"
  - ".claude/agents/translator.md"
  - scripts/i18n/check_locales.py
---

## Decided
VAPT, version/changelog and learnings run before the review chain; the guidance check runs before security-reviewer, which is the last step before the PR.

## Tried and ruled out
Keeping the old order and adding "re-run security-reviewer if the diff changed": it works, but it makes running the security review twice the normal case.

## Watch out
The receipt covers HEAD, index, working tree and new files, and expires after 30 minutes: even a learning committed after the review invalidates it.

## Translator TODO files go in .cache/, not /tmp
On Windows, Git Bash turns `/tmp` into the user's Temp folder for Python, but the agent's Read and Edit tools cannot open a `/tmp/...` path, so the translator could not read the TODO file `check_locales.py todo` wrote. The TODO files live in the repo's git-ignored `.cache/`, and `todo` creates the folder. Watch out: the translate caller's clean-tree check does not see ignored files, so `.cache/` leftovers are never flagged and are harmless.
