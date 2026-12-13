---
title: "Keep private names, credentials and commercial data out of public changes and manual screenshots"
author: Tom
date: 2026-12-13
branch: doc/frontend-review-guidelines
id: l-b84cfc63
scope: repo
status: active
replaces: l-1054e5dd
src: agent
touches:
  - CONTRIBUTING.md
  - ".github/pull_request_template.md"
  - CHANGELOG.md
  - ".claude/agents/docs-keeper.md"
  - scripts/docs/docker-docs.sh
  - scripts/screenshots/README.md
  - scripts/screenshots/pages.ts
  - scripts/screenshots/capture.ts
  - docs/admin/extensions.md
  - backend/app/services/extensions/license.py
  - backend/alembic/versions/182_encrypt_extension_license_text.py
---

## Decided

Treat everything that can reach the public repository or a published manual as public from the first push. Describe product behaviour and the protection a change provides. Keep private customer context, incident details and the prior exposure out of public text. Record sensitive rationale only in an authorized private channel. The original storage change (migration 182) was one example. This applies to every feature and every language.

## What to check before sharing

- Review the full branch history and diff, including commit messages, branch and file names, PR text and test plans, changelog, comments, docstrings, tests, fixtures, seed data, sample configurations, translations and shared learnings. Check attached logs, exports, screenshots and other artifacts too. Earlier commits and PR revisions may remain accessible after cleanup or a squash merge.
- Look for reserved names and keywords, aliases, abbreviations, spelling and case variants, internal project codes, real organizations, providers, people, email domains, logos, account names, hostnames, URLs, paths and identifiers. Include keys hidden in examples, formulas, filenames and links. Keep the actual list of private terms outside Git. Never paste the matched values into a public report or learning.
- Protect secrets and credentials, API keys, tokens and license keys. Also protect commercial data such as application, IT component and initiative costs, budgets, rates, forecasts, supplier terms, license quantities, usage, renewal dates and contract references. Totals, chart labels and combinations of otherwise ordinary details can identify a customer or reveal a deal.
- Build examples from scratch with fictional names, identifiers and internally consistent amounts. Never copy real records into a demo or retain real amounts under renamed entities. Use clearly synthetic placeholders for secrets.

## Manual screenshots

- Use scripts/docs/docker-docs.sh capture only on the isolated tea-docs stack with fresh synthetic data. Never use a live instance, a real user session or a production database copy. See [the capture guide](../../scripts/screenshots/README.md) and [docs-keeper](../../.claude/agents/docs-keeper.md).
- Inspect every affected final image at readable size in all ten locales, including reused images in changed pages. Check headers, avatars, breadcrumbs, menus, filters, search text, tables, totals, axes, legends, tooltips, notifications and background panels. Check the filename, image metadata, alt text and caption too. A successful capture, text search or secret scan cannot establish that the pixels are safe.
- If a value is real or uncertain, withhold the image. Correct the synthetic fixture or the demo page before capture, regenerate the affected images and inspect them again. Never edit a live database or rely on cropping or blurring a real screenshot.

## If something slips through

Stop publication and notify the owner privately with the affected paths and locations. Keep the values out of the report. If exposure already occurred, follow the incident process, including revocation or rotation of exposed credentials. Editing the latest file alone cannot undo a disclosure.
