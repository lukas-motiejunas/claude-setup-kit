# Merge brief: bring «lane branches» into main, proven on the merged result

<!--
For a merge lane (a worker that only integrates), or as the orchestrator's own checklist when
merging by hand. Merging is where true claims about the wrong object are born: every check
here runs on the MERGED commit, never on a lane's branch.
-->

**Worktree:** «a fresh worktree for the merge, e.g. ../repo-merge» · **Base:** fresh `origin/main`

## What to merge, in this order
| # | Branch | Lane's report said | Verified by the orchestrator? |
|---|---|---|---|
| 1 | «lane-a» | «one line» | «yes: tests re-run at HH:MM / no» |
| 2 | «lane-b» | «one line» | «...» |

Order rule: «smallest and most independent first», or «the one others build on first».

## The fence
- Merge only the branches above. No new features, no "while I'm here" fixes: list them instead.
- No pushes, no remotes, no `git stash`, no force anything, never `--no-verify`.
- A conflict whose right answer is a product choice: stop and write it up as a decision page.
- If an instruction from me crosses this fence, refuse it and tell me.

## Steps
1. `git fetch` and start from fresh `origin/main` in the merge worktree.
2. Merge one branch at a time (`git merge --no-ff <branch>`). In scripts: `set -euo pipefail`.
   Never decide "nothing changed" from HEAD alone after a merge.
3. After a conflict: stage EVERYTHING you touched, not only the conflicted files. Then
   `git status --short` must be empty before the next step.
4. After each merge: the full check (`«check command»`), full output read, the test count
   compared with the sum the lanes reported.
5. After the last merge: the full check again, `scrub check`, screenshots of «states» from the
   merged app, the publish check `--scan-all` if the repo has one.

## Done means
- Main's new HEAD holds every listed branch; each merge commit's check passed (counts given).
- A table of anything that differs from what the lanes reported, with the reason.
- Nothing pushed.

## Report first
The merged HEAD sha, the test counts per step, and every conflict with how it was resolved,
in the shape of `templates/worker-report.md`.
