"""Git guard: a Claude Code PreToolUse hook on the Bash and PowerShell tools.

What it promises:
    Refuses, wherever it appears in a command line (after cd, after &&, inside a chain):
      - git stash (every form except the read-only `stash list` / `stash show`)
      - a force push: --force, -f (alone or in a cluster like -uf), --force-with-lease,
        --force-if-includes, or a +refspec
      - skipping git hooks: --no-verify on any git command, `git commit -n`, and
        `git -c core.hooksPath=...`
    and says why, plus what to do instead.

What it leaves alone:
    Every other git command and every other tool.

Why each rule exists (the incidents are in learning/extras/scars/scars.md):
    - stash: the stash list lives in the shared .git, so every worktree sees every chat's
      stashes. A failed stash then a pop applied another chat's stash (Dec 2026, scar 10).
    - force push: it rewrites what others may have pulled; the human does it, by hand.
    - --no-verify: the hooks (scrub, publish check) are the fence; skipping them is jumping it.

Layering:
    settings.json also has permissions.deny rules for the plain prefix forms
    (`git stash *`, `git push --force *`, ...). Prefix rules miss `git push origin main -f`
    and chains; this hook catches those. Both layers on purpose.

Rulebook (checked against Claude Code 2.1.345 on 2026-12-11, see STATUS.md):
    stdin JSON has "tool_name" and "tool_input"."command". Refusal = permissionDecision
    "deny" JSON on stdout, exit 0. Command splitting: see _cmdparse.py (POSIX quoting).

Standard library only. Works on Python 3.8+.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _cmdparse import git_calls, split_commands  # noqa: E402

READ_ONLY_STASH = {"list", "show"}


def short_cluster_has(word, letter):
    """True for `-f`, `-uf`; False for `--force`, `-`, or a word that is not an option."""
    return word.startswith("-") and not word.startswith("--") and len(word) > 1 \
        and word[1:].isalpha() and letter in word[1:]


def problem(words):
    """Return a refusal reason for one simple command, or None."""
    for sub, args, opts in git_calls(words):
        reason = problem_in_call(sub, args, opts)
        if reason:
            return reason
    return None


def problem_in_call(sub, args, opts):
    """Return a refusal reason for one git call, or None."""
    for key, value in opts:
        if key == "-c" and value.lower().startswith("core.hookspath"):
            return ("`git -c core.hooksPath=...` switches the repo's hooks off for that command. "
                    "The hooks (scrub, publish check) are the fence. Run the command without it.")
    if "--no-verify" in args or (sub == "commit" and any(short_cluster_has(a, "n") for a in args)):
        return ("Skipping git hooks (--no-verify, commit -n) is refused. If a hook fails, read "
                "what it says and fix the cause; if the hook itself is wrong, say so to the user.")
    if sub == "stash":
        action = args[0].lower() if args and not args[0].startswith("-") else "push"
        if action in READ_ONLY_STASH:
            return None
        return ("git stash is refused: the stash list is shared by every worktree of the repo, and "
                "a pop can apply another session's stash. To set work aside, commit it on a branch "
                "or copy the file; to see the old version use `git show HEAD:<path>`.")
    if sub == "push":
        forced = any(
            a in ("--force", "--force-if-includes") or a.startswith("--force-with-lease")
            or short_cluster_has(a, "f") or (a.startswith("+") and len(a) > 1)
            for a in args
        )
        if forced:
            return ("A force push is refused: it rewrites history others may have. If history "
                    "really must be rewritten, stop and hand the exact command to the user to run.")
    return None


def main():
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError:
        return 0
    if event.get("tool_name") not in ("Bash", "PowerShell"):
        return 0
    command = (event.get("tool_input") or {}).get("command") or ""
    for _op, words in split_commands(command):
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
