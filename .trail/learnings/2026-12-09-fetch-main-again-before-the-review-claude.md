---
title: Fetch main again before the review of a long fix, because another pull request may have fixed the same thing meanwhile
author: Claude
date: 2026-12-09
branch: fix/attachment-hidden-card-404
id: l-f877f5bb
scope: repo
status: active
src: agent
touches:
  - backend/app/api/v1/file_attachments.py
  - backend/app/api/v1/documents.py
---

## Decided

- On 9 Dec 2026 this branch fixed "a hidden card answers 403 where a missing one answers 404" on attachment and document writes. While it was being tested, #137 merged the attachment-write half on `main`, with its own tests and a backlog entry naming what it left (document writes, the download's 404 text).
- The branch merged `main`, took `main`'s version of the attachment code and tests, and kept only what #137 had left.

## Tried and ruled out

- Checking the defect against `origin/main` only once, when the work started: true at that moment, stale some hours later.

## Watch out

- The overlap showed up only at the commit, because `git diff origin/main --stat` listed files the branch never touched. By then the simplifier and the code review had already run on code that `main` had replaced.
- Several sessions work from the same backlog file. Before the review chain, and again before the commit, run `git fetch origin main` and `git log HEAD..origin/main --oneline`, and read any commit that touches the same files.
- A backlog entry rewritten on `main` is the quickest sign that someone else took part of it.

In the code: `backend/app/api/v1/file_attachments.py`, `backend/app/api/v1/documents.py`, `docs/superpowers/backlog.md`.
