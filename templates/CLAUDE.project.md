# «Project name»

<!--
Skeleton for a repo's own CLAUDE.md (committed; the whole team's Claude reads it).
Draft the map with /init, then CORRECT it by hand and delete every line you didn't check.
A section stays only if it earns its place. Leave out what Claude can read from the code in
seconds. Open-branch state goes in memory or the notes file, not here. Rules that must hold
every time go in a tool (a hook, a test, a CI check), and this file points at the tool.
-->

«One line of humour is allowed. It keeps the file human.»

## What this is
«What it does, for whom, and the one thing it must never do.»

## The shape is unknown, so build bricks
The final shape of this project is not decided, on purpose. Build swappable bricks behind
small interfaces, each with a fake, so a brick can be swapped, added or dropped without a
rewrite. When a choice only matters for the final product (a threshold, a timeout, a label, a
model id), **pick a sensible default, make it a setting, say so in the commit, and don't ask.**
A wrong default then costs one line in a settings file.

Bricks serve this one flow. A generic engine, a framework or a plugin system is an anti-goal
until two real uses need it.

Permissions are not settings: anything that moves money, deletes, publishes or contacts a
person has a ceiling in code, and a setting may only lower it.

## Commands (exact, copy-pasteable)
| What | Command |
|---|---|
| install | «uv sync» |
| run | «uv run ...» |
| check: one honest line, non-zero on anything but a clean pass | «uv run python tools/check.py» |
| screenshots (headless) | «uv run <config dir>/skills/verify-before-done/shot.py <url> --out shots» |

## Map
| Folder / module | Holds | Contract it keeps |
|---|---|---|
| «src/...» | «...» | «e.g. money is integer cents, never floats» |

## Rules for new code
- «Each module starts with a header: what it promises, what it refuses, which rulebook it follows.»
- «Every outbound call goes through one client that counts and caps it; a test pins the list of call kinds.»
- «Every write test runs against a fake, never the real service.»
- «Secrets come only from the environment. Never print them; show key names only.»

## Git and scrub
This repo uses [scrub](«link or path to scrub»): `scrub.toml` at the root says what is removed
before sharing (AI trailers, personal tool state, hidden characters).
- Before every commit: `scrub check && git commit ...` (the profile's `scrub_before_commit`
  hook refuses a commit without it). Fix findings with `scrub docs --apply` / `scrub git --apply`.
- Hooks once per clone: `scrub hook install`. Never `--no-verify`.
- Before the first push: `scrub check` on the whole history, and the publish check
  (`pre_push_publish_check.py --scan-all`) if this repo has one.
- Identity for this repo: «name» / «email» (repo-local `git config`, not global).

## Rules born from incidents
<!-- Each: the rule, then one line of WHY with a date. A rule without its incident gets argued away. -->
- «Rule.» Why: «what happened, when.»

## Corrections (this file has been wrong before)
<!--
When a claim here turns out false, don't just fix it: keep a line saying what it used to say and
what believing it cost. A file that admits it was wrong teaches Claude to check it.
-->
- «This file used to say X. That was wrong because Y; believing it caused Z (date). Check
  «source» before trusting any similar claim here.»

## Done means
- A test seen failing first, for every rule touched.
- `«check command»` prints a clean one-line summary.
- Anything visible: headless screenshots of every state, looked at.
- `scrub check` clean, and `git status --short` empty: the proof is about the commit.
