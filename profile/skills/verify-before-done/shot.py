# /// script
# requires-python = ">=3.9"
# dependencies = ["pillow"]
# ///
"""Headless screenshots of a page at exact widths, including widths under 500 px.

What it promises:
    For each WIDTHxHEIGHT, one PNG of exactly that size, laid out at exactly that CSS width,
    from a headless Edge or Chrome that never opens a window on screen. The page is rendered
    inside an <iframe> of the exact size in a bigger window, then cropped: headless Edge clamps
    windows under ~492 px, and even a 1280-px window lays pages out at 1256 px (measured).
    Each shot gets a fresh, throwaway browser profile; a shot that doesn't appear is retried
    up to 4 times. It prints one line per shot: "ok <file>" or "FAIL <size>". Exit 1 if any
    failed: a missing picture must never look like a taken one.

What it refuses:
    Nothing is sent anywhere; it only loads the URL you give.

Usage:
    uv run shot.py <url> --out <dir> [--sizes 1280x900 390x844] [--name page] [--dark]
                   [--budget-ms 15000] [--browser <path to msedge/chrome>] [--no-frame]

Rulebook: Chromium's headless flags --headless, --screenshot, --window-size,
--virtual-time-budget, --user-data-dir, --hide-scrollbars, and
--blink-settings=preferredColorScheme=0 (dark) / 1 (light). The ~492 px clamp and the
late-written PNG were measured on Windows 10 with Edge (Dec 2026); see STATUS.md for this
kit's own measurement.
"""

import argparse
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse

MIN_LAYOUT_WIDTH = 500  # headless Edge won't lay a window out narrower than ~492 px
WINDOW_MARGIN = 60      # room around the iframe: the window's layout width is ~24 px under its size
FRAME_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>frame</title></head>
<body style="margin:0;background:#777">
<iframe id="f" style="border:0;display:block"></iframe>
<script>
  var q = new URLSearchParams(location.search), f = document.getElementById("f");
  f.style.width = q.get("w") + "px"; f.style.height = q.get("h") + "px"; f.src = q.get("src");
</script>
</body></html>
"""

CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "microsoft-edge", "microsoft-edge-stable", "google-chrome", "google-chrome-stable",
    "chromium", "chromium-browser",
]


def find_browser(explicit):
    if explicit:
        return explicit
    for c in CANDIDATES:
        if os.path.isfile(c):
            return c
        found = shutil.which(c)
        if found:
            return found
    sys.exit("shot: no Edge or Chrome found; pass --browser <path>")


def shoot(browser, url, png, win_w, win_h, budget_ms, dark, tmp_root):
    for attempt in range(1, 5):
        profile = tempfile.mkdtemp(prefix="profile-{}-".format(attempt), dir=tmp_root)
        cmd = [browser, "--headless", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
               "--user-data-dir=" + profile, "--window-size={},{}".format(win_w, win_h),
               "--virtual-time-budget={}".format(budget_ms), "--screenshot=" + str(png)]
        if dark is not None:
            cmd.append("--blink-settings=preferredColorScheme={}".format(0 if dark else 1))
        cmd.append(url)
        if png.exists():
            png.unlink()
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
        for _ in range(40):  # the PNG can appear after the browser returns
            if png.exists() and png.stat().st_size > 0:
                time.sleep(0.3)
                return True
            time.sleep(0.5)
    return False


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("url")
    p.add_argument("--out", required=True)
    p.add_argument("--sizes", nargs="+", default=["1280x900", "390x844"])
    p.add_argument("--name", default="page")
    p.add_argument("--dark", action="store_true", help="prefer the dark colour scheme")
    p.add_argument("--light", action="store_true", help="prefer the light colour scheme")
    p.add_argument("--budget-ms", type=int, default=15000)
    p.add_argument("--browser")
    p.add_argument("--no-frame", action="store_true",
                   help="shoot the page directly (the layout width will NOT be exact)")
    a = p.parse_args()
    from PIL import Image  # imported late so --help works without Pillow

    browser = find_browser(a.browser)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    dark = True if a.dark else (False if a.light else None)
    tmp_root = tempfile.mkdtemp(prefix="shot-")
    frame = pathlib.Path(tmp_root) / "frame.html"
    frame.write_text(FRAME_HTML, encoding="utf-8")
    failed = 0
    try:
        for size in a.sizes:
            w, h = (int(x) for x in size.lower().split("x"))
            final = out / "{}-{}x{}{}.png".format(a.name, w, h, "-dark" if a.dark else "")
            if a.no_frame:
                ok = shoot(browser, a.url, final, w, h, a.budget_ms, dark, tmp_root)
            else:
                # The page lives in an iframe of exactly w x h CSS px at the top-left corner of a
                # bigger window; the picture is cropped to w x h. This is the only way to get an
                # exact layout width: below ~492 px the window is clamped, and even a 1280-px
                # window laid the page out at 1256 px (both measured 2026-12-11, STATUS.md).
                query = urllib.parse.urlencode({"w": w, "h": h, "src": a.url})
                url = frame.as_uri() + "?" + query
                raw = out / (final.stem + ".raw.png")
                ok = shoot(browser, url, raw, max(w + WINDOW_MARGIN, MIN_LAYOUT_WIDTH + WINDOW_MARGIN),
                           h + 120, a.budget_ms, dark, tmp_root)
                if ok:
                    with Image.open(raw) as im:
                        im.crop((0, 0, w, h)).save(final)
                    raw.unlink()
            print("{} {}".format("ok  " if ok else "FAIL", final if ok else size))
            failed += 0 if ok else 1
    finally:
        time.sleep(1)
        shutil.rmtree(tmp_root, ignore_errors=True)  # the browser may still hold profile files
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
