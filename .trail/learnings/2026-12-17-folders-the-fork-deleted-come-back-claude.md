---
title: "Folders the fork deleted come back as modify/delete conflicts on an upstream sync: resolve with git rm"
author: Claude
date: 2026-12-17
branch: fix/fork-cleanup
id: l-4f2b8d61
scope: repo
status: active
src: agent
touches:
  - backend/app/config.py
  - mkdocs.yml
  - .github/workflows/ci.yml
---

## Decided
The fork deleted `marketing-site/`, `business case/`, `.devcontainer/`, `docs/extensions/` and `.github/FUNDING.yml` (Dec 2026, fork cleanup). When upstream changes them, `git merge upstream/main` stops with modify/delete conflicts: resolve each with `git rm`, never by restoring the file.

## Watch out
- The Extension Store and the community language library are off by an empty constant (`EXTENSION_STORE_URL`, `DEFAULT_LANGUAGE_CATALOGUE_URL` in `backend/app/config.py`): keep the empty value if upstream changes those lines.
- `GITHUB_LATEST_RELEASE_URL` in `update_check.py` points at the fork's releases. Keep it if upstream edits that line.
- The Sponsor feature is deleted (`SponsorshipDialog`, `useSponsorButtonEnabled`, `/settings/sponsor-button-enabled`). On a sync, resolve modify/delete with `git rm`, and drop upstream hunks in `AppLayout` / `SettingsAdmin` / `bootstrap` that add it back.
- `MARKETING_PAGES` stays `[]`.
- The `securityLog.settings.sponsor-button-enabled` label is kept on purpose so that old audit rows still display. Do not remove it as dead.
