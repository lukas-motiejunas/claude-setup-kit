"""Question gate: a Claude Code PreToolUse hook on the AskUserQuestion tool.

What it promises:
    A question to the user goes through only when its own text says where the answer was
    already looked for, with the word "Searched:" (any case). Otherwise the call is refused
    and Claude is told where to look first.

What it refuses:
    Any AskUserQuestion call whose questions contain no "searched:".

What it leaves alone:
    Every other tool, and plain-text questions at the end of a turn (this hook only sees the
    AskUserQuestion tool; if plain-text questions become the habit, that is a Stop hook,
    not this one).

Why it exists:
    "Search before asking" was a memory rule that got broken twice in one day. A rule
    broken twice belongs in a tool (vow 5). Born on the author's day job, Nov 2026.

Rulebook (checked against Claude Code 2.1.345 on 2026-12-11, see STATUS.md):
    - stdin: JSON with "cwd", "tool_name", "tool_input". AskUserQuestion's input holds a
      list "questions", each with a "question" text.
    - To refuse: print {"hookSpecificOutput": {"hookEventName": "PreToolUse",
      "permissionDecision": "deny", "permissionDecisionReason": ...}} and exit 0.
      Claude sees the reason.

Options:
    --only-under DIR [DIR ...]   gate only sessions whose cwd is inside one of these folders
                                 (e.g. only work projects). Without it, every project is gated.

Standard library only. Works on Python 3.8+.
"""

import json
import os
import sys

WHERE_TO_SEARCH = (
    "Refused by the question gate: search before asking. Look in "
    "(1) your memory folder for this project (MEMORY.md and its files), "
    "(2) the CLAUDE.md files, global and project, "
    "(3) the repo's docs and *.md files (git grep -il <term>), "
    "(4) the restart-proof notes file the session-start hook printed, "
    "(5) git history (git log --all -S <term>, git log --grep <term>), "
    "(6) the user's earlier messages in this session. "
    "If all of these come up empty, ask again and put 'Searched: <where you looked>' in the "
    "question text. If the choice only matters for the final product, pick a sensible default, "
    "make it a setting, and say so instead of asking."
)


def norm(path):
    """Compare Windows and POSIX paths alike: lower case, forward slashes, no trailing slash."""
    return os.path.normcase(os.path.abspath(path)).replace("\\", "/").rstrip("/")


def only_under(argv):
    if "--only-under" not in argv:
        return []
    return [norm(p) for p in argv[argv.index("--only-under") + 1:]]


def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError:
        # Not JSON: we cannot judge, so we do not block. Say so for the debug log.
        print("question_gate: stdin was not JSON; letting the call through", file=sys.stderr)
        return 0

    prefixes = only_under(sys.argv[1:])
    if prefixes:
        cwd = norm(data.get("cwd") or os.getcwd())
        if not any(cwd == p or cwd.startswith(p + "/") for p in prefixes):
            return 0  # outside the gated folders

    questions = (data.get("tool_input") or {}).get("questions") or []
    text = " ".join(str(q.get("question", "")) for q in questions if isinstance(q, dict))
    if "searched:" in text.lower():
        return 0

    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": WHERE_TO_SEARCH,
        }
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
