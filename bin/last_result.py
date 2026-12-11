# /// script
# requires-python = ">=3.11"
# ///
"""Print a worker's final result, cost, turns and minutes from its stream-json log.

Usage:
    uv run bin/last_result.py <name>            (looks in logs_dir from kit.toml)
    uv run bin/last_result.py <path/to/log.jsonl>

What it promises:
    The LAST `result` line's text, then one line: is_error, cost_usd, turns, minutes.
    Exit 0 = a result that is not an error; 1 = the result is an error; 3 = no result line
    (still running, crashed or killed). It never says "done" for a log without a result.

Rulebook: `claude -p --output-format stream-json` ends a run with one {"type": "result", ...}
line carrying result, is_error, total_cost_usd, num_turns, duration_ms. total_cost_usd is
API-equivalent on a subscription, not money charged.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kitconfig  # noqa: E402


def summary(log_path):
    found = kitconfig.results(log_path)
    if not found:
        return "NO RESULT LINE (worker still running, crashed, or killed)"
    r = found[-1]
    minutes = round((r.get("duration_ms") or 0) / 60000, 1)
    return (f"{r.get('result', '')}\n--- is_error {r.get('is_error')}  cost_usd {r.get('total_cost_usd')}  "
            f"turns {r.get('num_turns')}  min {minutes}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if not argv:
        print(__doc__)
        return 2
    target = Path(argv[0])
    log = target if target.suffix == ".jsonl" else kitconfig.load(argv[1] if len(argv) > 1 else None).log(argv[0])
    print(summary(log))
    found = kitconfig.results(log)
    if not found:
        return 3
    return 1 if found[-1].get("is_error") else 0


if __name__ == "__main__":
    sys.exit(main())
