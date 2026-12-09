---
title: Deny both reading and writing to test that hidden resources take precedence
author: Tom
date: 2026-12-09
branch: fix/attachment-card-visibility
id: l-4e8eaf3a
scope: repo
status: active
src: agent
touches:
  - backend/app/api/v1/file_attachments.py
  - backend/tests/api/test_attachment_document_write_scope.py
---

## Decided
For a write whose resource must be readable, cover a caller denied both read and write. The hidden resource must return the same not-found response as a missing one. Cover a readable resource with denied write separately for 403.

## Tried and ruled out
Giving the hidden-card caller a write grant exercises the read check, but lets a permission-first implementation pass: either check order returns 404.

## Watch out
In the code: backend/tests/api/test_attachment_document_write_scope.py. Keep the write-granted case as coverage of stakeholder rights. It answers a different question from denial precedence.
