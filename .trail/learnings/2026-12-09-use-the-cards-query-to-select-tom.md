---
title: Use the Cards query to select exported favorites
author: Tom
date: 2026-12-09
branch: fix/workspace-card-favorites
id: l-c551c864
scope: repo
status: active
src: agent
touches:
  - backend/app/services/workspace_io/exporter.py
---

Use the Cards sheet query to select the favorites to export because full_card_map deliberately includes archived cards for reference resolution, even when the bundle excludes those cards.
