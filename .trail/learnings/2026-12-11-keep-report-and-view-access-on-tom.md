---
title: Keep report and view access on the destination instance
author: Tom
date: 2026-12-11
branch: fix/workspace-transfer-local-data
id: l-fb4111c4
scope: repo
status: active
replaces: l-c551c864
src: agent
touches:
  - backend/app/services/workspace_io/bundle.py
  - backend/app/services/workspace_io/exporter.py
  - backend/app/services/workspace_io/applier.py
  - backend/app/services/workspace_io/entities.py
  - backend/app/services/workspace_io/secrets.py
  - ".claude/rules/feature-map.md"
---

## Decided

Keep report and Inventory view access on the destination because permission to read a sensitive report in Test does not imply permission to read it in Production. Copy only eligible content and its owner reference. New copies are private, with OData disabled. Production keeps its local access decisions, favorites and connections, including during old bundle imports.

```mermaid
flowchart TD
    W["Workspace transfer"] --> T["Export and import"]
    W --> L["Keep local, even on import from an older file"]
    T --> D["Cards, relations, costs, licenses and diagrams"]
    T --> C["Metamodel, dashboards and workspace preferences"]
    T --> R["Public and shared reports and inventory views: new copies are private"]
    L --> A["Visibility, recipients, edit rights, default view and OData publication"]
    L --> P["Card and diagram favorites, private reports and private inventory views"]
    L --> S["SSO, mail, AI connection, MCP, self-registration and secrets"]
    L --> H["ServiceNow connections, audit log and KPI history"]
```

## Tried and ruled out

The earlier card-favorites fix matched the user by email and copied personal choices. We considered copying recipients of shared reports and views. Both would copy decisions specific to one environment.

## Watch out

Apply the same exclusions in Admin and Ops exports and in preview and apply. Use instance backups for full recovery because a Workspace Transfer ZIP cannot restore private data or connections.

In the code: backend/app/services/workspace_io/{bundle,exporter,applier,entities,secrets}.py and .claude/rules/feature-map.md (36).
