---
title: test_ci_verdicts.py pins the CI path filters, so a new test helper path breaks it
author: Claude
date: 2026-11-29
branch: feat/build-cost-report
id: l-d94f57b3
scope: repo
status: active
src: agent
touches:
  - backend/tests/core/test_ci_verdicts.py
  - .github/workflows/ci.yml
---

## Watch out

- `test_ci_verdicts.py` holds a copy of the path lists the CI change filters use. Adding a path to a filter in the workflow (for instance a new script the backend tests depend on) without updating the test turns the test red on CI, in a file the branch did not otherwise touch.
- A grep for the exact path string finds the pinned copy; the code graph alone did not show the link.
- Replacing a `pytest.skip` with an assertion is not neutral either: the Guard Ratchet counts a new skip as a lowered bar.

In the code: `backend/tests/core/test_ci_verdicts.py`, `.github/workflows/ci.yml`.
