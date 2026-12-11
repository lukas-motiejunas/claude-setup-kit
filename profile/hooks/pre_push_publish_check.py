"""Publish check: a git pre-push hook that refuses to push your private words.

What it promises:
    Before `git push` sends anything, every commit about to leave the machine is scanned:
    author and committer names and emails, messages, file names and every ADDED diff line.
    Any match against your deny list refuses the push and lists the matches
    (commit, deny-list line number, the text).

What it refuses:
    A push holding a deny-list match.

What it never does:
    Claim "clean" for a check it did not run. With no deny list it prints
    "skipped: no deny list" and lets the push through (CI machines have no list).

The deny list lives OUTSIDE every repo (a list inside a repo would publish what it guards).
First match wins:
    --deny-list FILE  |  $PUBLISH_DENY_LIST  |  $CLAUDE_CONFIG_DIR/publish-deny.txt
    |  ~/.claude/publish-deny.txt
Format: one regular expression per line, case-insensitive; blank lines and # comments skipped.

Install into a repo (git hooks are not cloned, so once per clone), from inside the repo:
    python pre_push_publish_check.py --install
    An existing pre-push hook (scrub installs one) is kept: it is renamed to
    pre-push.before-publish-check and run after this check, with the same input.
Scan the whole history by hand, before a repo's first push:
    python pre_push_publish_check.py --scan-all
Prove it before trusting it: plant a fake word, watch the push be refused (learning/07).

Rulebook: git runs .git/hooks/pre-push with the remote name and URL as arguments and one
line per ref on stdin: "<local ref> <local sha> <remote ref> <remote sha>". A remote sha of
all zeros = a new branch on the remote. Git for Windows runs hooks with its own sh, so the
installed shim is an sh script.

Standard library only. Works on Python 3.8+.
"""

import os
import re
import subprocess
import sys

ZERO = "0" * 40
CHAINED = "pre-push.before-publish-check"
MARKER = "# installed by pre_push_publish_check.py --install"


def git(*args):
    out = subprocess.run(["git"] + list(args), capture_output=True)
    if out.returncode != 0:
        sys.stderr.write("publish check: git {} failed:\n{}\n".format(
            " ".join(args), out.stderr.decode("utf-8", "replace")))
        sys.exit(2)
    return out.stdout.decode("utf-8", "replace")


def deny_list_path(argv):
    if "--deny-list" in argv and argv.index("--deny-list") + 1 < len(argv):
        return argv[argv.index("--deny-list") + 1]
    if os.environ.get("PUBLISH_DENY_LIST"):
        return os.environ["PUBLISH_DENY_LIST"]
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return os.path.join(base, "publish-deny.txt")


def load_patterns(path):
    if not os.path.isfile(path):
        return None
    patterns = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                patterns.append((n, re.compile(line, re.IGNORECASE)))
            except re.error as e:
                sys.stderr.write("publish check: bad regex on line {} of {}: {}\n".format(n, path, e))
                sys.exit(2)
    return patterns


def text_for(rev_args):
    """Everything about these commits that would become public."""
    # --cc: also show what a merge commit itself changed (an "evil merge" hunk), which plain -p skips.
    return git("log", "--no-color", "-p", "--cc",
               "--format=commit %H%nauthor %an <%ae>%ncommitter %cn <%ce>%n%n%B", *rev_args)


def scan(text, patterns):
    """Identities, messages, file names and added lines. Removed lines are skipped: the commit
    that added them is scanned on its own, and refusing a deletion would block the very fix."""
    hits = []
    commit = "?"
    in_diff = False
    for line in text.splitlines():
        if line.startswith("commit ") and len(line) == 47:
            commit, in_diff = line[7:15], False
        elif line.startswith("diff --git "):
            in_diff = True
        if in_diff and line.startswith("-"):
            continue
        for n, rx in patterns:
            if rx.search(line):
                hits.append((commit, n, line.strip()[:160]))
    return hits


def ranges_from(stdin_text, remote="origin"):
    """Rev ranges to scan. A new branch is everything THIS remote doesn't have: a commit that is
    already on another remote (a private fork) is still new to this one."""
    ranges = []
    for raw in stdin_text.splitlines():
        parts = raw.split()
        if len(parts) != 4:
            continue
        _local_ref, local_sha, _remote_ref, remote_sha = parts
        if local_sha == ZERO:
            continue  # deleting a remote branch sends no content
        if remote_sha == ZERO:
            ranges.append([local_sha, "--not", "--remotes={}".format(remote)])
        else:
            ranges.append(["{}..{}".format(remote_sha, local_sha)])
    return ranges


def install():
    hooks_dir = git("rev-parse", "--git-path", "hooks").strip()
    os.makedirs(hooks_dir, exist_ok=True)
    target = os.path.join(hooks_dir, "pre-push")
    chained = os.path.join(hooks_dir, CHAINED)
    if os.path.isfile(target):
        with open(target, encoding="utf-8", errors="replace") as f:
            ours = MARKER in f.read()
        if not ours:
            if os.path.exists(chained):
                sys.stderr.write("publish check: both {} and {} exist; refusing to guess. Merge them by "
                                 "hand.\n".format(target, chained))
                return 2
            os.replace(target, chained)
            print("kept the existing pre-push hook as {} (it runs after the check)".format(chained))
    me = os.path.abspath(__file__).replace("\\", "/")
    python = sys.executable.replace("\\", "/")
    with open(target, "w", newline="\n") as f:
        f.write("#!/bin/sh\n{}\n".format(MARKER))
        f.write('input=$(cat)\n')
        f.write('printf "%s\\n" "$input" | "{}" "{}" "$@" || exit 1\n'.format(python, me))
        f.write('chained="$(dirname "$0")/{}"\n'.format(CHAINED))
        f.write('if [ -x "$chained" ]; then printf "%s\\n" "$input" | "$chained" "$@" || exit 1; fi\n')
        f.write("exit 0\n")
    try:
        os.chmod(target, 0o755)
    except OSError:
        pass
    print("installed: {} -> {}".format(target, me))
    return 0


def report(hits, where):
    if not hits:
        print("publish check: clean ({}).".format(where))
        return 0
    sys.stderr.write("publish check: REFUSED. {} match(es) from the deny list in {}:\n".format(len(hits), where))
    for commit, n, line in hits[:50]:
        sys.stderr.write("  commit {}  deny-list line {}:  {}\n".format(commit, n, line))
    if len(hits) > 50:
        sys.stderr.write("  ... and {} more\n".format(len(hits) - 50))
    sys.stderr.write("Fix the commits (rewrite or drop them) before pushing. Never bypass with --no-verify.\n")
    return 1


def main():
    argv = sys.argv[1:]
    if "--install" in argv:
        return install()
    path = deny_list_path(argv)
    patterns = load_patterns(path)
    if patterns is None:
        print("publish check: skipped: no deny list on this machine (looked for {}).".format(path))
        return 0
    if "--scan-all" in argv:
        return report(scan(text_for(["--all"]), patterns), "all history")
    stdin_text = sys.stdin.buffer.read().decode("utf-8", "replace")
    hits = []
    remote = argv[0] if argv and not argv[0].startswith("-") else "origin"  # git passes the remote name first
    for rev_args in ranges_from(stdin_text, remote):
        hits += scan(text_for(rev_args), patterns)
    return report(hits, "the commits being pushed")


if __name__ == "__main__":
    sys.exit(main())
