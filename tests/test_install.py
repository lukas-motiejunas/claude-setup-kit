"""install.py: dry run, apply, merge, backup, doctor, plugins, scrub. Every target is a temp dir."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT, calls

sys.path.insert(0, str(ROOT))
import install  # noqa: E402

INSTALL = ROOT / "install.py"


def run_install(*args, env=None):
    return subprocess.run([sys.executable, str(INSTALL), "--skip-prereqs", *args],
                          capture_output=True, text=True, encoding="utf-8", env=env)


def snapshot(folder):
    """{relative path: bytes} of every file under folder."""
    folder = Path(folder)
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


# ------------------------------------------------------------------ target resolution

def test_target_order_cli_then_env_then_default(tmp_path):
    assert install.resolve_target(str(tmp_path / "a"), {"CLAUDE_CONFIG_DIR": str(tmp_path / "b")}) == \
        (str(tmp_path / "a"), "--config-dir")
    assert install.resolve_target(None, {"CLAUDE_CONFIG_DIR": str(tmp_path / "b")}) == \
        (str(tmp_path / "b"), "CLAUDE_CONFIG_DIR")
    path, why = install.resolve_target(None, {})
    assert path.endswith(".claude") and "default" in why


def test_env_var_target_is_used_by_the_cli(tmp_path):
    target = tmp_path / "from-env"
    out = run_install(env=dict(os.environ, CLAUDE_CONFIG_DIR=str(target)))
    assert "chosen by CLAUDE_CONFIG_DIR" in out.stdout and not target.exists()


# ------------------------------------------------------------------ dry run

def test_dry_run_writes_nothing_into_an_empty_dir(tmp_path):
    target = tmp_path / "cfg"
    out = run_install("--config-dir", str(target))
    assert out.returncode == 0, out.stderr
    assert "Dry run: nothing was written." in out.stdout
    assert "new        settings.json" in out.stdout and "new        hooks/question_gate.py" in out.stdout
    assert not target.exists()


def test_dry_run_writes_nothing_into_an_existing_dir(tmp_path):
    target = tmp_path / "cfg"
    target.mkdir()
    (target / "settings.json").write_text('{"model": "opus"}', encoding="utf-8")
    (target / "CLAUDE.md").write_text("# mine\n", encoding="utf-8")
    before = snapshot(target)
    out = run_install("--config-dir", str(target))
    assert out.returncode == 0
    assert "settings.json diff:" in out.stdout and '+  "permissions": {' in out.stdout
    assert snapshot(target) == before


# ------------------------------------------------------------------ apply into an empty dir

def test_apply_into_an_empty_dir_installs_everything_with_real_paths(tmp_path):
    target = tmp_path / "cfg"
    out = run_install("--config-dir", str(target), "--apply", "--no-doctor")
    assert out.returncode == 0, out.stdout + out.stderr
    for rel in ("CLAUDE.md", "settings.json", "hooks/question_gate.py", "hooks/_cmdparse.py",
                "hooks/statusline.py", "skills/verify-before-done/SKILL.md",
                "skills/verify-before-done/shot.py", "skills/save-a-lesson/SKILL.md"):
        assert (target / rel).is_file(), rel
    assert (target / "notes").is_dir()
    assert not (target / "setup-kit-backups").exists()  # nothing was replaced
    settings = json.loads((target / "settings.json").read_text(encoding="utf-8"))
    text = json.dumps(settings)
    assert "{{" not in text
    gate = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    assert gate == '"{}" "{}/hooks/question_gate.py"'.format(
        install.fwd(install.default_hook_python()), install.fwd(str(target)))
    assert "Bash(git stash *)" in settings["permissions"]["deny"]


def test_installed_hook_commands_really_run(tmp_path):
    """The command strings written into settings.json work when run through a shell, the way
    Claude Code runs them."""
    target = tmp_path / "cfg"
    run_install("--config-dir", str(target), "--apply", "--no-doctor")
    settings = json.loads((target / "settings.json").read_text(encoding="utf-8"))
    cmd = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    payload = json.dumps({"tool_name": "AskUserQuestion", "tool_input": {"questions": [{"question": "Port?"}]}})
    # shell=True on purpose: the point is to run the exact string install.py wrote, through a
    # shell, as Claude Code does. The string comes from our own installed file, not from input.
    out = subprocess.run(cmd, shell=True, input=payload, capture_output=True, text=True)
    assert json.loads(out.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_second_apply_changes_nothing(tmp_path):
    target = tmp_path / "cfg"
    run_install("--config-dir", str(target), "--apply", "--no-doctor")
    before = snapshot(target)
    out = run_install("--config-dir", str(target), "--apply", "--no-doctor")
    assert out.returncode == 0
    assert "new " not in out.stdout and "merge " not in out.stdout and "update " not in out.stdout
    assert snapshot(target) == before


# ------------------------------------------------------------------ merge into an existing settings.json

USER_SETTINGS = {
    "model": "opus",
    "permissions": {"defaultMode": "auto", "allow": ["Bash(npm test)"], "deny": ["Bash(git stash)"]},
    "hooks": {
        "PreToolUse": [{"matcher": "AskUserQuestion",
                        "hooks": [{"type": "command", "command": "python ~/old/question_gate.py"}]}],
        "Stop": [{"hooks": [{"type": "command", "command": "my-memory-tool stop"}]}],
    },
    "cleanupPeriodDays": 99,
    "env": {"FOO": "bar"},
}


def test_merge_keeps_every_user_value_and_adds_the_rest(tmp_path):
    target = tmp_path / "cfg"
    target.mkdir()
    (target / "settings.json").write_text(json.dumps(USER_SETTINGS), encoding="utf-8")
    out = run_install("--config-dir", str(target), "--apply", "--no-doctor")
    assert out.returncode == 0, out.stdout
    s = json.loads((target / "settings.json").read_text(encoding="utf-8"))
    assert s["model"] == "opus" and s["env"] == {"FOO": "bar"} and s["cleanupPeriodDays"] == 99
    assert s["permissions"]["defaultMode"] == "auto"
    assert s["permissions"]["allow"][0] == "Bash(npm test)" and "Bash(git status)" in s["permissions"]["allow"]
    assert s["permissions"]["deny"].count("Bash(git stash)") == 1
    assert s["hooks"]["Stop"] == USER_SETTINGS["hooks"]["Stop"]
    # the user's own question gate stays, and the kit does not add a second one
    gates = [h["command"] for g in s["hooks"]["PreToolUse"] for h in g["hooks"] if "question_gate" in h["command"]]
    assert gates == ["python ~/old/question_gate.py"]
    assert "kept yours: hooks.PreToolUse already runs question_gate.py" in out.stdout
    assert "kept yours: permissions.defaultMode = \"auto\"" in out.stdout
    # the kit's other hooks were added
    cmds = " ".join(h["command"] for g in s["hooks"]["PreToolUse"] for h in g["hooks"])
    assert "git_guard.py" in cmds and "no_kill_by_name.py" in cmds and "SessionStart" in s["hooks"]


def test_apply_backs_up_the_old_settings_first(tmp_path):
    target = tmp_path / "cfg"
    target.mkdir()
    original = json.dumps(USER_SETTINGS)
    (target / "settings.json").write_text(original, encoding="utf-8")
    run_install("--config-dir", str(target), "--apply", "--no-doctor")
    backups = list((target / "setup-kit-backups").glob("*/settings.json"))
    assert len(backups) == 1 and backups[0].read_text(encoding="utf-8") == original


def test_invalid_settings_json_stops_everything(tmp_path):
    target = tmp_path / "cfg"
    target.mkdir()
    (target / "settings.json").write_text("{ not json", encoding="utf-8")
    before = snapshot(target)
    out = run_install("--config-dir", str(target), "--apply", "--no-doctor")
    assert out.returncode != 0 and "not valid JSON" in out.stdout + out.stderr
    assert snapshot(target) == before


def test_merge_unit_lists_and_scalars():
    notes = []
    merged = install.merge({"a": 1, "l": ["x"], "d": {"k": "mine"}}, {"a": 2, "l": ["x", "y"], "d": {"k": "kit", "n": 1}, "new": True}, notes)
    assert merged == {"a": 1, "l": ["x", "y"], "d": {"k": "mine", "n": 1}, "new": True}
    assert any(n.startswith("kept yours: a = 1") for n in notes)
    assert any(n.startswith("kept yours: d.k") for n in notes)


# ------------------------------------------------------------------ CLAUDE.md and kit-owned files

def test_an_existing_claude_md_is_kept_and_the_kit_copy_goes_beside_it(tmp_path):
    target = tmp_path / "cfg"
    target.mkdir()
    (target / "CLAUDE.md").write_text("# who I am: mine\n", encoding="utf-8")
    out = run_install("--config-dir", str(target), "--apply", "--no-doctor")
    assert (target / "CLAUDE.md").read_text(encoding="utf-8") == "# who I am: mine\n"
    assert "The vows" in (target / "CLAUDE.setup-kit.md").read_text(encoding="utf-8")
    assert "keep-yours CLAUDE.md" in out.stdout


def test_replace_claude_md_backs_up_first(tmp_path):
    target = tmp_path / "cfg"
    target.mkdir()
    (target / "CLAUDE.md").write_text("# mine\n", encoding="utf-8")
    run_install("--config-dir", str(target), "--apply", "--no-doctor", "--replace-claude-md")
    assert "The vows" in (target / "CLAUDE.md").read_text(encoding="utf-8")
    assert [p.read_text(encoding="utf-8") for p in (target / "setup-kit-backups").glob("*/CLAUDE.md")] == ["# mine\n"]


def test_a_changed_kit_hook_is_updated_and_the_old_one_backed_up(tmp_path):
    target = tmp_path / "cfg"
    run_install("--config-dir", str(target), "--apply", "--no-doctor")
    (target / "hooks" / "git_guard.py").write_text("# edited\n", encoding="utf-8")
    out = run_install("--config-dir", str(target), "--apply", "--no-doctor")
    assert "update     hooks/git_guard.py" in out.stdout
    assert (target / "hooks" / "git_guard.py").read_bytes() == (ROOT / "profile/hooks/git_guard.py").read_bytes()
    assert [p.read_text() for p in (target / "setup-kit-backups").glob("*/hooks/git_guard.py")] == ["# edited\n"]


def test_test_files_are_not_installed(tmp_path):
    target = tmp_path / "cfg"
    run_install("--config-dir", str(target), "--apply", "--no-doctor")
    assert not list((target / "hooks").glob("test_*"))


# ------------------------------------------------------------------ warnings, doctor, plugins, scrub

def test_api_key_warnings(tmp_path):
    w = install.api_key_warnings({"env": {"ANTHROPIC_API_KEY": "x"}}, {"ANTHROPIC_API_KEY": "y"})
    assert len(w) == 2 and all("ANTHROPIC_API_KEY" in x for x in w)
    assert install.api_key_warnings({}, {}) == []


def test_doctor_runs_against_the_target_and_reports_invalid_settings(tmp_path, fake_tools):
    target = tmp_path / "cfg"
    ok = run_install("--config-dir", str(target), "--apply")
    assert ok.returncode == 0 and "reports no invalid settings" in ok.stdout
    doctor_calls = [c for c in calls(fake_tools) if c["argv"][:1] == ["doctor"]]
    assert doctor_calls and doctor_calls[-1]["config_dir"] == str(target)
    bad = run_install("--config-dir", str(target), "--apply",
                      env=dict(os.environ, FAKE_DOCTOR_INVALID="cleanupPeriodDays: Number must be greater than 0"))
    assert bad.returncode == 1 and "cleanupPeriodDays" in bad.stdout


def test_plugins_dry_run_prints_and_apply_runs_against_the_target(tmp_path, fake_tools):
    target = tmp_path / "cfg"
    dry = run_install("--config-dir", str(target), "--plugins")
    assert "would run: claude plugin install superpowers@claude-plugins-official" in dry.stdout
    assert not [c for c in calls(fake_tools) if c["argv"][:1] == ["plugin"]]
    run_install("--config-dir", str(target), "--plugins", "--apply", "--no-doctor")
    plugin_calls = [c for c in calls(fake_tools) if c["argv"][:1] == ["plugin"]]
    assert ["plugin", "marketplace", "add", "anthropics/claude-plugins-official"] in [c["argv"] for c in plugin_calls]
    assert all(c["config_dir"] == str(target) for c in plugin_calls)
    assert not any("paysera" in " ".join(c["argv"]) for c in plugin_calls)  # optional ones stay off


def test_scrub_install_needs_apply_and_a_yes(tmp_path, fake_tools):
    target = tmp_path / "cfg"
    run_install("--config-dir", str(target), "--install-scrub", "C:/src/scrub")
    assert not [c for c in calls(fake_tools) if c["argv"][:1] == ["uv"]]
    no = subprocess.run([sys.executable, str(INSTALL), "--skip-prereqs", "--config-dir", str(target), "--apply",
                         "--no-doctor", "--install-scrub", "C:/src/scrub"], input="n\n", capture_output=True, text=True)
    assert "not installed (no confirmation)" in no.stdout
    assert not [c for c in calls(fake_tools) if c["argv"][:1] == ["uv"]]
    run_install("--config-dir", str(target), "--apply", "--no-doctor", "--install-scrub", "C:/src/scrub", "--yes")
    assert ["uv", "tool", "install", "C:/src/scrub"] in [c["argv"] for c in calls(fake_tools)]


def test_prereq_check_lists_missing_tools_with_install_commands(monkeypatch, capsys):
    monkeypatch.setattr(install.shutil, "which", lambda name: None)
    missing = install.check_prereqs(sys.executable)
    out = capsys.readouterr().out
    assert set(missing) == {"git", "uv", "claude", "gh", "scrub"}
    assert "MISSING git" in out and "install:" in out and "absent  gh" in out


def test_a_too_old_hook_python_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(install, "python_version", lambda path: (3, 7))
    rc = install.main(["--skip-prereqs", "--config-dir", str(tmp_path / "cfg"), "--apply"])
    assert rc == 2 and not (tmp_path / "cfg").exists()
