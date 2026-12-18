# AREA worktree reporting

[Workflow diagram](spec-to-pr.png) · [Current pre-PR procedure](../AGENTS.md#before-opening-a-pr-in-this-order)

The diagram shows the monitor layout. Follow the project order linked above. Before simplification, complete any required VAPT, update the version and changelog when applicable and ask about learnings. Resolve findings and repeat affected checks after each review before starting the next one, including before guidance review.

This is the agent command reference for AREA. Turbo EA ships the recorder, its Python modules and its tests. The separate **AREA-Workflow** repository contains the read-only dashboard and its general manual. If the local recorder is unavailable, report its absence and continue the development task without inventing events.

## Locations

| Location | Responsibility | Git |
| --- | --- | --- |
| [scripts/workflow/recorder.py](../scripts/workflow/recorder.py) and its sibling modules | Local writer for Codex and Claude | Tracked |
| Each linked AREA worktree · `.workflow/workflow.csv` | One journal for this worktree only | Ignored |
| `.workflow/` locks, temporary files and archives | Local recorder state | Ignored |
| `.workflow/README.md` and `.workflow/spec-to-pr.png` | Shared agent instructions and diagram | Tracked |

The Owner configures the reader in **AREA-Workflow**. Keep the configuration out of AREA. Each main session writes only its own linked worktree's journal. The primary checkouts are never reporting targets. Do not copy the path of another assistant into a command or inspect its environment.

## Main session only

Run these commands from the **root of your own linked Turbo EA worktree** with Python 3.12 and Git on `PATH`. Both assistants use the same relative command in their respective checkouts. The recorder needs neither the monitor nor `AREA_WORKFLOW_HOME`. Never run a script from the other assistant's directories. If this worktree predates the recorder, update it through the normal branch workflow before recording.

```powershell
$recorder = 'scripts/workflow/recorder.py'
if (-not (Test-Path -LiteralPath $recorder -PathType Leaf)) { throw 'Recorder missing' }
python -B $recorder check
if ($LASTEXITCODE -ne 0) { throw 'Check worktree registration and Git exclusions' }
```

Proceed only if the recorder reports `{"ignored": true}` for the journal, lock, temporary file and archive. Never force-add ignored data. Subagents report results to the main session and do not write the journal. A read-only review stays read-only. Record its dispatch and return from the main session outside that review.

## Recover the last receipt

If the chat lost the receipt for an existing journal, read its last validated event from your own linked worktree. This read-only command returns `journal`, `run`, `seq` and `kind` as JSON.

```powershell
$receipt = python -B scripts/workflow/recorder.py last | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Cannot recover the last receipt' }
$receipt
```

Existing CSV v1 journals stay in place. Keep their UUID, run and sequence. No migration, reset or archive is needed when switching to the local recorder. Stop the previous writer before continuing.

If validation fails, stop recording and report the problem. A receipt does not authorize taking over another session's run. Only the current writer may continue it at the next sequence. After `pr-opened`, `cancel` or `abandon`, start a new run with the same journal UUID, a fresh run ID and event ID, and sequence 1.

## Specification iterations for Codex and Claude

Keep the same run while refining a specification. Use the current receipt and a fresh event ID for each new action. The monitor can be offline while you record. Before viewing draft labels, labelled waits or questions on an older monitor, update AREA-Workflow, restart its server and reload the page. Older readers can report these valid CSV v1 events as an invalid journal. The `check` command verifies the linked worktree and Git exclusions.

| What actually happened | What to record |
| --- | --- |
| Drafting starts | `--kind phase --phase spec --step spec-draft --status running --label "Relation mapping"` starts iteration 1. |
| A new topic or a revised proposal | Count each proposal message once, even with multiple decisions. For a new topic, repeat the running draft phase with a new label. The first label on an unnamed draft keeps its number. Changes in case or spacing alone do not count. Use the revision procedure below for a revised proposal or if a new topic cannot be distinguished by its label. |
| A clarification or progress update | Reuse the exact label to keep the current topic and iteration. |
| The Owner needs to clarify a point | Keep the current step active. Use `--kind wait --decision other --label "Confermi le regole di accesso?"` with the actual decision, then `--kind resume --status running` only after a reply. A decision about one topic, a section, a mockup or a technical exception approves only that item. |
| A review or the Owner requests changes to the draft | If waiting, first record `--kind resume --status correcting` after the Owner replies. Record `--kind retry --phase spec --step spec-draft --label "Access rules"` once per revision. This also corrects a premature move to the plan. Follow with the running draft phase using the same label. Keep earlier events and repeat the review on the revised draft. |
| The whole specification is ready for approval | Finish the draft and its independent review. Start `spec-approval` and use `--kind wait --decision spec` for the whole document. If the reply is partial or requests edits, resume and return to the draft without completing approval. |
| The Owner explicitly approves the whole specification | Resume the wait and mark `spec-approval` complete. Start `plan-draft` only when planning actually begins. Approval of a single decision never starts the plan. |

Use a short, non-sensitive topic in the Owner's language, up to 100 characters. Start with a letter or digit. Use letters, digits, spaces, commas, periods, parentheses, hyphens, underscores and apostrophes. Omit the label if no safe topic is available. Never copy a prompt, path, personal identifier, provider name, cost or credential into the label.

For any `wait`, keep the correct decision code and include a concise question in the Owner’s language when safe. Use the topic character rules above, with up to 160 characters including an optional final question mark. Combine related decisions from the same message into a single question. If the question was omitted, the writer can supply it once during the same wait with `--kind question --label "Confermi le regole di accesso?"`. Never manufacture a reply to change a question. Resume only after the Owner replies.

For example, after a review requests changes, set `$receipt` to the latest successful JSON response parsed with `ConvertFrom-Json`. Replace the example topic with the actual subject.

```powershell
$next = [int]$receipt.seq + 1
$event = [guid]::NewGuid().ToString()
python -B $recorder record --journal $receipt.journal --run $receipt.run --seq $next --event $event --kind retry --phase spec --step spec-draft --label "Regole di accesso"
```

Keep the returned receipt before sending another event. If delivery is uncertain, retry the same event with the same ID and sequence. A refresh, a clarification or resending the same event never starts a new iteration.

## Recorder commands

The following example starts a **new journal**. Use fresh run and event IDs. An existing journal requires its UUID even for a new run. Keep the UUID and the accepted sequence from each successful response. For the next event increment the sequence by one. A retry of the same request reuses the event ID, sequence and payload.

```powershell
$start = python -B $recorder record --run demo3 --seq 1 --event e1 --kind run-start --total 2 | ConvertFrom-Json
$journal = $start.journal
python -B $recorder record --journal $journal --run demo3 --seq 2 --event e2 --kind task-start --task t1 --ordinal 1 --label "Report filter" --total 2
python -B $recorder record --journal $journal --run demo3 --seq 3 --event e3 --kind agent-start --task t1 --invocation fe1 --role frontend-dev --area frontend
python -B $recorder record --journal $journal --run demo3 --seq 4 --event e4 --kind skill --invocation fe1 --skill material-ui-styling --skill-state reported
python -B $recorder record --journal $journal --run demo3 --seq 5 --event e5 --kind tests --invocation fe1 --suite vitest --attempt a1 --passed 8 --failed 0
python -B $recorder record --journal $journal --run demo3 --seq 6 --event e6 --kind agent-stop --invocation fe1 --status complete
python -B $recorder record --journal $journal --run demo3 --seq 7 --event e7 --kind task-complete --task t1
```

| Event | When to record | Required context beyond the common fields |
| --- | --- | --- |
| `phase` | A step starts or its outcome changes | `--phase`, `--step`, `--status` from the [local CSV definitions](../scripts/workflow/journal.py) (`_PHASE_STEPS` and `_STATUSES`) |
| `lane` | An area is planned, active, finished, failed or explicitly skipped | `--task`, `--area`, `--status` |
| `wait` | The Owner must decide | `--decision` with spec, plan, appearance, protected, learning or other. Add `--label` for the question when safe. |
| `question` | Supply a missing question once during an open wait | `--label` with the actual question |
| `resume` | The Owner actually replied | `--status running` or `--status correcting` |
| `retry` | A correction reopens a step | `--phase`, `--step` and the same `--task` for a task retry |
| `pr-opened` | The PR has actually opened | No additional fields |
| `cancel` or `abandon` | An explicit stop or abandonment | After a branch switch only `abandon` can close the previous run. Use its original journal and run ID. |

Use one invocation ID per dispatch. Include `--model` only on `agent-start` if explicitly reported at dispatch. Otherwise leave it unknown, even when a model appears later. Read the `Monitor: loaded=[…] unavailable=[…]` line from the six shared roles (backend-dev, mcp-dev, frontend-dev, e2e-tester, code-simplifier and docs-keeper). For MCP server work, record `--role mcp-dev --area mcp` on `agent-start`. Keep backend API work under `--role backend-dev --area backend`. For each skill use `--kind skill --invocation ID --skill NAME --skill-state reported` for a declared load or `--skill-state unavailable` for a reported failure. Preserve fixed response formats for all other agents. Without an explicit declaration, leave skill usage unknown. Use `--skill-state expected` only for planned skills. Record failed checks faithfully. A blocking failure also needs a failed phase event. Never infer success from stopping an agent or completing the last task.

Never record prompts, paths, credentials, private data, commands or raw output. If recording fails, tell the Owner in chat, preserve existing data and continue normal work. Do not archive, reset or replace a journal automatically.

## Recorder tests

From the Turbo EA worktree root, run `python -B -m unittest discover -s scripts/workflow/tests`. The suite creates disposable repositories and includes a synthetic CSV from the original recorder. For changes to the protocol, also run the two-repository compatibility check in the AREA-Workflow manual.
