---
title: "\"Has this attribute been written\" is compared as JSON text, never with !="
author: Tom
date: 2026-12-06
branch: feat/calculation-fewer-triggers
cost: { minutes: 957, tokens: 2954264 }
id: l-e17d92b0
scope: repo
status: active
src: agent
touches:
  - "backend/app/services/card_write_service.py#update_card"
---

Decided: in `update_card`, `written_attributes` compares `json.dumps(value, default=str)` of the stored and the new value. It is the only thing that restores a calculated target a person wrote over when the calculation reads only relations.

Ruled out: `!=`. Python says `1 == 1.0 == True`, so a same value of another type was not counted as written and stayed stored. Adding `type(a) is not type(b)` closed it only at the top level: `[1] == [1.0]` and both are lists.

Ruled out: `sort_keys=True`. It raises `TypeError` on a nested object with keys of mixed types, which an extension can pass through `ctx.data.update_card`; the save failed where it used to succeed.

Watch out: three security review rounds found these one after the other; no test did. A key-order difference counts as a write: one extra engine run, accepted.
