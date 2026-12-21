---
title: "A bound in the Automations request schema answers before the feature's own worded problems"
author: Claude
date: 2026-12-18
branch: feat/automations-1
cost: { minutes: 60 }
id: l-c36f28b1
scope: repo
status: active
src: agent
touches:
  - backend/app/schemas/automations.py
  - backend/app/services/automations/model.py
  - backend/app/services/automations/rule_service.py
  - frontend/src/features/automations/problemWords.ts
  - frontend/src/features/automations/RuleEditorPage.tsx
---

## Decided
- A refused Automations rule answers 422 with `{"detail": {"problems": [{code, path, params}]}}`; the editor words each problem beside its field. A tight `min_length` / `max_length` on `RuleIn` (`schemas/automations.py`) answers earlier, with FastAPI's list-shaped `detail`, and the person reads the validator's raw English sentence ("String should have at least 1 character").
- The schema keeps only wide bounds against abuse (`name` up to 10 000). The normal cases are refused by the rule model: `model.identity_problems` (empty or over-long name, empty card type), raised by `rule_service._restore` on create, update and the test run of a draft, on or off.
- A non-empty unknown card type is still stored paused with the problem listed: a rule whose card type was deleted later must stay editable.
- Where a bound still lives only in the schema (`description` 4000, `subject_type` 100) the editor caps the input (`maxLength` through `slotProps.htmlInput`).
- An empty card type reads "Choose a card type." (`when.cardTypeMissing`, chosen in `problemText` when `params.subject_type` is empty). The key is not under `problems.*`: `actionCodes.test.ts` keeps that prefix equal to the backend's problem codes.

## Tried and ruled out
- Only dropping `min_length` from the schema: `_restore` refused a save only for structure problems, so a paused rule with an empty name or no card type would have been stored.
- Refusing every unknown card type on save: it would block editing a rule whose type was deleted.

## Watch out
- Unit and API tests did not see it, because each asserted its own layer; the browser spec did. A new bounded string on a route schema of this feature needs either a worded problem in `model.py` or a cap on the input.

In the code: backend/app/schemas/automations.py (`RuleIn`), backend/app/services/automations/model.py (`identity_problems`), backend/app/services/automations/rule_service.py (`_restore`), frontend/src/features/automations/problemWords.ts.
