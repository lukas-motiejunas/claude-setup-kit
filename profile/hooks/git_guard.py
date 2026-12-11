"""Git guard: a Claude Code PreToolUse hook on the Bash and PowerShell tools.

What it promises:
    Refuses, wherever it appears in a command line (after cd, inside && chains, inside
    `bash -c "..."` / `pwsh -Command "..."`), with the reason and what to do instead:
      - git stash (every form except the read-only `stash list` / `stash show`)
      - a force push: --force, -f (alone or in a cluster like -uf), --force-with-lease,
        --force-if-includes, any unambiguous abbreviation of those (git accepts `--forc`),
        or a +refspec
      - skipping git hooks: --no-verify or its abbreviations on any git command, `commit -n`,
        core.hooksPath set by `-c`, `--config-env`, GIT_CONFIG_KEY_n / GIT_CONFIG_PARAMETERS,
        or `git config core.hooksPath ...`
      - `-c alias.*=...` (an alias defined on the fly can hide any of the above)
      - `git diff/log/show --output=...` and `--ext-diff`: the settings auto-allow
        diff/log/show as read-only, and these two make them write files or run programs.

What it leaves alone:
    Every other git command, and every other tool.

Why each rule exists (incidents in learning/extras/scars/scars.md):
    - stash: the stash list lives in the shared .git, so every worktree sees every chat's
      stashes. A failed stash then a pop applied another chat's stash (Dec 2026, scar 10).
    - force push: it rewrites history others may have; the human does it, by hand.
    - hook skipping: the hooks (scrub, publish check) are the fence; skipping them jumps it.

Layering and the axiom:
    settings.json also denies the plain prefix forms (`git stash *`, `git push --force *`).
    Prefix rules miss `git push origin main -f` and chains; this hook catches those. Like
    every command-line reader, it stops mistakes, not a determined attacker (see _cmdparse).

Rulebook (checked against Claude Code 2.1.345 on 2026-12-11, see STATUS.md):
    stdin JSON has "tool_name" and "tool_input"."command". Refusal = permissionDecision
    "deny" JSON on stdout, exit 0. Git accepts any unambiguous prefix of a long option.

Standard library only. Works on Python 3.8+.
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _cmdparse import all_commands, git_calls  # noqa: E402

READ_ONLY_STASH = {"list", "show"}
FORCE_OPTIONS = ("--force", "--force-with-lease", "--force-if-includes")
HOOKS_PATH = re.compile(r"core\.hookspath", re.IGNORECASE)
# config keys that can hide anything: an alias runs any command, an include pulls in any config
SNEAKY_KEY = re.compile(r"^\s*'?(alias\.|include\.|includeif\.)", re.IGNORECASE)
SNEAKY_REASON = ("Setting alias.* or include.* on the fly (-c, --config-env, GIT_CONFIG_*) is refused: "
                 "it can hide any command or switch hooks off. Run the real command instead.")
CONFIG_READS = {"get", "--get", "--get-all", "--get-regexp", "--list", "-l", "list"}

HOOKS_REASON = ("Setting core.hooksPath switches the repo's hooks off. The hooks (scrub, publish "
                "check) are the fence. Run the command without it.")
NO_VERIFY_REASON = ("Skipping git hooks (--no-verify, commit -n) is refused. If a hook fails, read "
                    "what it says and fix the cause; if the hook itself is wrong, tell the user.")


def long_option_prefix(arg, full, minimum):
    """True when arg (before any '=') is an abbreviation of `full` that git would accept."""
    name = arg.split("=", 1)[0]
    return len(name) >= minimum and full.startswith(name)


def short_cluster_has(word, letter):
    """True for `-f`, `-uf`; False for `--force`, `-`, or a word that is not an option."""
    return word.startswith("-") and not word.startswith("--") and len(word) > 1 \
        and word[1:].isalpha() and letter in word[1:]


def env_reason(words):
    """GIT_CONFIG_* assignments in the command that set core.hooksPath."""
    for w in words:
        if "=" not in w or w.startswith("-"):
            continue
        name, value = w.split("=", 1)
        if name.upper().startswith("GIT_CONFIG"):
            if HOOKS_PATH.search(value):
                return HOOKS_REASON
            if SNEAKY_KEY.search(value) or "'alias." in value.lower() or "'include" in value.lower():
                return SNEAKY_REASON
    return None


def problem_in_call(sub, args, opts):
    """Return a refusal reason for one git call, or None."""
    for key, value in opts:
        if key in ("-c", "--config-env") and HOOKS_PATH.search(value):
            return HOOKS_REASON
        if key in ("-c", "--config-env") and SNEAKY_KEY.search(value):
            return SNEAKY_REASON
    if sub == "config" and args and args[0].lower() not in CONFIG_READS:
        # a write (or anything not clearly a read up front) that names a dangerous key
        if any(HOOKS_PATH.search(a) for a in args):
            return HOOKS_REASON
        if any(SNEAKY_KEY.search(a) for a in args):
            return SNEAKY_REASON
    if any(long_option_prefix(a, "--no-verify", 6) for a in args) \
            or (sub == "commit" and any(short_cluster_has(a, "n") for a in args)):
        return NO_VERIFY_REASON
    if sub == "stash":
        action = args[0].lower() if args and not args[0].startswith("-") else "push"
        if action in READ_ONLY_STASH:
            return None
        return ("git stash is refused: the stash list is shared by every worktree of the repo, and "
                "a pop can apply another session's stash. To set work aside, commit it on a branch "
                "or copy the file; to see the old version use `git show HEAD:<path>`.")
    if sub == "push":
        forced = any(
            any(long_option_prefix(a, full, 5) for full in FORCE_OPTIONS)
            or short_cluster_has(a, "f") or (a.startswith("+") and len(a) > 1)
            for a in args
        )
        if forced:
            return ("A force push is refused: it rewrites history others may have. If history "
                    "really must be rewritten, stop and hand the exact command to the user to run.")
    if sub in ("diff", "log", "show") and any(
            long_option_prefix(a, "--output", 6) or a == "--ext-diff" for a in args):
        return ("`git {} --output` / `--ext-diff` write files or run programs, and diff/log/show "
                "are auto-allowed as read-only. Print to stdout instead.".format(sub))
    return None


def problem(words):
    """Return a refusal reason for one simple command, or None."""
    calls = git_calls(words)
    if calls:
        reason = env_reason(words)
        if reason:
            return reason
    for sub, args, opts in calls:
        reason = problem_in_call(sub, args, opts)
        if reason:
            return reason
    return None


def main():
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError:
        return 0
    if not isinstance(event, dict) or event.get("tool_name") not in ("Bash", "PowerShell"):
        return 0
    command = (event.get("tool_input") or {}).get("command") or ""
    for _op, words in all_commands(command):
        reason = problem(words)
        if reason:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": "Refused by git_guard: " + reason,
            }}))
            return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
