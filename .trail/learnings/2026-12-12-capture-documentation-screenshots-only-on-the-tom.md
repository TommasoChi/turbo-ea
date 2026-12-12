---
title: Capture documentation screenshots only on the isolated tea-docs demo stack
author: Tom
date: 2026-12-12
branch: doc/frontend-review-guidelines
id: l-e8c6869b
scope: repo
status: active
replaces: l-b5b0b266
src: agent
touches:
  - scripts/docs/docker-docs.sh
  - scripts/screenshots/capture.ts
  - scripts/screenshots/README.md
---

Generate documentation screenshots exclusively with scripts/docs/docker-docs.sh capture. Use only the synthetic demo data seeded on the isolated tea-docs stack. Never set an alternative base URL or point capture.ts at a running instance. Capture signs in and changes preferences, so even a visual check requires disposable data.
