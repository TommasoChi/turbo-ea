# Choose native ArchiMate shapes and apply their layer colours

**Shipped:** [TommasoChi/turbo-ea#154](https://github.com/TommasoChi/turbo-ea/pull/154). **Baseline:** fork `470fd3f5c`, upstream [`624b9d0a2`](https://github.com/vincentmakes/turbo-ea/tree/624b9d0a2afadca2ca2fc4ce492685e8694e8b73).

## What the administrator sees

In **Metamodel → Card types**, an administrator creates a type, searches for an ArchiMate shape and sees the shape beside its name before saving. For example, choose *Application Component* for a new “Hosted application” type. It immediately resolves to that shape in the Dependencies report and in a card’s Dependencies section. In the type drawer, choose *Device* on the Hardware subtype. Another subtype without mappings continues to use the type-level shape.

The same tab offers **More → Apply ArchiMate colours**. The dialog lists each affected type with its current accent, proposed accent and layer. The administrator may enable **Shade types within each layer** and then **Apply**. **Restore default colours** previews the built-in type defaults and applies them on confirmation. Changing a shape and applying a colour are independent choices. A saved diagram keeps its XML, manual formatting, layout and relationship mappings. Consumers that display the current type accent, including live badges, naturally show the updated accent.

| Surface | Example | Save boundary |
|---|---|---|
| Create type or type drawer header | Shape **Application Component** · miniature · Application | Create/Save the type |
| Add subtype or edit subtype template | Shape **Device** · miniature · Technology | Add/Save the subtype |
| Existing type/subtype with several eligible mappings | **Default shape** plus miniature, or **Choose a default** | Save this form |
| Apply colours | Hosted application · Application · current swatch → proposed swatch | Apply the listed count |

### Visual walkthrough

[Try Card Types, Card Mapping and the colour preview](2026-12-11-archimate-colors-shape-preview-design-assets/index.html). In the walkthrough, save a choice, open the other view and select the same type and scope to see the result.

| Card Types | Card Mapping | Apply colours |
|---|---|---|
| [Choose a shape for Hardware](2026-12-11-archimate-colors-shape-preview-design-assets/shape-preview.png) | [Inspect the shared mapping for All or a named subtype](2026-12-11-archimate-colors-shape-preview-design-assets/card-mapping.png) | [Compare the current and proposed type colours](2026-12-11-archimate-colors-shape-preview-design-assets/palette-preview.png) |

The implementation plan must link this same walkthrough and these three images when it is written.

These are native 3.x shapes supported by the current fork. ArchiMate 4 vocabulary, diagram version selection, DrawIO conversion and native diagram Sync have separate scopes.

## One mapping seen from two places

**Card Types and Architecture Studio → Card Mapping edit the same Enterprise Object associations and the same default.** Card Types starts from the card type. Card Mapping starts from the Enterprise Object. In both views the association is identified by the card type, its scope and the Enterprise Object. Each scope can have at most one explicit default. Saving in either view updates what the other displays when reopened.

| Scope for IT Component in either view | What the choice applies to |
|---|---|
| **All subtypes** (`card_subtype_key = null`) | The type itself, cards without a subtype and subtypes that have no mappings of their own. There is one type-wide choice. Saving it does not write a row for each subtype. |
| **Hardware**, **Software**, or another named subtype | Only that subtype. Its default can differ from All and from the defaults for its siblings. Choosing an inherited shape explicitly creates a mapping at that subtype. |

For example, set **All → Node** in Card Types and reopen Card Mapping. The type-wide Node association is there. Set **Hardware → Device** in Card Mapping and reopen Card Types. Hardware shows Device, All still shows Node, and Software still inherits Node if it has no mappings. Changing All later updates the inherited result for Software while preserving Hardware’s own default. The same outcomes apply when the two screens exchange roles. A type without subtypes still has its type-wide choice.

Upstream also gives a named subtype priority over the type. Its `elementFor` helper in `frontend/src/lib/archimate.ts` reads one element field per scope. The fork uses its existing many-to-many Enterprise Object rows and its per-scope preferred mapping. Reuse the upstream picker and palette UI with that existing storage and resolution behaviour.

* Search visible Enterprise Objects whose key is a native element and passes the existing LDV eligibility test. Group them by native layer in its palette order. Show the translated native element name or the registry display name according to existing native naming conventions. An option has a text label, keyboard selection and a miniature. Searching filters the loaded choices locally. Offer only associations the administrator can edit in Card Mapping. Keep locked registry rows such as Grouping read-only, including in the new shape command. Hidden, custom-only, unknown and connector objects cannot become an LDV shape through this control.
* Use the current native renderer’s geometry, header, glyph, colours and decorations for a plain standalone instance of the element. A small fitted drawing preserves proportions. The label provides its accessible name. Test Device and DataObject as selectable options and selected values. Test the Grouping miniature in its read-only state. Compare their details with output from the actual native editor. Upstream screenshots of a DrawIO stencil are not the visual reference for this fork.
* The shape field in the create form is optional. For an existing scope show the explicit default if eligible, or the effective single candidate as automatic. With no subtype scope, show the resolved type-level shape as inherited (or the parent’s unresolved state). With an exact subtype scope and zero eligible candidates, show **No eligible shape**. With multiple eligible candidates and no valid default, show **Choose a default**. A previously selected but now ineligible default is visibly unavailable and preserved on unrelated saves.
* Selecting an eligible object adds its mapping only when missing at this exact scope and marks it as the default. Existing alternatives survive. Selecting an inherited shape explicitly at the subtype creates a subtype override. Clearing an explicit choice removes the default flag and keeps every mapping. For one remaining candidate that shape becomes automatic. For multiple candidates the scope becomes ambiguous. Only a subtype with no mappings inherits. Link directly to Card Mapping for removing a mapping. Clearly distinguish **Clear default** from inheritance. Cancelling writes nothing.
* In both directions, a committed change is reflected when either admin surface is reopened, and a fresh LDV uses the same choice. Invalidate the existing scopes and metamodel caches after success. No inventory traversal or per-type fetch to populate the picker or colour preview.

## Reads and display states

Load the metamodel once per admin screen, including hidden card types as today. For an authenticated metamodel administrator with the feature enabled, use the existing bulk reads `GET /metamodel/enterprise-objects?include_hidden=true` (registry names, visibility, colours and mapping rows) and `GET /metamodel/archimate-ldv/scopes` via `useArchimateLdvScopes`. API paths here are relative to `/api/v1`. Reuse loaded data across the picker and palette; changing the search, opening options or selecting a row makes no per-type requests. Show loading/error with retry separately from an empty result. A failed read must never look like an invitation to overwrite an existing default.

| Observation | State shown | Form’s comparison value |
|---|---|---|
| At the exact tier, the default ID belongs to an eligible candidate | Explicit default | Exact tier's stored default ID |
| Exact default is null and there is one eligible candidate | Automatic | Null |
| Exact default is null and there are several eligible candidates | Choose a default | Null |
| Admin sees an exact default ID outside the eligible candidates | Default unavailable. Also show the effective LDV result (a sole eligible candidate still wins) | Stored unavailable ID, enabling an intentional clear or replacement |
| Exact scope exists with no eligible candidates | No eligible shape. An unavailable default is shown if present | Exact default ID or null |
| Subtype has no exact scope | Inherited from type if resolved; otherwise show the type-level unresolved reason | Null, even when the parent has an explicit default |
| Type has no exact scope | No mapping | Null |

The response already distinguishes these states: each `LdvScope` has `card_type_key`, `card_subtype_key`, `candidates[{mapping_id,element_type}]` and `default_mapping_id`. Admin responses can contain an unavailable default ID; non-admin responses keep the existing scope shaping. Use `resolveLdvShape` for the effective element, retaining the exact scope separately for the label and comparison value. An explicit choice is sent only after a user change. Keep scopes and loaded registry metadata isolated by `authReadScope(user)` (including impersonation and grants). Never display stale data from another identity. On successful writes, invalidate LDV scope and type caches and refresh any mounted registry view. On conflict discard stale read results and reload current data while keeping the form draft; explicitly reconfirm. Late responses from a superseded request cannot replace refreshed data. An open native diagram remains a saved snapshot.

## Save behaviour

**Requests.** Extend the existing type operations with named Pydantic request models in `backend/app/schemas/`: `MetamodelTypeCreateRequest` for `POST /metamodel/types`, `MetamodelTypePatchRequest` for `PATCH /metamodel/types/{key}`, and nested `ArchimateShapeChoice`. Both outer models allow existing dictionary keys (`ConfigDict(extra="allow")`); pass the legacy fields to the existing validators/writers with `exclude_unset=True`, preserving their omission, explicit-null and error semantics. Keep the extension/legacy input filters; unknown keys do not acquire persistence through the new models. The two new optional members are validated without injecting defaults into legacy commands. Declare constrained non-null field types for the OpenAPI wire contract. Missing fields are optional; reject explicit null members as invalid. Use field-presence-aware validation where internal model defaults use null.

| Member | Contract |
|---|---|
| `archimate_shape_choice` on create/patch | Omitted means do not read or change the preference as part of this write. A supplied object has `extra="forbid"` and requires **all three** keys: `subtype_key` (null for type, otherwise nonempty string, max 100), `element_key` (null for clear, otherwise nonempty native EO key, max 100), `expected_default_mapping_id` (UUID or null). New scopes compare against null. |
| `expected_color` on patch | Optional strict string matching `^#[0-9A-Fa-f]{6}$`, accepted only with an explicitly supplied `color`. The usual validation of the requested target colour still applies. Reject this guard on create. Omitted on patch retains ordinary colour editing. |

**Access.** `/admin/metamodel` requires `admin.metamodel`. Hide the shape controls, default editor action, Apply ArchiMate colours and its companion Restore default colours preset unless `useArchimateEnabled` reports loaded and enabled (bootstrap field `archimate_enabled`). Keep the ordinary type colour picker available. All type writes and the Card Mapping default PUT retain `PermissionService.require_permission(db,user,"admin.metamodel")`. For a valid authenticated request, check that grant before the module or target. Permission denial is 403 `{"detail":"Insufficient permissions"}`; unauthenticated requests continue through `get_current_user` (e.g. missing credentials is 401 `{"detail":"Not authenticated"}`).

Apply `app.services.archimate.ldv_creation.require_module(db)` to **every supplied shape choice** on the type POST/PATCH (including clear) and to **every** `PUT /metamodel/archimate-ldv/default` even for a no-op. The helper reads `AppSettings.general_settings["archimateEnabled"]` on row `id="default"`, defaulting to false; disabled returns 403 `{"detail":"ArchiMate module disabled"}` before writing or revealing target state. A combined type+shape edit fails as a whole. This intentionally extends the module check used in the native LDV creation path to these default-setting writes. The bulk scope/registry GETs and general Enterprise Object association add/remove operations retain their existing auth contracts: those operations maintain many-to-many links, not an explicit default-setting command. The LDV automatically resolving a sole remaining candidate after link maintenance is the existing rule. A generic authorized `PATCH {color}` (with or without `expected_color`) works with the module disabled, as does a type save omitting the choice. Palette confirmation writes the expressly reviewed colours using this same colour API.

**Transaction and conflicts.** For a combined command lock the existing type before applying the ordinary form changes, or flush the newly created type first. Check that the selected tier exists in the resulting type definition, the selected object still exists, is editable in Card Mapping and is eligible for the LDV, and the stored exact-tier default still matches the expected ID. Reuse/create the association and change the default in the same transaction using the existing unique constraint and `replace_ldv_default` semantics. Hold the common type lock until commit for both combined writes and the stand-alone default setter. Re-read state after acquiring the lock. Protect eligibility during the change (lock the selected EO before validating current visibility). Concurrent creation of the same association via the existing mapping route must reuse the now-committed row or return a refreshable conflict; a unique violation never leaves a half-written type. Keep unrelated associations, extension guards and existing audit semantics. Commit type/subtype + new association + preference + ordinary metamodel audit records once; failures roll them all back. An unchanged association or default emits no duplicate event. Preserve existing POST 201/PATCH 200 serialized type responses and standalone PUT 200 `LdvScope`.

| Failed check | Wire result and recovery |
|---|---|
| Malformed typed input (including forbidden/omitted nested keys, unexpected null or invalid guard) | FastAPI 422 `{"detail":[...]}` with validation location; fix the field. |
| Choice references a missing subtype or locked/ineligible/unknown object | 422 `{"detail":"Unknown card subtype"}` or `{"detail":"Choose an eligible ArchiMate shape"}`; preserve draft. |
| Concurrent choice or association conflict on a combined command | 409 `{"detail":<current exact LdvScope>}`, using an empty scope for a tier with no rows. Keep stand-alone default PUT’s existing 409 scope format. Reload choices and require another Save. |
| Guarded colour does not match under the row lock | 409 `{"detail":"type_color_changed"}`. Reload types before showing a new palette preview. Comparison is case-insensitive. |
| Missing target type or duplicate type create | Existing PATCH 404 `{"detail":"Type not found"}` and existing duplicate POST 400 `{"detail":"Type key already exists"}`; legacy validation and auth errors retain their contracts. |

Declare the additive models, fields, success and error schemas in OpenAPI. No schema migration, registry reset or palette activation runs on upgrade.

## Which types get a colour

1. Use the same bulk scopes and `resolveLdvShape(type.key, null, scopes)` as the dependency view. A single eligible mapping resolves automatically. If there are several, use their eligible explicit default. Skip an unresolved type, including one mapped only at subtype level. The persisted accent belongs to the **type**, so a Hardware subtype never changes the colour of the entire IT Component type. Show how many types were skipped for unresolved mappings; an empty selection explains why Apply is unavailable.
2. Derive the target from the native element’s taxonomy layer, independent of the card category, individual Enterprise Object colour or a diagram’s viewpoint. Port upstream’s seven named card accent tokens. Native **physical** uses upstream’s **technology** accent and **other** uses **common**. All other layers use the same named upstream layer. Keep native shape fills/strokes intact. The upstream palette cites DrawIO v32.7.10 `js/diagramly/sidebar/Sidebar-ArchiMate4.js` for the layer fills; the darker accent values are Turbo EA’s derived accessible palette. Document that distinction beside the tokens.
3. Use upstream’s optional deterministic shading: native types grouped by target accent family, sorted by stable type key, bounded HSL lightness spread, and readability tests against both theme backgrounds. Compute shades over all resolved types before pruning unchanged colours. Compare colours case-insensitively. Apply includes mapped hidden types as upstream does, and marks them **Hidden** in the preview. Restore includes all types with a valid server-provided `default_color` that differs. This restores product defaults, not the colours from before an earlier run. A custom type without a default is omitted from restore.
4. Take a snapshot of the listed changes on confirmation and send one colour-only PATCH per type in list order. Add an optional `expected_color` on colour PATCH, checked against the current colour under a type row lock, case-insensitively; stale colours return 409 before writing. Legacy requests without it retain their current contract. The user approves the individual colours shown; subsequent mapping changes affect a *new* preview. No bulk write, overlapping run or automatic retry. On partial failure retain successes, identify failed types, refresh the metamodel/scopes, and allow explicit confirmation of the newly computed remaining changes. Cancel before Apply performs zero writes. Use the normal colour audit and cache invalidation; failures and unchanged colours create no audit entries.

## Upstream reuse

Base the comparison on upstream PR [#1499](https://github.com/vincentmakes/turbo-ea/pull/1499) at the pinned tree above. Keep these paths, public component names and behaviours wherever the native data model permits.

| Source under `frontend/src/` | Keep | Fork adaptation and tests |
|---|---|---|
| `features/admin/metamodel/PalettePresetDialog.tsx` | Before/after preview, shade switch, confirmation, progress, partial failures and refresh | Supply fork resolutions, skipped count, hidden label and expected colour. Port its `.test.tsx` and `.mutation.test.tsx`. |
| `lib/archimate.ts`, `theme/tokens.ts` | Palette-only `buildArchimatePalette`, `buildDefaultPalette`, accent tokens, shade and contrast calculations | Source layer from the fork resolver. Keep the fork’s native notation/renderer. Port palette cases of `lib/archimate.test.ts` and `theme/archimateTokens.test.ts`, including native physical/other. |
| `features/admin/metamodel/ArchimateElementPicker.tsx` | Searchable grouped autocomplete, preview in options and selected value, clear/disabled state | Use registry objects, native layer order and default/inheritance semantics. Adapt `ArchimateElementPicker.test.tsx` for keyboard, draft and unavailable cases. |
| `components/ArchimateElementIcon.tsx` | Component boundary, sizing and accessible use beside a label | Draw from native `features/archimate/engine/notation.ts`, `icons.ts` and the renderer’s style rules. Adapt `ArchimateElementIcon.test.tsx`. Keep upstream DrawIO-generated icon tables out of the native preview. |
| `features/admin/MetamodelAdmin.tsx`, `features/admin/metamodel/TypeDetailDrawer.tsx` | Placement, menu, confirm flow, create, header and subtype entry points | Merge only relevant hunks and tests from each corresponding `.test.tsx`. Preserve the fork’s fields, edit guards, translations, and extension controls. |
| Fork `api/enterpriseObjects.ts`, `features/archimate/mapping/resolveLdvShape.ts`, backend `services/archimate/ldv_mapping.py` | Authoritative scopes, eligibility, explicit default and cache invalidation | Adapt the type form save to call the existing services in its transaction. Do not copy upstream’s `archimate_element` columns, mapping migration or ArchiMate 4 ID table. |

## Acceptance

| Test surface | Observable result |
|---|---|
| Type create/edit and subtype add/edit | Select by keyboard and see the native drawing before save. Cancel leaves no changes. Save, reopen and check the same choice in Card Mapping, report and card. |
| Cross-view persistence | Exercise both Card Types → Card Mapping and Card Mapping → Card Types for All and each of two sibling subtypes. Reopen after Save and verify the same mapping ID/default, independent siblings, inherited values and preserved alternative associations. Cancel leaves both views unchanged. |
| Mapping resolution | Test subtype override versus parent fallback, single automatic, several without default, hidden/custom/connector, explicit clear, previously unavailable choice, and switching between two existing associations. Old diagrams retain XML and positions. |
| API and atomicity | Authorized combined create/update succeeds. Module disabled rejects POST/PATCH shape choice and Card Mapping PUT, including clear/no-op; ordinary colour editing still succeeds. Denial, invalid shape/subtype, concurrent default change and failure after mapping creation all leave previous type, mappings and audit intact. Reusing the same mapping adds no duplicate. Old clients preserve choices. |
| Palette | Several types on one layer, mixed layers, physical/other, type-only versus subtype-only mapping, hidden type, mixed-case hex, no-op, shade stability under reordering, reset for built-ins and custom types without defaults. Initial render and Cancel issue no PATCH. |
| Partial failure | For three previewed rows the second PATCH conflicts; first and third succeed exactly once. Show which failed and why, then refresh. Explicit retry only writes reviewed remaining rows. Double-click cannot start another batch. |
| Native visual parity | Preview geometry/colours and representative details match native editor output on light and dark themes. Swatches have readable names and numeric colour values visible or available to assistive technology. |
| Isolated browser | Create a custom type with a shape, add another as a subtype, verify the displayed shape/default, apply the previewed palette, revisit the type and check its saved colour. Restore a changed built-in. Keep tests scoped to these flows. |

**Agent’s calls for owner review.** Colours operate on whole types, including hidden types listed in the preview. Physical shares the technology accent family; other uses common. Clearing a shape preserves existing Enterprise Object associations. Restore uses the declared built-in default. These choices keep type colours, native shapes and existing many-to-many mappings independently editable.

## Feature map coverage

Metamodel admin (3) and ArchiMate (16) change. The Card page (2) and Reports (21) are existing consumers: the refreshed dependency graph picks up the new mapping through its current resolver. Their UI, data requests and save logic keep the existing contracts. The table covers their incoming and outgoing capability relationships, including the shipped Reports → ArchiMate path.

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| 2 Card page | 13 BPM | Process flow and assessment panels keep their inputs. |
| 2 Card page | 12 PPM / Initiatives | Initiative financial, timeline and management panels retain their current API. |
| 2 Card page | 23 ADR & SoAW | Decision and statement-of-work tabs keep their own dialogs and state. |
| 2 Card page | 24 Risk Register | Risk rows and the risk dialog use the existing card ID. |
| 2 Card page | 25 TurboLens & Compliance | Compliance findings and promotion are independent of shape and colour settings. |
| 2 Card page | 21 Reports | The existing embedded LDV and report use the same resolution after a refresh; no new card request or control. |
| 2 Card page | 10 Costs | Card cost history and visibility are unaffected. |
| 2 Card page | 11 Licensing | Licence status and visibility remain unchanged. |
| 2 Card page | 26 EOL | EOL tracking depends on product settings, not the shape. |
| 2 Card page | 8 Data quality & flags | DQ scoring and rings keep the ordinary card-type settings. |
| 2 Card page | 27 Calculations | Calculated-field values and read-only state remain untouched. |
| 2 Card page | 30 Live updates | An admin configuration write requires no card event or card-specific watcher. |
| 2 Card page | 4 Relations | The inventory relation tab keeps its current row identities. |
| 2 Card page | 5 Stakeholders | Stakeholder assignments retain existing role definitions. |
| 2 Card page | 7 Tags | Tag links are independent of mapping choices. |
| 2 Card page | 28 Surveys and Todos | Todo and survey panels retain their normal API. |
| 2 Card page | 29 Comments and notifications | Comments and subscriptions keep their data and permission checks. |
| 2 Card page | 31 Resources | Resource and diagram links keep their IDs. |
| 2 Card page | 35 History | Card history remains separate from the metamodel audit. |
| 2 Card page | 42 Extensions | Extension tabs and header slots receive the same props. |
| 3 Metamodel admin | 16 ArchiMate | The forms set the exact-tier default and derive palette previews from native type-level resolutions. |
| 3 Metamodel admin | 8 Data quality & flags | Colour-only and default-only changes preserve the scoring signature. |
| 3 Metamodel admin | 12 PPM / Initiatives | Actual field edits retain initiative timeline validation. |
| 3 Metamodel admin | 10 Costs | Colour-only PATCH carries no cost fields; the derived-field guard remains. |
| 3 Metamodel admin | 15 Catalogues & principles | Card type commands leave principles and catalogue rows alone. |
| 3 Metamodel admin | 5 Stakeholders | Creating a type still ensures role definitions exist. |
| 3 Metamodel admin | 6 Org chart & cones | Cone visibility settings keep their current storage and access rules. |
| 3 Metamodel admin | 42 Extensions | Preserve extension-owned subtype metadata and protected operations. |
| 8 Data quality & flags | 3 Metamodel admin | Scoring still consumes configured field/slot weights. |
| 10 Costs | 2 Card page | Cost report side-panel close and refresh remain independent of native shape choices. |
| 12 PPM / Initiatives | 2 Card page | PPM continues to embed card details through its existing contract. |
| 12 PPM / Initiatives | 21 Reports | Keep the portfolio report shell, filters and exports. |
| 13 BPM | 3 Metamodel admin | BPM-minted relation keys keep their meaning. |
| 13 BPM | 21 Reports | Process map inputs and rendering remain unchanged. |
| 14 Value chain | 21 Reports | The value-chain shell, export and legend keep their current behaviour. |
| 16 ArchiMate | 18 Diagrams | A saved native diagram keeps its XML, formatting and location when its inventory type changes. |
| 16 ArchiMate | 3 Metamodel admin | Native renderer supplies shape previews; the existing EO associations store choices. |
| 17 Data Modeller | 16 ArchiMate | Shared shortcuts and download helpers keep their APIs. |
| 18 Diagrams | 16 ArchiMate | Validation and Exchange import/export use the existing taxonomy. |
| 21 Reports | 11 Licensing | The licensing route and dataset are unchanged. |
| 21 Reports | 26 EOL | EOL data reads ignore these metamodel commands. |
| 21 Reports | 14 Value chain | The value-chain endpoint and response keep their current contract. |
| 21 Reports | 22 Dashboards | Dashboard KPI snapshot reads are unrelated to the type palette. |
| 21 Reports | 32 Web portals | Portfolio filters reuse the existing portal evaluator. |
| 21 Reports | 23 ADR & SoAW | EA delivery dialogs and the initiative tree keep their current inputs. |
| 21 Reports | 18 Diagrams | Report diagram creation still takes the reviewed graph; the picker does not edit existing diagrams. |
| 21 Reports | 8 Data quality & flags | Data quality bands and portfolio flags keep their established inputs. |
| 25 TurboLens & Compliance | 3 Metamodel admin | Compliance regulations retain their schema. |
| 25 TurboLens & Compliance | 21 Reports | The embedded TurboLens LDV retains its current notation and display options. |
| 40 Custom locales | 3 Metamodel admin | Type and subtype labels still use metamodel-aware localisation. |
| 21 Reports | 16 ArchiMate | A fresh report resolves the administrator’s new winning shape at the exact tier. |
| 33 Users and auth | 3 Metamodel admin | Both type saves and Card Mapping PUT retain the same metamodel permission and principal. |
| 34 Settings and module flags | 3 Metamodel admin | The enabled setting governs the new UI commands and both ways to set or clear an explicit default. Manual type colour remains editable. |
| 36 Workspace transfer | 3 Metamodel admin | Type colours follow the existing card-type configuration export/import. |
| 36 Workspace transfer | 16 ArchiMate | Destination Enterprise Object associations and LDV default choices remain instance-local. |
| 39 REST and OpenAPI | 3 Metamodel admin | Document optional inputs, validation errors, conflicts and stable response shapes. |
| 35 Audit log | 3 Metamodel admin | Existing type, mapping and default actions describe committed changes with human-readable labels. |
| 43 MCP | 3 Metamodel admin | Clients that omit the new type fields retain the current contracts; explicit default commands honour the same gate. |
| 42 Extension grants | 3 Metamodel admin | No new bridge capability or mutation of contribution ownership. |
| 30 Live updates | 3 Metamodel admin | Invalidate local metamodel and LDV caches on save; no admin broadcast or timer is introduced. |
| 40 Custom locales | 16 ArchiMate | New UI labels use translation keys. Registry names remain data-driven. |
| 45 User manual | 3 Metamodel admin | Show choose/apply/restore and partial-success recovery in the admin manual. |
| 38 Excel | 3 Metamodel admin | Excel does not expose a new mapping preference column. |
| 37 Platform migration | 3 Metamodel admin | Importers continue to interpret their existing input formats. |
| 44 Deploy | 3 Metamodel admin | Use existing tables, with no new runtime configuration. |
| 46 Demo data | 3 Metamodel admin | Keep seeded colours and demo records on upgrade. Presets require a user action. |
