# Draw.io and ArchiMate Studio — capability matrix

[Functional proposal](../2026-12-15-upstream-sync-archimate-design.md) · [Interactive mockup](archimate-mapping.html)

The owner selected one 3.2 / 4.0 switch per metamodel form. Each profile keeps independent values in the [shared versioned AREA model](../2026-12-15-upstream-sync-archimate-design.md#architecture-decision-approved-on-2026-12-15). The sync introduces 4.0 catalogue entries for Draw.io and Dependencies. The linked specification defines direction exceptions and acceptance criteria.

| Capability | Draw.io Standard | Draw.io ArchiMate 3.2 | Draw.io ArchiMate 4.0 | ArchiMate Studio 3.2 |
| --- | --- | --- | --- | --- |
| Card and subtype shape | Standard appearance | AREA Enterprise Object preference | Upstream type and subtype mapping | Existing native preference, multiple associations |
| Relationship | Standard | AREA mapping | Upstream mapping | AREA mapping and validation |
| Access | Standard | AREA CRUD and fixed modes | Extend upstream with AREA CRUD and fixed modes | Existing CRUD and fixed modes |
| Direction | Inventory semantics | Preserve canonical Access, apply other inversions once | Independent inverse switch, explicit Flow direction first | Preserve canonical Access and native validation |
| Create from Dependencies | Existing | Add 3.2 exporter | Adopt 4 exporter | Preserve detailed review, viewpoint and permissions |
| Aggregated drawing | Confirm | Confirm | Confirm | Require detailed graph |
| Colour | Shared type accent | 3.2 palette | 4 library palette | Native renderer |
| Diagram and inventory | Existing Draw.io sync | Preserve Draw.io sync | Preserve upstream sync with line stamps | Preserve reviewed Sync from PR #162 |
| Last 20 revisions | Adopt | Include | Adopt | Separate future PR |

## Future PRs

- **Studio history.** Retain 20 native versions with author, date, preview and restore as a new revision. Preserve Exchange XML, viewpoint and language version. Recheck permissions and reconcile inventory changes through native Sync. Never roll back inventory data on restore.
- **Native Studio 4.0.** The native 4.0 viewpoint catalogue, native renderer, validation, creation, imports, exports and Sync belong to the [version roadmap](../2026-12-14-archimate-versions-design.md). The Draw.io mapping alone does not enable them.
