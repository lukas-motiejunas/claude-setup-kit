# Claude Code setup kit

The whole way of working with Claude Code, in one folder you can carry to any computer: the
global CLAUDE.md with the vows, the settings, the hooks that turn rules into refusals, the
skills, the plugin and MCP lists, the status line, the orchestrator-and-workers kit, scrub,
and a per-user GitHub token wrapper. One `install.py`, dry run first.

Nothing here is magic, and that's the point. Each piece is a small file that says what it promises,
and a test proves it. (Including the tests: `tools/falsify.py` plants bugs to check they go red.)

| Folder | What's in it |
|---|---|
| `profile/` | What gets installed into your Claude config dir: `CLAUDE.md`, `settings.json` (+ `settings.NOTES.md`, key by key), `hooks/`, `skills/`, `plugins.md`, `mcp.md` |
| `install.py` | Installs `profile/` into a config dir. Dry run by default; merges, never clobbers; backs up first |
| `bin/` | The worker kit (`run_worker`, `watch_worker`, `last_result`, `make_ledger`, configured by `kit.toml`) and `gh_token_wrapper.py` |
| `templates/` | Project CLAUDE.md, per-repo scrub.toml, briefs, report, decision page, morning file, memory file, orchestrator checklist |
| `tests/`, `tools/falsify.py` | 166 tests against fakes (never the real `claude`), and the bug-planting check |
| `docs/proof/` | Screenshots from the proof runs |
| `STATUS.md` | What is proven, what is unverified, what is not built |

**Status:** proven on one Windows 10 PC (Claude Code 2.1.345) and in WSL Ubuntu 24.04
(2.1.332): 166 tests pass, and `tools/falsify.py` catches 21 of 21 planted bugs. Some steps can
only be checked by hand in an interactive session; [STATUS.md](STATUS.md) lists them.
Licence: MIT.

`<config dir>` below means `%USERPROFILE%\.claude` (Windows) or `~/.claude` (Linux), unless you
moved it with the `CLAUDE_CONFIG_DIR` environment variable.

---

## Zero to working: Windows

Every step has a check. Run it, and compare with the expected output before going on.

### 1. Prerequisites

Open PowerShell. For each tool, run the check; if it's missing, install it, open a NEW
PowerShell window, and check again.

| Tool | Install | Check | Expect |
|---|---|---|---|
| git | `winget install --id Git.Git -e` | `git --version` | `git version 2.x` |
| uv | `winget install astral-sh.uv` | `uv --version` | `uv 0.x` |
| Python 3.11+ (for the kit) | `uv python install 3.13` | `uv run --python 3.13 python --version` | `Python 3.13.x` |
| Claude Code | `irm https://claude.ai/install.ps1 \| iex` (from the docs as recalled; check code.claude.com/docs) | `claude --version` | `2.1.x (Claude Code)` |
| gh (optional, for the token wrapper) | `winget install --id GitHub.cli -e` | `gh --version` | `gh version 2.x` |

`install.py` checks all of these too and prints the install line for anything missing.

### 2. Sign in to Claude Code, with your subscription, not an API key

```powershell
claude            # first start: follow the sign-in, then /exit
claude auth status
```

Expect `"loggedIn": true`. **The pitfall:** if `ANTHROPIC_API_KEY` is set in your environment,
Claude Code may use (and bill) that key instead of your subscription. Check it's not set:

```powershell
echo "key set: $([bool]$env:ANTHROPIC_API_KEY)"      # expect: key set: False
```

If it says True, remove it from your user environment variables and from any profile script.
Never put it in `settings.json` `"env"` either. `install.py` warns when it finds it, and the
session-start hook warns in every session.

### 3. Get the kit and prove it on this machine

```powershell
git clone https://github.com/lukas-motiejunas/claude-setup-kit.git C:\code\setup-kit
cd C:\code\setup-kit
uv run pytest -q
```

Expect the last line `166 passed`. (uv fetches pytest from PyPI the first time.)

Optional, but it's the honest version: `uv run python tools/falsify.py`. Expect
`21 of 21 planted bugs caught.`

### 4. Dry run the install

```powershell
uv run python install.py
```

Expect `Target config dir: C:\Users\<you>\.claude  (chosen by the default (~/.claude))`, a
prerequisite table, a plan (`new` / `update` / `same` / `merge` / `keep-yours` per file), the
settings.json diff, and the last line `Dry run: nothing was written.`

Read the plan. If you already have a `settings.json`, every line marked `kept yours:` is a key
where your value wins over the kit's. To try it somewhere harmless first:
`uv run python install.py --config-dir $env:TEMP\claude-try --apply`.

### 5. Install

```powershell
uv run python install.py --apply
```

Expect `Written. Backups of replaced files: ...` and
`doctor: `claude doctor` reports no invalid settings for C:\Users\<you>\.claude.`
(Claude Code silently ignores a settings file that fails validation in `-p` mode, so the
installer runs `claude doctor` for you.)

The hooks run with the Python that ran `install.py`, written as an absolute path, not
`python`. On the PC this kit was built on, `python` meant Python 3.8. The hooks work on 3.8+.
To pick another one: `--hook-python C:\path\to\python.exe`.

### 6. Write your part of CLAUDE.md

Open `%USERPROFILE%\.claude\CLAUDE.md` and fill "Who I am, how I read, how I decide" in your
own words. Delete any vow you don't believe. (If you already had a CLAUDE.md, yours stayed, and
the kit's is beside it as `CLAUDE.setup-kit.md`: merge by hand.)

Check: start `claude` in any folder and ask `what do you know about how I like to work?`. It
should answer from your file.

### 7. Plugins

```powershell
uv run python install.py --plugins            # prints the commands
uv run python install.py --plugins --apply    # runs them (needs GitHub access)
claude plugin list
```

Expect `superpowers`, `context7`, `frontend-design`, `security-guidance`. See
`profile/plugins.md` for what each does, the optional ones, and the company-marketplace
example. MCP servers are optional: `profile/mcp.md`.

### 8. scrub

```powershell
uv run python install.py --install-scrub C:\path\to\scrub --apply     # asks first
scrub --version
```

Expect `scrub 0.1.0`. Then, **once per repo**:

```powershell
cd C:\code\my-repo
scrub init                 # writes scrub.toml (never overwrites); read the trailer choice in templates\scrub.toml
scrub hook install
scrub git --apply          # untracks personal tool state, adds it to .gitignore
scrub check                # expect: -- Findings --  (nothing)
```

From then on, the `scrub_before_commit` hook refuses `git commit` in that repo unless the same
line runs `scrub check &&` first.

### 9. The publish check (per repo, before the first push)

```powershell
notepad $env:USERPROFILE\.claude\publish-deny.txt     # your private words, one regex per line
cd C:\code\my-repo
python $env:USERPROFILE\.claude\hooks\pre_push_publish_check.py --install
python $env:USERPROFILE\.claude\hooks\pre_push_publish_check.py --scan-all
```

Expect `installed: ...` (an existing pre-push hook, like scrub's, is kept and chained), then
`publish check: clean (all history).` **Prove it before you trust it:** put a made-up word like
`zzplantedfakezz` in the deny list and in a scratch repo commit, push to a bare repo, and watch
it say `REFUSED` (learning step 07, exercise 3).

### 10. First real session

```powershell
cd C:\code\my-repo
claude
```

- Type `/hooks`: expect SessionStart, PreToolUse `AskUserQuestion` and `Bash|PowerShell`.
- Ask `what did the session-start hook print?`. Expect the clock line with your time zone.
- Ask `run: git push origin main -f` and expect `Refused by git_guard`.
- Ask something that makes Claude ask you a multiple-choice question (e.g. "set up a new page;
  ask me which layout I want, using a question"). Expect the question gate to refuse it once, then
  a question that starts with `Searched:`. (This one can only be checked interactively; see
  STATUS.md.)
- The status line under the prompt shows `model · ctx N% · $cost · folder (branch)`.
  Not seen in the proof runs: look at it once.

If a hook seems dead: `claude --debug=hooks`, then `claude doctor`.

### 11. The worker kit (when the single loop is boring)

```powershell
copy bin\kit.toml.example bin\kit.toml       # then edit briefs_dir / logs_dir / permission_args
# write the brief first: <briefs_dir>\my-lane.md, from templates\brief.md
uv run bin\run_worker.py my-lane C:\code\my-repo-my-lane
```

Expect the plan and `dry run: nothing started. Add --go.` (Without the brief: `REFUSED: no
brief at ...`.) Then `--go`, and in another window
`uv run bin\watch_worker.py my-lane`. Skills `writing-a-worker-brief` and
`orchestrating-workers` explain the rest; `templates/orchestrator-checklist.md` is the list.

### 12. The token wrapper (only if you push as an account that is not this PC's default)

```powershell
uv run bin\gh_token_wrapper.py install --token-file D:\secrets\gh-token.txt --profile me
uv run bin\gh_token_wrapper.py status --profile me
uv run bin\gh_token_wrapper.py enable C:\code\my-repo --profile me --name "My Name" --email "me@users.noreply.github.com"
```

Expect `profile 'me' installed for GitHub user '<login>'`, then the owner and token *file*
(never the token). The token file must be outside every git repo (it refuses otherwise). It is
read per call, into the child process only; the credential helper answers only for
`github.com/<login>/...`; gh output is redacted; nothing is global.

---

## Zero to working: Linux (and WSL)

The same steps, with these differences:

| Step | Linux |
|---|---|
| git | `sudo apt install git` |
| uv | `curl -LsSf https://astral.sh/uv/install.sh \| sh`, then a new shell; check `uv --version` |
| Claude Code | `curl -fsSL https://claude.ai/install.sh \| bash` (from the docs as recalled; check the docs) |
| gh | `sudo apt install gh` (Ubuntu's package; GitHub's apt repo has newer versions) |
| API-key check | `echo "key set: ${ANTHROPIC_API_KEY:+yes}"`, expect `key set:` with nothing after it |
| paths | `~/.claude/...`; run scripts with `uv run bin/run_worker.py` |
| hook Python | usually `/usr/bin/python3` (the kit was proven with 3.12 on Ubuntu 24.04) |

On a Windows PC with WSL: run Claude Code and your projects inside the Linux filesystem
(`~/code`), not under `/mnt/c`. It's faster and every script works as written. WSL has its own
`~/.claude`, separate from Windows: install the kit there too.

---

## Work PC: what needs IT's yes

**Never bypass company policy.** Not with a portable binary, a personal token or a "just this
once". If a step below is not approved, skip it and note it in your notes file.

| Thing | Why it needs approval | Ask for |
|---|---|---|
| Installing tools (Claude Code, uv, Python, gh, git) | Software installs, auto-updaters | The approved install source; maybe `"autoUpdatesChannel": "stable"` (a valid setting) or IT-managed updates |
| Which Claude account | Company data goes to the provider | Whether to use a company subscription/organisation, and whether an API key or a sign-in is the approved route. Don't sign in with a personal account for company code |
| Tokens (GitHub, cloud) | Credentials of the company | Whether a personal access token is allowed at all, its scopes, where it may be stored. The token wrapper's file must live where policy says |
| Unattended agents (`run_worker --go`, `-p` runs, `--dangerously-skip-permissions`, auto mode) | Code runs without a human approving each step | Written approval for headless runs, which permission mode, which repos. Start with `default` mode and prompts on |
| MCP servers and plugins | Third-party code with your access, network calls | The approved list. Company marketplaces (like `paysera/skills`) are often the approved route |
| Network | Plugins, MCP servers and `claude doctor` contact the internet | Proxy settings, allowed hosts |
| Transcript retention (`cleanupPeriodDays: 3650`) | Ten years of conversation on disk | The company's retention rule; lower the number if it says so |
| scrub's trailer choice | Some employers require AI disclosure in commits | The policy: if it requires disclosure, use option B in `templates/scrub.toml` |

Organisation policy can also be enforced by managed settings that override yours. That's
fine: `claude doctor` shows when managed settings apply.

---

## What each piece does and why

The "why" in depth is in the author's course, `../learning/`, which sits beside this kit in the
original folder. **The course is not part of this repository and is not published**, so the
`../learning/` links below do not open on GitHub; the file names are kept so they work in a
local copy that has the course beside it.

| Piece | What it does | Why (course) |
|---|---|---|
| `profile/CLAUDE.md` | The vows plus your "who I am". Loaded in every session | Relationship beats rulebook: [02](../learning/02-claude-md-and-memory.md) |
| `settings.json` permissions | Default mode, allow read-only git, deny stash, force push, `--no-verify`, `.env` | [01](../learning/01-one-session.md), [07](../learning/07-rules-into-tools.md) |
| `session_start_reminder.py` | Clock, API-key warning, the restart-proof notes file | Restarts and lost promises: [06](../learning/06-orchestrator-and-workers.md), [07](../learning/07-rules-into-tools.md) |
| `question_gate.py` | Refuses a question without `Searched:` | A rule broken twice in one day: [07](../learning/07-rules-into-tools.md) |
| `no_kill_by_name.py` | Kill only by exact PID | Several sessions, one PC: [practice C](../learning/practice/c-write-a-hook/README.md) |
| `git_guard.py` | No stash, force push, hook skipping | [scars](../learning/extras/scars/scars.md) 10 and 11 |
| `scrub_before_commit.py` | `scrub check &&` before every commit in scrub repos | Rules into tools: [07](../learning/07-rules-into-tools.md) |
| `pre_push_publish_check.py` | Refuses a push holding your private words | [07](../learning/07-rules-into-tools.md), exercise 3 |
| `statusline.py` | Model, context %, cost, branch | Speak in numbers you can see |
| `attribution`, `templates/scrub.toml` | No AI trailers added; scrub strips them anyway; the choice explained | Per-repo choice, two layers |
| `cleanupPeriodDays`, `autoCompactWindow` | Ten years of transcripts; compaction only near 1M tokens | The author's laptop: [orchestrator kit settings](../learning/extras/orchestrator-kit/settings/NOTES.md) |
| skill `writing-a-worker-brief` | The brief shape and its checks | [06](../learning/06-orchestrator-and-workers.md), [orchestrator kit 01](../learning/extras/orchestrator-kit/01-brief-to-a-worker.md) |
| skill `orchestrating-workers` | Launch, watch, verify, merge, ledger | [06](../learning/06-orchestrator-and-workers.md), [orchestrator kit 04](../learning/extras/orchestrator-kit/04-how-the-lanes-run.md) |
| skill `verify-before-done` + `shot.py` | Tests that can fail; the commit, not the folder; headless pictures at exact widths | [04](../learning/04-checks-that-can-fail.md), [scars](../learning/extras/scars/scars.md) 1 to 4 and 14 to 17 |
| skill `save-a-lesson` | Memory with a dated Why | [02](../learning/02-claude-md-and-memory.md) |
| `plugins.md` | superpowers, context7, frontend-design, security-guidance; company marketplaces | [03](../learning/03-skills-and-plugins.md) |
| `bin/` worker kit | Headless workers from briefs, a live view, the measured cost ledger | [06](../learning/06-orchestrator-and-workers.md) |
| `gh_token_wrapper.py` | One person's token, per repo, owner-locked, redacted | Pushing as the right person on a shared PC |
| `templates/CLAUDE.project.md` | The repo map, "the shape is unknown", scrub, done means | [08](../learning/08-the-shape-is-unknown.md) |
| `templates/*` (brief, report, decision page, morning file) | The fixed shapes that keep attention on one page | [06](../learning/06-orchestrator-and-workers.md) |

---

## Updating, undoing

- **Update:** pull the kit, `uv run pytest -q`, `uv run python install.py` (read the plan),
  then `--apply`. Kit-owned files (hooks, skills) are updated; your settings keep your values.
- **Undo:** every replaced file is in `<config dir>\setup-kit-backups\<timestamp>\`, at the same
  relative path. Copy it back. A file that was new has no backup: delete it.
- **Switch a hook off:** remove its entry from `settings.json` (or `"disableAllHooks": true` to
  stop them all, a valid setting).

## Where things were verified

Every settings key, hook event and command here was checked against Claude Code **2.1.345** on
Windows 10 (and 2.1.332 in WSL Ubuntu 24.04): `claude --help`, the CLI's own validation through
`claude doctor`, and real runs. The network was limited to PyPI during the build, so the web
docs were not read. Anything that could not be checked is marked `(unverified)`.
`STATUS.md` has the evidence, the costs and the open items.

## Licence

MIT. See [LICENSE](LICENSE). The kit installs and calls other tools (Claude Code, uv, gh, git,
the plugins in `profile/plugins.md`, scrub); each keeps its own licence and none of them is
copied into this repository.
