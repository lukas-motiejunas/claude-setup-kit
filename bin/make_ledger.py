# /// script
# requires-python = ">=3.11"
# ///
"""Rebuild the cost ledger from each worker's own result lines. Measured, never estimated.

Usage:
    uv run bin/make_ledger.py            writes [ledger] output from kit.toml and prints it
    uv run bin/make_ledger.py --print    prints only

What it promises:
    One row per worker: API-equivalent USD, turns, wall-clock minutes, from its log in
    logs_dir. Workers come from [ledger.tasks] (name = what it did), or every *.jsonl when that
    table is empty. A worker with no result line is listed as "no result line", never as 0.
    A resumed worker writes one result line per segment: total_cost_usd is cumulative for the
    session, so the MAX is taken; turns and duration are per segment, so they are SUMMED.

Rulebook: the `result` line of `claude -p --output-format stream-json` (see last_result.py).
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kitconfig  # noqa: E402


def rows(cfg):
    names = list(cfg.ledger_tasks) or sorted(p.stem for p in cfg.logs_dir.glob("*.jsonl"))
    out = []
    for name in names:
        found = kitconfig.results(cfg.log(name))
        what = cfg.ledger_tasks.get(name, "")
        if not found:
            out.append((name, what, None, None, None))
            continue
        cost = max(r.get("total_cost_usd") or 0 for r in found)
        turns = sum(r.get("num_turns") or 0 for r in found)
        minutes = round(sum(r.get("duration_ms") or 0 for r in found) / 60000, 1)
        out.append((name, what, cost, turns, minutes))
    return out


def render(cfg, table):
    lines = [f"# {cfg.ledger_title}", "",
             "Cost is the CLI's `total_cost_usd`: API-equivalent on a subscription plan, not money "
             "charged. Minutes are wall clock.", "",
             "| Worker run | What | API-equivalent USD | Turns | Minutes |", "|---|---|---|---|---|"]
    for name, what, cost, turns, minutes in table:
        if cost is None:
            lines.append(f"| {name} | {what} | no result line | | |")
        else:
            lines.append(f"| {name} | {what} | {kitconfig.money(cost)} | {turns} | {minutes} |")
    measured = [r for r in table if r[2] is not None]
    lines.append(f"| **total** | | **{kitconfig.money(sum(r[2] for r in measured))}** | **{sum(r[3] for r in measured)}** "
                 f"| **{sum(r[4] for r in measured):.0f}** |")
    if cfg.ledger_notes:
        lines.append("")
        lines += cfg.ledger_notes
    return "\n".join(lines) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--print", action="store_true", help="print only, don't write the file")
    p.add_argument("--config")
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cfg = kitconfig.load(a.config)
    text = render(cfg, rows(cfg))
    if not a.print:
        cfg.ledger_output.parent.mkdir(parents=True, exist_ok=True)
        cfg.ledger_output.write_text(text, encoding="utf-8", newline="\n")
        print(f"written: {cfg.ledger_output}")
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
