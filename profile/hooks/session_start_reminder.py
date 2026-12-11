"""Session-start reminder: a Claude Code SessionStart hook.

What it promises:
    When a session starts, resumes, or is cleared, Claude is shown:
      - the machine's clock with its time zone, so no time is ever written from memory;
      - a warning if ANTHROPIC_API_KEY is set in this environment (the subscription-vs-API
        pitfall: see profile/settings.NOTES.md, "env");
      - the project's restart-proof notes file, if there is one, and how many open "- [ ]"
        items it holds.
    Every worktree of one repository sees the SAME notes file: the name comes from the
    repository's shared git folder, not from the folder the session started in.

What it refuses:
    Nothing. It never blocks a session. When something goes wrong it prints one short line
    and exits 0.

Where the notes file lives (outside every repo, so it is never committed):
    <notes dir>/<repo-name>.md
    <notes dir> is, first match wins:
      --notes-dir DIR                 (install.py writes this into settings.json)
      $CLAUDE_CONFIG_DIR/notes
      ~/.claude/notes
    --notes FILE uses one exact file instead.

Rulebook (checked against Claude Code 2.1.345 on 2026-12-11, see STATUS.md):
    - SessionStart sends JSON on stdin with "cwd" and "source" (startup, resume, clear...).
    - Exit code 0: what this prints on stdout is added to Claude's context.

Standard library only. Works on Python 3.8+ (any python on the PATH will do).
"""

import datetime
import json
import os
import subprocess
import sys

MAX_LINES = 120  # the notes file is read at every start; keep what reaches the context small


def repo_name(cwd):
    """Name of the main repository, the same for each of its worktrees. None outside git."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--git-common-dir"],
            cwd=cwd, capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    common = out.stdout.strip()
    if out.returncode != 0 or not common:
        return None
    # ".git" (relative) in the main checkout, an absolute path in a worktree: join() handles both.
    common = os.path.abspath(os.path.join(cwd, common)).rstrip("/\\")  # .../kasa/.git
    return os.path.basename(os.path.dirname(common))                    # kasa


def option(argv, name):
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return None


def notes_dir(argv):
    chosen = option(argv, "--notes-dir")
    if chosen:
        return chosen
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    if config:
        return os.path.join(config, "notes")
    return os.path.join(os.path.expanduser("~"), ".claude", "notes")


def notes_path(cwd, argv):
    exact = option(argv, "--notes")
    if exact:
        return exact
    name = repo_name(cwd) or os.path.basename(os.path.abspath(cwd))
    return os.path.normpath(os.path.join(notes_dir(argv), name + ".md"))


def main():
    argv = sys.argv[1:]
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError:
        data = {}
    cwd = data.get("cwd") or os.getcwd()

    now = datetime.datetime.now().astimezone()
    print("Clock on this machine: {} ({}). Use this; never write a time from memory.".format(
        now.strftime("%Y-%m-%d %H:%M"), now.tzname()))

    if os.environ.get("ANTHROPIC_API_KEY"):
        print("WARNING: ANTHROPIC_API_KEY is set in this environment. Claude Code may bill that API "
              "key instead of the signed-in subscription. Tell the user before doing paid work; "
              "`claude doctor` shows which credential is in use.")

    path = notes_path(cwd, argv)
    if not os.path.isfile(path):
        print("No restart-proof notes file at {}. If this work spans sessions, create it from "
              "templates/morning-file.md in the setup kit.".format(path))
        return 0
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except (OSError, UnicodeDecodeError) as e:
        print("Notes file {} exists but could not be read: {}".format(path, e))
        return 0

    open_items = sum(1 for ln in lines if ln.lstrip().startswith("- [ ]"))
    print("Restart-proof notes: {} ({} open items). Read them before starting; keep them current "
          "as items close.".format(path, open_items))
    print("-----")
    print("\n".join(lines[:MAX_LINES]))
    if len(lines) > MAX_LINES:
        print("... {} more lines not shown. The file is getting long: trim what is closed.".format(
            len(lines) - MAX_LINES))
    print("-----")
    return 0


if __name__ == "__main__":
    # Windows consoles may default to a legacy code page; never crash on a name like "Motiejūnas".
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
