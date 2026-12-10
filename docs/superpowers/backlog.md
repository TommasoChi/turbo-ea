# Backlog

Things noticed while working on `fix/cost-report` that are out of scope for it. One entry each: what, why it matters, rough size.

## Extend relations to subtypes

**What.** Relation types are defined between card *types* only (for example Application → ITComponent), never between *subtypes*. Cardinality (`1:1`, `1:n`, `n:m`) is also set per relation type, so it cannot differ by subtype.

**Why it matters.** Found while specifying "Group by linked card" in the cost report (`2026-10-30-cost-report-types-sankey-fullscreen-design.md`): every relation on the instance is `n:m`, so no linked card can be offered as a group. Subtype-level relations and cardinality would let a relation be `n:1` for one subtype only.

**Size.** Believed very high: touches the metamodel, relation validation, every relation writer (`relation_orientation.py`), the metamodel editor, importers, workspace transfer and the UI pickers. Needs its own brainstorm and spec before any estimate.

## A malformed card id is a 500, not a 404 or 422

**What.** Many route handlers start with `uuid.UUID(card_id)`, which raises `ValueError` on a malformed id, and no global handler turns it into a client error, so the answer is 500. `parse_uuid` (in `app/api/`) already does the conversion properly and is the helper to use everywhere.

**Why it matters.** Robustness, not security: noisy 500s in the logs and a wrong status for the client. Seen in `list_file_attachments` and `upload_file_attachment`; the same pattern is across `app/api/v1/`. The survey VAPT of 2026-12-10 saw the same 500 on a malformed id, and on a very deeply nested JSON body.

**Size.** Medium and mechanical: grep `uuid.UUID(` in `app/api/v1/`, switch to `parse_uuid`, one regression test per file (or a guard test that forbids the bare call), in one dedicated PR.

## Cost year window reads one year at a time

**What.** `card_costs.get_window` (the Costs section's `GET /cards/{id}/costs`) resolves each of its six years with its own query and one catalogue read per year, up to about 18 queries to open the section. The licensing work (`card_licenses.items_by_card`, built on `yearly_rows.resolve_year`) loads the card's rows once and resolves every year in memory, so the licensing section opens with 2 queries (rows + catalogue).

**Why it matters.** Performance only, no behaviour change: one card at a time, so nobody is hurt today. It is also two code paths for the same year rules, which is how they drift.

**Size.** Small and mechanical, in its own pull request after the licensing one merges: generalise `items_by_card` in `yearly_rows` over the row model, make `card_costs.get_window` call it, and keep the cost tests as the guard unchanged (`test_card_costs.py`, `test_card_costs_api.py`, `test_cost_rollover_loop.py`, the cost report tests). Use `simplify` as a step of that PR.

## Compatibility shims left in the cost code by the licensing work

**What.** Four shims exist only so the unchanged cost tests keep monkeypatching old names: `redact_event_costs` in `cost_field_filter.py` (no production caller, only `test_cost_field_filter.py`), the `FISCAL_YEAR_LOOKBACK` re-export with `# noqa: F401` in `card_costs.py`, the `row_fn` / `fallback_fn` hook parameters on `yearly_rows.resolve` / `editable`, and the `_row` / `_fallback_row` wrappers in `card_costs.py`.

**Why it matters.** About 25 lines and a second code path for the same rules. No behaviour impact.

**Size.** Small, with the "Cost year window reads one year at a time" item above: point those tests at `strip_change_keys`, `fiscal_year.FISCAL_YEAR_LOOKBACK` and `yearly_rows.row` / `fallback_row`, then delete the shims and the hook parameters.

## Cost delete ignores the write window; saved reports leak past their permission

**What.** (1) `card_costs.delete_item` has no `in_window` check, so `DELETE /cards/{id}/costs/{fy}/items/{key}` can erase a year that PUT refuses (the licensing twin was fixed in the licensing branch). (2) `GET /saved-reports` returns `thumbnail` and `config` of public reports of any type without checking the permission that type needs: a viewer without `licenses.view` (or `costs.view`) receives the thumbnail, a picture of the figures, and a role that cannot read a card type receives the hidden card's id in `config.cardId` / `pickedCardId`. Creating a report is correctly gated.

**Why it matters.** Both are Low (found by the licensing VAPT): the first needs an old row to exist, the second shows a picture of numbers the caller cannot open.

**Size.** (1) one line and a test in `card_costs.py`. (2) Small-medium, in its own pull request: in the saved-reports list, withhold `thumbnail` and `config` of reports whose type needs a permission the caller lacks, and drop card ids that `CardReadScope` hides; one test per report type that carries a card id.

## Agent instructions still name the old browser e2e stack

**What.** Since the browser e2e stack is one per branch ([TommasoChi/turbo-ea#142](https://github.com/TommasoChi/turbo-ea/pull/142)), the fixed names `tea-e2e` and `127.0.0.1:18930` are out of date in `CLAUDE.md` and `AGENTS.md` (step 3a), `.claude/rules/testing-ci.md`, `.claude/rules/ppm.md` and `.claude/agents/e2e-tester.md`.

**Why it matters.** Agents execute these files: one that follows the old names looks for a stack that is not there.

**Size.** Small, docs only. Each of these files is edited only after the owner's yes for that file.
