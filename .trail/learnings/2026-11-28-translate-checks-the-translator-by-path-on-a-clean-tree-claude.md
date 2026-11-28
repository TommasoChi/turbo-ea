---
title: /translate checks the translator by path on a clean tree; ignored files are an accepted limit
author: Claude
date: 2026-11-28
branch: chore/e2e-tester-agent
---

## Decided
- The translator runs with `acceptEdits` and Bash, so its edit boundary cannot be enforced in prose. The owner chose: the caller requires a clean tree first, uses the same `git status --porcelain --untracked-files=all` flags before and after, records HEAD, and reverts any path outside the allowlist. Ignored files (new, edited or deleted), `.git/`, paths outside the checkout and the contents of allowlisted files are a stated limit the owner accepts.

## Tried and dropped
- Five security passes each found a new hole in a fuller post-run check written as prose: a `git hash-object` baseline for already-dirty paths, the `--ignored` listing (tens of thousands of lines from `node_modules/` and `__pycache__/`, and the translator's own tests add ignored files on every run), ignored files that vanish.

## Watch out
- Do not reopen this with more prose. The next real step is a before/after script that compares the listings with a tool, or taking Bash away from the translator (the caller then runs `check_locales.py` and the parity tests).

In the code: `.claude/skills/translate/SKILL.md` ("Caller, around the run"), `.claude/agents/translator.md`, `backend/tests/services/test_agent_instructions_budget.py` (`test_translate_skill_checks_the_translators_changed_paths`).
