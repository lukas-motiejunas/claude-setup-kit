"""A fake `claude` for the tests. It never contacts anything.

Behaviour:
    claude -p ... --output-format stream-json ...   reads the prompt from stdin, writes an
        init line, one assistant text line, one tool_use line and a result line. The result
        cost comes from $FAKE_CLAUDE_COST (default 0.42); $FAKE_CLAUDE_ERROR=1 makes it an error.
    claude doctor                                    prints a doctor report; when
        $FAKE_DOCTOR_INVALID is set, it includes an "Invalid settings" section with that text.
    claude plugin ...                                 prints "fake plugin ok".
    Every call appends {"argv": [...], "stdin": "...", "cwd": "..."} as one JSON line to
    $FAKE_CLAUDE_RECORD, if set, so tests can check exactly what was run.
"""

import json
import os
import sys


def record(stdin_text):
    path = os.environ.get("FAKE_CLAUDE_RECORD")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"argv": sys.argv[1:], "stdin": stdin_text, "cwd": os.getcwd(),
                                "config_dir": os.environ.get("CLAUDE_CONFIG_DIR")}) + "\n")


def main():
    args = sys.argv[1:]
    if args[:1] == ["doctor"]:
        record("")
        print("Claude Code doctor\n\nRunning: fake\n")
        if os.environ.get("FAKE_DOCTOR_INVALID"):
            print("Invalid settings\n- settings.json > " + os.environ["FAKE_DOCTOR_INVALID"] + "\n")
        print("0 warnings found")
        return 0
    if args[:1] == ["plugin"]:
        record("")
        print("fake plugin ok")
        return 0
    if "-p" in args:
        prompt = sys.stdin.read()
        record(prompt)
        sid = args[args.index("--session-id") + 1] if "--session-id" in args else "no-session"
        is_error = os.environ.get("FAKE_CLAUDE_ERROR") == "1"
        lines = [
            {"type": "system", "subtype": "init", "session_id": sid},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Reading the brief."}]}},
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Bash", "input": {"command": "git status --short"}}]}},
            {"type": "result", "subtype": "success", "is_error": is_error,
             "result": "FAKE RESULT for: " + prompt.strip().splitlines()[0] if prompt.strip() else "FAKE RESULT",
             "total_cost_usd": float(os.environ.get("FAKE_CLAUDE_COST", "0.42")),
             "num_turns": 3, "duration_ms": 90000, "session_id": sid},
        ]
        for line in lines:
            print(json.dumps(line), flush=True)
        sys.stderr.write("fake stderr line\n")
        return 1 if is_error else 0
    record("")
    print("fake claude: unsupported call " + " ".join(args), file=sys.stderr)
    return 64


if __name__ == "__main__":
    sys.exit(main())
