# Software quality: zero lint warnings, one rule at a time

**Status:** draft (not yet approved by the owner).
**Branch of the first PR:** `fix/software-quality-1`.

## Intent and why

The owner's company holds a strict software-quality bar: a code inspection must report **zero
warnings**. Today the post-edit hook reports 5,501 findings that CI does not enforce (3,294 Ruff on
`backend/`, 2,207 Biome on `frontend/`), so the number does not fall and can grow. This work brings
every one of those rules to zero and makes CI and the hook refuse a new finding.

## Goals

- Zero findings for every rule listed under *Epics*, over the whole of `backend/` and of
  `frontend/src`, `frontend/e2e`, `frontend/scripts`.
- Each rule, once at zero, is enforced by CI and reported by the hook as an error, so it stays at zero.
- The backlog board (artifact "Board Backlog turbo-ea") shows the state: the item of a rule is closed
  by the PR that brings it to zero.

## Non-goals

- No change of product behaviour. A PR that needs one stops and asks the owner.
- SonarQube itself: nothing in the repository configures it and no report is available. What it finds
  beyond these rules is a later piece of work.
- New lint rules beyond the ones the hook already reports.

## Anti-goals

- A rule switched on for everybody before its findings are at zero. Other development runs in
  parallel on other branches; it must never be blocked by a finding it did not create.
- Getting to zero by suppression: no blanket `noqa`, no `biome-ignore` without a reason, no lowered
  floor, no narrowed measurement or mutation scope (`.claude/rules/testing-ci.md`, Guard Ratchet).

## How it works today (verified 2026-12-11)

- **Hook.** `.claude/settings.json` (`PostToolUse`) runs `node scripts/quality/post-edit.cjs` directly;
  `.codex/hooks.json` runs the same script. It does not go through the Makefile.
- **`scripts/quality/python-check.cjs`** runs Ruff with `--config pyproject.toml`, plus the rules
  `B,S,C901,UP` hard-coded in the script (`--extend-select`) and `--target-version py311` (the project
  is `py312`). A finding of a rule that is in `pyproject.toml` is printed as `Error:`, any other as
  `Warning:`. So adding a rule to `pyproject.toml` turns it from warning to error in the hook with no
  script change.
- **`scripts/quality/frontend-check.cjs`** runs Biome with `frontend/biome.json`, where these rules
  are `error` (`noUnusedImports`, `noUnusedVariables`, `useExhaustiveDependencies`,
  `noExplicitAny`, the five a11y rules) and two are `warn` (`noExcessiveCognitiveComplexity` at 10,
  `noDangerouslySetInnerHtml`).
- **Makefile.** `make python-check` / `make frontend-check` call the same two scripts for manual use.
  `make lint-backend` and `make format` run `ruff` with `pyproject.toml`. `make lint-frontend` runs
  ESLint only, not Biome.
- **CI.** `ruff check backend/` and `ruff format --check backend/` read `backend/pyproject.toml`
  (`select = ["E","F","I","N","W","RET501","S110","S112","S107"]`). `npm run lint:biome`
  (`frontend/package.json`) runs Biome with five `--only=` a11y rules.
- **pre-commit** (`.pre-commit-config.yaml`) reads `pyproject.toml`.
- **The tests of the hook scripts** (`scripts/quality/*.test.cjs`) are not run by CI.
- **Agents.** `.claude/agents/backend-dev.md` (lines 79-84) and `frontend-dev.md` (lines 72-77) tell
  the agent to "examine every warning"; `code-simplifier.md` (line 66) says to check with Ruff.

## Approaches

1. **One PR per rule (chosen by the owner).** Each PR brings one rule to zero everywhere and switches
   that one rule on in CI. Nobody else is blocked by a rule that is not clean yet.
2. One PR per kind of work (about ten PRs). Rejected: several rules land together, harder to track
   on the board.
3. One PR per folder, all rules together. Rejected by the owner: it needs the hook and CI to know
   every rule at once with per-folder exemptions, which changes the hook for everybody while other
   development is running.

## What every rule PR contains

| Part | Ruff rule | Biome rule |
|---|---|---|
| Code | the rule at zero over `backend/` | the rule at zero over `frontend/src`, `e2e`, `scripts` |
| Enforcement | the rule code added to `select` in `backend/pyproject.toml` | `--only=<group>/<rule>` added to `lint:biome` in `frontend/package.json` |
| Hook | no change (see above) | no change |
| Board | the rule's item moved to `DONE`, the note line updated | same |
| Proof | `ruff check backend/` clean; the count for that rule is 0 | `npm run lint:biome` clean; count 0 |

Each PR follows the repository's ordinary chain (tests of the touched files, `code-simplifier`,
`code-reviewer`, `security-reviewer`) and takes no `/VERSION` bump and no changelog entry: it changes
nothing a user can see.

## Epics

One epic is one rule and one PR, except E33 and E34. Counts are of 2026-12-11, Ruff 0.17.6 with
`--target-version py312`, Biome 2.6.8. Recount at the start of each PR.

| # | Board | Rule | Findings | Kind of work |
|---|---|---|---|---|
| E01 | L21 | hook passes `py311`, project is `py312` | 2 | script: drop `--target-version`; add `node --test scripts/quality/*.test.cjs` to CI |
| E02 | L1 | Ruff B008 | 1,574 | config: `flake8-bugbear.extend-immutable-calls` for the FastAPI markers; fix what is left |
| E03 | L3 | Ruff UP017 | 546 | safe autofix |
| E04 | L2 | Ruff UP007 | 513 | safe autofix |
| E05 | L5 | Ruff UP035 | 92 | safe autofix |
| E06 | L13 | Ruff UP037 | 9 | safe autofix |
| E07 | L16 | Ruff UP045 | 4 | safe autofix |
| E08 | L33 | Ruff UP041 | 2 | safe autofix |
| E09 | L23 | Ruff B010 | 1 | safe autofix |
| E10 | L24 | Ruff UP018, UP034, UP031 | 3 | autofix and by hand |
| E11 | L31 | Biome noUnusedImports, noUnusedVariables | 5 | autofix; `make lint-frontend` also runs `npm run lint:biome` |
| E12 | L19 | Ruff UP042 | 2 | by hand |
| E13 | L34 | Ruff UP046 | 1 | by hand |
| E14 | L32 | Ruff UP047 | 16 | by hand |
| E15 | L18 | Ruff B018 | 3 | by hand (`vulture_whitelist.py`) |
| E16 | L15 | Ruff B007 | 5 | by hand |
| E17 | L25 | Ruff B017 | 1 | by hand |
| E18 | L26 | Ruff S108 | 1 | by hand |
| E19 | L22 | Ruff S324 | 1 | by hand |
| E20 | L20 | Ruff S314 | 2 | security: check the input, `defusedxml` if untrusted |
| E21 | L17 | Ruff B023 | 4 | possible real bug: a regression test per case that is one |
| E22 | L11 | Ruff B904 | 13 | by hand |
| E23 | L10 | Ruff B905 | 26 | by hand |
| E24 | L9 | Ruff S101 | 30 | by hand; `python-check.test.cjs` uses S101 as its example warning and changes here |
| E25 | L8 | Ruff S608 | 32 | security: each case read; ORM where input reaches the string |
| E26 | L7 | Ruff S105 | 62 | security: the 5 in `app/` read one by one |
| E27 | L6 | Ruff S106 | 63 | tests only |
| E28 | L12 | Ruff S603 | 18 | tests only |
| E29 | L14 | Ruff S607 | 8 | tests only |
| E30 | L30 | Biome noDangerouslySetInnerHtml | 27 | each case goes through `sanitizeRichHtml`; `biome.json` `warn` to `error`; `frontend-check.test.cjs` uses it as its example warning and changes here |
| E31 | L29 | Biome useExhaustiveDependencies | 362 | by hand, with tests: a wrong dependency list is a possible refresh bug |
| E32 | L28 | Biome noExplicitAny | 580 (412 in tests) | by hand |
| E33 | L4 | Ruff C901 (complexity over 10) | 262 | refactor; several PRs by area, the rule is switched on by the last one |
| E34 | L27 | Biome noExcessiveCognitiveComplexity (over 10) | 1,233 | refactor; several PRs by area, `warn` to `error` and CI in the last one |
| E35 | - | closing PR | - | see below |

Order: configuration and autofix first (small review, large count), then by-hand and security rules,
then the two React/TypeScript rules, the two complexity rules last because they are the only real
refactors.

### E35, the closing PR

- `backend/pyproject.toml`: the single rule codes collapse to the families `B`, `S`, `C901`, `UP`, so
  a rule of those families that has no finding today is enforced too.
- `scripts/quality/python-check.cjs`: the hard-coded `--extend-select B,S,C901,UP` and the
  `Warning:` branch go; its test follows.
- `frontend/package.json`: `lint:biome` stops listing `--only=` and reads all of `biome.json`.
- `Makefile`: the description of `python-check` ("expanded Ruff rules").
- `.claude/agents/backend-dev.md` lines 79-82 and `frontend-dev.md` lines 72-75: "examine every
  warning" becomes "the hook reports errors only; none may remain".
- `SETUP.md` (the hook sections around lines 219-226, 346-351, 382): they describe warnings.
- `CLAUDE.md`, `AGENTS.md`: the lines that list the Ruff rules of CI and the "five accessibility
  rules" of Biome. Edited only after the owner's yes, line by line, the same in both files.

### Files that do not change

`.pre-commit-config.yaml` and `.github/workflows/ci.yml` (their commands read the configuration; the
only CI edit is the new test step of E01), `.claude/agents/code-simplifier.md`, `CONTRIBUTING.md`,
`.claude/rules/testing-ci.md`. `.codex/hooks.json` is never edited from this environment; it runs the
same script and so follows it.

## Constraints

- A rule is added to CI only by the PR that brings it to zero. Another branch that adds a finding of
  that rule afterwards fails CI once it merges `main`, and fixes it there.
- **Upstream sync.** Code merged from `upstream/main` can bring findings of a rule already switched
  on; the sync PR fixes them. Autofix PRs (E03-E05) touch hundreds of lines and will conflict with
  later syncs; the owner accepted this.
- **CI gates on changed lines.** Diff coverage (80%) and the mutation gate judge every line a PR
  changes, also when the change is only of form. A survivor is answered with a test, never with a
  pragma to get green. If an autofix PR cannot pass for that reason, stop and tell the owner.
- **Guard Ratchet.** No PR of this work may need the `guard-change-approved` label; a PR that would
  is redesigned.
- `CLAUDE.md`, `AGENTS.md` and `.claude/rules/*` are edited only after the owner's yes for each file.
- The board is edited by the session that opens the PR, after the PR is merged.

## Agent's calls (the owner can overturn any of them)

1. E01 also puts the hook-script tests in CI: today a change to the hook is checked by nothing.
2. No `/VERSION` bump and no changelog entry for any PR of this work.
3. Rule codes are added one by one and collapsed to families only in E35.
4. E33 and E34 are sliced by area (backend: `app/api/v1`, `app/services`, the rest; frontend: one
   slice per `src/features/<name>` plus `components`, `lib`, `hooks`); the rule is enforced by the
   last slice.

## Open for the owner

1. **Migrations (`backend/alembic/versions/`, 624 findings, 175 files).** `pyproject.toml` says
   historical migrations are not edited. Autofix them (proposed: the fixes are typing syntax only), or
   exempt the folder in the configuration?
2. **Fake passwords in tests (S105/S106, 120 of the 125 findings).** Exempt `tests/**` in the
   configuration, as S107 already is (proposed), or rewrite each test?
3. **A justified suppression.** Where a finding is a proven false positive (for example a table name
   from a constant in S608), is `# noqa: <rule>` with the reason on the line acceptable, listed in the
   PR, or must the code be rewritten until the tool is silent?
4. **Complexity threshold.** Ruff and Biome are set to 10. If the company's SonarQube profile uses
   another number (its default is 15), which one is the target? It decides the size of E33 and E34
   (1,495 functions at 10).
5. **`mcp-server/` and `scripts/*.py`.** The hook does not look at them and they are not counted
   here. In scope as further epics, or out?

## Left to the builder

- The exact `extend-immutable-calls` list for B008.
- How each by-hand finding is fixed, and the slicing of E33 and E34 inside the areas named above.
- The wording of the board items when they close.

## Feature map coverage

This work changes no feature's behaviour, data or API: it rewrites code in place under rules that
forbid a behaviour change, and changes developer tooling. No relation of
`.claude/rules/feature-map.md` §2a starts or ends at a changed feature. The platform rows it could
touch:

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| 39 REST API, OpenAPI | every `/api/v1` router | Nothing: B008 is closed by configuration, route signatures and the committed spec stay as they are; a PR whose `scripts/dump_openapi.py` output differs has changed behaviour and stops. |
| 44 Deploy, images | backend / frontend build | Nothing: no dependency, image or environment variable changes (E20 may add `defusedxml`; if it does, that PR owns the dependency and the image check). |
| 36 Workspace transfer | models and migrations | Nothing: no model or schema change; E04/E05 may reformat migration files only if the owner chooses so (open point 1). |
| 42 Extensions | SDK surface (`TimelineSlider`, UI SDK 1.19 frozen) | Nothing: no exported signature changes; E32/E34 must not alter a type or component the SDK exposes. |
| 45 User manual | `docs/` | Nothing: no UI or behaviour change. |
