# MCP guidelines

Use this guide when a change affects an MCP caller, even if the diff only touches a backend route, a permission, an extension manifest or an API schema. For example, changing a field returned by `/cards` affects `search_cards`. A dashboard colour change with no MCP interaction skips this guide.

## How to use this guide

Start with the row for your role. Then read the marked sections for your phase. **Read** means required for that phase when MCP is affected. **If** means consult only for the indicated subject. A dash means no routine load. Read only the sections relevant to the change, once per assignment. Recheck them when the scope or revision changes. A spec or plan reviewer uses the same column as its author in a fresh context.

Codex and Claude Code use the same [role definitions](../SETUP.md#project-agents-for-claude-code-and-codex), [MCP rules](../.claude/rules/mcp-server.md) and [architecture](ARCHITECTURE.md). The project rules and approved contracts take precedence over external examples. The [MCP Builder entry point](../.claude/skills/mcp-builder/SKILL.md) selects the references. Read-only roles read the corresponding files directly and retain their existing tool and output limits.

## Responsibilities

| Stage | Owner | MCP work |
| --- | --- | --- |
| Specification | Main session with brainstorming | Describe the user's question, the tool to choose, expected results and failure cases. Check existing tools first. |
| Specification review | `spec-plan-reviewer` | Flag decisions a developer would have to guess, including ambiguous tool selection and permission boundaries. |
| Plan | Main session with writing-plans | Map contracts, implementation tasks and tests to the spec. Separate server changes from backend changes. |
| Plan review | Fresh `spec-plan-reviewer` | Verify each affected caller, test and handoff against the spec. |
| MCP implementation | `mcp-dev` | Own `mcp-server/` and its tests. Preserve the tool contract, including extension behaviour. |
| Backend integration | `backend-dev` | Own `backend/`. Trace the affected API to the MCP caller. Hand server changes back to the main session for assignment to `mcp-dev`. |
| Frontend | `frontend-dev` | Consult the relevant contract only when a screen consumes or changes MCP behaviour. |
| MCP tests | `mcp-dev` | Check the published schema, results and failure modes with isolated fixtures. |
| Browser tests | `e2e-tester` | Cover affected UI flows on the isolated stack. No browser work for a server-only change. |
| Simplification | `code-simplifier` | Preserve observable names, defaults, annotations and results. Re-run affected tests. |
| Code review | `code-reviewer` | Check tool selection, Python quality, compatibility and test evidence independently. |
| Guidance review | `guidance-reviewer` | Check affected instructions, skill links, shared roles and parity across hosts. |
| Security review | `security-reviewer` | Apply both existing static checklists to the final scope. Trace identity, visible data and write controls. |
| Release audits | `ponytail-audit` and `security-audit` | At the release commit, verify the MCP design and controls against the code, each within its audit scope. |

## Reference matrix

| Source | Spec | Plan | Dev | Test | Simplify | Code review | Security |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [MCP rules](../.claude/rules/mcp-server.md) | Read | Read | Read | Read | Read | Read | Read |
| [Architecture](ARCHITECTURE.md) | Read | Read | Read | If | If | Read | Read |
| [MCP Builder](../.claude/skills/mcp-builder/SKILL.md) | Read | Read | Read | Read | Read | Read | Read |
| [Best practices](../.claude/skills/mcp-builder/reference/mcp_best_practices.md) | Read | Read | Read | Read | Read | Read | If |
| [Tool design](../.claude/skills/mcp-builder/reference/tool-design.md) | Read | Read | Read | If | Read | Read | If |
| [Python server](../.claude/skills/mcp-builder/reference/python_mcp_server.md) | — | Read | Read | Read | Read | Read | If |
| [Evaluation](../.claude/skills/mcp-builder/reference/evaluation.md) | If | Read | If | Read | — | Read | — |
| [Elicitation](../.claude/skills/mcp-builder/reference/elicitation.md) | If | If | If | If | — | If | If |
| [Server capabilities](../.claude/skills/mcp-builder/reference/server-capabilities.md) | If | If | If | If | If | If | If |
| [Resources and prompts](../.claude/skills/mcp-builder/reference/resources-and-prompts.md) | If | If | If | If | — | If | — |

The Dev and Test columns cover the MCP server. Use the same Test column when reviewing test coverage. Adjacent roles use only the references needed for their boundary. Guidance review checks the affected instructions. Release audits use the Code review or Security column as appropriate.

- Consult architecture for integration boundaries, sessions and deployment. Use tool design for discoverability and schema changes. Review best practices and Python examples when the control under review depends on them.
- Use evaluation for usability and reproducible expected results. Select scenarios for the change. Reading the guide does not start an evaluation or authorize a model call.
- Use elicitation for interactive input, server capabilities for progress or cancellation, and resources and prompts when changing those primitives. Check client support and describe a text fallback. Do not assume both hosts support the same UI.

## Python skills

| Skill | Plan | Dev | Test | Simplify | Code review |
| --- | --- | --- | --- | --- | --- |
| [async-python-patterns](../.claude/skills/async-python-patterns/SKILL.md) | If | Read | If | If | If |
| [python-error-handling](../.claude/skills/python-error-handling/SKILL.md) | If | Read | Read | If | Read |
| [python-resource-management](../.claude/skills/python-resource-management/SKILL.md) | — | If | If | If | If |
| [python-type-safety](../.claude/skills/python-type-safety/SKILL.md) | — | If | If | If | If |
| [python-anti-patterns](../.claude/skills/python-anti-patterns/SKILL.md) | — | — | — | If | Read |
| Ponytail at `ultra` | Read | Read | Read | Read | Read |

Match conditional skills to concurrency, exception handling, connection or stream lifetime, and typing respectively. During simplification, consult the anti-pattern checklist for the Python construct being changed. Keep independent review with the reviewer.

## Workflow

Solid arrows show the working sequence. Dotted arrows show the references shared by each group of activities. Follow only the affected development branches. Follow the [pre-PR procedure](../AGENTS.md#before-opening-a-pr-in-this-order) for conditional checks, corrections and final review. Release audits run separately when a release is requested.

```mermaid
flowchart TD
    S["Specification"] --> SR["spec-plan-reviewer"]
    SR --> SO{"Owner approves?"}
    SO -->|Revise| S
    SO -->|Yes| P["Implementation plan"]
    P --> PRV["Fresh spec-plan-reviewer"]
    PRV --> PO{"Owner approves?"}
    PO -->|Revise| P
    PO -->|Yes| T["Select next task"]
    T --> M["mcp-dev<br/>Server and MCP tests"]
    T --> B["backend-dev<br/>Affected API and tests"]
    T --> F["frontend-dev<br/>Affected UI and tests"]
    M & B & F --> R["Independent task review"]
    R --> N{"More work?"}
    N -->|Yes| T
    N -->|No| V["Affected checks, E2E and owner decisions"]
    V --> C["code-simplifier"]
    C -->|Re-run affected tests| CR["code-reviewer"]
    CR --> FIX["Fix findings and retest"]
    FIX --> GR["guidance-reviewer"]
    GR --> FC["Apply fixes, retest and prepare final commit"]
    FC --> SEC["security-reviewer"]
    SEC -->|Checks pass| OPEN["Verified commit and PR"]
    SEC -->|Findings| FC

    SR -.-> GS["MCP guidelines<br/>Spec and tool design"]
    PRV -.-> GP["MCP guidelines<br/>Plan and test coverage"]
    T -.-> GD["MCP guidelines<br/>Dev and Test columns"]
    C -.-> GC["MCP guidelines<br/>Simplify and Code review"]
    CR -.-> GC
    GR -.-> GG["Shared roles and parity"]
    SEC -.-> GX["MCP guidelines<br/>Security column"]
    OPEN ~~~ A["Separate release audits"] -.-> GA["MCP guidelines<br/>Code review and Security"]

    classDef guide fill:#fff3cd,stroke:#b7791f,color:#372600
    classDef server fill:#dcfce7,stroke:#15803d,color:#134e27
    classDef owner fill:#e0edff,stroke:#3469a4,color:#173355
    class GS,GP,GD,GC,GG,GX,GA guide
    class M server
    class SO,PO owner
```

## Contract checks

1. **Selection.** Describe when to use a neighbouring tool. For example, use `search_cards` for direct filters and `query_cards` for a chain of relations. Preserve tool identifiers and distinguish native ArchiMate from DrawIO.
2. **Inputs and results.** Check required parameters, unknown fields, defaults, limits, page boundaries and error hints against the actual API. Preserve published response formats unless the owner approves a contract change.
3. **Identity.** Access the backend through the existing HTTP client as the caller. Check the [API contract](../.claude/rules/api-contracts.md) and [card visibility rules](../.claude/rules/card-read-scope.md) when applicable. Never request credentials through an interactive form.
4. **Writes.** Check preview, confirmation, batch tracking, partial failure and rollback where supported. Follow the separate extension rules. A client prompt cannot replace the server's checks. For cancellation, specify what happens to completed writes.
5. **Evidence.** Use synthetic fixtures. For a changed tool, test its visible behaviour and relevant refusal cases in [the MCP suite](../mcp-server/tests/). For a protocol change, consider an in-memory client session using the project SDK range. Run browser checks only for affected pages. Record any unverified client or transport behaviour.
