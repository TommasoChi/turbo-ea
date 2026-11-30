---
title: The admin Run fills inside one transaction; only the nightly commits per card
author: Claude
date: 2026-11-30
branch: feat/calculation-fill-when-empty
id: l-3c013919
scope: repo
status: active
src: agent
touches:
  - backend/app/services/calculation_fill.py
  - backend/app/api/v1/calculations.py
---

## Decided

- The Run's fill pass (`fill_cards_of_type`) works on the request's session and commits at the end together with the recalculation, so one admin Run stays one transaction and one auto-batch.
- Candidates come back in `Card.id` order (`candidate_card_ids`), so the row locks of two overlapping Runs, or a Run and the nightly, are taken in the same order and cannot cross.

## Tried and ruled out

- A commit per card inside the Run (proposed by the security review): it would split one admin action into many commits and batches. The nightly does commit per card, because it has no request to belong to and must never hold a session across the whole pass.

## Watch out

- A long Run holds the candidates' row locks and the calculation row (`last_run_at`) until its final commit. A concurrent save of a card of that type waits for it, and Postgres may abort one of the two as a deadlock.

In the code: `backend/app/services/calculation_fill.py` (`candidate_card_ids`, `fill_cards_of_type`, `run_nightly_fill`), `backend/app/api/v1/calculations.py` (`recalculate_type`).
