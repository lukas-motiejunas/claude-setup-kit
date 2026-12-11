"""Scrub before commit: a Claude Code PreToolUse hook on the Bash and PowerShell tools.

What it promises:
    In a repository that has a scrub.toml at its root, a `git commit` is refused unless the
    same command line runs `scrub check` first AND only lets the commit run when the check
    passed:
        Bash:        scrub check && git commit -m "..."
        PowerShell:  scrub check; if ($?) { git commit -m "..." }
    The refusal says exactly that.

What it leaves alone:
    Repositories without scrub.toml (scrub is chosen per repo), every non-commit command,
    every other tool.

Why it exists:
    The rule "run scrub check before every commit" lived in briefs and got skipped. scrub's
    own commit-msg and pre-commit hooks strip at commit time, but `scrub check` also reads
    the tracked files and the whole history, and it says out loud that it ran. A rule that
    must hold every time belongs in a tool (vow 5). `;` instead of `&&` is refused on purpose:
    a `;` runs the commit even when the check failed (scar 11, Dec 2026).

How the repository is found:
    the hook's cwd, moved by an earlier `cd X` / `pushd X` / `Set-Location X` in the same line,
    or by `git -C X`; then upwards to the folder holding .git.

Rulebook (checked against Claude Code 2.1.345 on 2026-12-11, see STATUS.md):
    stdin JSON has "cwd", "tool_name" and "tool_input"."command". Refusal = permissionDecision
    "deny" JSON on stdout, exit 0. Command splitting: _cmdparse.py.

Standard library only. Works on Python 3.8+.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _cmdparse import git_calls, split_commands  # noqa: E402

CD_WORDS = {"cd", "pushd", "set-location", "sl", "chdir"}


def repo_root(start):
    d = os.path.abspath(start)
    while True:
        if os.path.exists(os.path.join(d, ".git")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def is_scrub_check(words):
    for i, w in enumerate(words[:-1]):
        base = os.path.basename(w.replace("\\", "/")).lower()
        if base in ("scrub", "scrub.exe") and words[i + 1].lower() == "check":
            return True
    return False


def guarded_powershell(words):
    """`if ($?) { git commit ... }` or `if ($LASTEXITCODE -eq 0) { ... }`."""
    text = " ".join(words).lower()
    return bool(words) and words[0].lower() == "if" and ("$?" in text or "$lastexitcode" in text)


def check(command, cwd, tool):
    """Return a refusal reason, or None."""
    commands = split_commands(command)
    where = cwd
    for idx, (_op, words) in enumerate(commands):
        if words and words[0].lower() in CD_WORDS and len(words) > 1:
            where = os.path.join(where, words[-1])
            continue
        for sub, _args, opts in git_calls(words):
            if sub != "commit":
                continue
            target = where
            for key, value in opts:
                if key == "-C":
                    target = os.path.join(target, value)
            root = repo_root(target)
            if not root or not os.path.isfile(os.path.join(root, "scrub.toml")):
                continue
            if passed_check_first(commands, idx, tool):
                continue
            return ("this repo ({}) has a scrub.toml, so every commit runs `scrub check` first and "
                    "only commits when it passed. Bash: `scrub check && git commit ...`. "
                    "PowerShell: `scrub check; if ($?) {{ git commit ... }}`. If scrub check reports "
                    "findings, fix them (`scrub docs --apply`, `scrub git --apply`) and never "
                    "bypass a hook.".format(root))
    return None


def passed_check_first(commands, idx, tool):
    """True when the nearest earlier `scrub check` gates commands[idx].

    Gates = every operator between them is && (Bash), or, for PowerShell, the commit sits in
    an `if ($?)` / `if ($LASTEXITCODE ...)` block.
    """
    for j in range(idx - 1, -1, -1):
        if not is_scrub_check(commands[j][1]):
            continue
        ops_between = [commands[k][0] for k in range(j + 1, idx + 1)]
        if all(op == "&&" for op in ops_between):
            return True
        return tool == "PowerShell" and guarded_powershell(commands[idx][1])
    return False


def main():
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError:
        return 0
    tool = event.get("tool_name")
    if tool not in ("Bash", "PowerShell"):
        return 0
    command = (event.get("tool_input") or {}).get("command") or ""
    reason = check(command, event.get("cwd") or os.getcwd(), tool)
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "Refused by scrub_before_commit: " + reason,
        }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
