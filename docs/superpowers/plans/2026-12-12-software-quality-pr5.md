# Software quality PR 5 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ruff rules UP047, B905, S314 and B023 are at zero and enforced by CI in `backend/` and `mcp-server/`.

**Architecture:** 48 places: 47 backend and 1 MCP. One is a real fix: the Archi-native ArchiMate import parses an admin upload with the stdlib, so a hostile file is expanded instead of refused (S314, E20). It moves to `defusedxml` with its own regression test, a patch bump and a changelog line. B023 (4) is read and is not a bug in either file; the closures are rewritten so they do not capture a loop variable. B905 (26) is read case by case, and every `zip` gets `strict=True` or `strict=False` with the reason. UP047 (16) moves generic functions to type-parameter syntax by hand. Then the four codes join `select`.

**Tech Stack:** Ruff 0.17.6 (Python 3.12), `defusedxml` (already a backend dependency), pytest, mypy.

**Spec:** `docs/superpowers/specs/2026-12-11-software-quality-zero-lint-warnings-design.md` (PR 5: E14, E23, E20, E21).

## Global Constraints

- Recounted on 2026-12-12, Ruff 0.17.6 `--target-version py312`: backend 47 (B905 26, UP047 15, B023 4, S314 2), MCP 1 (UP047 `turbo_ea_mcp/api_client.py:36`). Migrations: 1 UP047 (`182_encrypt_extension_license_text.py:38`), exempt.
- Each Ruff code goes into `select` in `backend/pyproject.toml` **and** `mcp-server/pyproject.toml`, in the same order (the mirror test).
- The migrations exemption gains `UP047` (spec E14); no file under `alembic/versions/` is edited.
- A suppression carries its reason on the line and is listed in the PR description (owner's decision 1).
- SDK versions are frozen (`SDK_VERSION` 1.5, `UI_SDK_VERSION` 1.19): no exported signature of `app/services/extensions/` changes (`contribution_guard.py` and `cron.py` are internal).
- Only E20 changes behaviour. It gets a regression test that fails before the fix, a patch bump of `/VERSION` (2.243.0 → 2.243.1) and a `CHANGELOG.md` `### Security` line (spec, Non-goals). Any other behaviour change stops and asks the owner.
- A mutation survivor is answered with a test, never with a pragma to get green (spec, Constraints). A `strict=True` mutated to `False` cannot be killed where the lengths match by construction, so Task 3 drops the `zip` wherever a plain loop says the same. If the gate still reports such a survivor, it gets `# pragma: no mutate, lengths equal by construction`, listed in the Test Plan (owner's decision, 2026-12-12; testing-ci.md, equivalent mutant). Any other survivor gets a test.
- Proof: `ruff format --check . && ruff check .` clean in `backend/` and `mcp-server/`; mypy clean.
- Board after the merge: L32, L10, L20 and L17 move to `DONE`.

## Review Focus

1. S314: a hostile native upload must become a 422, never a 500 nor a saved example. `defusedxml` raises `DTDForbidden` / `EntitiesForbidden`, which are `ValueError`s. `_exchange_xml_from_upload` (`metamodel.py:3285-3288`) catches `ValueError` and hands the text to `validate_exchange`, which refuses it. Today the same file is expanded, validates and is saved (201). Task 1 pins both the converter and the route.
2. B905 `strict=True` on a line where the two sides can differ turns a silent truncation into a `ValueError`. Every `strict=True` below cites why the lengths match. The one place where they can differ, the LeanIX sheet row against its headers, stays `strict=False`.
3. B023 rewrites must keep the same values: `problem()` in `licensing_migration.py` reports the `field`, `category` and `value` of the entry being read; `settle_markup` in `document_collab.py` sees the `allowed` set as it is after the pass's `|=`.
4. UP047 with a bounded `TypeVar` keeps the bound (`def f[T: Base](…)`). A `TypeVar` left unused is deleted. `cast("T | None", …)` still type-checks (Task 4, mypy step).
5. `itertools.pairwise` in `test_seed_demo.py` yields the same pairs as `zip(dated, dated[1:])`.

---

### Task 1: S314, the Archi-native import parses with defusedxml (E20)

**Files:**
- `backend/app/services/archimate/archi_native_import.py:21,130`
- `backend/tests/services/test_archi_native_import.py` (new test)
- `backend/tests/api/test_archimate_viewpoint_examples_api.py` (new test)
- `backend/tests/services/test_archimate_viewpoint_example_seed.py:76` (trusted repo fixtures: same parser, no `noqa`)
- `VERSION`, `CHANGELOG.md`

- [ ] **Step 1:** Write `test_a_native_model_with_a_dtd_is_refused` in `test_archi_native_import.py`: `NATIVE_MINI` preceded by `<!DOCTYPE model>` (a DTD with no entity, so only `forbid_dtd` can refuse it and its mutant dies); `with pytest.raises(DTDForbidden): convert_archi_native_to_exchange(xml)` (`from defusedxml import DTDForbidden`).
- [ ] **Step 1b:** Write `test_upload_rejects_a_native_model_with_a_dtd` in `tests/api/test_archimate_viewpoint_examples_api.py`, on the pattern of `test_upload_rejects_invalid_xml`: post the same Archi-native model with `<!DOCTYPE model [<!ENTITY x "y">]>` → 422; the example's name is not in the list the viewpoint returns afterwards.
- [ ] **Step 2:** `./scripts/test.sh tests/services/test_archi_native_import.py tests/api/test_archimate_viewpoint_examples_api.py` → both new tests FAIL (the stdlib parses the DTD; the route saves the example).
- [ ] **Step 3:** In `archi_native_import.py`, parse with `from defusedxml.ElementTree import fromstring` and call `fromstring(native_xml, forbid_dtd=True)`, as in `validate.py`. Keep `Element, SubElement, indent, tostring` from `xml.etree.ElementTree`: they build output and parse nothing. In `test_archimate_viewpoint_example_seed.py`, import `fromstring` from `defusedxml.ElementTree`.
- [ ] **Step 4:** `./scripts/test.sh tests/services/test_archi_native_import.py tests/services/test_archimate_viewpoint_example_seed.py tests/api/test_archimate_viewpoint_examples_api.py` → PASS.
- [ ] **Step 5:** `VERSION` → `2.243.1`. In `CHANGELOG.md`, add `## [2.243.1] - <merge date>` with `### Security` and the line: "The Archi-native ArchiMate import refuses a file with a DTD or entities instead of expanding it."
- [ ] **Step 6:** Commit "Parse the Archi-native ArchiMate import with defusedxml".

### Task 2: B023, closures without a loop variable (E21)

**Files:** `backend/app/services/licensing_migration.py:180-200`, `backend/app/services/document_collab.py:181-184`.

Neither is a bug: both closures run within the iteration that made them. They are rewritten so no closure captures a loop variable.

- [ ] **Step 1:** `licensing_migration.py`: delete the nested `problem()`. Add a module function `_problem(field: str, category: Any, value: Any, reason: str) -> dict` that returns the same dict (`"field"`, `"category": str(category)`, `"value": str(value)[:50]`, `"reason"`). The two calls become `problems.append(_problem(field, category, value, reason))`, with the literal `"no_category"` in the first.
- [ ] **Step 2:** `document_collab.py:183`: `lambda text, allowed=allowed: settle_markup(text, doc_kind, allowed.__contains__)`. `_map_texts` calls `fn(text)` with one argument (`document_collab.py:119-126`).
- [ ] **Step 3:** `ruff check --select B023 .` → no findings; `./scripts/test.sh tests/services/test_licensing_migration.py tests/services/test_alembic_192_license_metrics.py tests/services/test_document_collab.py` → PASS.
- [ ] **Step 4:** Commit "Bind the loop values the licensing migration and document save use".

### Task 3: B905, zip with strict (E23)

Each line was read on 2026-12-12. The comment column says why the lengths match.

| File:line | `strict=` | Why |
|---|---|---|
| `api/v1/cards.py:3511`, `api/v1/events.py:443,476`, `api/v1/mutation_batches.py:433`, `api/v1/reports.py:282,694` | True | `payloads` comes from the same event list, one per event (scrub, `redact_cost_events`, `add_cost_summaries` each return one payload per input) |
| `api/v1/mutation_batches.py:673` | True | `payloads` scrubs `[event.data for event in all_events]` |
| `services/audit_labels.py:154` | True | `keysets` gets one entry per payload in the loop above |
| `services/cost_event_redaction.py:54,57` | True | docstring: `payloads` is parallel to `events` |
| `services/cost_event_redaction.py:90` | True | `summarise` returns one text per payload it gets |
| `services/dashboard_query.py:1362,1374,1379` | True | `dims` and the raw/name tuples have two items each; `keys` gets one per dimension |
| `services/eol_service.py:152` | True | `asyncio.gather` returns one result per awaitable |
| `services/event_cost_scrub.py:326` | — | `[(None, p) for p in payloads]`, the shape of line 322; no zip |
| `services/extensions/contribution_guard.py:430` | True | `origins` starts at `len(items)` and every insert into `items` inserts into `origins` (lines 298-315, 356) |
| `services/extensions/cron.py:108` | True | five fields, checked just above |
| `services/metamodel_strings.py:517` | — | `itertools.pairwise((*slot.path, None))`: same pairs, and right for the empty path of a flat slot (`flat_slot`, line 292), where `strict=True` would raise and break every category, dashboard, regulation and resource translation |
| `services/ppm_fields.py:699` | True | an `ast.Compare` has one comparator per operator |
| `services/seed.py:6565` | True | `new_opts` is a comprehension over `options` |
| `services/survey_yearly_items.py:206` | True | `preview_*` returns one old value per op (`step` per op) |
| `services/migration/sources/leanix/xlsx_parser.py:628` | False | a LeanIX row can be shorter or longer than its header row; extra cells are dropped by design |
| `tests/api/test_ppm_build_cost.py:401` | True | two literals of three items |
| `tests/services/test_data_quality.py:1077` | — | `enumerate(cards, start)`; no zip |
| `tests/services/test_seed_demo.py:169` | — | `itertools.pairwise(dated)` instead of `zip(dated, dated[1:])` |

- [ ] **Step 1:** Apply the table. Add a short comment on the `strict=False` line: `# a row may be shorter or longer than the headers`.
- [ ] **Step 2:** `ruff format . && ruff check --select B905 .` → no findings.
- [ ] **Step 3:** `./scripts/test.sh tests/services/test_audit_labels.py tests/services/test_cost_event_redaction.py tests/services/test_license_event_redaction.py tests/services/test_dashboard_query.py tests/api/test_dashboards.py tests/services/test_eol_query.py tests/api/test_eol.py tests/services/test_event_cost_scrub.py tests/services/test_extension_contribution_guard.py tests/api/test_metamodel_ext_contributions.py tests/services/test_extension_cron.py tests/services/test_metamodel_strings.py tests/services/test_ppm_fields.py tests/services/test_ppm_fields_formula_forms.py tests/services/test_survey_yearly_items.py tests/services/test_migration_leanix_xlsx_parser.py tests/services/test_migration_leanix_xlsx_parser_exact.py tests/api/test_event_cost_feeds.py tests/api/test_license_event_feeds.py tests/services/test_rollback_service.py tests/api/test_cards.py tests/api/test_ppm_build_cost.py tests/services/test_data_quality.py tests/services/test_seed_demo.py tests/api/test_events.py tests/api/test_mutation_batches.py tests/api/test_mutation_batch_rollback_access.py tests/api/test_reports.py tests/api/test_reports_extended.py` → PASS.
- [ ] **Step 4:** Commit "Say whether each zip must be the same length".

### Task 4: UP047, type parameters (E14)

**Files:** `backend/pyproject.toml` (migrations entry); `app/services/bo_relationship.py:713`, `card_type_categories.py:92`, `item_catalogue.py:52,58,73,109`, `lifecycle.py:213`, `ppm_gantt_move.py:36`, `process_lane_orgs.py:36,58,62`, `relation_orientation.py:64`, `yearly_rows.py:33,43,105`; `mcp-server/turbo_ea_mcp/api_client.py:36`.

- [ ] **Step 0:** Add `"UP047"` to the migrations entry of `backend/pyproject.toml` (`"alembic/versions/*.py" = [...]`).
- [ ] **Step 1:** In each function: `def f[T](…)` (`def f[T: Bound](…)` when the `TypeVar` has a bound; constraints become `[T: (A, B)]`). Delete each module's `TypeVar` and its import when nothing else uses it. Keep `cast("T | None", …)` as it is.
- [ ] **Step 2:** `ruff format . && ruff check --select UP047,F401 .` in `backend/` and `mcp-server/` → no findings. `bo_relationship.py`: the nested `apply` (lines 765-766) also uses `SnapshotItem`; give it its own `[SnapshotItem: BaseModel]` parameter too, then delete the `TypeVar`.
- [ ] **Step 3:** From `backend/`: `python -m pip install -e ".[dev]" --upgrade --upgrade-strategy eager`, then `python -m mypy app/` → no new error.
- [ ] **Step 4:** `./scripts/test.sh tests/api/test_bo_relationship_api.py tests/services/test_card_type_categories.py tests/api/test_card_type_categories.py tests/services/test_item_catalogue.py tests/services/test_lifecycle.py tests/services/test_relation_lifecycle_readers.py tests/services/test_ppm_gantt_move.py tests/services/test_process_lane_orgs.py tests/services/test_relation_orientation.py tests/services/test_yearly_rows.py`; `cd mcp-server && venv/Scripts/python -m pytest -q` → PASS (apart from `test_document_tools.py::TestHtmlToText::test_unclosed_and_stray_tags_do_not_fail`, which also fails on `main`).
- [ ] **Step 5:** Commit "Use type parameters for the generic functions".

### Task 5: enforce

- [ ] **Step 1:** Add `"UP047", "B905", "S314", "B023",` to both `select` lists, after `"UP042",`.
- [ ] **Step 2:** `ruff format --check . && ruff check .` in `backend/` and `mcp-server/` → clean; `cd mcp-server && venv/Scripts/python -m pytest tests/test_vulture_gate.py -q` → PASS.
- [ ] **Step 3:** In the spec's PR table, `| 4 |` → `| 4 (#160) |`.
- [ ] **Step 4:** Commit "Enforce UP047, B905, S314 and B023".

### Task 6: instruction files (only with the owner's yes, one file at a time)

- `CLAUDE.md` and `AGENTS.md` line 82: append `` `UP047`, `B905`, `S314`, `B023` `` after `UP042`. Then `diff CLAUDE.md AGENTS.md` → empty; `test_agent_instructions_budget.py` → PASS.
- `.claude/rules/archimate.md:75-79` (XXE paragraph): it says `archi_native_import.py`'s stdlib `fromstring` only re-serializes validated content, but the upload route converts before it validates (`metamodel.py:3287`). Proposed text: "…parsed only through `defusedxml.ElementTree.fromstring(xml, forbid_dtd=True)`: in `validate.py` and, for an Archi-native upload, in `archi_native_import.py`, which converts before validation. Never the stdlib parser on untrusted input."

Without a yes, nothing: the spec leaves line 82 to E35.


## Feature map coverage

One row per touched feature. The Related column names every §2a relation that starts or ends there, as of 2026-12-12.

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 16 ArchiMate | →18, →3; 3→, 17→, 18→, 21→ | The Archi-native import refuses a DTD or entities; a hostile file is reported by `validate_exchange` instead of expanded. Mapping, viewpoints, Exchange import (already `defusedxml`) and LDV are unchanged | 1 |
| 11 Licensing | →10, →42; 2→, 10→, 21→, 28→ | `licensing_migration.py`: same problem rows from a module function; `item_catalogue.py` / `yearly_rows.py` signatures only | 2, 4 |
| 10 Costs | →2, →32, →11, →36, →4; 1→, 2→, 3→, 4→, 11→, 12→, 13→, 22→, 27→, 28→, 32→, 34→, 37→, 41→ | `cost_event_redaction.py`, `event_cost_scrub.py` zip `strict=True` on parallel lists; `item_catalogue.py`, `yearly_rows.py` signatures only | 3, 4 |
| 23 ADR & SoAW | →28, →29, →18, →12; 2→, 21→, 25→, 42→, 46→ | `document_collab.py`: the same `allowed` set reaches `settle_markup`; saves unchanged | 2 |
| 35 Audit & history | 1→, 26→, 27→ | `audit_labels.py`, `mutation_batches.py`, `events.py` zip on parallel lists; same entries and rollback checks | 3 |
| 1 Cards & inventory | →10, →27, →8, →6, →17, →12, →29, →42, →4, →9, →35; 4→, 6→, 9→, 12→, 15→, 17→, 22→, 25→, 28→, 30→, 41→, 42→ | `cards.py` history payload zip; same response | 3 |
| 30 Live updates | →1, →17, →43, →44; 2→, 29→ | `events.py` feed zip; same events | 3 |
| 21 Reports | →11, →26, →14, →22, →32, →23, →18, →16, →8; 2→, 3→, 12→, 13→, 14→, 25→ | `reports.py` activity zip; same payload | 3 |
| 22 Dashboards | →8, →10, →1; 21→ | `dashboard_query.py` zips over two dimensions; same records | 3 |
| 26 EOL | →8, →32, →35; 2→, 21→ | `eol_service.py` zip over `gather` results; same cycles | 3 |
| 42 Extensions | →1, →36, →23, →24, →28, →18, →43; 1→, 2→, 3→, 11→, 29→, 31→, 34→, 41→ | `contribution_guard.py`, `cron.py` internal zips; no exported signature, SDK frozen | 3 |
| 40 Custom locales | →3, →41; 33→ | `metamodel_strings.py` path walk with `pairwise`; same slots, flat slots included | 3 |
| 37 Platform migration | →10, →12 | `xlsx_parser.py` keeps truncating a ragged row (`strict=False`) | 3 |
| 12 PPM / Initiatives | →10, →32, →27, →4, →1, →28, →29, →2, →24, →21, →34; 1→, 2→, 3→, 23→, 27→, 32→, 37→, 41→ | `ppm_fields.py` compare zip; `ppm_gantt_move.py` signature only | 3, 4 |
| 28 Surveys & Todos | →5, →1, →10, →11, →8, →29; 12→, 13→, 23→, 24→, 42→ | `survey_yearly_items.py` preview zip; same preview | 3 |
| 3 Metamodel admin | →16, →8, →21, →12, →32, →10, →15, →5, →6, →42; 8→, 13→, 16→, 25→, 40→ | `seed.py` option fill and `card_type_categories.py` signature; same metamodel | 3, 4 |
| 13 BPM | →4, →3, →28, →29, →21, →10; 2→, 14→, 32→, 46→ | `process_lane_orgs.py` signatures only | 4 |
| 4 Relations | →27, →8, →10, →17, →1; 1→, 10→, 12→, 13→, 17→, 25→, 27→ | `relation_orientation.py`, `lifecycle.py` signatures only; orientation and in-effect rules unchanged | 4 |
| 17 Data Modeller | →4, →1, →16; 1→, 4→, 30→ | `bo_relationship.py` signature only | 4 |
| 46 Demo data | →25, →23, →13 | Test only (`test_seed_demo.py`, `pairwise`) | 3 |
| 43 MCP server | 30→, 42→ | `chunked` signature only; no tool or contract changes | 4 |
| 44 Deploy | 30→ | Nothing: `defusedxml` is already a backend dependency; no image or variable changes | 1 |

Rule files read before the change (§3): `archimate.md` (16); `licensing-items.md`, `cost-items.md`, `cost-fiscal-year.md` (10, 11); `db-sessions-events-audit.md`, `uploads.md`, `extensions-backend.md` (23, 35, 30); `card-read-scope.md`, `relations.md`, `frontend-grids.md` (1, 4); `card-flags-eol.md` (21, 26); `dashboards.md` (22); `extensions-sdk-bridges.md`, `extensions-ui.md` (42); `custom-locales.md`, `i18n-locales.md` (40); `platform-migration.md` (37); `ppm.md` (12); `surveys.md` (28); `settings-and-seed.md` (3, 46); `bpm.md` (13); `data-modeller.md` (17); `mcp-server.md` (43); `diagrams.md` (4, 21); `public-access.md` (30); `deploy.md` (44); `testing-ci.md`.

## Agent's calls

- E20 is the PR's one behaviour change: `forbid_dtd=True` as in `validate.py`, so the two parsers refuse the same inputs. Patch bump and Security line, as the spec's Non-goals ask.
- The test file's `fromstring` also moves to `defusedxml` (no `noqa`): one parser for ArchiMate XML in the repo.
- B023 is rewritten rather than suppressed. The licensing closure becomes a module function; the document one binds `allowed` as a default argument (Ruff's own suggestion), since a helper would need four arguments for one call.
- `strict=False` only in the LeanIX parser. Everywhere else the lengths match by construction, so `strict=True` changes no behaviour and catches a future mismatch.
- `itertools.pairwise` where the two sides are one list and its tail (`metamodel_strings.py`, `test_seed_demo.py`); a plain loop or `enumerate` where a zip only pairs a list with what it was built from.
- Task 6 proposes the line 82 change now, with the owner's yes, instead of waiting for E35 as the spec's line 238 says.
