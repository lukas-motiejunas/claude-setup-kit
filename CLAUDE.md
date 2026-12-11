# setup-kit

A Claude Code setup you can carry to any PC. This file is for the sessions that maintain the kit
itself. (The kit's guards were made to refuse things, so expect your own `git stash` to be refused.)

## What this is
`profile/` is installed into a Claude config dir by `install.py`; `bin/` is the worker kit and the
token wrapper; `templates/` are copied by hand. It must never write into a config dir, a repo or
a token file without the user's explicit `--apply` / `--go` / command.

## Commands
| What | Command |
|---|---|
| all tests (fakes only, never the real `claude`) | `uv run pytest -q` |
| hooks on an old Python | `HOOK_PYTHON=<path to python3.8> uv run pytest tests/test_hooks.py -q` |
| prove the tests can fail | `uv run python tools/falsify.py` (expects "N of N planted bugs caught") |
| validate the skills | `claude plugin validate profile/skills --strict` |
| try the installer safely | `uv run python install.py --config-dir <temp dir>` (add `--apply` in a temp dir only) |
| Linux check | clone into WSL's `/tmp`, run the same `uv run pytest -q` |

## Rules for changes
- **Never install into, or run tests against, the real `~/.claude`.** Every test uses a temp
  dir; `tests/conftest.py` puts fake `claude`/`gh`/`uv` first on PATH for every test.
- Hooks (`profile/hooks/`) are standard library only and Python 3.8-compatible: the hook
  interpreter on a user's PC may be old. `test_hooks_are_python38_compatible_syntax` checks the
  syntax; the `HOOK_PYTHON` run checks the behaviour.
- A guard hook must never crash: in PreToolUse, a non-zero exit other than 2 lets the call
  through (Claude Code's own rule).
- Every new guard rule gets a test that was red before the rule. Add a mutation for it to
  `tools/falsify.py` when it protects something that matters.
- Every settings key added to `profile/settings.json` is verified with the doctor-probe (wrong
  type → `claude doctor` must reject it) and gets a row in `profile/settings.NOTES.md`.
  Never invent a key; `claude doctor` silently accepts unknown keys.
- `install.py` stays dry-run-first, merge-never-clobber, backup-before-write.

## Git and scrub
- Identity is repo-local. No Co-Authored-By trailers. `scrub check && git commit ...` every
  time (the profile's own hook enforces it here too). Never `--no-verify`, never `git stash`,
  never push from a session.
- Don't commit proof logs: they hold local paths and user names. Summarise them in STATUS.md.
- In `.md` files, never write the Claude Code badge line itself: scrub's docs hook deletes any line
  that matches it.

## Corrections (this kit has been wrong before)
- The screenshot helper used to switch to the iframe only under 500 px. A measurement on
  2026-12-11 showed a 1280-px headless Edge window lays out at 1256 px, so every "1280" shot
  was 24 px off. It now always uses the iframe. Check a width claim with a page that prints
  `innerWidth` before trusting it.
