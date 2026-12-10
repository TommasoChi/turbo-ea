---
title: A coordinating session cannot open another session's PR; each session opens its own on the owner's word
author: Claude
date: 2026-12-10
branch: feat/survey-cost-items-licenses
id: l-7c41e9a2
scope: repo
status: active
src: agent
touches:
  - .claude/hooks/check-security-review.cjs
  - .claude/hooks/security-review.cjs
---

## Decided
When one session coordinates several others towards merge, it schedules shared resources (one heavy Docker job at a time), collects status and tells the owner what each session waits for. Each session pushes and opens its own PR, from its own checkout, on the owner's word written in that session.

## Tried and ruled out
- Relaying the owner's delegation ("take every decision in my name") to the other sessions: they refuse a go-ahead quoted by another session for a push, a PR, an edit to `CLAUDE.md` / `.claude/rules/*` or a learning, and they are right to.
- Opening the other branch's PR from the coordinating session: the PR hook refuses with "The PR head must match the reviewed branch in the origin repository". The security-review receipt is tied to the checkout and the branch that was reviewed.
- Promising the owner that every PR is merged by morning: without him at the keyboard only the coordinating session's own branch can get as far as a PR.

## Watch out
- Pushing another session's branch from the shared repository works (`git push origin <branch>`), but it does not unblock the PR.
- The security-review receipt lasts 30 minutes. A session that waits for the owner must review again before it opens the PR.
- Ask the owner, before he leaves, to write his go-ahead in each session.
