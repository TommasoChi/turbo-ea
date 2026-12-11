# ArchiMate colours and shape previews implementation plan

> **For agentic workers:** Use `superpowers:subagent-driven-development` with the project’s named agents after owner approval. The calling session owns Git. Steps use checkboxes.

**Goal.** Let an administrator choose the native shape for All or a named subtype from Card Types, see that same choice in Card Mapping, and preview an explicit change to card-type colours.

**Architecture.** Both admin surfaces write the existing Enterprise Object associations and their per-scope default. The native renderer supplies the miniature. The palette uses the type-wide resolution and the fork’s ordinary metamodel colour PATCH.

**Tech stack.** FastAPI, Pydantic, async SQLAlchemy/PostgreSQL, React, TypeScript, MUI, native SVG, Vitest and Playwright.

**Approved design and mockups.** [Design](../specs/2026-12-11-archimate-colors-shape-preview-design.md) · [Interactive walkthrough](../specs/2026-12-11-archimate-colors-shape-preview-design-assets/index.html) · [Card Types](../specs/2026-12-11-archimate-colors-shape-preview-design-assets/shape-preview.png) · [Card Mapping](../specs/2026-12-11-archimate-colors-shape-preview-design-assets/card-mapping.png) · [Colour preview](../specs/2026-12-11-archimate-colors-shape-preview-design-assets/palette-preview.png). The walkthrough’s summary strip is a guide to its examples.

## Global constraints

One feature PR. Delivery order: T1 backend writes → T2 native picker and forms → T3 palette → T4 browser acceptance and release checks. Keep upstream paths, component names, compatible prop names and test group names. The fork’s current native taxonomy, diagram XML and renderer remain authoritative. No new table, column, migration, registry reset, workspace section, diagram conversion or automatic recolouring. All is a null subtype key. Every named subtype has a distinct scope. At most one explicit default belongs to each scope. Existing alternative associations survive a default switch or clear. The approved design’s request, status and display-state tables are part of this plan.

**Rules to read while executing.** Read `.claude/rules/feature-map.md` and its “Where to look” rows for 2, 3, 16 and 21. Across T1–T4 these are `archimate.md`, `diagrams.md`, `settings-and-seed.md`, `card-read-scope.md`, `relations.md`, `cost-items.md`, `licensing-items.md`, `cost-fiscal-year.md`, `card-flags-eol.md`, `ppm.md`, `risk-register.md`, `turbolens-grc.md`, `frontend-grids.md`, `i18n-locales.md` and `custom-locales.md`. T1 also reads `api-contracts.md`, `db-sessions-events-audit.md` and `workspace-transfer.md`; T2–T3 read `frontend-patterns.md` and `frontend/UI_GUIDELINES.md`; T4 reads `testing-ci.md` and `docs.md`. The table below identifies the task responsible for each dependency. A consumer listed for a scope check does not need a product change.

## Review focus

| Input or failure | Required test |
|---|---|
| An ineligible explicit default remains while one usable candidate exists | T2 displays both unavailable default and automatic effective shape; saving an unrelated field preserves the stored ID. |
| Two admins change the same scope through different screens | T1 compares the exact ID under lock; one stale command yields 409, with no partial type, association or audit. T2 retains the draft and asks for a fresh Save. |
| An admin changes identity or closes the drawer while a request is outstanding | T2 discards the obsolete response. Neither a former admin’s data nor a previous tier populates the new form. |
| An admin clears Hardware while Software inherits All | T1/T2 test zero, one and several remaining eligible rows. Only an absent subtype scope inherits. |
| A colour changes between preview and Apply, or Apply is double-clicked | T1/T3 guard the previous colour, finish the other rows once and require confirmation for the refreshed remainder. |

## Step 0 — Pinned upstream inventory

Comparison source: upstream [`624b9d0a2`](https://github.com/vincentmakes/turbo-ea/tree/624b9d0a2afadca2ca2fc4ce492685e8694e8b73), including [#1499](https://github.com/vincentmakes/turbo-ea/pull/1499). Fork baseline for the design: `470fd3f5c`. Read a file with `git show 624b9d0a2:<path>`; compare with `git diff 624b9d0a2 HEAD -- <path>`. Before coding recheck these paths against updated main. If a sync already supplied a hunk or test, exercise it in place. No upstream checkout or wholesale merge is needed.

Paths below are relative to `frontend/src/` unless otherwise indicated. Destination is the same path for each port.

| File(s) and task | Reuse decision | Tests to take or adapt |
|---|---|---|
| `features/admin/metamodel/ArchimateElementPicker.tsx` · T2 | Keep grouped MUI autocomplete, clear/search, option and selected-value layout. Supply eligible native EO keys, fork layer order and default/inheritance explanation. | Port `ArchimateElementPicker.test.tsx` from the same directory. Replace upstream catalog fixtures with native EO fixtures. Retain search, keyboard, clear, disabled and selected miniature assertions. |
| `components/ArchimateElementIcon.tsx` · T2 | Retain public component and sizing contract. Render the fork’s native geometry and style in the miniature. | Port `components/ArchimateElementIcon.test.tsx` with assertions against `features/archimate/engine/ArchimateRenderer.test.ts` fixtures/output. DrawIO icon tables and screenshot goldens describe a different renderer. |
| `features/admin/MetamodelAdmin.tsx`, `features/admin/metamodel/TypeDetailDrawer.tsx` · T2/T3 | Port only form placement, menu actions and dialog wiring. Keep the current forms, type PATCH flow, extension ownership and metamodel cache. | Adapt relevant cases from adjacent `MetamodelAdmin.test.tsx` and `TypeDetailDrawer.test.tsx`. Keep fork cases and add bidirectional All/Hardware/Software assertions. |
| `lib/archimate.ts`, `theme/tokens.ts` · T3 | Take accent tokens, palette change generation, exact HSL shading and readability helpers. Replace only the upstream element→layer input with the fork resolver. `lib/color.ts` already has `isHexColor`, `relativeLuminance` and `contrastRatio`. | Port palette/restore/readability groups in `lib/archimate.test.ts`, shading arithmetic and boundary groups in `lib/archimate.structure.test.ts`, and accent/contrast cases in `theme/archimateTokens.test.ts`. Preserve the full coverage of shade limits. |
| `features/admin/metamodel/PalettePresetDialog.tsx` · T3 | Reuse dialog, progress, frozen list, in-flight guard, reporting and refresh. Add fork layer/source, hidden/skipped status, guarded PATCH and explicit retry. | Port adjacent `PalettePresetDialog.test.tsx` and `PalettePresetDialog.mutation.test.tsx` (ordinary Vitest specs). Adapt body expectations and use the real three-row partial-failure scenario. |
| Fork-only · T1/T2/T4 | Keep `ldv_mapping.py`, `resolveLdvShape.ts`, existing EO APIs and LDV default identity. Upstream’s `elementFor` describes subtype priority but its single field cannot represent alternative associations. | Retain and extend `backend/tests/services/test_archimate_ldv_mapping.py`, `backend/tests/api/test_enterprise_objects_api.py`, `features/archimate/mapping/resolveLdvShape.test.ts`, `features/admin/metamodel/CardMappingRowEditor.test.tsx` and `LdvMappingDefaultEditor.test.tsx` in that directory as applicable. Add the admin browser scenario in T4; upstream’s `frontend/e2e/diagram-archimate.spec.ts` exercises DrawIO. |

## T1 — Save a form and its shape together; protect the colour preview

**Owner:** backend-dev. **Files:** add `backend/app/schemas/metamodel_type.py` and `backend/tests/api/test_metamodel_shape_palette.py`; extend `backend/app/api/v1/metamodel.py`, `backend/app/services/archimate/ldv_mapping.py`, the T1 tests in Step 0 and `docs/api/openapi.json`. Reuse `services/archimate/ldv_creation.require_module`. Read the existing create/update, add-mapping and standalone default paths before extracting any shared logic.

- [ ] Write failing tests for the design’s API table. `test_shape_and_type_save_atomically`: force a failure after adding the mapping; assert type/subtype, associations, preference and audits roll back. `test_two_writers_one_scope`: use two transactions and competing expected defaults, verify 409 with current exact scope and no duplicate row. Cover same-association races with the existing add route, fresh create, reuse of an existing row, subtype added in the same patch, clear and no-op.
- [ ] Cover ordinary create/PATCH with legacy extras, explicit null on existing fields, extension-contributed subtypes, both shapes of missing/hidden/ineligible/locked choices and unknown subtype. Verify unauthenticated/forbidden responses, module off on both type operations and standalone default PUT (including clear/no-op); ordinary type saves and manual colour PATCH still work. Check correct 201/200, 400 duplicate, 404 missing, 422 invalid and 409 conflict payloads per design. Exercise guarded colour with mixed-case equal value, mismatch, malformed value and `expected_color` without `color`. Baseline targeted run must fail on the new assertions.
- [ ] Implement `MetamodelTypeCreateRequest`, `MetamodelTypePatchRequest`, `ArchimateShapeChoice` with the approved wire shapes. Preserve outer `extra="allow"` and legacy field presence via `exclude_unset=True`. Pop the control members before ordinary type assignment; reject explicit null commands, use of the patch-only guard `expected_color` on create and unknown nested fields. Nested `subtype_key`, `element_key`, `expected_default_mapping_id` are all required; null means type-wide, clear and no stored default, respectively. Constrain non-null subtype and element keys to 1–100 characters. Reject null command or guard, require a six-digit hex expected colour only alongside color, and preserve the design’s structured 409 details and field-specific 422 errors. Make the generated OpenAPI distinguish omission from invalid null.
- [ ] In `ldv_mapping.py` add a transaction-scoped helper `apply_type_shape_choice(db, actor, card_type, choice)` returning audit details to the existing writer. Lock the type before read/compare for updates, flush a new type first, check the resulting subtype, exact scope and selected EO (lock and validate eligibility). Apply `require_module` after the metamodel grant and before target access on both explicit-default entry points. Preserve the existing generic mapping APIs. Reuse `replace_ldv_default` for the preference and its audit. The association key is (EO, type, nullable subtype); a concurrent insert is reused or reported as a refreshable conflict without committing partial work. Emit human-readable audit only for actual changes. The route commits once.
- [ ] On guarded colour PATCH, read the current type under the same row lock, compare six-digit hex case-insensitively and return 409 `type_color_changed` before any writes if stale. Preserve the Organization permission lock, derived-field guards, DQ signature checks and existing response shapes. Validate T1 with `./scripts/test.sh tests/api/test_metamodel_shape_palette.py tests/api/test_enterprise_objects_api.py tests/services/test_archimate_ldv_mapping.py tests/api/test_metamodel_ext_contributions.py` and the relevant legacy type-create/PATCH cases in `tests/api/test_metamodel.py`. Expect green. Regenerate with `python scripts/dump_openapi.py` from repository root; inspect the two type request bodies and default PUT errors. Main session commits T1 after Ruff.

## T2 — Native picker and the same preference in both views

**Owner:** frontend-dev. Modify the T2 files in Step 0, `src/types/index.ts`, `src/api/enterpriseObjects.ts`, `CardMappingTabContent.tsx` and `CardMappingRowEditor.tsx` under `frontend/src/features/admin/metamodel/`. Shared fork inputs: `useArchimateEnabled`, `useArchimateLdvScopes`, `authReadScope`, `useMetamodel`, `listEnterpriseObjects(true)`, `resolveLdvShape(typeKey,subtypeKey,scopes)`. Native reference: `features/archimate/engine/{ArchimateRenderer,notation,icons}.ts` and `taxonomy/elements.ts` within `features/archimate/`.

- [ ] Start with picker, icon and form tests from Step 0. Assert equal miniature body/detail/header/glyph and native tokens against actual renderer output for Device/DataObject and the read-only Grouping example, in both themes. Render with a fitted viewBox that preserves proportions; keep a visible text label and keyboard navigation. Upstream `ArchimateElementPicker` consumes `value`, `onChange`, `label`, `disabled` and the native options list. Each option has its EO key, display name, layer and eligibility. Use registry display name and native editor label fallback, no key-as-label; preserve local translations and native layer ordering.
- [ ] Load the EO registry and LDV scopes in bulk when the authenticated admin has a loaded/enabled module. Reuse already loaded results for the same identity. Preserve the exact default ID (including an unavailable ID), candidates and effective shape separately. Use the spec’s display-state table for automatic, explicit, inherited, ambiguous, unavailable and unmapped. Failed reads show retry; disable shape saves until the data are current. A delayed request from a previous identity cannot repopulate the form.
- [ ] Wire create type, drawer header, add subtype and edit subtype to T1. Keep the draft selection local until Save; send `archimate_shape_choice` only if changed. The tier key is null for All; pending new subtype sends its final key. On an inherited choice the expected default for that subtype is null. Clear removes only the explicit preference. Card Mapping uses its existing per-EO editor and default PUT. Both paths refresh registry, scope and type data after success. Hide default actions from both surfaces when the module is disabled and keep generic mapping maintenance intact. On 409 keep the draft, refresh actual state and require another Save. Never mark an unavailable row as a new choice.
- [ ] Add table-driven cases for editing All/Hardware/Software in both directions. Assert the same mapping ID/default after reopening the other view; siblings survive, a subtype without rows follows All, repeat saves reuse the bridge row, cancel leaves both screens unchanged. Two eligible alternatives plus clear gives “Choose a default”; one eligible candidate resolves automatically. Confirm old diagram XML and saved positions are untouched. For a stale or expired identity, disable writes and discard old results. Distinguish an unavailable explicit default from the valid automatic candidate it may coexist with. Run from `frontend/`: `npm run test:run -- ArchimateElementPicker ArchimateElementIcon MetamodelAdmin TypeDetailDrawer CardMappingRowEditor CardMappingTabContent LdvMappingDefaultEditor useArchimateLdvScopes resolveLdvShape`. Get the new cases red first, then green with existing cases. Main session commits T2.

## T3 — Apply and restore type colours

**Owner:** frontend-dev. Use the T3 production and test files in Step 0, `useMetamodel().invalidateCache`, the same bulk scopes, and T1’s guarded colour PATCH. Keep colour storage on the card type. No per-card query or loop of GETs.

- [ ] Add failing palette tests: `resolveLdvShape(type.key,null,scopes)` supplies the type’s native layer; exclude subtype-only/ambiguous/unmapped types, count skips, include mapped hidden types with a label. Map physical→technology and other→common. Reuse all seven upstream accent values, provenance and HSL calculations (step .08, spread .32, luminance ≤ .6 and contrast ≥ 1.6 on both token backgrounds). Sort stable type keys within each family, compute shades before dropping unchanged rows. Restore only differing valid `default_color` values regardless of mapping; preserve custom types without defaults. Assert no mutations during preview/cancel.
- [ ] Keep `buildDefaultPalette(types)`; use `buildArchimatePalette(types, {shade, layerByTypeKey})` with `layerByTypeKey: ReadonlyMap<string, ArchimateLayer>` populated from the resolved registry tier. Map native layers to accent families inside the builder. Preserve the existing ordered array of proposed changes, each carrying at least `key`, `type`, `from`, `to`; provide preview layer, hidden flag and skipped count from the same resolution pass. Keep `PalettePresetDialog`/More-menu labels and ordinary colour picker. Distinguish an empty preview from loading or a failed fetch. All user-facing copy starts in the English admin namespace.
- [ ] Dialog tests freeze 3 rows. If the second returns 409, PATCH rows one and three exactly once and display the second by name. Each request sends only `color: row.to, expected_color: row.from` to that type. Disable apply/close during a run, handle other per-row errors, refresh the metamodel/scopes after completion, show current before/after before retry. The normal manual picker remains available when the module is off. From `frontend/` run `npm run test:run -- lib/archimate.test lib/archimate.structure theme/archimateTokens PalettePresetDialog MetamodelAdmin`. Compare rendered dialog with the approved colour image; main session commits T3.

## T4 — Verify the complete workflow and prepare the feature PR

- [ ] Update `docs/admin/metamodel.md` and the applicable ArchiMate admin/guide cross-reference in `docs/guide/archimate.md`. Explain All vs exact subtype, clearing vs removing an association, Apply vs Restore, hidden/skipped types, permission/module gates and recovery from stale edits. Update English labels; run translator for nine locales and docs-keeper for strict Docker docs and image references. For the future product PR follow the current version/changelog rule.
- [ ] E2E owner adds `frontend/e2e/archimate-metamodel-shapes.spec.ts` using the existing project fixtures. In an isolated demo session create a custom type with Node for All, add Hardware and Software, save Device on Hardware, confirm on Card Mapping, switch the exact preference back there and verify on Card Types. Exercise a subtype with two mappings and explicit clear; verify a different named subtype stays independent and inheritance works after removal of its final association. Refresh report and card Dependencies for cards of those scopes and check their native shapes. Apply a shaded palette, revisit the persisted type colour and restore a changed built-in. Run `./scripts/e2e/docker-e2e.sh all e2e/archimate-metamodel-shapes.spec.ts`. Only the isolated stack.
- [ ] Run applicable backend type check, targeted tests from T1–T3 and relevant access, audit, i18n and OpenAPI guards in sequence. Check that the ordinary Inventory/LDV queries, existing XML, workspace format and extension contracts have no incidental changes. The mockup’s browser tests validate the example only; runtime acceptance uses the real UI and database. Follow the project simplify/review chain and applicable permission-change verification before the future PR. Collect applicable mutation results from PR CI.

## Feature map coverage

The rows below reproduce the approved spec’s directed impacts. T4 scope checks for unaffected consumers use the diff and relevant existing guards. They do not imply rebuilding or rerunning those features independently.

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 2 Card page | 13 BPM | Process flow and assessment panels keep their inputs. | T4 |
| 2 Card page | 12 PPM / Initiatives | Initiative financial, timeline and management panels retain their current API. | T4 |
| 2 Card page | 23 ADR & SoAW | Decision and statement-of-work tabs keep their own dialogs and state. | T4 |
| 2 Card page | 24 Risk Register | Risk rows and the risk dialog use the existing card ID. | T4 |
| 2 Card page | 25 TurboLens & Compliance | Compliance findings and promotion are independent of shape and colour settings. | T4 |
| 2 Card page | 21 Reports | The existing embedded LDV and report use the same resolution after a refresh; no new card request or control. | T2, T4 |
| 2 Card page | 10 Costs | Card cost history and visibility are unaffected. | T4 |
| 2 Card page | 11 Licensing | Licence status and visibility remain unchanged. | T4 |
| 2 Card page | 26 EOL | EOL tracking depends on product settings, not the shape. | T4 |
| 2 Card page | 8 Data quality & flags | DQ scoring and rings keep the ordinary card-type settings. | T4 |
| 2 Card page | 27 Calculations | Calculated-field values and read-only state remain untouched. | T4 |
| 2 Card page | 30 Live updates | An admin configuration write requires no card event or card-specific watcher. | T4 |
| 2 Card page | 4 Relations | The inventory relation tab keeps its current row identities. | T4 |
| 2 Card page | 5 Stakeholders | Stakeholder assignments retain existing role definitions. | T4 |
| 2 Card page | 7 Tags | Tag links are independent of mapping choices. | T4 |
| 2 Card page | 28 Surveys and Todos | Todo and survey panels retain their normal API. | T4 |
| 2 Card page | 29 Comments and notifications | Comments and subscriptions keep their data and permission checks. | T4 |
| 2 Card page | 31 Resources | Resource and diagram links keep their IDs. | T4 |
| 2 Card page | 35 History | Card history remains separate from the metamodel audit. | T4 |
| 2 Card page | 42 Extensions | Extension tabs and header slots receive the same props. | T4 |
| 3 Metamodel admin | 16 ArchiMate | The forms set the exact-tier default and derive palette previews from native type-level resolutions. | T1, T2, T3 |
| 3 Metamodel admin | 8 Data quality & flags | Colour-only and default-only changes preserve the scoring signature. | T1 |
| 3 Metamodel admin | 12 PPM / Initiatives | Actual field edits retain initiative timeline validation. | T1 |
| 3 Metamodel admin | 10 Costs | Colour-only PATCH carries no cost fields; the derived-field guard remains. | T1 |
| 3 Metamodel admin | 15 Catalogues & principles | Card type commands leave principles and catalogue rows alone. | T4 |
| 3 Metamodel admin | 5 Stakeholders | Creating a type still ensures role definitions exist. | T1 |
| 3 Metamodel admin | 6 Org chart & cones | Cone visibility settings keep their current storage and access rules. | T1 |
| 3 Metamodel admin | 42 Extensions | Preserve extension-owned subtype metadata and protected operations. | T1 |
| 8 Data quality & flags | 3 Metamodel admin | Scoring still consumes configured field/slot weights. | T1 |
| 10 Costs | 2 Card page | Cost report side-panel close and refresh remain independent of native shape choices. | T4 |
| 12 PPM / Initiatives | 2 Card page | PPM continues to embed card details through its existing contract. | T4 |
| 12 PPM / Initiatives | 21 Reports | Keep the portfolio report shell, filters and exports. | T4 |
| 13 BPM | 3 Metamodel admin | BPM-minted relation keys keep their meaning. | T4 |
| 13 BPM | 21 Reports | Process map inputs and rendering remain unchanged. | T4 |
| 14 Value chain | 21 Reports | The value-chain shell, export and legend keep their current behaviour. | T4 |
| 16 ArchiMate | 18 Diagrams | A saved native diagram keeps its XML, formatting and location when its inventory type changes. | T4 |
| 16 ArchiMate | 3 Metamodel admin | Native renderer supplies shape previews; the existing EO associations store choices. | T1, T2, T3 |
| 17 Data Modeller | 16 ArchiMate | Shared shortcuts and download helpers keep their APIs. | T4 |
| 18 Diagrams | 16 ArchiMate | Validation and Exchange import/export use the existing taxonomy. | T4 |
| 21 Reports | 11 Licensing | The licensing route and dataset are unchanged. | T4 |
| 21 Reports | 26 EOL | EOL data reads ignore these metamodel commands. | T4 |
| 21 Reports | 14 Value chain | The value-chain endpoint and response keep their current contract. | T4 |
| 21 Reports | 22 Dashboards | Dashboard KPI snapshot reads are unrelated to the type palette. | T4 |
| 21 Reports | 32 Web portals | Portfolio filters reuse the existing portal evaluator. | T4 |
| 21 Reports | 23 ADR & SoAW | EA delivery dialogs and the initiative tree keep their current inputs. | T4 |
| 21 Reports | 18 Diagrams | Report diagram creation still takes the reviewed graph; the picker does not edit existing diagrams. | T4 |
| 21 Reports | 8 Data quality & flags | Data quality bands and portfolio flags keep their established inputs. | T4 |
| 25 TurboLens & Compliance | 3 Metamodel admin | Compliance regulations retain their schema. | T4 |
| 25 TurboLens & Compliance | 21 Reports | The embedded TurboLens LDV retains its current notation and display options. | T4 |
| 40 Custom locales | 3 Metamodel admin | Type and subtype labels still use metamodel-aware localisation. | T2, T3, T4 |
| 21 Reports | 16 ArchiMate | A fresh report resolves the administrator’s new winning shape at the exact tier. | T2, T4 |
| 33 Users and auth | 3 Metamodel admin | Both type saves and Card Mapping PUT retain the same metamodel permission and principal. | T1, T2, T3 |
| 34 Settings and module flags | 3 Metamodel admin | The enabled setting governs the new UI commands and both ways to set or clear an explicit default. Manual type colour remains editable. | T1, T2, T3 |
| 36 Workspace transfer | 3 Metamodel admin | Type colours follow the existing card-type configuration export/import. | T1, T4 |
| 36 Workspace transfer | 16 ArchiMate | Destination Enterprise Object associations and LDV default choices remain instance-local. | T1, T4 |
| 39 REST and OpenAPI | 3 Metamodel admin | Document optional inputs, validation errors, conflicts and stable response shapes. | T1 |
| 35 Audit log | 3 Metamodel admin | Existing type, mapping and default actions describe committed changes with human-readable labels. | T1 |
| 43 MCP | 3 Metamodel admin | Clients that omit the new type fields retain the current contracts; explicit default commands honour the same gate. | T1 |
| 42 Extension grants | 3 Metamodel admin | No new bridge capability or mutation of contribution ownership. | T1 |
| 30 Live updates | 3 Metamodel admin | Invalidate local metamodel and LDV caches on save; no admin broadcast or timer is introduced. | T2, T3 |
| 40 Custom locales | 16 ArchiMate | New UI labels use translation keys. Registry names remain data-driven. | T2, T3, T4 |
| 45 User manual | 3 Metamodel admin | Show choose/apply/restore and partial-success recovery in the admin manual. | T4 |
| 38 Excel | 3 Metamodel admin | Excel does not expose a new mapping preference column. | T4 |
| 37 Platform migration | 3 Metamodel admin | Importers continue to interpret their existing input formats. | T4 |
| 44 Deploy | 3 Metamodel admin | Use existing tables, with no new runtime configuration. | T4 |
| 46 Demo data | 3 Metamodel admin | Keep seeded colours and demo records on upgrade. Presets require a user action. | T4 |
