# /// script
# requires-python = ">=3.11"
# ///
"""Start one headless Claude Code worker from a brief file. Prints the plan unless --go.

Usage:
    uv run bin/run_worker.py <name> <workdir>            # dry run: shows exactly what would run
    uv run bin/run_worker.py <name> <workdir> --go       # runs it, waits, prints the result
    options: --model M   --budget USD   --config kit.toml   --overwrite

What it promises:
    - The brief is <briefs_dir>/<name>.md (see bin/kit.toml). It is sent on stdin, so a long
      brief never hits the Windows command-line length limit.
    - A fresh session id (uuid4) is written to <briefs_dir>/<name>.session BEFORE the run, so a
      worker that dies can still be resumed: `claude -r <id>` in its workdir.
    - stdout (stream-json) goes to <logs_dir>/<name>.jsonl, stderr to <name>.err.
    - At the end it prints the exit code and the worker's own result line (last_result.py).
What it refuses:
    - To run without --go.
    - A missing brief or workdir.
    - To overwrite an existing log (it holds the cost record) unless --overwrite.

Rulebook: `claude -p --output-format stream-json --verbose --session-id <uuid> -n <name>`, all
from `claude --help` (2.1.345). Permission flags come from kit.toml, never hard-coded here.
"""

import argparse
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kitconfig  # noqa: E402
from last_result import summary  # noqa: E402


def build_command(cfg, name, session_id, model=None, budget=None):
    cmd = list(cfg.command) + ["-p", "--output-format", "stream-json", "--verbose",
                               "--session-id", session_id, "-n", cfg.name_prefix + name]
    model = model or cfg.model
    if model:
        cmd += ["--model", model]
    budget = cfg.max_budget_usd if budget is None else budget
    if budget:
        cmd += ["--max-budget-usd", f"{budget:g}"]
    cmd += cfg.permission_args + cfg.extra_args
    return cmd


def main(argv=None):
    p = argparse.ArgumentParser(description="Start one headless worker from <briefs_dir>/<name>.md")
    p.add_argument("name")
    p.add_argument("workdir")
    p.add_argument("--go", action="store_true", help="really run (otherwise print the plan)")
    p.add_argument("--model")
    p.add_argument("--budget", type=float, help="max USD for this run (overrides kit.toml)")
    p.add_argument("--config")
    p.add_argument("--overwrite", action="store_true", help="replace an existing log")
    a = p.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")

    cfg = kitconfig.load(a.config)
    brief, workdir = cfg.brief(a.name), Path(a.workdir).resolve()
    log, err = cfg.log(a.name), cfg.err(a.name)
    problems = []
    if not brief.is_file():
        problems.append(f"no brief at {brief}")
    if not workdir.is_dir():
        problems.append(f"no workdir at {workdir}")
    if log.exists() and log.stat().st_size and not a.overwrite:
        problems.append(f"{log} already holds a run (its cost record); pass --overwrite to replace it")
    session_id = str(uuid.uuid4())
    cmd = build_command(cfg, a.name, session_id, a.model, a.budget)

    print(f"config:  {cfg.source}")
    print(f"brief:   {brief}  (sent on stdin)")
    print(f"workdir: {workdir}")
    print(f"log:     {log}")
    print(f"session: {session_id}  -> {cfg.session_file(a.name)}")
    print("command: " + " ".join(cmd))
    if problems:
        for pr in problems:
            print("REFUSED: " + pr)
        return 2
    if not a.go:
        print("dry run: nothing started. Add --go.")
        return 0

    # Resolve the program here, in our own folder, never in the workdir: Windows looks in the
    # current directory before PATH, so a claude.exe inside a worktree could run instead.
    exe = shutil.which(cmd[0])
    if not exe:
        print(f"REFUSED: {cmd[0]} is not on PATH")
        return 2
    cmd[0] = exe
    cfg.logs_dir.mkdir(parents=True, exist_ok=True)
    cfg.session_file(a.name).write_text(session_id + "\n", encoding="utf-8")
    with open(brief, "rb") as fin, open(log, "wb") as fout, open(err, "wb") as ferr:
        rc = subprocess.run(cmd, stdin=fin, stdout=fout, stderr=ferr, cwd=workdir).returncode
    print(f"exit={rc}")
    print(summary(log))
    return rc


if __name__ == "__main__":
    sys.exit(main())
