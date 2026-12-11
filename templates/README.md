# Templates

Copy, then make them yours. None of them is meant to be used unread.

| File | Goes to | Used by |
|---|---|---|
| `CLAUDE.project.md` | `<repo>/CLAUDE.md` (committed) | every session in that repo |
| `scrub.toml` | `<repo>/scrub.toml` (or run `scrub init`); the trailer choice is explained at the top | scrub's hooks, the `scrub_before_commit` hook |
| `brief.md` | `<briefs_dir>/<name>.md` | `bin/run_worker.py`, skill `writing-a-worker-brief` |
| `merge-brief.md` | `<briefs_dir>/<name>.md` for a merge lane | skill `orchestrating-workers` |
| `worker-report.md` | what a worker sends back | the brief's "report first" |
| `decision-page.md` | `<repo or notes>/decisions/<what>.md` | anything that needs the person's one word |
| `morning-file.md` | `<config dir>/notes/<repo-name>.md` | the session-start hook prints it |
| `memory-feedback.md` | the shape of one memory file | skill `save-a-lesson` |
| `orchestrator-checklist.md` | open beside the orchestrator | skill `orchestrating-workers` |

`<config dir>` is `~/.claude` unless you moved it with `CLAUDE_CONFIG_DIR` (see the README).
