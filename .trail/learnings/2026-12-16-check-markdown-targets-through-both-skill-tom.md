---
title: Check Markdown targets through both skill paths on Windows
author: Tom
date: 2026-12-16
branch: doc/mcp-builder
id: l-1040a4cf
scope: repo
status: active
src: agent
touches:
  - scripts/quality/restore-skills.cjs
---

A skill can load successfully while its Markdown links fail on Windows. The Codex entry .agents/skills/mcp-builder is a junction to .claude/skills/mcp-builder. PowerShell resolved ../../rules/mcp-server.md against the visible path before traversing the junction. Claude reached .claude/rules but Codex looked under .agents/rules. For links outside a shared skill, go up to the repository root before naming the target, as in ../../../.claude/rules/mcp-server.md. Keep links within a skill relative to that skill. Run node scripts/quality/restore-skills.cjs to restore missing directory links. It does not repair Markdown destinations. Check each local target from both entry paths, without resolving the skill directory first, and verify any heading fragment separately.
