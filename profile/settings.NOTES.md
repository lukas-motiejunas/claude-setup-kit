# settings.json, key by key

`profile/settings.json` is a template. `install.py` replaces `{{PYTHON}}` and `{{CONFIG_DIR}}`,
then **merges** it into the target `settings.json` (your values win; see the README).

**How each key was verified** (Claude Code 2.1.345, Windows 10, 2026-12-11):

- **doctor-probe**: the key was put in a sandbox config dir with a deliberately wrong type, and
  `claude doctor` rejected it with the expected type or enum. So the key is in the CLI's schema.
  (`claude doctor` silently accepts unknown keys, so "no complaint" proves nothing. Only a
  rejected wrong value proves a key exists.) The probe script is described in STATUS.md.
- **cli-text**: the CLI's own help or description text, read from `claude --help` or the binary.
- **run**: seen working in a real `claude -p` run (STATUS.md has the run).
- **(unverified)**: none of the above.

| Key | Value here | What it does | Verified |
|---|---|---|---|
| `permissions.defaultMode` | `"default"` | Asks before anything not allowed. Valid values: `default`, `acceptEdits`, `plan`, `auto`, `dontAsk`, `bypassPermissions`. Start in `default`; the author's `auto` only works because of the fences around it (written rules, refusing scripts, read-only access). | doctor-probe (the enum came from the CLI's error) |
| `permissions.allow` | read-only git, `scrub check` | Commands that never prompt. Grow this one approved command at a time. Put long commands in a script, so one short rule covers them. | doctor-probe |
| `permissions.ask` | `git reset --hard`, `git clean` | Always ask, even in a looser mode. | doctor-probe |
| `permissions.deny` | stash, force push, `--no-verify`, `.env`, `~/.ssh` | Refused outright. These are prefix rules: `git push origin main -f` slips past them, so `hooks/git_guard.py` covers the rest. | doctor-probe; real runs show `git_guard` refusing |
| `hooks.SessionStart` | `session_start_reminder.py` | Clock, API-key warning, the restart-proof notes file. | run |
| `hooks.PreToolUse` `AskUserQuestion` | `question_gate.py` | Refuses a question that doesn't say "Searched:". | run |
| `hooks.PreToolUse` `Bash\|PowerShell` | `no_kill_by_name.py`, `git_guard.py`, `scrub_before_commit.py` | Kill only by PID; no stash, force push or hook skipping; `scrub check &&` before a commit in scrub repos. | run (`git_guard` and `no_kill_by_name`); unit tests for all three |
| `statusLine` | `statusline.py` | One line: model, context %, cost, folder and branch. Type `command` is the only valid type. `padding` is a number. | doctor-probe for the keys; the **rendering** is (unverified): it only shows in an interactive terminal |
| `attribution` | `{"commit": "", "pr": ""}` | Empty strings: Claude Code adds no Co-Authored-By trailer to commits and no badge to PRs. scrub removes them anyway if they appear (two layers). The older boolean `includeCoAuthoredBy` also still validates; don't set both. | doctor-probe for the shape; "empty string means no line" is from the docs as recalled (unverified here) |
| `cleanupPeriodDays` | `3650` | Keep transcripts ten years (the default is 30 days, per the CLI's own text). Old sessions are the raw record. `0` is rejected. | doctor-probe; the CLI's error text suggests 3650 itself |
| `autoMemoryEnabled` | `true` | Auto memory on: Claude keeps `projects/<project>/memory/` with a `MEMORY.md` index. Set explicitly so a fresh or work PC doesn't depend on a default. | doctor-probe |
| `showTurnDuration` | `true` | Shows how long each turn took. Agent-minutes are the real unit for estimates. | doctor-probe |
| `modelSettings.<model>.autoCompactWindow` | `1000000` for the four current models | Compact only when the context nears 1M tokens, so long sessions keep their context. This is the author's laptop setting. The CLI's own description: tokens "(at least 100000), or "auto" for the window tuned for the model", and it warns "Overriding auto may result in high token usage, especially when resuming long sessions". **Delete this block to get Claude Code's tuned default.** | cli-text. doctor does not type-check it (a wrong value passed silently) |

## Not set, on purpose

| Key | Why not |
|---|---|
| `env` | Nothing goes in here. **Never put `ANTHROPIC_API_KEY` in `env`** (or in your shell profile) on a machine that uses a Claude subscription: Claude Code may then bill the API key instead (the CLI says "Unused API key" and has a "stay on API billing" note; `claude doctor` and `/status` show which credential is in use). `install.py` warns when it finds the key in your environment or in an existing `env` block, and the session-start hook warns in every session. |
| `enabledPlugins` | Set by `claude plugin install`, not by hand. See `plugins.md`. |
| `skipDangerousModePermissionPrompt`, `defaultMode: auto` | The author's laptop has both. Not for day one. |
| `crossSessionInbound` | Valid values `accept` / `hold` / `refuse` (doctor-probe). The default is fine. An invalid value makes Claude Code **hold** every cross-session message for approval (the CLI's own error text). |
| `autoUpdatesChannel` | Valid: `latest`, `stable`, `rc` (doctor-probe). A work PC may want `stable`: ask IT. |
| `tui`, `voice`, `agentPushNotifEnabled` | Taste. `tui` valid values: `default`, `fullscreen`. |
| `apiKeyHelper` | Only for API-key setups. |

## Hook events this CLI knows

From `claude doctor`'s own error for an unknown event (2.1.345): PreToolUse, PostToolUse,
PostToolUseFailure, PostToolBatch, Notification, UserPromptSubmit, UserPromptExpansion,
SessionStart, SessionEnd, Stop, StopFailure, Interrupt, SubagentStart, SubagentStop, PreCompact,
PostCompact, PreModelSwitch, PostModelSwitch, PermissionRequest, PermissionDenied, Setup,
TeammateIdle, TaskCreated. Hook types: command, prompt, agent, http, mcp_tool.

The CLI's own text for PreToolUse: "Exit code 0 - stdout/stderr not shown | Exit code 2 - show
stderr to model and block tool call | Other exit codes - show stderr to user only but continue
with tool call". **A crashing guard lets the call through**, so the guards here never crash
on odd input. They return 0 and let it through, by design.

## The `{{PYTHON}}` in every command

`install.py` writes the absolute path of a Python it has checked, quoted, with forward slashes.
It does not write `python` or `python3`, because the name means different things on different PCs. On
the PC this kit was built on, `python` was 3.8 and `python3` may be the Microsoft Store stub.
The hooks need Python 3.8 or newer and only the standard library. To change it, re-run
`install.py --hook-python <path> --apply`.

## What the guard hooks are, and are not

`git_guard`, `no_kill_by_name` and `scrub_before_commit` read the command line, including
chains (`&&`, `;`, pipes), nested shells (`bash -lc "..."`, `pwsh -Command "..."`, `cmd /c`,
`eval`), git's abbreviated options and its config-injection routes. Two automated security
reviews were run on 2026-12-11; every gap they found that a hurried human or model could
plausibly type got a fix and a test that was red before the fix.

A third review round (same day) proposed attacker-grade routes: git config keys that run
programs (`core.pager`, `core.sshCommand`, `diff.external`, `filter.*`), `GIT_CONFIG_GLOBAL` /
`HOME` overrides, pager environment variables. **Declined on purpose** (ASSUMED): chasing
those makes the hooks unreadable (vow 8) and still cannot close the script-file route. The two
cheap parser fixes from that round (`bash -c -x 'script'`, `eval` joining its words) were taken.

They stop **mistakes**: a habit, a copied command, a model on autopilot. They do **not** stop a
determined attacker: anything that can write a script file and run it gets past any
command-line reader. The other fences matter as much: the permission mode, worktrees, the
written fence in each brief, and which keys and accounts a session can reach at all.
