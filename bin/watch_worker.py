# /// script
# requires-python = ">=3.11"
# ///
"""Watch a headless worker live: what it says, which tools it runs, what the run cost.

Usage (in your own terminal):
    uv run bin/watch_worker.py <name>          follow <logs_dir>/<name>.jsonl as it grows
    uv run bin/watch_worker.py <name> --once   print what is there now, then stop

What it promises:
    Read-only. One short line per event: "say:" for text, "tool:" for a tool call with its
    command / file / pattern, and a DONE line with cost, turns, minutes and is_error.
    It never prints file contents or tool output in full.
    Follow mode stops by itself after the result line, or with Ctrl+C.

Rulebook: stream-json lines from `claude -p --output-format stream-json --verbose`:
{"type": "assistant", "message": {"content": [{"type": "text"|"tool_use", ...}]}} and a final
{"type": "result", ...}.
"""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kitconfig  # noqa: E402


def short(text, n=140):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1] + "…"


def describe(event):
    """Lines to print for one stream-json event (maybe none)."""
    out = []
    kind = event.get("type")
    if kind == "assistant":
        for c in (event.get("message") or {}).get("content") or []:
            if c.get("type") == "text" and (c.get("text") or "").strip():
                out.append(f"  say:  {short(c['text'])}")
            elif c.get("type") == "tool_use":
                inp = c.get("input") or {}
                what = (inp.get("command") or inp.get("file_path") or inp.get("pattern")
                        or inp.get("description") or inp.get("url") or "")
                out.append(f"  tool: {c.get('name')}: {short(what, 110)}")
    elif kind == "result":
        cost = event.get("total_cost_usd") or 0
        minutes = (event.get("duration_ms") or 0) / 60000
        out.append(f"=== DONE  cost ${kitconfig.money(cost)}  turns {event.get('num_turns')}  {minutes:.1f} min  "
                   f"is_error={event.get('is_error')} ===")
    return out


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("name")
    p.add_argument("--once", action="store_true")
    p.add_argument("--config")
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    log = kitconfig.load(a.config).log(a.name)
    print(f"watching {log}" + ("" if a.once else "  (Ctrl+C to stop)"))
    if a.once and not log.exists():
        print("no log yet")
        return 3
    while not log.exists():
        time.sleep(1)
    with open(log, encoding="utf-8", errors="replace") as f:
        while True:
            line = f.readline()
            if not line:
                if a.once:
                    return 0
                time.sleep(0.5)
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            for text in describe(event):
                print(text, flush=True)
            if event.get("type") == "result" and not a.once:
                return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
