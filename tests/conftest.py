"""Shared test setup.

The one rule: tests never reach the real `claude`, `gh` or `uv`. An autouse fixture puts a
folder of fakes FIRST on PATH for every test, so anything that looks a program up by name gets
the fake. The fakes record what they were called with.
"""

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / "profile" / "hooks"
BIN = ROOT / "bin"
FAKES = Path(__file__).resolve().parent / "fakes"


def write_shim(folder, name, script):
    """A `name` on PATH that runs `python script`, on Windows (.cmd) and POSIX (sh)."""
    folder.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    if os.name == "nt":
        (folder / f"{name}.cmd").write_text(f'@"{py}" "{script}" %*\r\n', encoding="utf-8")
    else:
        p = folder / name
        p.write_text(f'#!/bin/sh\nexec "{py}" "{script}" "$@"\n', encoding="utf-8")
        p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


@pytest.fixture(autouse=True)
def fake_tools(tmp_path_factory, monkeypatch):
    fakebin = tmp_path_factory.mktemp("fakebin")
    write_shim(fakebin, "claude", FAKES / "fake_claude.py")
    write_shim(fakebin, "gh", FAKES / "fake_gh.py")
    write_shim(fakebin, "uv", FAKES / "fake_uv.py")
    record = fakebin / "calls.jsonl"
    monkeypatch.setenv("PATH", str(fakebin) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setenv("FAKE_CLAUDE_RECORD", str(record))
    monkeypatch.setenv("FAKE_UV_RECORD", str(record))
    for name in ("CLAUDE_CONFIG_DIR", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "WORKER_KIT_CONFIG",
                 "PUBLISH_DENY_LIST", "GH_TOKEN_WRAPPER_HOME", "GH_TOKEN_WRAPPER_GH"):
        monkeypatch.delenv(name, raising=False)
    return record


def calls(record):
    if not Path(record).exists():
        return []
    return [json.loads(line) for line in Path(record).read_text(encoding="utf-8").splitlines() if line.strip()]


def run_hook(name, payload, *args, env=None):
    """Run a hook like Claude Code does. $HOOK_PYTHON picks the interpreter (default: this one),
    so the suite can prove the hooks on an old Python: HOOK_PYTHON=<python3.8> uv run pytest."""
    data = payload if isinstance(payload, str) else json.dumps(payload)
    python = os.environ.get("HOOK_PYTHON") or sys.executable
    return subprocess.run([python, str(HOOKS / name), *args], input=data.encode("utf-8"),
                          capture_output=True, env=env)


def decision(proc):
    """The permissionDecision a PreToolUse hook printed, or None for 'let it through'."""
    out = proc.stdout.decode("utf-8").strip()
    if not out:
        return None
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"]


GIT_ID = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]


def git(cwd, *args, env=None, check=True):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=env, check=check)


def make_repo(path):
    path = Path(path)
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    (path / "a.txt").write_text("x\n", encoding="utf-8")
    git(path, "add", "a.txt")
    git(path, *GIT_ID, "commit", "-qm", "init")
    return path
