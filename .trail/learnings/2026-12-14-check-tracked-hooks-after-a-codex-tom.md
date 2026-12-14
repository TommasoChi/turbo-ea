---
title: Check tracked hooks after a Codex session starts
author: Tom
date: 2026-12-14
branch: doc/frontend-review-guidelines
id: l-3134d82b
scope: repo
status: active
src: agent
touches:
  - ".trail/hook.cjs"
  - ".trail/statusline.cjs"
  - ".claude/settings.json"
  - ".trail/.gitignore"
---

Check the working tree after starting a Codex CLI session. Even with a read-only reviewer, Trail SessionStart can regenerate tracked hooks and overwrite local customizations before the reviewer starts.
