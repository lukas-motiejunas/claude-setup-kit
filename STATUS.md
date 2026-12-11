# STATUS

Written 2026-12-11, about 06:00 (FLE Standard Time, read from the machine's clock), on the build
PC: Windows 10 Pro, Claude Code **2.1.345**, git 2.45.1, uv 0.13.13, Python 3.13 (kit) and 3.8
(the `python` on PATH, used for the hooks). Also WSL Ubuntu 24.04: Claude Code **2.1.332**,
Python 3.12.3, uv 0.13.9, git 2.43.0.

Network during the build: PyPI (for pytest and Pillow), plus Anthropic for the paid `claude -p`
runs below and for `claude doctor`'s own connectivity check. The web docs were **not** read.
Every claim below is checked against the CLI itself or marked unverified.

## Proven (measured, with what was run)

### Tests
| What | Where | Result |
|---|---|---|
| `uv run pytest -q` | Windows | **166 passed** (hooks 123, install 21, worker kit 11, token wrapper 11) |
| same, hooks run by Python 3.8.10 (`HOOK_PYTHON=...Python38\python.exe`) | Windows | **123 passed** |
| `uv run python tools/falsify.py` | Windows | control: the unmutated copy passes; **21 of 21 planted bugs caught** |
| `uv run pytest -q` in a fresh clone in WSL `/tmp` | Linux | **166 passed** at commit 3be918e (and 165 at 78271ba) |
| `tools/falsify.py` | Linux | **21 of 21** caught (at 3be918e) |

Tests never call the real CLI: a fixture puts fake `claude`, `gh` and `uv` first on PATH.

Every guard fix after the first commit came with tests that were **red on the commit before**,
checked by running the new tests against the old hooks (`git archive <old> profile/hooks`):
21 red on a88d772, 11 red on d0c3225, 1 red on 77d49c7. One test added in ef56dc6 was NOT red
before (the outer scan already caught it); its commit message says so.

### Settings keys: the doctor-probe
Method: put a key in a sandbox config dir with a deliberately wrong type, run `claude doctor`
with `CLAUDE_CONFIG_DIR` pointing there, and read its "Invalid settings" section. A key the CLI
knows is rejected with its real type or enum. (`claude doctor` silently accepts an unknown key,
so "no complaint" proves nothing.)

Rejected as expected, so they are real keys: `permissions.defaultMode` (enum: acceptEdits,
auto, bypassPermissions, default, dontAsk, plan), `permissions.allow/ask/deny/additionalDirectories`,
`permissions.disableBypassPermissionsMode` ("disable"), `hooks` (event names and hook types
listed by the CLI), `statusLine.type` ("command" only), `statusLine.command`,
`statusLine.padding`, `attribution` (false/true or `{commit, pr}` strings), `includeCoAuthoredBy`,
`cleanupPeriodDays` (≥ 1; the CLI's own hint suggests 3650), `env`, `enabledPlugins`,
`extraKnownMarketplaces`, `model`, `outputStyle`, `language`, `plansDirectory`,
`autoMemoryEnabled`, `autoMemoryDirectory`, `autoCompactEnabled`, `showTurnDuration`,
`alwaysThinkingEnabled`, `includeGitInstructions`, `respectGitignore`, `disableAllHooks`,
`defaultShell` (bash/powershell), `tui` (default/fullscreen), `crossSessionInbound`
(accept/hold/refuse), `autoUpdatesChannel` (latest/stable/rc), `claudeMdExcludes`,
`skipDangerousModePermissionPrompt`, `agentPushNotifEnabled`, and more in the notes.

Not type-checked by doctor (a wrong value passed silently): `modelSettings.*`,
`effortLevel`, `statusLine.refreshInterval`, top-level `autoCompactWindow`. The CLI's own help
text describes `modelSettings.<model>.autoCompactWindow` ("at least 100000, or auto"), so it is
real, but its effect is not proven here.

### `CLAUDE_CONFIG_DIR`
- The CLI's own text: "the Claude Code config directory ($CLAUDE_CONFIG_DIR or ~/.claude)".
- `claude auth status` with it set prints `"configDirectory": "<the sandbox>"`.
- Real run 1 below: the hooks installed in the sandbox fired.

### Install into a sandbox (never the real config dir)
`python install.py --config-dir %TEMP%\sk-proof\cfg`: the dry run wrote nothing (the dir did not
exist afterwards). With `--apply`: 15 files (8 hooks, 5 skill files, CLAUDE.md, settings.json)
plus `notes/`, and then `doctor: claude doctor reports no invalid settings`. The same in WSL
(`/usr/bin/python3` as the hook Python, doctor clean on 2.1.332).

### Real Claude Code runs
| # | Run | Proves | Cost (the CLI's `total_cost_usd`, API-equivalent) |
|---|---|---|---|
| 1 | `CLAUDE_CONFIG_DIR=<sandbox> claude -p --include-hook-events` in a temp repo with a notes file (Windows) | The installed SessionStart hook fires from the sandbox and prints the clock, the notes file found by repo name, "2 open items". The run then stops: "Not logged in" (a fresh config dir has no sign-in) | **$0** |
| 2 | `claude -p --model haiku --settings <sandbox>/settings.json --setting-sources project,local --no-session-persistence`, asked to make 4 tool calls | **git_guard** refused `git push origin main -f`; **no_kill_by_name** refused `taskkill /IM zz-no-such-process.exe`; **scrub_before_commit** refused `git commit --allow-empty -m test` in a repo with scrub.toml. The hook events show `permissionDecision: deny` with each reason, and the model quoted the reasons back. The commands were chosen to dodge the `permissions.deny` prefixes, so the refusals came from the hooks. | **$0.0037** (4 turns, 12 s) |
| 3 | `uv run bin/run_worker.py proof-lane <temp repo> --go` with the real `claude` (haiku, cap $0.05, persistence off) | The brief goes in on stdin and the session id and name are passed; `watch_worker --once`, `last_result` (exit 0) and `make_ledger` read the real log | **$0.0022** (1 turn) |
| 4 | Run 1 again in WSL (Linux, Claude Code 2.1.332) | The SessionStart hook fires from a sandbox config dir on Linux | **$0** |

**Total measured: $0.0058.** Not in this total: this build session itself (an interactive
`claude -p` worker; its own result line will hold its cost).

**The question gate was NOT proven live.** In `-p` mode the `AskUserQuestion` tool is not
loaded, even with `--tools "AskUserQuestion,Bash"` (the init line listed only Bash, and the
model said the tool was missing). It is proven by unit tests only. README step 10 has the
interactive check.

### Screenshots (headless Edge, Windows; the pictures are in `docs/proof/`)
A page that prints `innerWidth` (`docs/proof/width-test-page.html`):
- a direct 390-px window → `innerWidth=492`, wide layout (the known clamp);
- a direct 1280-px window → `innerWidth=1256` (**new finding**: 24 px narrower than asked);
- `shot.py` (iframe harness) at 390 → `innerWidth=390`, narrow layout; at 1280 → `innerWidth=1280`.
All four were looked at. `shot.py` now always uses the iframe.

### Skills
`claude plugin validate profile/skills --strict` passes. A copy with one skill's description
removed fails it ("No description in frontmatter"), so the check can fail.

### Security review
The security-guidance plugin reviewed the hook code four times during the build. Gaps a
hurried human or model could plausibly type were fixed with red-first tests; attacker-grade
routes were declined on purpose (see `profile/settings.NOTES.md`, "What the guard hooks are,
and are not").

## Footprint of the proof runs on the real config dir
Runs 2 and 3 needed a sign-in, so they used the default config dir for **authentication only**:
settings came from the sandbox (`--settings`), the owner's user settings were excluded
(`--setting-sources project,local`, so none of their hooks or plugins ran), and session
persistence was off. Afterwards the real `settings.json` and `CLAUDE.md` were unchanged (file
times checked). The CLI's own housekeeping touched `~/.claude.json` and its automatic backup
under `~/.claude/backups/`, and probably a `~/.claude/sessions/<pid>.json`. Other sessions were
writing to the same folder at the same time, so this attribution is approximate. Run 1 and
`claude doctor` were pointed at the sandbox only.

## Unverified (and why)
- **Status line rendering** and its input field names (`model.display_name`,
  `context_window.used_percentage`, `context_window.current_usage`, `cost.total_cost_usd`,
  `workspace.current_dir`): from the docs as recalled. Each name was found as a string in the
  2.1.345 binary, but a status line only renders in an interactive terminal, which this run
  could not open. The script prints `?` for a missing field instead of failing.
- **Plugin ids and installs**: no network to GitHub. Ids come from the author's laptop settings
  and the course. `install.py --plugins` was tested only against the fake `claude`.
- **MCP add commands** for Chrome DevTools, Playwright and Microsoft Learn: package names and
  flags as recalled; marked in `mcp.md`.
- **Claude Code install commands** (`install.ps1`, `install.sh` URLs): not found in the binary,
  not fetched.
- **`attribution: {"commit": "", "pr": ""}` means "no trailer"**: the shape is doctor-verified;
  the empty-string meaning is from the docs as recalled. scrub strips the trailer anyway.
- **`permissions.deny` behaviour** live: the rules validate, but the proof run deliberately
  avoided their prefixes so the hooks would be what refused.
- **The PowerShell tool**: the guards handle `tool_name: "PowerShell"` with the command in
  `tool_input.command` (unit-tested), but no live run used the PowerShell tool.
- **The token wrapper against real GitHub**: only a fake `gh`. The credential-helper
  protocol is exercised for real through git's `!` helper string in a test.
- **`--install-scrub` with the real uv**: fake uv only (scrub was already installed on this PC).
- **The `claude doctor` parsing** in `install.py` looks for the "Invalid settings" heading
  of 2.1.345/2.1.332 output; a future wording change would make it report "no invalid settings"
  wrongly. Noted here as a known weak point.
- **The `modelSettings` 1M compaction window**: real key (CLI text), effect not measured.

## Not built (on purpose, parked here)
- A `Stop` hook for plain-text questions: the course says build it only when the gate's gap is
  actually hit twice.
- A per-project `check` and `safe-data` tool: project-specific; `templates/CLAUDE.project.md`
  points at where they go.
- A heavy-job queue and deploy loop: not a one-person problem yet.
- A real PowerShell tokenizer for the guards (see the known limits).

## ASSUMED (decided without asking, as the brief allowed)
1. Proof runs 2 and 3 authenticate through the default config dir, with settings only from the
   sandbox, user settings excluded and persistence off, because a fresh `CLAUDE_CONFIG_DIR` has
   no sign-in and copying the owner's credential file was not acceptable.
2. Hook commands use an absolute, quoted Python path chosen by `install.py` (the base
   interpreter when run from a venv), not `python` / `python3`.
3. `permissions.defaultMode` is `default`, not the author's `auto`.
4. Kept the author's `modelSettings.*.autoCompactWindow = 1000000` for the four current model
   ids, documented with the CLI's own warning about token use.
5. `attribution` empty in the profile (no AI trailers added); the per-repo choice lives in
   scrub.toml (option A strips, B keeps).
6. An existing CLAUDE.md is never replaced by default; the kit's copy goes beside it.
7. The worker kit's default permission is `--permission-mode acceptEdits`, not
   `--dangerously-skip-permissions`; `kit.toml` says how to opt in.
8. `git reset --hard` and `git clean` are in `ask`, not `deny`.
9. The README links to the course at `../learning/` (the original folder layout).
10. Declined the attacker-grade suggestions of the third security review round.
11. `shot.py` needs Pillow (fetched by `uv run` from PyPI) for cropping.
12. Briefs and logs default to `~/worker-kit/`, outside every repo.
