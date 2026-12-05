---
title: Tenere allineate le istruzioni di Codex e Claude
author: Tom
date: 2026-12-05
branch: doc/agent-model-references
id: l-5d70ddfa
scope: repo
status: active
replaces: l-cb3c9336
src: agent
touches:
  - ".github/pull_request_template.md"
  - ".github/workflows/ci.yml"
  - AGENTS.md
  - CLAUDE.md
  - CONTRIBUTING.md
  - backend/tests/core/test_ci_verdicts.py
  - backend/tests/services/test_agent_instructions_budget.py
  - backend/tests/services/test_ci_path_gates.py
  - dev/ARCHITECTURE.md
---

## Decided
Una modifica alle regole condivise va fatta nello stesso commit in AGENTS.md e CLAUDE.md, perché i due assistenti leggono file diversi.

## Tried and ruled out
Gestire le istruzioni separatamente aveva portato Codex a seguire regole già sostituite nel progetto.

## Watch out
La CI verifica la parità del testo quando cambia uno dei due file.

In the code: AGENTS.md, CLAUDE.md, backend/tests/services/test_agent_instructions_budget.py, .github/workflows/ci.yml.
