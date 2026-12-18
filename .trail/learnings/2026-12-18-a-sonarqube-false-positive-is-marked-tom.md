---
title: "A SonarQube false positive is marked on its line with NOSONAR and a reason, never excluded in sonar-project.properties"
author: Tom
date: 2026-12-18
branch: fix/sonarqube-false-positives
id: l-7b41e0c6
scope: repo
status: active
src: agent
touches:
  - sonar-project.properties
  - Dockerfile
  - backend/app/main.py
---

## Decided
- Each false positive gets a bare `NOSONAR` at the end of the flagged line (`# NOSONAR` in Python, `// NOSONAR` in TypeScript), with a `Sonar Sxxxx: <reason>` comment above it. On a call that spans several lines the marker goes on the line where the call starts.
- In a Dockerfile the marker is a standalone `# NOSONAR` line directly above the instruction.

## Tried and ruled out
- Issue exclusions in `sonar-project.properties`: they are not documented for SonarQube Cloud, and they hide a whole rule or path, so a real finding there would be hidden too.

## Watch out
- The analysis runs only on a push to `main`, so a marker cannot be proven before the merge.
- A test input that trips a rule (raw bidi control characters, rule `text:S6389`) is rewritten as a `\uXXXX` escape, not marked.

In the code: .github/workflows/sonarqube.yml, sonar-project.properties, the `Sonar S` comments under backend/app/ and frontend/src/.
