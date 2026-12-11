"""No kill by name: a Claude Code PreToolUse hook on the Bash and PowerShell tools.

What it promises:
    Refuses a command that stops processes by NAME or PATTERN:
        taskkill /IM x   (also //IM from Git Bash, -im)
        pkill ..., killall ...
        Stop-Process -Name x,  Get-Process x | Stop-Process,  kill -Name x (PowerShell alias)
        wmic process where name=... delete / call terminate
        pgrep x | xargs kill,  kill $(pgrep x)
    and tells Claude to find the exact PID instead.

What it leaves alone:
    Kills by exact PID (taskkill /PID n, kill n, Stop-Process -Id n) and every other command.

Why it exists:
    Several Claude sessions on one PC each run their own python.exe or node.exe. A kill by
    name takes out every session's processes, not only yours.

Rulebook (checked against Claude Code 2.1.345 on 2026-12-11, see STATUS.md):
    stdin JSON has "tool_name" and "tool_input"; both tools carry the text in "command".
    Refusal = permissionDecision "deny" JSON on stdout, exit 0.

Standard library only. Works on Python 3.8+.
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _cmdparse import all_commands, git_calls  # noqa: E402

PATTERN_KILLERS = {"pkill", "killall", "pkill.exe", "killall.exe"}
# Programs that only TALK about other words: `grep killall notes.md` is innocent.
TALKERS = {"grep", "egrep", "fgrep", "rg", "echo", "printf", "man", "which", "type", "apropos",
           "findstr", "select-string", "sls", "get-help", "write-output", "write-host", "cat"}
GIT_TALKS = {"log", "grep", "show", "diff", "blame", "status"}

BY_NAME = [
    re.compile(r"\btaskkill\b[^|;&\n]*\s(?:/|//|-)im\b", re.IGNORECASE),
    re.compile(r"\b(?:Stop-Process|spps|kill)\b[^|;&\n]*\s-(?:Name|ProcessName)\b", re.IGNORECASE),
    re.compile(r"\b(?:Get-Process|gps|ps)\b(?![^|]*\s-Id\b)[^|;\n]*\|\s*(?:Stop-Process|spps|kill)\b",
               re.IGNORECASE),
    re.compile(r"\bwmic\b[^|;&\n]*\bprocess\b[^|;&\n]*\bname\s*=", re.IGNORECASE),
    re.compile(r"\bxargs\b[^|;&\n]*\bkill\b", re.IGNORECASE),            # pgrep x | xargs kill
    re.compile(r"\bkill\b[^;&\n]*\$\(\s*(?:pgrep|pidof)\b", re.IGNORECASE),  # kill $(pgrep x)
]

REASON = (
    "Refused by no_kill_by_name: stopping processes by name or pattern also kills other "
    "sessions' processes. Find the exact PID first (PowerShell: Get-Process -Name python | "
    "Select-Object Id,StartTime,Path; or netstat -ano | findstr :8000), check that it is "
    "yours, then stop only that one: Stop-Process -Id <pid>, taskkill /PID <pid>, or kill <pid>."
)


def first_program(words):
    """The program a simple command runs, past `env` and VAR=value prefixes."""
    for w in words:
        if w == "env" or ("=" in w and not w.startswith("-")):
            continue
        return os.path.basename(w.replace("\\", "/")).lower()
    return ""


def refuses(command):
    # pkill / killall as a WORD anywhere (so `sudo -u x pkill`, `timeout 5 killall` and
    # `bash -c "pkill x"` are caught), unless the program only talks about the word
    # (`grep killall notes.md`). A word like `killall-docs` is a different word.
    for _op, words in all_commands(command):
        if first_program(words) in TALKERS:
            continue
        calls = git_calls(words)  # git only talks in log/grep/show/diff; elsewhere it can run things
        if calls and first_program(words) in ("git", "git.exe") \
                and all(sub in GIT_TALKS and not opts for sub, _a, opts in calls):
            continue
        # also inside VAR=value / --opt=value words: `git -c core.sshCommand='pkill x' fetch`
        tokens = [t for w in words for t in re.split(r"[=\s]+", w) if t]
        if any(os.path.basename(t.replace("\\", "/")).lower() in PATTERN_KILLERS for t in tokens):
            return True
    return any(rx.search(command) for rx in BY_NAME)


def main():
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError:
        return 0
    if event.get("tool_name") not in ("Bash", "PowerShell"):
        return 0
    command = (event.get("tool_input") or {}).get("command") or ""
    if refuses(command):
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": REASON,
        }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
