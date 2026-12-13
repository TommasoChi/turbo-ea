# Turbo EA design catalog

Use this index to find a component before creating one. The
[UI guidelines](UI_GUIDELINES.md#11-when-a-ui-change-needs-approval) define when
a design needs approval. The [tokens](src/theme/tokens.ts) and [MUI theme](src/theme/index.ts)
define the visual values.

## Find a pattern

Read only the rows relevant to the change. These links identify existing
implementations. Listing a component here does not approve every visual choice
in its current implementation.

| Area | Start with | What to look for |
| --- | --- | --- |
| Layout | [AppLayout](src/layouts/AppLayout.tsx) and [ReportShell](src/features/reports/ReportShell.tsx) | Page structure, navigation and report actions |
| Widgets | [MetricCard](#metriccard) | A single KPI with supporting context |
| Forms | [CardPicker](src/components/CardPicker.tsx) and [CardMultiPicker](src/components/CardMultiPicker.tsx) | Selecting one or several existing cards |
| Dialogs | [DragFillConfirmDialog](src/components/grid/DragFillConfirmDialog.tsx) | Confirmation before applying a change to multiple rows |
| Tables and grids | [Grid patterns](UI_GUIDELINES.md#36-tables--grids) and [useColumnFreeze](src/components/grid/useColumnFreeze.ts) | Column controls and grid interactions |
| Charts | [ChartWidget](src/features/dashboard/widgets/ChartWidget.tsx) | Dashboard chart rendering |
| Card details | [CardDetail](src/features/cards/CardDetail.tsx) | Sections and actions for an inventory card |
| Feedback | [ApprovalStatusBadge](src/components/ApprovalStatusBadge.tsx) and [LifecycleBadge](src/components/LifecycleBadge.tsx) | Status labels and indicators |
| Loading, empty and error states | [State guidelines](UI_GUIDELINES.md#38-loading-empty-error) | Distinguishing pending work, missing data and failed requests |
| Responsive layout | [AppLayout](src/layouts/AppLayout.tsx) | Navigation at different viewport widths |

## Widgets

### MetricCard

**Existing implementation** · [Source](src/features/reports/MetricCard.tsx) · [Surface guidance](UI_GUIDELINES.md#32-cards-ui-surfaces)

Use this tile for one headline figure. The label identifies the measure, the
value has the strongest visual weight and an optional subtitle provides context.
Check whether the figure is read-only or opens a drill-down before reusing it.

## Recording an approved decision

During the final guidance check, propose an entry when a decision applies to
other screens. After owner approval, update the existing entry or add one and
link it from the index. Include the following details where applicable.

- **Purpose and status** — user task, approval and link to the decision.
- **Implementation** — component source, supported variants and when to reuse it.
- **Visual hierarchy** — what users should notice first and why.
- **Behavior** — relevant interactions, states, keyboard access and small-screen behavior.
- **Visual reference** — link to an approved mockup or screenshot. Follow [Visual Acceptance](UI_GUIDELINES.md#12-visual-acceptance) and keep temporary test output out of the catalog.

Link to shared guidelines and token definitions instead of copying their values.
