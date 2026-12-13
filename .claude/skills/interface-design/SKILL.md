---
name: interface-design
description: Review and refine the visual hierarchy, density and interaction of Turbo EA screens, forms, dashboards and dialogs.
disable-model-invocation: true
---

# Interface Design for Turbo EA

Use the same workflow in Codex and Claude Code. Consult this guide explicitly
for an affected interface. Skip it for work with no visual impact.

## Start with the user's task

Read the relevant entries from the [design index](../../../.interface-design/system.md).
Identify the primary task, the most important information and the next action.
Use the [approval levels](../../../frontend/UI_GUIDELINES.md#11-when-a-ui-change-needs-approval)
to determine what the owner needs to decide. Respect an approved mockup while
checking the actual result for usability problems.

## Select the relevant design guidance

The [upstream guide](references/upstream.md) is reference material. Use only
the sections below that apply to the change. The project workflow, approval
rules, MUI 6 and existing shared components take precedence over its examples.

| Task | Reference | What to check |
| --- | --- | --- |
| New view or substantial redesign | [Intent](references/upstream.md#intent-first) | Identify the user, the task and the action that deserves emphasis. |
| Forms, dialogs and card details | [Hierarchy](references/upstream.md#visual-hierarchy--composition) | Group related controls, place errors next to inputs and keep the primary action reachable. |
| Reports, dashboards and grids | [Density](references/upstream.md#density-is-a-decision-expressed-in-px) | Keep comparable data aligned and show the units, labels and context needed to interpret figures. |
| Surfaces and emphasis | [Layering](references/upstream.md#subtle-layering-the-backbone) | Reuse the theme for contrast, depth and spacing. |
| Interaction feedback | [Polish and motion](references/upstream.md#polish--motion-essentials) | Make state changes clear with keyboard access and reduced motion. |

Use the [catalog](../../../frontend/system-design.md) before introducing a
component. Keep product values in the shared tokens and theme. Work within
the approved scope and preserve existing behavior and permissions.

## Check the result

Follow [Visual Acceptance](../../../frontend/UI_GUIDELINES.md#12-visual-acceptance)
for every visible change. Compare actual screenshots from the isolated E2E stack
with available references. Identify concrete problems and keep subjective
suggestions separate. The calling session handles the owner's decision.

Keep `.interface-design/system.md` as an index. Propose reusable decisions in
the [catalog review](../../../frontend/system-design.md#recording-an-approved-decision)
during the existing final guidance check. Do not start a separate save or
approval workflow from the upstream guide.
