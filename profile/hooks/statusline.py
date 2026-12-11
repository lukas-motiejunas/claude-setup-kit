"""Status line: the one line under Claude Code's prompt box. Model, context used, cost, folder.

What it promises:
    Prints exactly one line, e.g.
        Opus 5.5 · ctx 42% · $1.23 · setup-kit (master)
    - model:  model.display_name, else model.id
    - ctx:    context_window.used_percentage; else computed from
              context_window.current_usage / context_window.context_window_size; else "ctx ?"
    - cost:   cost.total_cost_usd. On a subscription this is the API-equivalent figure, not
              money charged (the same number `claude -p` reports as total_cost_usd).
    - folder: the last part of workspace.current_dir (else cwd), plus the git branch read
              straight from .git/HEAD (no subprocess: this runs often and must be fast).
    A field that is missing prints "?" instead of crashing: a status line that dies shows
    nothing, and nothing looks like "all fine".

What it refuses:
    Nothing. It never fails; on bad input it prints "status line: no input".

Rulebook:
    Claude Code runs statusLine.command and sends one JSON object on stdin; the first line of
    stdout is shown. The field names above are the ones in Claude Code's status line docs as
    recalled on 2026-12-11; each name was found as a string inside the 2.1.345 binary, but
    the live rendering was NOT seen in this kit's proof run (it only renders in an interactive
    terminal). See STATUS.md, "unverified". Check yours with /statusline or by looking.

Standard library only. Works on Python 3.8+.
"""

import json
import os
import sys


def dig(data, *keys):
    for k in keys:
        if not isinstance(data, dict):
            return None
        data = data.get(k)
    return data


def context_percent(data):
    pct = dig(data, "context_window", "used_percentage")
    if isinstance(pct, (int, float)):
        return "{:.0f}%".format(pct)
    size = dig(data, "context_window", "context_window_size")
    usage = dig(data, "context_window", "current_usage")
    if isinstance(size, (int, float)) and size > 0 and isinstance(usage, dict):
        used = sum(usage.get(k) or 0 for k in
                   ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        return "{:.0f}%".format(100.0 * used / size)
    return "?"


def git_branch(folder):
    """Branch name from .git/HEAD, following a worktree's `gitdir:` file. None if not a repo."""
    d = os.path.abspath(folder)
    while True:
        dot_git = os.path.join(d, ".git")
        if os.path.isdir(dot_git):
            head = os.path.join(dot_git, "HEAD")
            break
        if os.path.isfile(dot_git):
            try:
                with open(dot_git, encoding="utf-8") as f:
                    line = f.read().strip()
            except OSError:
                return None
            if not line.startswith("gitdir:"):
                return None
            gitdir = line[len("gitdir:"):].strip()
            head = os.path.join(d, gitdir, "HEAD") if not os.path.isabs(gitdir) else os.path.join(gitdir, "HEAD")
            break
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent
    try:
        with open(head, encoding="utf-8") as f:
            ref = f.read().strip()
    except OSError:
        return None
    if ref.startswith("ref: refs/heads/"):
        return ref[len("ref: refs/heads/"):]
    return ref[:8] or None  # detached HEAD: short sha


def render(data):
    model = dig(data, "model", "display_name") or dig(data, "model", "id") or "?"
    cost = dig(data, "cost", "total_cost_usd")
    cost_txt = "${:.2f}".format(cost) if isinstance(cost, (int, float)) else "$?"
    folder = dig(data, "workspace", "current_dir") or data.get("cwd") or ""
    where = os.path.basename(folder.rstrip("/\\")) if folder else "?"
    branch = git_branch(folder) if folder else None
    if branch:
        where += " ({})".format(branch)
    return "{} · ctx {} · {} · {}".format(model, context_percent(data), cost_txt, where)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
        if not isinstance(data, dict):
            raise ValueError
    except ValueError:
        print("status line: no input")
        return 0
    print(render(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
