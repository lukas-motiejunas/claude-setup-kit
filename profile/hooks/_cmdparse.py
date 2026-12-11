"""Split a shell command line into simple commands, for the PreToolUse guards.

What it promises:
    split_commands("cd a && git commit -m 'x; y'") returns
        [("", ["cd", "a"]), ("&&", ["git", "commit", "-m", "x; y"])]
    Each item is (the operator that joined it to the previous command, its words).
    Quotes are respected, so a ';' or '&&' inside quotes never splits.
    git_calls(words) finds every `git <subcommand>` in one simple command, past git's global
    options such as -C and -c.

    all_commands(line) does the same and also opens `bash -c "..."`-style nested commands.

What it refuses:
    Nothing. A line it cannot fully parse (an unclosed quote) still gets a best-effort
    split. The guards that use it lean towards refusing when the result is unclear.

The axiom the guards work under:
    They stop MISTAKES (a habit, a copied command, a model on autopilot), not a determined
    attacker: anything that can write a script file and run it can get past a command-line
    reader. The real fences are elsewhere too: permissions, worktrees, which keys a session
    can reach at all.

Rulebook:
    POSIX sh quoting (single quotes literal, double quotes with backslash escapes), which is
    what Claude Code's Bash tool runs, also on Windows through Git Bash. PowerShell commands
    are split with the same rules: close enough for spotting `git` words, not a real
    PowerShell parser. Subshells, $( ) and backticks are not looked into.

Standard library only. Works on Python 3.8+.
"""

import os

OPERATORS = ("&&", "||", ";", "|", "&", "\n")


def split_commands(line):
    """Return [(joining_operator, [words...]), ...] for a command line."""
    commands = []
    words = []
    word = ""
    in_word = False
    op_before = ""
    quote = None
    i = 0
    n = len(line)

    def end_word():
        nonlocal word, in_word
        if in_word:
            words.append(word)
        word = ""
        in_word = False

    while i < n:
        ch = line[i]
        if quote == "'":
            if ch == "'":
                quote = None
            else:
                word += ch
            i += 1
            continue
        if quote == '"':
            if ch == "\\" and i + 1 < n and line[i + 1] in '"\\$`':
                word += line[i + 1]
                i += 2
                continue
            if ch == '"':
                quote = None
            else:
                word += ch
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            in_word = True
            i += 1
            continue
        if ch == "\\" and i + 1 < n and line[i + 1] != "\n":
            word += line[i + 1]
            in_word = True
            i += 2
            continue
        op = next((o for o in OPERATORS if line.startswith(o, i)), None)
        if op:
            end_word()
            if words:
                commands.append((op_before, words))
            words = []
            op_before = op
            i += len(op)
            continue
        if ch in " \t\r":
            end_word()
            i += 1
            continue
        word += ch
        in_word = True
        i += 1
    end_word()
    if words:
        commands.append((op_before, words))
    return commands


POSIX_SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "sh.exe", "bash.exe", "zsh.exe"}
POWERSHELLS = {"pwsh", "powershell", "pwsh.exe", "powershell.exe"}
CMD = {"cmd", "cmd.exe"}


def _is_command_flag(shell, word):
    w = word.lower()
    if shell in POSIX_SHELLS:  # -c, or a cluster holding c: -lc, -ec, -xc
        return w.startswith("-") and not w.startswith("--") and "c" in w[1:] and w[1:].isalpha()
    if shell in POWERSHELLS:   # -Command and any abbreviation of it (-c, -com, -comm, ...)
        return len(w) >= 2 and w.startswith("-") and "-command".startswith(w)
    if shell in CMD:
        return w in ("/c", "/k")
    return False


def all_commands(line, depth=0):
    """split_commands(line), plus the commands inside `bash -c "..."` / `bash -lc "..."`,
    `pwsh -Command "..."` (or -c), `cmd /c "..."` and `eval "..."`, recursively (3 levels).
    Every word after the command flag is read as a possible script. A guard that only read the
    outer line would miss `bash -lc "git push -f"`."""
    found = []
    for op, words in split_commands(line):
        found.append((op, words))
        if depth >= 3:
            continue
        for i, w in enumerate(words):
            shell = os.path.basename(w.replace("\\", "/")).lower()
            if shell == "eval":  # eval joins its words, then runs the result
                found.extend(all_commands(" ".join(words[i + 1:]), depth + 1))
                break
            flag_at = next((j for j in range(i + 1, len(words)) if _is_command_flag(shell, words[j])), None)
            if flag_at is not None and flag_at + 1 < len(words):
                # Both readings, the union: cmd and PowerShell join the rest into one command;
                # a POSIX shell takes one word as the script (after any options).
                found.extend(all_commands(" ".join(words[flag_at + 1:]), depth + 1))
                if shell not in CMD:
                    for inner in words[flag_at + 1:]:
                        found.extend(all_commands(inner, depth + 1))
                break
    return found


# git options that take a separate value, e.g. `git -C path status`
_GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path",
                        "--config-env"}


def is_git(word):
    base = os.path.basename(word.replace("\\", "/")).lower()
    return base in ("git", "git.exe")


def git_calls(words):
    """Every git call in one simple command, as a list of (subcommand, args, opts).

    `git` is looked for at ANY position, not only the first word, so that
    `if ($?) { git commit }` (PowerShell) and `env X=1 git push -f` are seen. The price is a
    false refusal for `echo git push -f`; the guards accept that trade on purpose.
    """
    calls = []
    for i, w in enumerate(words):
        if is_git(w):
            sub, args, opts = git_subcommand(words[i:])
            if sub is not None:
                calls.append((sub, args, opts))
    return calls


def git_subcommand(words):
    """For words like ["git", "-C", "x", "push", "-f"], return ("push", ["-f"], [("-C", "x")]).

    opts is a list of (option, value) pairs, in order (git allows -c several times).
    words[0] must be the git executable; otherwise (None, [], []).
    """
    if not words or not is_git(words[0]):
        return None, [], []
    i = 1
    opts = []
    while i < len(words) and words[i].startswith("-"):
        w = words[i]
        if w in _GIT_OPTS_WITH_VALUE and i + 1 < len(words):
            opts.append((w, words[i + 1]))
            i += 2
            continue
        if "=" in w:
            opts.append(tuple(w.split("=", 1)))
        else:
            opts.append((w, ""))
        i += 1
    if i >= len(words):
        return None, [], opts
    return words[i].lower(), words[i + 1:], opts
