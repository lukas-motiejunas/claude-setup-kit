---
name: verify-before-done
description: Use before saying anything is done, fixed, passing or ready - before a commit, a report, a merge or a PR. Runs the proof - a test seen failing first, the project's checks with full output, scrub check and the publish check, and screenshots of every visible state from a headless browser (with the trick for widths under 500 px) - and labels each result as measured, fake or not checked.
---

# Verify before done

"Done" is a claim about **the commit**, proven by checks that **could have failed**. Every
claim in the final report carries one label: MEASURED (I ran it; here is what it printed),
FAKE (my throwaway setup, not the person's real one), or NOT CHECKED (and why).

## 1. Tests that can fail

- [ ] For each rule you touched, a test that fails without the change. Prove it: revert the
      fix (or break the guard), run, watch it go red, restore, run, green. A test that passes
      both ways proves nothing (a batch of 14 "fixes" once had exactly one such test).
- [ ] Run the project's own check command (see its CLAUDE.md), not a hand-made filter.
- [ ] Read the **whole** summary: errors, "failed to run", collected counts. A test file that
      fails to import reports no failing tests, and a filtered line still says "13 passed".
- [ ] The test count went up by the number of tests you added.
- [ ] Type check / lint really ran. A green build is not a type check (one stripped types and
      hid 158 errors).
- [ ] Shell scripts that test or ship: `set -euo pipefail`. A pipe's exit code is the last
      command's.

## 2. The commit, not the folder

- [ ] `git status --short` is empty: everything the proof covered is committed.
- [ ] After a merge conflict, everything you touched is staged, not only the conflicted files.
- [ ] In a repo with `scrub.toml`: `scrub check && git commit ...` (the `scrub_before_commit`
      hook enforces the order). Findings get fixed (`scrub docs --apply`, `scrub git --apply`),
      never bypassed. No `--no-verify`.
- [ ] Before a push of a repo that has the publish check installed: it says `clean`, and NOT
      `skipped` (skipped means no deny list on this machine: say so in the report).
- [ ] Claims about what runs in production are read from fresh `origin/main`, and you say which
      commit.

## 3. Pictures of anything visible

Screenshots come from a **headless** browser, never a window on the person's screen. Use the
helper beside this file:

    uv run <config dir>/skills/verify-before-done/shot.py <url> --out <dir> --sizes 1280x900 390x844

- **Exact widths need the iframe.** Headless Edge (and Chrome) will not lay a page out
  narrower than about 492 px: `--window-size=390,844` silently gives a 492-px layout cropped
  to 390. And even a 1280-px window laid the page out at **1256** px. Both were measured on
  2026-12-11 (`innerWidth` printed on the page; pictures in the kit's `docs/proof/`). So
  `shot.py` always loads the page inside an `<iframe>` of the exact size on a bigger window,
  then crops. Media queries inside the iframe see the iframe's width, so the layout is the
  real one. `--no-frame` shoots directly, if you ever need to.
- Edge can return before the PNG is written, or skip a shot: `shot.py` waits for the file and
  retries with a fresh profile folder. A page that fetches data needs a longer
  `--budget-ms` (15000 painted a page with chained fetches; 90000 was once needed for a
  slow iframe).
- [ ] Every state: settings on and off, empty, one item, 99+ items, long names, errors, light
      and dark (`--dark`).
- [ ] **Look at each picture** (open the PNG). Say which you looked at and which you didn't.
- [ ] Measure sideways overflow with a script (child edges against the container), don't
      eyeball it. "Fits in the box" isn't "fits": check the spacing against the neighbours.
- [ ] Click every control for real (Playwright, headless): check at once, again a few seconds
      later, after a reload, in a fresh browser. Pictures of a menu are not proof that the
      switch works.

## 4. The report

First line: the result (done / not done / blocked by X). Then MEASURED, FAKE, NOT CHECKED,
then your own corrections: anything you said earlier that turned out wrong, and where you said
it. "Fixed" is the requester's word: they confirm it on their own data, not you.
