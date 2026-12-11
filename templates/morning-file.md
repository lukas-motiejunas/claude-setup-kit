# «repo» notes · restart-proof

<!--
Lives OUTSIDE the repo: <config dir>/notes/<repo-name>.md (e.g. ~/.claude/notes/shop.md).
The session-start hook prints it at the start of every session, in every worktree of the repo
(the name comes from the repo's shared .git, not the folder). Keep it SHORT: it is read every
time. Delete closed items; history belongs in git and a journal.
Rule: any promise a session makes ("I'll check at 18:00") goes in here, or it dies with the session.
Times: read the clock, write the time zone.
-->

Updated: «YYYY-MM-DD HH:MM, time zone» by «which session»

## Must be true before the next merge to main
- [ ] «e.g. `<check command>` clean on main after the payments merge»

## Checks owed
- [ ] «what» · owed by «lane» · due «when»

## Decisions today (the person's words, verbatim)
- «HH:MM» "«exact words»" → means: «plain reading»

## Waiting on the person
- [ ] «decision page link» · answer with «letter / y-n»

## Lanes
| Lane | Session name | Session id | Worktree | Doing now | Last report |
|---|---|---|---|---|---|
| «recon» | «w-recon» | «uuid from <name>.session» | «../repo-recon» | «...» | «HH:MM» |

## After a restart
1. Reopen each worker in its worktree: `claude -r <session id>` (or `claude -r <name>`). Say nothing to them yet.
2. The orchestrator reads this file.
3. The orchestrator nudges each worker by name with the check it owed and when it was due.
