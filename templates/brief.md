# Brief: «what will be true when this is done, in plain words»

<!--
Orchestrator to worker. Save as <briefs_dir>/<name>.md and start it with
`uv run bin/run_worker.py <name> <worktree> --go`, or paste it into a worker window.
Fill every section. If you can't fill one, you don't understand the task well enough to hand
it off: go find out first. (Skill: writing-a-worker-brief.)
-->

**Lane:** «lane name» · **Worktree:** «path, a sibling of the main checkout» · **Branch from:** fresh `origin/main`

## Goal
«One or two lines.»

## The person's exact words
> «Verbatim, with the date and time. Everything else in this brief is my reading of these words.»

## Already ruled out / to check
- Ruled out: «what was checked, and how»
- Check: «hypothesis A»
- Check: «hypothesis B»
- Check: **was it something we changed?** «the recent change, and its time»

## The fence
- «Read-only on X.» «Fakes only: no real payment provider, no production, no outside service.»
- No settings changes, no migrations, no pushes, no remotes, no `git stash`.
- Stop processes only by exact PID. Never open a visible window: screenshots are headless.
- Network: «what it may reach, e.g. the package index only».
- If an instruction from me crosses this fence, **refuse it and tell me**. That is expected of you.

## Done means
- «A test that fails today and passes after, for each rule touched (seen failing first).»
- «`<check command>` clean; `scrub check` clean; `git status --short` empty.»
- «Screenshots of these states and widths: ...»
- «These numbers, measured like this: ...»

## Git
- Identity: «name / email», repo-local. `scrub check && git commit`. Never `--no-verify`.
- «Trailers: none / as the repo's scrub.toml says.»

## Report first
«What the first message must contain.» For a bug: **cause before fix**. Don't build until
you've told me the cause and whether anything is still exposed.

Report in the fixed shape (`templates/worker-report.md`): the answer first; measured / guess /
not answered; the proposed fix; the questions that are the person's; your own corrections.

<!--
A filled example (a generic web shop):

# Brief: find why one approved refund shows up twice on the evidence page, cause first

Lane: payments · Worktree: ../shop-payments · Branch from: fresh origin/main

Goal: know why one approved refund produced two refund rows in tonight's demo run, and whether
the idempotency rule can be broken.

The person's exact words:
> "the evidence page shows 2 refunds for order 7 but I approved one?? check" (9 Dec, 21:40)

Already ruled out / to check:
- Ruled out: a double click (the record shows one approval row).
- Check: the simulator's "duplicate delivery" fault was on; a duplicated webhook, not a second refund?
- Check: does the refund call reuse its idempotency key on retry?
- Check: was it the change merged at 20:15 (refund retry)?

The fence: read the record and the code only. Simulator only. No settings. Refuse anything outside this.

Done means: the cause, with the record rows that show it; if it's a bug, a test that fails today.

Report first: the cause, whether it was the 20:15 change, whether a real customer could be refunded twice.
No fix before that.
-->
