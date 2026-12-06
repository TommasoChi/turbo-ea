---
title: "A key argument in a formula is refused unless it is quoted text, and never by function name"
author: Tom
date: 2026-12-06
branch: feat/calculation-formula-rules
cost: { minutes: 803, tokens: 2610955 }
id: l-10874f49
scope: repo
status: active
src: agent
touches:
  - "backend/app/services/calculation_needs.py#_forbidden_in_tree"
  - backend/app/services/calculation_engine.py
---

Decided: in a calculation formula a keyword argument named `key` is refused (`KEY_ARGUMENT` in `calculation_needs.py`) unless its value is a string literal. It closes `max(items, key="".ljust)`, where `max` itself calls the bound method, past the method-call refusal.

Ruled out: refusing every `key=`. `PLUCK(items, key)` and `FILTER(items, key, value)` have a parameter named `key` (a dot-path string), so the total ban refused formulas that worked and the startup pass would have switched active calculations off. The code review found it; no test did.

Ruled out: checking only calls named `min` / `max`. It would hold today only because simpleeval looks a called name up in its function table and never in variables (`m = max` then `m(...)` is FunctionNotDefined); the check on every `key=` does not lean on that detail.

Watch out: a new `SAFE_FUNCTIONS` entry that calls one of its arguments, or resolves a string with `getattr`, reopens the hole. PPM custom-field formulas (`ppm_fields.py`) use the evaluator without this refusal, on purpose.
