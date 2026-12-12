# Shared Trail learnings

[learnings/](learnings/) contains one Markdown file per approved learning.
Record decisions, approaches that were ruled out and pitfalls to avoid.
Keep each note short and commit it with the change it describes.

## Session start

[Claude Code](../.claude/settings.json) and [Codex](../.codex/hooks.json) both
run [hook.cjs](hook.cjs) at session start. For this event, the hook looks
only for the project's copy of Trail in the root `node_modules/` directory.

If the local Trail entry point is missing, the hook lists up to 12 active
learnings in reverse filename order. It skips held, retired and superseded
notes. If none qualify, it shows nothing. You can still read the Markdown
files directly without installing Trail.

The local cache stays on each machine. See [.gitignore](.gitignore).
