# Choose native ArchiMate shapes and apply their layer colours

**Status:** Design for owner review. **Baseline:** fork `470fd3f5c`, upstream [`624b9d0a2`](https://github.com/vincentmakes/turbo-ea/tree/624b9d0a2afadca2ca2fc4ce492685e8694e8b73).

## What the administrator sees

In **Metamodel → Card types**, an administrator creates a type, searches for an ArchiMate shape and sees the shape beside its name before saving. For example, choose *Application Component* for a new “Hosted application” type. It immediately resolves to that shape in the Dependencies report and in a card’s Dependencies section. In the type drawer, choose *Device* on the Hardware subtype. Another subtype without mappings continues to use the type-level shape.

The same tab offers **More → Apply ArchiMate colours**. The dialog lists each affected type with its current accent, proposed accent and layer. The administrator may enable **Shade types within each layer** and then **Apply**. **Restore default colours** previews the built-in type defaults and applies them on confirmation. Changing a shape and applying a colour are independent choices. A saved diagram keeps its XML, manual formatting, layout and relationship mappings. Consumers that display the current type accent, including live badges, naturally show the updated accent.

| Surface | Example | Save boundary |
|---|---|---|
| Create type or type drawer header | Shape **Application Component** · miniature · Application | Create/Save the type |
| Add subtype or edit subtype template | Shape **Device** · miniature · Technology | Add/Save the subtype |
| Existing type/subtype with several eligible mappings | **Default shape** plus miniature, or **Choose a default** | Save this form |
| Apply colours | Hosted application · Application · current swatch → proposed swatch | Apply the listed count |

**Preview of the two interactions** (illustrative data).

```text
IT Component / Hardware                 Card types / Apply ArchiMate colours
Before: Node · inherited from type      Type                Before      After
Search: device                          Hosted application  #336699  →  #2f8aa6
  Technology                            IT Component        #996633  →  #4f9132
    [Device miniature] Device           Shade within layers: off
After Save: Device · subtype default    Cancel              Apply 2 changes
```

In the left example, the IT Component type remains Node. In the right example, cancelling keeps both original accents. Confirming writes the two proposed accents in the order shown.

These are native 3.x shapes supported by the current fork. ArchiMate 4 vocabulary, diagram version selection, DrawIO conversion and native diagram Sync have separate scopes.

## One mapping seen from two places

Architecture Studio → Card Mapping remains the editor for all Enterprise Object links. The new picker is another way to set the existing dependency-view default at exactly one type or subtype. Its stored identity is the Enterprise Object mapping row. No single-valued shape field is added to card types or subtype JSON.

* Search visible Enterprise Objects whose key is a native element and passes the existing LDV eligibility test. Group them by native layer in its palette order. Show the translated native element name or the registry display name according to existing native naming conventions. An option has a text label, keyboard selection and a miniature. Searching filters the loaded choices locally. Hidden, custom-only, unknown and connector objects cannot become an LDV shape through this control.
* Use the current native renderer’s geometry, header, glyph, colours and decorations for a plain standalone instance of the element. A small fitted drawing preserves proportions. The label provides its accessible name. Representative option and selected-value tests compare the miniature with output from the actual native editor for Device, DataObject and Grouping, including their details. Upstream screenshots of a DrawIO stencil are not the visual reference for this fork.
* The empty create field is optional. For an existing scope show the explicit default if eligible, or the effective single candidate as automatic. With no subtype scope, show the resolved type-level shape as inherited (or the parent’s unresolved state). With an exact subtype scope and zero eligible candidates, show **No eligible shape**. With multiple eligible candidates and no valid default, show **Choose a default**. A previously selected but now ineligible default is visibly unavailable and preserved on unrelated saves.
* Selecting an eligible object adds its mapping only when missing at this exact scope and marks it as the default. Existing alternatives survive. Selecting an inherited shape explicitly at the subtype creates a subtype override. Clearing an explicit choice removes the default flag and keeps every mapping. For one remaining candidate that shape becomes automatic. For multiple candidates the scope becomes ambiguous. Only a subtype with no mappings inherits. Link directly to Card Mapping for removing a mapping. Clearly distinguish **Clear default** from inheritance. Cancelling writes nothing.
* In both directions, a committed change is reflected when either admin surface is reopened, and a fresh LDV uses the same choice. Invalidate the existing scopes and metamodel caches after success. No inventory traversal or per-type fetch to populate the picker or colour preview.

## Save behaviour

Reuse `POST /metamodel/types` and `PATCH /metamodel/types/{key}`, the existing subtype add/template save and the existing mapping/default tables. Add an optional typed `archimate_shape_choice` member to the request, separate from the type fields. Its members are `subtype_key` (null for type), `element_key` (null for clear), and `expected_default_mapping_id` (UUID or null for the explicit default seen at this tier). Omitted choice preserves all links/defaults. Reject a null command, unknown fields, invalid selectors, an unknown/hidden/ineligible chosen object or subtype missing from the resulting type definition with 422. A new type or newly added subtype can therefore save a choice in the same submission. For a new scope the expected default is null. A create with no selection omits the member.

The existing `admin.metamodel` grant owns these mutations. The new ArchiMate controls are shown when Architecture Studio is enabled. Reject a shape command with the module disabled using the native module gate. Ordinary edits that omit the command stay available. Preserve existing extension ownership restrictions on subtype edits and all legacy request/response semantics for callers omitting the new fields.

Within the enclosing type write, lock the parent type (flush a newly created type first), validate the resulting subtype and eligibility against current rows, compare the explicit default, reuse or create the exact association, and update the flag through the shared LDV default logic. The caller owns the commit. The type/subtype edit, new association, default switch and corresponding existing metamodel audit entries succeed together. An unchanged association/default emits no duplicate mapping event. The existing mapping unique constraint applies; handle a concurrent insert without duplicating an association or reporting a partial save. On a mismatched expected default return 409, refresh choices, retain the form draft and require an explicit new Save. There is no silent retry. A rejected request creates no orphan type or subtype. Keep the existing Card Mapping API compatible and share eligible/default checks. Regenerate OpenAPI and describe both additive inputs explicitly on the type operations, which currently take dictionary bodies.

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
| Mapping resolution | Test subtype override versus parent fallback, single automatic, several without default, hidden/custom/connector, explicit clear, previously unavailable choice, and switching between two existing associations. Old diagrams retain XML and positions. |
| API and atomicity | Authorized combined create/update succeeds. Denied user, module disabled, invalid shape/subtype, concurrent default change, and failure after mapping creation all leave previous type, mappings and audit intact. Reusing the same mapping adds no duplicate. Old clients preserve choices. |
| Palette | Several types on one layer, mixed layers, physical/other, type-only versus subtype-only mapping, hidden type, mixed-case hex, no-op, shade stability under reordering, reset for built-ins and custom types without defaults. Initial render and Cancel issue no PATCH. |
| Partial failure | For three previewed rows the second PATCH conflicts; first and third succeed exactly once. Show which failed and why, then refresh. Explicit retry only writes reviewed remaining rows. Double-click cannot start another batch. |
| Native visual parity | Preview geometry/colours and representative details match native editor output on light and dark themes. Swatches have readable names and numeric colour values visible or available to assistive technology. |
| Isolated browser | Create a custom type with a shape, add another as a subtype, verify the displayed shape/default, apply the previewed palette, revisit the type and check its saved colour. Restore a changed built-in. Keep tests scoped to these flows. |

**Agent’s calls for owner review.** Colours operate on whole types, including hidden types listed in the preview. Physical shares the technology accent family; other uses common. Clearing a shape preserves existing Enterprise Object associations. Restore uses the declared built-in default. These choices keep type colours, native shapes and existing many-to-many mappings independently editable.

## Feature map coverage

The changed capabilities are Metamodel admin (3) and ArchiMate (16). The first seventeen rows follow the directed couplings in the feature map, including the report integration shipped in #138/#149. The remaining rows cover the relevant platform contracts.

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| 3 Metamodel admin | 16 ArchiMate | Type/subtype forms expose the native shape/default; palette resolves the same type tier. |
| 3 Metamodel admin | 8 Data quality & flags | Colour and mapping alone preserve the scoring signature. Actual edits to scoring fields keep their ordinary behaviour. |
| 3 Metamodel admin | 12 PPM / Initiatives | Existing field/timeline validation stays on the type path. |
| 3 Metamodel admin | 10 Costs | A colour-only PATCH carries no cost fields; the normal derived-field guard remains. |
| 3 Metamodel admin | 15 Catalogues & principles | The actions are confined to Card types and do not edit catalogue rows. |
| 3 Metamodel admin | 5 Stakeholders | Existing role definitions and permissions remain part of regular type creation. |
| 3 Metamodel admin | 6 Org chart & cones | Colour/default writes do not edit cone settings. |
| 3 Metamodel admin | 42 Extensions | Preserve contributed subtype metadata and protected operations. |
| 8 Data quality & flags | 3 Metamodel admin | Existing consumers read their same weights without per-card work for an accent change. |
| 13 BPM | 3 Metamodel admin | No change to BPM relation keys or mapping. |
| 16 ArchiMate | 18 Diagrams | Only future resolutions use new choices; existing diagram records and manual styling stay intact. |
| 16 ArchiMate | 3 Metamodel admin | Native geometry supplies previews and existing EO associations store choices. |
| 17 Data Modeller | 16 ArchiMate | Shared shortcut and download components keep their API. |
| 18 Diagrams | 16 ArchiMate | Native taxonomy, Exchange validation and the save format remain as today. |
| 21 Reports | 16 ArchiMate | Dependencies and the embedded card view read the same winning mapping after refresh. |
| 25 TurboLens & Compliance | 3 Metamodel admin | New inputs do not change regulations consumed by compliance. |
| 40 Custom locales | 3 Metamodel admin | Localised type labels and registry names remain readable in preview. |
| 34 Module flags / 33 Auth | 3, 16 | Existing bootstrap switch and metamodel grant govern shape edits and UI actions. |
| 36 Workspace transfer | 3, 16 | Persist type colour in the existing transferable field. EO links and defaults remain instance-local. |
| 39 REST/OpenAPI | 3, 16 | Document optional write commands, their conflicts and unchanged legacy responses. |
| 35 Audit/history | 3, 16 | Existing type/mapping/default actions reflect committed changes. |
| 43 MCP / 42 extension grants | 3, 16 | Existing clients that omit the optional fields continue to work. |
| 30 Live updates | 3, 16 | Invalidate local metamodel and LDV caches. Admin screens need no new broadcast or polling. |
| 40 UI locales / 45 Manual | 3, 16 | Translate labels, status and help; show choose, apply, restore and partial success in the admin manual. |
| 38 Excel / 37 Platform migration | 3, 16 | Existing import/export schemas do not gain editable mapping preference columns. |
| 44 Deploy / 46 Demo data | 3, 16 | Existing tables and native shapes suffice. No install step or bulk recolouring on upgrade. |
