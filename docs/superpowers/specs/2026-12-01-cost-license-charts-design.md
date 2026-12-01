# Cost-year alignment, stacked licensing charts and nightly recovery

**Status:** Independently reviewed; awaiting user approval. The user selected used + available for licensing. Enabling Forecast in the report remains a proposal, not an approved change.
**Baseline:** `f80c642bf3a975f31fe3b39a8854ead6ec214463`, version 2.227.0. Main and the feature branch are aligned; no product changes have started.
**Branch:** `codex/fix-cost-license-charts`, primary checkout only.

## Intent and scope

Correct the selected-year presentation in the Costs section of Application and IT Component cards. Replace overlapping licensing series with an additive used/available representation shared by card sections and the Licensing report. Propose making the report's Forecast year selectable, matching the card's planning window. At the user's request, also repair the interrupted backend mutation generation shown by the linked nightly job.

Existing cost/license amounts, catalogues, permissions, card visibility and stored fiscal-year rows remain authoritative. There are no database migrations, schema changes, data repairs or automatic confirmations. Initiative/Build Cost ERP behavior is outside this change.

## Approaches and decisions

- **Licensing:** the user chose one stacked bar: 100 licensed and 80 used becomes 80 used + 20 available. Separate bars and summing licensed + actual were not selected.
- **Cost highlight:** use the existing ECharts builder with a reversed copy of its internal rows and a non-inverted category axis. This preserves Forecast at the top visually and avoids the installed ECharts 6.1.0 inverse-bar `markArea` positioning defect. A category-name substitution still reproduced the defect; a custom renderer added unnecessary registration. No manual index correction, input mutation, library upgrade or new dependency is needed.
- **Shared charts:** update the existing `components/licensing/` option builders and wrappers so the card and report render the same values. Keep their present orientations, catalogue ordering, metric separation and per-pair hues.
- **Forecast proposal:** extend the existing read/report path by one year rather than introducing a new endpoint or synthesizing future rows. User approval is still required for this part.

## 1. Costs: one selected fiscal year

The bold year, highlighted band, TCO, item tiles, confirmation action and warning must all refer to the same selected fiscal year. Preserve the visual descending order (Forecast first), existing amounts, opacity rules, RTL support and the fiscal-year selector.

The defect was reproduced using real ECharts SVG/SSR: with FY26 selected, its label center was at y=40 but the highlight occupied y=53.33–80, the FY25 row. It also occurred with all values zero. Reversing an internal copy and using `inverse: false` passed 72 diagnostic renders across row counts, heights, zero/nonzero values, LTR/RTL and every selected row. These diagnostics are evidence for the approach, not a substitute for regression tests.

For an unconfirmed year with an earlier source row, retain the warning that names the selected year and the actual source year. If no source row exists, use a separate translated message stating that the selected year has no saved amounts; do not print an empty source-year placeholder. Keep current-year-only carry-forward and all write/confirmation permissions unchanged.

## 2. Licenses: used + available

For each metric/type pair with a known actual count, draw adjacent segments in one stack:

- Used = actual.
- Available = `max(licensed - actual, 0)`.
- The total drawn is `max(licensed, actual)`; licensed and actual are never added together.

Examples: 100/80 produces 80 + 20; 100/100 produces 100 + 0; 100/120 produces 120 + 0. Overuse remains visible through the true count, existing ratio and server-provided status; it is not clipped or represented by negative availability. Zero licensed with positive usage remains representable.

When actual is absent/null, usage and availability are unknown: show the licensed allocation with neutral/labelled styling and the existing missing-actual indication, without claiming zero use or full availability. Forecast likewise shows planned licensed counts only, without an actual segment or consumption/compliance claim. Preserve the difference between absent actual and actual=0, and between an absent historical cell and a stored zero-valued cell.

Apply the same rules to `PairBars` and `PairHistory`, including expanded report rows. Historical bars remain per-year columns; pair bars remain horizontal. Each metric retains its own scale. Used is solid, available is a lighter segment in the pair's existing hue; unknown/planned allocation is identified as licensed/planned, not as available. Tooltips, end labels, pair buttons and legends describe the same values, with translations and existing catalogue label resolution. Status remains a server decision; arithmetic for segment lengths does not introduce a frontend status calculation.

## 3. Forecast in the Licensing report — proposal

Today the frontend excludes `current+1` from the picker and the API refuses it with `forecast_not_selectable`. The shared year window already includes it. If approved:

- Offer the full shared window `current-4 … current+1`, including restored saved Forecast selections. FY27 is the Forecast when the server's current fiscal year is FY26; never hardcode calendar years.
- Permit `current+1` in the existing report endpoint; reject years outside that window. Retain the existing HTTP 400 error codes: `forecast_not_selectable` above `current+1`, `fiscal_year_out_of_range` below `current-4`, and the existing validation precedence. Preserve missing-permission and hidden-card behavior.
- Forecast reads only its own stored rows, including a confirmed empty row. It never carries counts or actuals forward from the current/past year. No rows are created merely to populate the report.
- Set Forecast card-row `status` and `worst_pct` to null, consistent with the card endpoint and the existing nullable report-row contract. Keep existing technical metric/type status fields and DTO shapes; no new nullable schema fields are required.
- A fiscal-calendar change can make a year containing recorded actuals become Forecast. The report's read projection then returns `actual=null` and `pct=null`, deriving the existing technical metric/type states from the allocation with no actual; it preserves every response field. Never clear or rewrite those stored actuals. Reading the same year as current/past again returns its recorded actuals. This is a contract for the newly permitted report year, not a change to the existing card endpoint's payload.
- The report's Forecast chart/table/expanded rows display licensed planning counts and no actual, utilisation or compliance indicators. Do not turn a null card status into a visible compliant state. Hide the status tiles and status column/badges, and clear the status filter when entering Forecast so a previous status choice cannot hide planning rows. Retain applicable metric/type/card/scope/group filters and existing Platform aggregation. If the restored/current sort targets a hidden actual, utilisation or status column, use Name ascending; retain any sort whose column is still visible.
- Pair history opened from a Forecast row still shows all its years: current/past columns retain recorded usage and availability, while only the Forecast column shows planned allocation alone.
- Current-year licensed-only carry-forward, past-year reads and the six-year window remain unchanged. Regenerate OpenAPI documentation for the changed route description/behavior.

## 4. Backend mutation nightly recovery

**Requested evidence:** [run 46600664497, backend shard 3/6](https://github.com/TommasoChi/turbo-ea/actions/runs/46600664497/job/142480778195). Its actual checkout was `db8f7fe68860af2e369dec44d088ec733119b7b8`; the current baseline is newer, but the relevant generation and resource-limit paths remain unchanged.

The first half failed with `MemoryError` in mutmut's `create_mutants`. The workflow applies `ulimit -v 3145728` before starting the wrapper, so the 3 GiB virtual-memory cap also constrains generation. The second half reached test collection but could not import `AnalysisStatus` from the generated `app.api.v1.turbolens`. Inspection of the saved `nightly-state-backend-3` artifact (ID `15464037924`) confirms that `./app/api/v1/turbolens.py` is **zero bytes**. The original source defines the enums. This is a generation/recovery failure; changing the test's import would hide the broken generated module.

The repair must allow the next half/run to regenerate incomplete output instead of accepting it as a valid cached module. Invalidate empty generated modules whose original source is nonempty, together with the generation metadata that would otherwise make mutmut skip them. Check the entire generated backend tree, including modules outside the current shard: pytest can import those too. Perform this check before generation and after a generation error, preserving other modules' valid measured verdicts and the resumable checkpoint behavior. Confirm the pinned mutmut version's cache layout before choosing which sidecars to invalidate.

For backend runs, move the existing 3 GiB virtual-memory cap from the workflow shell to pytest process initialization through the existing mutation plugin. Apply it when `MUTANT_UNDER_TEST` is **present**, including its empty value for clean/stats passes. Leave ordinary pytest runs and the generation/orchestration process uncapped by this test-worker limit, retain any stricter inherited limit, and preserve the plugin's source-scan deselection. The backend workflow must no longer impose this cap on generation. Keep the MCP workflow's existing protection unchanged; this failure does not justify expanding the repair to its harness. Do not raise timeouts or exclude the affected module/tests.

An incomplete generation must fail visibly, be named in the harness diagnostics, and leave recoverable state. Neither a generation failure nor an unmutated test-collection failure may be presented as a killed mutant or a passing shard. Keep shard counts, budgets, mutation scope, score floors and required checks intact. No product/API changes or database changes are part of this nightly repair.

## Verification and delivery

- Observe regression failures before product fixes. Test real SVG geometry for the selected cost band, visual order, zero totals, first/last rows and RTL; preserve input immutability. Component tests cover warning text with and without a source year.
- Test licensing stack lengths/total, overuse, zero allocation, absent actual, absent cells and Forecast in both builders, then card/report rendering and pair selection. Preserve keyboard access and unclipped tooltips.
- If Forecast is approved, add API/service tests for success, 403, hidden cards, stored empty/missing future rows, no carry-forward, non-January fiscal starts and out-of-window years; retain existing current/past and Platform regressions. Test a calendar transition with stored actuals: Forecast output masks them without changing storage, and a subsequent current/past read still returns them. Test full history and saved/restored hidden-column sort fallback.
- For the nightly repair, reproduce interrupted generation using temporary files and mocked process results: an empty generated module outside the current shard, with `.py.meta` and `.py.spans` still present, must be regenerated on resume; a second valid module and its cached verdicts must survive. Failures must remain nonzero and appear in harness diagnostics. Update the existing workflow guard's backend assertion to verify that both halves leave generation free of the shell cap and the pytest plugin applies the worker cap; retain its MCP assertion. Test stats, empty-value clean and active-mutant contexts, ordinary pytest and stricter inherited limits. Run only the affected mutation-script/workflow guard tests locally; use GitHub Actions for the actual mutation run.
- Use targeted tests one selection at a time, project agents and the repository's translation/documentation/browser workflow. No local mutation testing, whole local suites, owner-instance tests or VAPT. Mutation evidence comes from CI when a PR is requested.
- Update the relevant English manual and UI keys; delegate the nine locale siblings. Capture the affected existing UI states on isolated stacks and check the manual/image contract. Follow the normal version/changelog and pre-PR review sequence when publishing is requested.
- Protected cost/licensing rule wording will need factual updates to match the accepted design; draft them and obtain explicit approval per file before editing. This spec does not authorize edits to those rules.

## Agent's calls

Keep current chart orientations, semantic tokens and pair hues. Use existing components and the verified axis workaround. Preserve numeric consumption labels and server status semantics. Treat unknown actual as unknown, clamp only available to zero on overuse, clear the inapplicable status filter on entry into Forecast, and fall back to Name ascending only when a sort column is hidden. Forecast masking is a read-only projection of existing data; history remains complete. The user-facing decision still pending is whether to enable Forecast in the report. No PR, merge or deployment is authorized by writing this spec.
