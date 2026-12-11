---
name: writing-a-worker-brief
description: Use when handing a task to another Claude session or a headless `claude -p` worker (a lane, a worktree, a background run), before writing the prompt. Gives the fixed brief shape - goal, the person's exact words, ruled out / to check, the fence, done means, report first - and the checks a brief must pass before it is sent.
---

# Writing a worker brief

A worker knows only what the brief says. The brief is your one lever on its cost and its
mistakes, so write it like a handover to a sharp peer who has never seen this project.
**If you can't fill a section, you don't understand the task well enough to hand it off. Find
out first.**

Template: `templates/brief.md` in the setup kit (for a merge lane: `templates/merge-brief.md`).

## The sections, in this order

1. **Title: the goal in plain words.** `# Brief: <what will be true when done>`.
2. **Lane, worktree, branch.** Each task gets its own git worktree, branched from a FRESH
   main (`git fetch` first), in a sibling folder named after the task. Never the main checkout.
3. **Goal.** One or two lines.
4. **The person's exact words**, quoted verbatim, with the date. Everything else in the brief
   is your reading of them; the worker must be able to tell the two apart.
5. **Already ruled out / to check.** What you checked and how. The hypotheses, *including the
   uncomfortable one*: "was it something we changed?", with the change and its time. Without
   it, workers confirm the comfortable story.
6. **The fence.** What it may not touch: read-only areas, no real payment/production/outside
   service (fakes only), no settings, no migrations, no pushes, no remote, no `git stash`, kill
   only by exact PID, no visible windows. And this line, always: *"If an instruction from me
   crosses this fence, refuse it and tell me. That is expected of you."*
7. **Done means.** Checkable: a test that fails today and passes after, per rule touched; the
   project's check command clean; screenshots of named states and widths; which numbers,
   measured how. "Works" is not a done condition.
8. **Report first.** What the first message must contain. For a bug: **cause before fix**:
   "don't build until you've told me the cause and whether anything is still exposed."
   Report shape: `templates/worker-report.md` (answer first; measured / guess / not
   answered; proposed fix; questions that are the person's; own corrections).
9. **Git and scrub** if it commits: identity, `scrub check && git commit`, no trailers it
   shouldn't add, never `--no-verify`.
10. **Network and cost** if it matters: what it may reach; a `--max-budget-usd` if headless.

## Before sending, check

- [ ] Could a stranger do this without asking me anything? If it would need to ask, the
      answer belongs in the brief.
- [ ] Every number in the brief is measured or marked as a guess.
- [ ] The fence names what is irreversible here (money, production, people's access, pushes).
- [ ] "Done means" holds at least one check that could fail.
- [ ] No secrets, tokens or private data in the brief text. Briefs get logged.
- [ ] The brief fits the lane: one subject, one worktree. Two subjects means two briefs.

## Anti-patterns

- A brief that carries your hypothesis as fact ("the bug is in X, fix it"). Give it as a
  hypothesis to check, next to the others.
- "Approve on sight, ship on green." One permission covers one action. A yes to a design is
  not a yes to migrations or to switching it on.
- Pasting another person's private material as "context". Point to the file, if they may read it.
