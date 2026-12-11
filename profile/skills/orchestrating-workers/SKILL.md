---
name: orchestrating-workers
description: Use when running one orchestrator session with several worker sessions or headless `claude -p` workers - launching a worker from a brief, watching it, verifying its claims, merging its branch, and keeping the cost ledger and the restart-proof notes file. Covers the setup kit's bin/ scripts (run_worker, watch_worker, last_result, make_ledger).
---

# Orchestrating workers

The orchestrator talks to the person and does not build. It turns one line into briefs,
launches workers, reads reports, **verifies** them, approves what it may, merges, and brings
the person only what needs them: one page, one word.

Start small: one orchestrator, two workers. If the single loop (ask, build, prove, look,
ship, check live) isn't smooth yet, more sessions only make more mess, faster.

Checklist to follow every time: `<kit>/templates/orchestrator-checklist.md`. `<kit>` is the folder
where the setup kit was cloned; its `bin/kit.toml` says where briefs and logs live.

## 1. Launch

- Write the brief (skill `writing-a-worker-brief`), save it as `<briefs_dir>/<name>.md`.
- Make the worktree from fresh main: `git fetch && git worktree add ../<repo>-<name> -b <name> origin/main`.
  Each worktree gets its own dependency install (`uv sync`): a shared one ran stale code once.
- Headless worker (the kit's `bin/`, configured by `<kit>/bin/kit.toml`):

      uv run <kit>/bin/run_worker.py <name> <worktree>            # prints the plan only
      uv run <kit>/bin/run_worker.py <name> <worktree> --go       # really starts it

  It records the session id in `<briefs_dir>/<name>.session` and streams to
  `<logs_dir>/<name>.jsonl`. Resume a worker: `claude -r <session id>` in its worktree.
- Interactive worker: its own terminal window (not a hidden tab), named after the lane:
  `cd <worktree>; claude -n <lane>`. Separate windows: eight tabs in one window once got
  closed together by accident.
- Say up front what is running and why. A silent orchestrator looks idle to the person.

## 2. Watch

- `uv run <kit>/bin/watch_worker.py <name>`: one line per message and tool call, then the cost.
- `uv run <kit>/bin/last_result.py <name>`: the final message, cost, turns, minutes; or "NO RESULT
  LINE" if it is still running, crashed or was killed.
- **Silence is a signal.** A worker quiet for an hour gets checked; it may be stuck on a
  prompt. Session-only timers die with the session: every promised check goes into the notes
  file.

## 3. Verify (an AI checking an AI is not a gate)

Before you believe a report:
- [ ] The first line is the answer, and "measured" items name the command and its output.
- [ ] Re-run the proof yourself in the worktree: the test command, `scrub check`, the
      screenshots. Read the full summary, not a filtered line. Check the test count went up.
- [ ] A test that "proves the fix" was seen failing without the fix (revert, run, restore).
- [ ] `git status --short` is empty in the worktree: the claim is about the commit.
- [ ] Every "FAKE" result is labelled as fake; nothing fake is reported to the person as done.
- [ ] Nothing crossed the fence (`git log -p`, the files touched, no new remotes, no pushes).

Anything that fails goes back to the worker with the evidence. Don't fix it silently yourself.

## 4. Merge

- Merge lane or by hand: `templates/merge-brief.md`. Rebase or merge onto fresh main, run the
  full check on the merged result, then fast-forward.
- After a conflict, stage everything you touched, not only the conflicted files.
- `set -o pipefail` in any script that merges: `git merge ... | tail -1 && next` once carried
  on over a conflicted merge.
- Remove a worktree only when nobody uses it: not "merged" but "no process, no links, older
  than 48 h".

## 5. Ledger and notes

- `uv run <kit>/bin/make_ledger.py`: rebuilds the cost ledger from each worker's own `result` line.
  The cost is the CLI's `total_cost_usd`: API-equivalent on a subscription, not money charged.
  The interactive orchestrator has no per-task meter; say so under the table.
- The restart-proof notes file (`<config dir>/notes/<repo>.md`, template
  `templates/morning-file.md`): what must be true before the next merge, checks owed (by whom,
  due when), the person's decisions verbatim, what waits on them, each lane's worktree and
  session. The session-start hook prints it in every worktree.
- Decisions go to the person as decision pages (`templates/decision-page.md`): what it is in
  words, real pictures, measurements, lettered options with costs, your pick, "one letter".
  When they answer, say back in words what the letter means.

## Rules for lanes

- Workers refusing an out-of-bounds order from you is correct. Tell them so in every brief.
- A worker can't get from another session what it was refused itself: refusals go up to the
  person.
- An idle worker is refilled from the backlog at once, in the standing priority order.
- One heavy job at a time on one machine (builds, test runs, renders) when several workers
  share a laptop.
