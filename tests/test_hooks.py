"""The profile's hooks, run as Claude Code runs them: a subprocess with JSON on stdin.

Falsify any of them (learning/04): break one guard, run this file, watch a test go red, undo.
"""

import json
import os
import subprocess
import sys

import pytest

from conftest import HOOKS, decision, git, make_repo, run_hook

sys.path.insert(0, str(HOOKS))
import _cmdparse  # noqa: E402


def bash(command, cwd="/tmp", tool="Bash"):
    return {"cwd": str(cwd), "tool_name": tool, "tool_input": {"command": command},
            "hook_event_name": "PreToolUse"}


# ------------------------------------------------------------------ _cmdparse

def test_split_respects_quotes_and_operators():
    got = _cmdparse.split_commands("cd a && git commit -m 'x; y && z' ; echo \"q|r\" | wc")
    assert got == [("", ["cd", "a"]), ("&&", ["git", "commit", "-m", "x; y && z"]),
                   (";", ["echo", "q|r"]), ("|", ["wc"])]


def test_git_calls_finds_git_anywhere_and_skips_global_options():
    calls = _cmdparse.git_calls(["if", "($?)", "{", "git", "-C", "repo", "-c", "a=b", "commit", "-m", "x", "}"])
    assert calls == [("commit", ["-m", "x", "}"], [("-C", "repo"), ("-c", "a=b")])]
    assert _cmdparse.git_calls(["/usr/bin/git", "push"])[0][0] == "push"
    assert _cmdparse.git_calls(["echo", "hello"]) == []


# ------------------------------------------------------------------ question gate

def ask(question, cwd="C:/code/kasa"):
    return {"cwd": cwd, "tool_name": "AskUserQuestion",
            "tool_input": {"questions": [{"question": question, "options": []}]}}


def test_gate_denies_a_question_without_searched():
    out = run_hook("question_gate.py", ask("Which port should the server use?"))
    assert decision(out) == "deny"
    assert "Searched:" in json.loads(out.stdout)["hookSpecificOutput"]["permissionDecisionReason"]


def test_gate_allows_a_question_that_says_where_it_searched():
    out = run_hook("question_gate.py", ask("searched: CLAUDE.md, memory, docs/. Which port?"))
    assert out.returncode == 0 and decision(out) is None


def test_gate_only_under_skips_other_folders_and_lookalikes():
    for cwd in ("C:/other/project", "C:/code/kasa-recon"):
        assert decision(run_hook("question_gate.py", ask("Which port?", cwd), "--only-under", "C:/code/kasa")) is None


def test_gate_only_under_covers_subfolders():
    out = run_hook("question_gate.py", ask("Which port?", "C:/code/kasa/src"), "--only-under", "C:/code/kasa")
    assert decision(out) == "deny"


def test_gate_lets_non_json_through_and_says_so():
    out = run_hook("question_gate.py", "not json")
    assert out.returncode == 0 and decision(out) is None and b"not JSON" in out.stderr


# ------------------------------------------------------------------ session-start reminder

def test_reminder_prints_clock_and_counts_open_items(tmp_path):
    notes = tmp_path / "notes.md"
    notes.write_text("# kasa\n- [ ] check A\n- [x] done B\n- [ ] check C\n", encoding="utf-8")
    out = run_hook("session_start_reminder.py", {"cwd": str(tmp_path), "source": "startup"}, "--notes", str(notes))
    text = out.stdout.decode("utf-8")
    assert out.returncode == 0
    assert "Clock on this machine" in text and "2 open items" in text and "check C" in text


def test_reminder_uses_the_main_repo_name_from_a_worktree(tmp_path):
    main_repo = make_repo(tmp_path / "kasa")
    worktree = tmp_path / "kasa-recon"
    git(main_repo, "worktree", "add", "-q", str(worktree), "-b", "recon", "main")
    notes_dir = tmp_path / "notes"
    notes_dir.mkdir()
    (notes_dir / "kasa.md").write_text("- [ ] shared item\n", encoding="utf-8")
    out = run_hook("session_start_reminder.py", {"cwd": str(worktree)}, "--notes-dir", str(notes_dir))
    assert "shared item" in out.stdout.decode("utf-8")


def test_reminder_notes_dir_defaults_to_claude_config_dir(tmp_path):
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "proj.md").write_text("- [ ] from config dir\n", encoding="utf-8")
    proj = tmp_path / "proj"
    proj.mkdir()
    env = dict(os.environ, CLAUDE_CONFIG_DIR=str(tmp_path))
    out = run_hook("session_start_reminder.py", {"cwd": str(proj)}, env=env)
    assert "from config dir" in out.stdout.decode("utf-8")


def test_reminder_never_fails_without_notes_or_input(tmp_path):
    out = run_hook("session_start_reminder.py", "", "--notes", str(tmp_path / "missing.md"))
    assert out.returncode == 0 and b"No restart-proof notes file" in out.stdout


def test_reminder_warns_about_an_api_key_only_when_set(tmp_path):
    payload = {"cwd": str(tmp_path)}
    quiet = run_hook("session_start_reminder.py", payload, "--notes", str(tmp_path / "x.md"))
    assert b"ANTHROPIC_API_KEY" not in quiet.stdout
    env = dict(os.environ, ANTHROPIC_API_KEY="sk-test-not-real")
    loud = run_hook("session_start_reminder.py", payload, "--notes", str(tmp_path / "x.md"), env=env)
    assert b"WARNING: ANTHROPIC_API_KEY" in loud.stdout and b"sk-test-not-real" not in loud.stdout


# ------------------------------------------------------------------ no kill by name

@pytest.mark.parametrize("command", [
    "taskkill /IM python.exe /F", "taskkill //F //IM node.exe", "pkill -f server.py", "killall node",
    "Stop-Process -Name python", "Get-Process python | Stop-Process", "ps node | kill",
    "wmic process where name='python.exe' delete", "pgrep -f vite | xargs kill", "kill $(pgrep node)",
    "cd x && pkill python", "sudo -u root pkill node", "timeout 5 killall node", "bash -c 'pkill -f server'",
    "git -c core.sshCommand='pkill x' fetch", "bash -lc 'killall node'",
])
def test_no_kill_refuses_by_name(command):
    tool = "PowerShell" if "Process" in command else "Bash"
    assert decision(run_hook("no_kill_by_name.py", bash(command, tool=tool))) == "deny", command


@pytest.mark.parametrize("command", [
    "taskkill /PID 1234 /F", "kill 1234", "Stop-Process -Id 1234", "Get-Process -Id 1234 | Stop-Process",
    "echo skill", "git log --grep killall-docs", "grep killall notes.md", "git log --grep killall",
])
def test_no_kill_allows_by_pid_and_innocent_words(command):
    tool = "PowerShell" if "Process" in command else "Bash"
    assert decision(run_hook("no_kill_by_name.py", bash(command, tool=tool))) is None, command


def test_no_kill_ignores_other_tools():
    payload = {"tool_name": "Write", "tool_input": {"command": "pkill x"}}
    assert decision(run_hook("no_kill_by_name.py", payload)) is None


# ------------------------------------------------------------------ git guard

@pytest.mark.parametrize("command", [
    "git stash", "git stash push -m wip", "git stash pop", "cd wt && git stash",
    "git push --force", "git push origin main -f", "git push -uf origin x", "git push --force-with-lease",
    "git push origin +main", "git commit --no-verify -m x", "git commit -nm x", "git push --no-verify",
    "git -c core.hooksPath=/dev/null commit -m x", "env GIT_X=1 git push origin main --force",
    "git -C ../other stash",
    # abbreviations git accepts, other ways to skip hooks, nested shells (security review, 2026-12-11)
    "git commit --no-verif -m x", "git push --forc", "git push --force-w", "git push --force-with-lease=main",
    "git --config-env=core.hooksPath=HP commit -m x",
    "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m x",
    "git config core.hooksPath /dev/null", "git -c alias.p='push -f' p", "bash -c 'git push -f'",
    'pwsh -Command "git stash"', "eval 'git stash pop'", "git diff --output=/tmp/x", "git log --ext-diff -p",
    # second review round
    "bash -lc 'git push -f'", "wsl.exe -d Ubuntu -u me -e bash -lc 'cd x && git stash'", "pwsh -c 'git stash'",
    'powershell -Com "git push --force"', "cmd /c git push -f", "git -c include.path=/tmp/x commit -m x",
    "git config alias.p 'push -f'", "git config core.hooksPath /dev/null --get",
    "GIT_CONFIG_PARAMETERS=\"'alias.p'='push -f'\" git p",
    # third review round: options between the flag and the script; eval joins its words
    "bash -c -x 'git push -f'", "eval git push -f", "pwsh -Command git stash",
])
def test_git_guard_refuses(command):
    assert decision(run_hook("git_guard.py", bash(command))) == "deny", command


@pytest.mark.parametrize("command", [
    "git stash list", "git stash show -p", "git push origin main", "git push -u origin feature",
    "git commit -m 'never use --force or git stash'", "git commit -am 'x'", "git status",
    "git log --grep stash", "echo push -f", "git config --get core.hooksPath", "git push --follow-tags",
    "git diff --stat", "git log --oneline -5", "bash -c 'git status'", "git config --list",
    "bash -lc 'git status --short'", "git config user.name 'A Person'",
])
def test_git_guard_allows(command):
    assert decision(run_hook("git_guard.py", bash(command))) is None, command


# ------------------------------------------------------------------ scrub before commit

def scrub_repo(tmp_path, with_toml=True):
    repo = make_repo(tmp_path / "r")
    if with_toml:
        (repo / "scrub.toml").write_text("version = 1\n", encoding="utf-8")
    return repo


@pytest.mark.parametrize("command", [
    "git commit -m x", "scrub check; git commit -m x", "scrub check || git commit -m x",
    "git add -A && git commit -m x", "scrub docs && git commit -m x",
    "echo scrub check && git commit -m x", "bash -c 'git commit -m x'",
])
def test_scrub_gate_refuses_commit_without_a_passing_check_first(tmp_path, command):
    repo = scrub_repo(tmp_path)
    out = run_hook("scrub_before_commit.py", bash(command, cwd=repo))
    assert decision(out) == "deny", command
    assert b"scrub check" in out.stdout


@pytest.mark.parametrize("command", [
    "scrub check && git commit -m x", "scrub check && git add -A && git commit -m x",
    "git status", "scrub check --json && git -c x=y commit -m x", "uvx scrub check && git commit -m x",
])
def test_scrub_gate_allows_checked_commits_and_other_commands(tmp_path, command):
    repo = scrub_repo(tmp_path)
    assert decision(run_hook("scrub_before_commit.py", bash(command, cwd=repo))) is None, command


def test_scrub_gate_powershell_if_block(tmp_path):
    repo = scrub_repo(tmp_path)
    ok = bash("scrub check; if ($?) { git commit -m x }", cwd=repo, tool="PowerShell")
    ok2 = bash("scrub check; if ($LASTEXITCODE -eq 0) { git commit -m x }", cwd=repo, tool="PowerShell")
    assert decision(run_hook("scrub_before_commit.py", ok)) is None
    assert decision(run_hook("scrub_before_commit.py", ok2)) is None
    for bad in ("scrub check; git commit -m x", "scrub check; if ($wat) { git commit -m x }",
                "echo $? scrub check; if ($?) { git commit -m x }",
                "scrub check; if ($?) { echo ok } else { git commit -m x }",
                "scrub check; if ($?) { echo ok }; git commit -m x"):
        assert decision(run_hook("scrub_before_commit.py", bash(bad, cwd=repo, tool="PowerShell"))) == "deny", bad


def test_scrub_gate_reads_only_leading_assignments(tmp_path):
    """A GIT_DIR=... word inside a commit message must not move the gate to another folder."""
    repo = scrub_repo(tmp_path)
    out = run_hook("scrub_before_commit.py", bash("git commit -m GIT_DIR=/tmp/nowhere", cwd=repo))
    assert decision(out) == "deny"


def test_scrub_gate_ignores_repos_without_scrub_toml(tmp_path):
    repo = scrub_repo(tmp_path, with_toml=False)
    assert decision(run_hook("scrub_before_commit.py", bash("git commit -m x", cwd=repo))) is None


def test_scrub_gate_follows_cd_and_dash_c(tmp_path):
    repo = scrub_repo(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    for command in ("cd {} && git commit -m x".format(repo.as_posix()),
                    "git -C {} commit -m x".format(repo.as_posix()),
                    "git --git-dir={0}/.git --work-tree={0} commit -m x".format(repo.as_posix()),
                    "GIT_DIR={}/.git git commit -m x".format(repo.as_posix())):
        assert decision(run_hook("scrub_before_commit.py", bash(command, cwd=elsewhere))) == "deny", command


def test_scrub_gate_works_from_a_subfolder(tmp_path):
    repo = scrub_repo(tmp_path)
    sub = repo / "src"
    sub.mkdir()
    assert decision(run_hook("scrub_before_commit.py", bash("git commit -m x", cwd=sub))) == "deny"


# ------------------------------------------------------------------ status line

def status(payload):
    out = run_hook("statusline.py", payload)
    assert out.returncode == 0
    return out.stdout.decode("utf-8").strip()


def test_statusline_full_payload(tmp_path):
    repo = make_repo(tmp_path / "proj")
    line = status({"model": {"id": "claude-opus-5-5", "display_name": "Opus 5.5"},
                   "workspace": {"current_dir": str(repo)}, "cost": {"total_cost_usd": 1.234},
                   "context_window": {"used_percentage": 41.6, "context_window_size": 200000}})
    assert line == "Opus 5.5 · ctx 42% · $1.23 · proj (main)"


def test_statusline_computes_context_from_usage_and_survives_missing_fields(tmp_path):
    line = status({"model": {"id": "x-model"}, "cwd": str(tmp_path),
                   "context_window": {"context_window_size": 1000,
                                      "current_usage": {"input_tokens": 100, "cache_read_input_tokens": 150}}})
    assert line.startswith("x-model · ctx 25% · $? · ")
    assert status({}) == "? · ctx ? · $? · ?"
    assert status("garbage") == "status line: no input"


def test_statusline_reads_a_worktree_branch(tmp_path):
    repo = make_repo(tmp_path / "main")
    wt = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", str(wt), "-b", "lane-a", "main")
    assert status({"workspace": {"current_dir": str(wt)}}).endswith("wt (lane-a)")


# ------------------------------------------------------------------ publish check

PUBLISH = HOOKS / "pre_push_publish_check.py"


def publish_setup(tmp_path, existing_hook=None):
    deny = tmp_path / "deny.txt"
    deny.write_text("# test list\nzzplantedfakezz\n\\bsecretcorp\\b\n", encoding="utf-8")
    env = dict(os.environ, PUBLISH_DENY_LIST=str(deny))
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    repo = make_repo(tmp_path / "pub")
    git(repo, "remote", "add", "origin", str(remote))
    if existing_hook:
        hook = repo / ".git" / "hooks" / "pre-push"
        hook.write_text(existing_hook, encoding="utf-8", newline="\n")
        hook.chmod(0o755)
    out = subprocess.run([sys.executable, str(PUBLISH), "--install"], cwd=repo, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return repo, env


def commit_line(repo, line, message):
    with open(repo / "a.txt", "a", encoding="utf-8") as f:
        f.write(line + "\n")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qam", message)


def test_publish_clean_push_goes_through(tmp_path):
    repo, env = publish_setup(tmp_path)
    push = git(repo, "push", "origin", "main", env=env, check=False)
    assert push.returncode == 0 and "clean" in push.stdout + push.stderr


def test_publish_refuses_a_planted_fake_in_any_case(tmp_path):
    repo, env = publish_setup(tmp_path)
    git(repo, "push", "-q", "origin", "main", env=env)
    commit_line(repo, "note about zzPlantedFakezz", "add note")
    push = git(repo, "push", "origin", "main", env=env, check=False)
    assert push.returncode != 0 and "REFUSED" in push.stderr
    assert "add note" not in git(repo, "log", "origin/main", "--oneline").stdout


def test_publish_refuses_a_word_in_the_commit_message(tmp_path):
    repo, env = publish_setup(tmp_path)
    commit_line(repo, "harmless", "thanks to the SecretCorp team")
    assert git(repo, "push", "origin", "main", env=env, check=False).returncode != 0


def test_publish_without_a_deny_list_says_skipped_never_clean(tmp_path):
    repo, env = publish_setup(tmp_path)
    env["PUBLISH_DENY_LIST"] = str(tmp_path / "missing.txt")
    push = git(repo, "push", "origin", "main", env=env, check=False)
    assert push.returncode == 0
    assert "skipped: no deny list" in push.stdout + push.stderr and "clean" not in push.stdout + push.stderr


def test_publish_keeps_and_runs_an_existing_pre_push_hook(tmp_path):
    marker = tmp_path / "chained-ran.txt"
    existing = "#!/bin/sh\ncat > '{}'\nexit 0\n".format(marker.as_posix())
    repo, env = publish_setup(tmp_path, existing_hook=existing)
    assert (repo / ".git" / "hooks" / "pre-push.before-publish-check").exists()
    push = git(repo, "push", "origin", "main", env=env, check=False)
    assert push.returncode == 0
    assert "refs/heads/main" in marker.read_text(encoding="utf-8")  # it got the same stdin


def test_publish_scans_a_new_branch_even_if_another_remote_has_it(tmp_path):
    """A commit already pushed to a private mirror is still new to the public remote."""
    repo, env = publish_setup(tmp_path)
    git(tmp_path, "init", "-q", "--bare", str(tmp_path / "mirror.git"))
    git(repo, "remote", "add", "mirror", str(tmp_path / "mirror.git"))
    git(repo, "checkout", "-q", "-b", "feature")
    commit_line(repo, "zzplantedfakezz in a private note", "private note")
    no_list = dict(env, PUBLISH_DENY_LIST=str(tmp_path / "missing.txt"))  # the mirror push is not scanned
    assert git(repo, "push", "-q", "mirror", "feature", env=no_list, check=False).returncode == 0
    push = git(repo, "push", "origin", "feature", env=env, check=False)
    assert push.returncode != 0 and "REFUSED" in push.stderr


def test_publish_scans_what_a_merge_commit_itself_adds(tmp_path):
    repo, env = publish_setup(tmp_path)
    git(repo, "push", "-q", "origin", "main", env=env)
    git(repo, "checkout", "-q", "-b", "side")
    (repo / "b.txt").write_text("side\n", encoding="utf-8")
    git(repo, "add", "b.txt")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "side")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "--no-ff", "--no-commit", "side")
    (repo / "b.txt").write_text("side\nzzplantedfakezz slipped in during the merge\n", encoding="utf-8")
    git(repo, "add", "b.txt")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "merge side")
    push = git(repo, "push", "origin", "main", env=env, check=False)
    assert push.returncode != 0 and "REFUSED" in push.stderr


def test_publish_scan_all_finds_a_word_on_another_branch(tmp_path):
    repo, env = publish_setup(tmp_path)
    git(repo, "checkout", "-q", "-b", "side")
    commit_line(repo, "zzplantedfakezz", "side work")
    git(repo, "checkout", "-q", "main")
    scan = subprocess.run([sys.executable, str(PUBLISH), "--scan-all"], cwd=repo, env=env,
                          capture_output=True, text=True)
    assert scan.returncode == 1 and "REFUSED" in scan.stderr


def test_hooks_are_python38_compatible_syntax():
    """The hook Python may be as old as 3.8 (it was on the build PC). No walrus, no match,
    no builtin generics in annotations: compile with feature_version=(3, 8)."""
    import ast
    for path in HOOKS.glob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 8))
