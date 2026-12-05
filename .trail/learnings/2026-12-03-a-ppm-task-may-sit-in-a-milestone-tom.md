---
title: "A PPM task may sit in a milestone; only a Gantt drop refuses one"
author: Tom
date: 2026-12-03
branch: sync/upstream-2.229.0
cost: { minutes: 7, tokens: 8931 }
id: l-745758af
scope: repo
status: active
src: agent
touches:
  - backend/app/api/v1/ppm.py
  - backend/app/services/ppm_gantt_move.py
  - mcp-server/turbo_ea_mcp/ppm.py
---

## Decided
On the 2.229 sync the fork took upstream's rule: a task's `wbs_id` may point to a milestone of its own initiative (`_require_wbs_in_initiative` only calls `wbs_of_initiative`). The fork's earlier refusal (`check_new_parent` on the task's package) was dropped, and MCP `save_ppm_tasks` was aligned. A work package's `parent_id` may also be a milestone through `create_wbs` / `update_wbs`; that was true on both sides and was never refused. Only a Gantt drop refuses a milestone (`_check_new_parent`). The MCP `save_ppm_work_packages` stays stricter: no milestone as a new parent, and no `is_milestone` on a package that holds work packages (one holding only tasks may become one).

## Tried and ruled out
Keeping the fork's task refusal: upstream's web UI and API already accept it, and two behaviours for one route would split the fork from upstream at every sync.

## Watch out
A rule draft claimed that a work package's new parent refuses a milestone. No route ever did. Check the route before writing such a sentence.
