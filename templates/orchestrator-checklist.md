# Orchestrator checklist

The orchestrator talks to the person and doesn't build. Copy this list into the notes file
for a long day, or keep it open. (Skill: orchestrating-workers.)

## Before the first worker
- [ ] The single loop is smooth on this repo: ask, build, prove, look, ship, check live.
- [ ] The repo's CLAUDE.md says the shape is unknown, lists the exact commands, and has a
      "done means".
- [ ] `scrub.toml` exists and `scrub hook install` ran in this clone (if the repo uses scrub).
- [ ] The notes file exists: `<config dir>/notes/<repo>.md` (template: `morning-file.md`).
- [ ] `bin/kit.toml` points at your briefs and logs folders, OUTSIDE the repo.

## For each task
- [ ] Brief written from `brief.md`: goal, the person's exact words, ruled out / to check
      ("was it us?"), the fence, done means, report first. Every section filled.
- [ ] Worktree from fresh `origin/main`, its own dependency install.
- [ ] Started (`run_worker.py <name> <worktree>` dry run, then `--go`), and said out loud: what
      runs, why, roughly how many agent-minutes.
- [ ] Lane added to the notes file: session name, session id, worktree, task.

## While they run
- [ ] `watch_worker.py <name>` for the ones that matter. Silence for an hour → check it.
- [ ] Every promise with a time ("check at 18:00") → the notes file, not the session.
- [ ] An idle worker is refilled from the backlog at once.

## When a report comes back
- [ ] First line is the answer. Measured / guess / not answered / own corrections present.
      100% measured and answered → be suspicious, not happy.
- [ ] Re-run its proof yourself in its worktree: full test output, the count went up, a test
      seen failing without the fix, `scrub check`, `git status --short` empty.
- [ ] Fakes labelled as fakes; nothing fake goes to the person as done.
- [ ] Nothing crossed the fence (`git log -p`, no remotes, no pushes, no settings).
- [ ] Problems go back to the worker with the evidence.

## Bringing it to the person
- [ ] Only what is theirs: taste between real options, money, people, hard-to-undo things.
- [ ] As a decision page (`decision-page.md`): words first, real pictures, measurements,
      lettered options with costs, your pick, "one letter".
- [ ] The index page lists every open decision, smallest first.
- [ ] When they answer, say back in words what the letter means.
- [ ] One permission covers one action: a yes to a design is not a yes to migrations,
      deploys or switching it on.

## Merging
- [ ] `merge-brief.md`: one branch at a time onto fresh main, full check after each, stage
      everything touched after a conflict, `set -euo pipefail` in scripts.
- [ ] The person pushes, or says the exact word that lets you.

## End of day
- [ ] `make_ledger.py`: the cost table from each worker's own result line. Say what it doesn't count.
- [ ] The notes file is current: owed checks, decisions verbatim, what waits on the person.
- [ ] Worktrees removed only when nobody uses them: no process, no links, older than 48 h.
