---
title: ast.parse raises MemoryError on Python 3.12 for deep nesting
author: Tom
date: 2026-12-06
branch: feat/formula-engine-analysis
cost: { minutes: 540, tokens: 2003525 }
id: l-e103af01
scope: repo
status: active
src: agent
touches:
  - backend/app/services/calculation_needs.py
  - backend/app/services/calculation_lint.py
---

Code that calls `ast.parse` on text a user wrote must catch `SyntaxError`, `ValueError`, `RecursionError` and `MemoryError`. On Python 3.12 the parser raises `MemoryError` ("Parser stack overflowed - Python source too complex to parse") for a deeply nested expression, not only `RecursionError`: `"-" * 100000 + "1"` and, under the 5,000-character formula cap, `"(" * 199 + "-" * 4500 + "1" + ")" * 199`. An `except Exception` around the call covers it; a hand-written tuple of exceptions does not, and the error then leaves as a 500. Found only at the third security review, in `formula_needs` / `validate_syntax` (`backend/app/services/calculation_needs.py`) and `_parse` (`backend/app/services/calculation_lint.py`): a stored formula of that shape made every card save of its type fail, because `combined_needs` runs outside the per-calculation `except Exception` in `run_calculations_for_card`.
