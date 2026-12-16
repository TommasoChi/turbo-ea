# Draw.io and ArchiMate Studio — capability matrix

[Functional proposal](../2026-12-15-upstream-sync-archimate-design.md) · [Interactive mockup](archimate-mapping.html)

The owner selected one 3.2 / 4.0 switch per metamodel form. Each profile keeps independent values in the [shared versioned AREA model](../2026-12-15-upstream-sync-archimate-design.md#architecture-decision-approved-on-2026-12-15). The sync introduces 4.0 catalogue entries for Draw.io and Dependencies. The [relationship controls](../2026-12-15-upstream-sync-archimate-design.md#142-relationship-and-inversion-controls-approved) keep the AREA 3.2 and upstream 4.0 API contracts separate. Both panels preview the effective direction.

## Supported destinations in this sync

The report and card retain three display modes. The 3.2 view uses AREA and can create a native Studio diagram in detailed mode. Only Standard and 4.0 are available for Draw.io. Aggregated views require confirmation for Draw.io export.

| Capability | Draw.io Standard | Draw.io ArchiMate 4.0 | ArchiMate Studio 3.2 |
| --- | --- | --- | --- |
| Card and subtype shape | Standard appearance | Upstream type and subtype mapping | Existing native preference, multiple associations |
| Relationship | Standard | Upstream mapping | AREA mapping and validation |
| Access | Standard | Extend upstream with AREA CRUD and fixed modes | Existing CRUD and fixed modes |
| Direction | Inventory semantics | Independent inverse switch, explicit Flow direction first | Preserve canonical Access and native validation |
| Create from Dependencies | Existing | Adopt 4 exporter | Preserve detailed review, viewpoint and permissions |
| Aggregated drawing | Confirm | Confirm | Require detailed graph |
| Colour | Shared type accent | 4 library palette | Native renderer |
| Diagram and inventory | Existing Draw.io sync | Preserve upstream sync with line stamps | Preserve reviewed Sync from PR #162 |
| Last 20 revisions | Adopt | Adopt | Separate future PR |

## Future PRs

Track all deferred work in the [epic register at the end of the spec](../2026-12-15-upstream-sync-archimate-design.md#future-epics-and-follow-up-decisions).

- **Draw.io ArchiMate 3.2 (AM-01).** Add a dedicated 3.2 exporter and editor notation using the pinned 3.2 library, AREA shape preferences, canonical Access endpoints and CRUD. Cover detailed and aggregated exports, history, MCP edits and transfer without silently converting an existing drawing.

- **Studio history (AM-02).** Follow the [same restore flow as Draw.io](../../../../.claude/rules/diagrams.md#drawio-version-history-and-restore) for the latest 20 native revisions. Show author and date, preview read-only, warn about unsaved edits and require confirmation. Restore as a new revision, preserving Exchange XML, viewpoint and language version. Recheck native permissions, compare with the current inventory and let the user review each difference or skip all updates. Keep explicit links and inventory unchanged. Any inventory operation requires a separate native Sync. See [section 1.4.7](../2026-12-15-upstream-sync-archimate-design.md#147-drawio-version-history-and-restore-approved).
- **Native Studio 4.0 (AM-03 and AM-04).** The native 4.0 viewpoint catalogue, native renderer, validation, creation, imports, exports and Sync belong to the [version roadmap](../2026-12-14-archimate-versions-design.md). The Draw.io mapping alone does not enable them.

### Review of upstream 4.0 shapes and semantics (AM-09)

Use upstream's Draw.io rendering and mapping behaviour for the current sync, with the approved AREA exceptions. Before implementing native 4.0, check every adopted element and relationship in Dependencies and Draw.io against the [reference index](#modelling-references) and the applicable specification.

- Compare visual appearance, glyphs, colours, line patterns and endpoint markers with the intended element or relationship.
- Verify meaning separately from appearance. Check type and subtype mappings, direction, inversion, Assignment versus Access, CRUD, Flow and directed associations. Flag unsupported pairs and any difference between inferred and explicit relationships.
- Record each decision with a source and a reproducible example. Identify what to retain, correct or implement separately in Studio. Leave previously saved diagrams unchanged during review.

### Native 4.0 relationship modelling

The current sync adds Draw.io notation, direction previews and contextual help. The following capabilities belong to future native Studio work (AM-05 through AM-08).

| Capability | Expected behaviour |
| --- | --- |
| System of Record | Check how native modelling should reuse the existing Data Modeller `dataOwnership` master designation for each data object. Keep that decision independent of CRUD and the type-wide mapping. |
| Multiplicity | Model and validate the allowed cardinality at each end of a relationship. Preserve it through editing and exchange. |
| Relationship matrix | Determine which relationships a given source and target support under 4.0, including their direction. Validate against the applicable specification. |
| Direct and derived relationships | Distinguish a directly permitted relationship from one supported through a derivation. Explain the distinction when proposing choices. |
| Derivation engine | Evaluate permitted paths, show the reasoning behind each inferred relationship and keep inferred results distinct from recorded inventory links. |

When the owner supplies the 4.0 XSDs, use them to verify the exchange format alongside the language specification and native tests. Evaluate API convergence only after the native implementation is available and tested.

### Future relationship mapping

Both items are deferred beyond this sync. For now each ArchiMate version keeps one mapping per inventory relation type. CRUD can still determine the Access mode of each record. Editing a line in Studio does not create an inventory mapping.

- [ ] **AM-10 · Relationship mapping by card subtype.** Support rules for the source subtype, the target subtype or their combination. Test two relations of the same type with different endpoint subtypes and a third with no matching rule.
- [ ] **AM-11 · Mapping for a single inventory relation.** Allow an explicit choice for one relation ID. Test two links of the same type between the same cards. Changing or clearing one choice must leave the other link and the type default intact.

Before implementation, define precedence when rules overlap and which mapping applies after a choice is cleared. Validate each choice against its own ArchiMate version. Keep the two profiles independent and preserve the underlying inventory links and CRUD flags.

## Modelling references

Start with the [3.2 vs 4.0 comparison](https://meta.linked.archi/docs/guide/archimate/archimate-3.2-vs-4.0/). For each change, record the 3.2 behaviour, the corresponding 4.0 rule and a test example. Flag concepts with no direct counterpart. Keep existing diagrams unchanged during this review.

| Topic | Check the current AREA 3.2 implementation | Design native Studio 4.0 |
| --- | --- | --- |
| Concepts | [3.2 modelling guide](https://meta.linked.archi/docs/guide/archimate/archimate-3.2-modeling-guide/) · Check existing use cases and semantics. | [4.0 modelling guide](https://meta.linked.archi/docs/guide/archimate/archimate-4.0-modeling-guide/) · Define new scenarios, including Assignment versus Access. |
| Metamodel | [3.2 taxonomy](https://meta.linked.archi/archimate3/tax/) · Compare elements, classifications and names. | [4.0 taxonomy](https://meta.linked.archi/archimate4/tax/) · Identify changes in domains, shared concepts and specializations. |
| Relationships | [3.2 relationship tables](https://meta.linked.archi/archimate3/relationship-tables/) · Check the current matrix, endpoints and direction tests. | [4.0 relationship tables](https://meta.linked.archi/archimate4/relationship-tables/) · Design validation and distinguish direct and derived cases. |
| Viewpoint catalogue | [3.2 ViewpointCatalog](https://meta.linked.archi/archimate3/viewpoints/#ViewpointCatalog) · Compare the installed examples and groupings. | [4.0 ViewpointCatalog](https://meta.linked.archi/archimate4/viewpoints/#ViewpointCatalog) · Plan the new catalogue and its coverage. |
| Viewpoints | [3.2 viewpoints](https://meta.linked.archi/archimate3/viewpoints/) · Check the elements, concerns and examples for each viewpoint. | [4.0 viewpoints](https://meta.linked.archi/archimate4/viewpoints/) · Design each viewpoint and its acceptance examples. |

Linked.Archi provides modelling guidance and reference data. Check differences against the applicable Open Group specification before changing the implementation. The example viewpoint catalogues guide coverage and allow organization-specific viewpoints. Draw.io remains the source for the upstream 4.0 notation in this sync.
