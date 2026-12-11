"""Shared config for the worker kit: reads kit.toml.

What it promises:
    load(path=None) returns a Config with absolute paths, from the first that exists:
        the path given (--config), $WORKER_KIT_CONFIG, bin/kit.toml, bin/kit.toml.example.
    Relative paths in the file are relative to the file's own folder. "~" is expanded.
    Config.source says which file was used, so every script can print it.

What it refuses:
    A kit.toml with an unknown section or key: a typo must fail loudly, not silently use a
    default (that is how a "dry run" once ran for real elsewhere).

Rulebook: TOML via tomllib, so Python 3.11+ (run the scripts with `uv run`, which reads the
`requires-python` line at the top of each script).
"""

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent

KNOWN = {
    "paths": {"briefs_dir", "logs_dir"},
    "claude": {"command", "name_prefix", "model", "permission_args", "max_budget_usd", "extra_args"},
    "ledger": {"output", "title", "tasks", "notes"},
}


@dataclass
class Config:
    source: Path
    briefs_dir: Path
    logs_dir: Path
    command: list
    name_prefix: str = ""
    model: str = ""
    permission_args: list = field(default_factory=list)
    max_budget_usd: float = 0.0
    extra_args: list = field(default_factory=list)
    ledger_output: Path = None
    ledger_title: str = "Cost ledger"
    ledger_tasks: dict = field(default_factory=dict)
    ledger_notes: list = field(default_factory=list)

    def brief(self, name):
        return self.briefs_dir / f"{name}.md"

    def session_file(self, name):
        return self.briefs_dir / f"{name}.session"

    def log(self, name):
        return self.logs_dir / f"{name}.jsonl"

    def err(self, name):
        return self.logs_dir / f"{name}.err"


def find(path=None):
    candidates = [path, os.environ.get("WORKER_KIT_CONFIG"), HERE / "kit.toml", HERE / "kit.toml.example"]
    for c in candidates:
        if c and Path(c).is_file():
            return Path(c).resolve()
    raise SystemExit("worker kit: no kit.toml found (copy bin/kit.toml.example to bin/kit.toml)")


def _path(base, value):
    p = Path(os.path.expanduser(value))
    return p if p.is_absolute() else (base / p).resolve()


def load(path=None):
    src = find(path)
    with open(src, "rb") as f:
        data = tomllib.load(f)
    for section, values in data.items():
        if section not in KNOWN:
            raise SystemExit(f"worker kit: unknown section [{section}] in {src}")
        for key in values:
            if key not in KNOWN[section]:
                raise SystemExit(f"worker kit: unknown key {section}.{key} in {src}")
    base = src.parent
    paths, claude, ledger = data.get("paths", {}), data.get("claude", {}), data.get("ledger", {})
    command = claude.get("command", ["claude"])
    if isinstance(command, str):
        command = [command]
    return Config(
        source=src,
        briefs_dir=_path(base, paths.get("briefs_dir", "briefs")),
        logs_dir=_path(base, paths.get("logs_dir", "worker-logs")),
        command=list(command),
        name_prefix=claude.get("name_prefix", ""),
        model=claude.get("model", ""),
        permission_args=list(claude.get("permission_args", [])),
        max_budget_usd=float(claude.get("max_budget_usd", 0) or 0),
        extra_args=list(claude.get("extra_args", [])),
        ledger_output=_path(base, ledger.get("output", "cost-ledger.md")),
        ledger_title=ledger.get("title", "Cost ledger"),
        ledger_tasks=dict(ledger.get("tasks", {})),
        ledger_notes=list(ledger.get("notes", [])),
    )


def results(log_path):
    """Every `result` line of a stream-json log, as dicts, in order. Bad lines are skipped."""
    import json
    out = []
    if not Path(log_path).is_file():
        return out
    with open(log_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict) and d.get("type") == "result":
                out.append(d)
    return out


def money(usd):
    """USD for people: 2 decimals, but 4 below one cent, so a tiny measured cost never reads 0.00."""
    usd = usd or 0
    return f"{usd:.2f}" if usd == 0 or abs(usd) >= 0.01 else f"{usd:.4f}"
