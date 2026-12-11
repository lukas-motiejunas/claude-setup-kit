"""A fake `uv` for the tests: records the call to $FAKE_UV_RECORD and succeeds."""

import json
import os
import sys

path = os.environ.get("FAKE_UV_RECORD")
if path:
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"argv": ["uv"] + sys.argv[1:], "stdin": "", "cwd": os.getcwd()}) + "\n")
if sys.argv[1:2] == ["--version"]:
    print("uv 0.0.0-fake")
else:
    print("fake uv ok")
