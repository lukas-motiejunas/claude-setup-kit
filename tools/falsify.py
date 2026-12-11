"""Prove the tests can fail: plant one known bug at a time in a temp copy, run the tests.

What it promises:
    For each mutation below, a fresh copy of the kit (without .git and .venv) gets exactly one
    source line changed, then the matching test file runs. The mutation is CAUGHT when the
    tests fail. It prints one line per mutation and exits 1 if any mutation survived (a test
    that passes both ways proves nothing; scar 2).
    It also refuses a mutation whose "old" text is not found exactly once: a mutation that
    silently didn't apply would look like a surviving bug, or worse, like a caught one.

What it never does:
    Touch the real files. Everything happens in a temp folder that is deleted afterwards.

Usage (from the kit folder):  uv run python tools/falsify.py
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (file, old text, new text, test file that must catch it, what the bug means)
MUTATIONS = [
    ("profile/hooks/question_gate.py", 'if "searched:" in text.lower():', "if True:",
     "tests/test_hooks.py", "gate lets every question through"),
    ("profile/hooks/git_guard.py", "if action in READ_ONLY_STASH:", "if True:",
     "tests/test_hooks.py", "git stash allowed"),
    ("profile/hooks/git_guard.py", 'long_option_prefix(a, "--no-verify", 6)', 'a == "--no-verify"',
     "tests/test_hooks.py", "abbreviated --no-verif allowed"),
    ("profile/hooks/git_guard.py", "for _op, words in all_commands(command):", "for _op, words in all_commands(command)[:1]:",
     "tests/test_hooks.py", "nested bash -c / chained commands not read"),
    ("profile/hooks/scrub_before_commit.py", 'and rest[1].lower() == "check"', 'or "check" in [w.lower() for w in words]',
     "tests/test_hooks.py", "`echo scrub check` counts as a check"),
    ("profile/hooks/pre_push_publish_check.py", '"--remotes={}".format(remote)', '"--remotes"',
     "tests/test_hooks.py", "commits on another remote skipped"),
    ("profile/hooks/pre_push_publish_check.py", '"-p", "--cc",', '"-p",',
     "tests/test_hooks.py", "merge-commit content not scanned"),
    ("profile/hooks/scrub_before_commit.py", 'return tool == "PowerShell" and guarded_powershell(commands[idx][1])',
     "return True", "tests/test_hooks.py", "`scrub check; git commit` accepted"),
    ("profile/hooks/no_kill_by_name.py", "return any(rx.search(command) for rx in BY_NAME)", "return False",
     "tests/test_hooks.py", "taskkill /IM allowed"),
    ("profile/hooks/session_start_reminder.py", 'if os.environ.get("ANTHROPIC_API_KEY"):', "if False:",
     "tests/test_hooks.py", "no API-key warning"),
    ("profile/hooks/statusline.py", 'return "{:.0f}%".format(pct)', 'return "?"',
     "tests/test_hooks.py", "context % lost"),
    ("profile/hooks/pre_push_publish_check.py", "if rx.search(line):", "if False:",
     "tests/test_hooks.py", "publish check finds nothing"),
    ("install.py", "        if key not in user:\n", "        if True:\n",
     "tests/test_install.py", "kit values clobber the user's"),
    ("install.py", "            shutil.copy2(dst, bak)", "            pass",
     "tests/test_install.py", "no backup before overwrite"),
    ("install.py", "    if args.apply:\n        backup = apply(", "    if True:\n        backup = apply(",
     "tests/test_install.py", "dry run writes"),
    ("install.py", "                if existing:", "                if False:",
     "tests/test_install.py", "duplicate hooks added"),
    ("bin/gh_token_wrapper.py", 'if not path.lower().startswith(cfg["owner"].lower() + "/"):', "if False:",
     "tests/test_gh_token_wrapper.py", "token handed out for anyone's repo"),
    ("bin/gh_token_wrapper.py", 'return text.replace(tok, "***") if tok else text', "return text",
     "tests/test_gh_token_wrapper.py", "token printed"),
    ("bin/make_ledger.py", "cost = max(", "cost = sum(",
     "tests/test_worker_kit.py", "resumed worker's cost double-counted"),
    ("bin/run_worker.py", "stdin=fin,", "stdin=subprocess.DEVNULL,",
     "tests/test_worker_kit.py", "brief never reaches the worker"),
    ("bin/run_worker.py", "    if not a.go:\n", "    if False:\n",
     "tests/test_worker_kit.py", "dry run starts a worker"),
]


def copy_kit(dest):
    shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", ".pytest_cache"))


def main():
    survived = 0
    with tempfile.TemporaryDirectory(prefix="falsify-") as tmp:
        # Control: the UNmutated copy must pass, or every "caught" below would mean nothing.
        control = Path(tmp) / "control"
        copy_kit(control)
        tests = sorted({m[3] for m in MUTATIONS})
        proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests],
                              cwd=control, capture_output=True, text=True)
        if proc.returncode != 0:
            print("CONTROL FAILED: the unmutated copy does not pass; fix that first.\n" + proc.stdout[-2000:])
            return 2
        print("control   the unmutated copy passes: " + proc.stdout.strip().splitlines()[-1])
        for i, (rel, old, new, test, meaning) in enumerate(MUTATIONS, 1):
            work = Path(tmp) / f"m{i}"
            copy_kit(work)
            path = work / rel
            text = path.read_text(encoding="utf-8")
            if text.count(old) != 1:
                print(f"BROKEN    {rel}: the text to mutate is found {text.count(old)} times, not once")
                survived += 1
                continue
            path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
            proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", test],
                                  cwd=work, capture_output=True, text=True)
            caught = proc.returncode != 0
            survived += 0 if caught else 1
            print(f"{'caught  ' if caught else 'SURVIVED'}  {rel:<42} {meaning}")
    print(f"\n{len(MUTATIONS) - survived} of {len(MUTATIONS)} planted bugs caught.")
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
