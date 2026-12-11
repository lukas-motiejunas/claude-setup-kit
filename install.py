"""Install the setup kit's Claude Code profile into a Claude config dir. Dry run by default.

What it promises:
    - Target dir, first match wins: --config-dir DIR, then $CLAUDE_CONFIG_DIR, then ~/.claude.
      It prints which one it chose and why.
    - Without --apply it writes NOTHING. It prints the plan and the settings.json diff.
    - With --apply, every file it would change is first copied to
      <target>/setup-kit-backups/<timestamp>/<same relative path>.
    - settings.json is MERGED, never clobbered:
        * a key you have keeps your value (the kit's value is shown as "kit suggests");
        * lists (permissions.allow/ask/deny) gain the kit's missing entries, yours stay first;
        * hooks: a kit hook is added only if no hook of yours already runs the same script.
      An existing settings.json that is not valid JSON stops the install (exit 2); fix it first.
    - CLAUDE.md: installed if you have none. If yours differs, yours stays and the kit's goes
      beside it as CLAUDE.setup-kit.md, for you to merge by hand (--replace-claude-md replaces
      it, after the backup).
    - hooks/ and skills/: the kit owns these files and updates them (after the backup).
    - Prerequisites (git, uv, Python, Claude Code, gh, scrub) are checked; missing ones are
      listed with their install commands.
    - --install-scrub SOURCE runs `uv tool install SOURCE` after asking (--yes skips the question).
    - --plugins runs the `claude plugin ...` commands from profile/plugins.json against the
      target dir (needs network; dry run prints them).
    - After --apply, if `claude` is on PATH, `claude doctor` is run against the target dir and
      any "Invalid settings" it reports are printed. `claude -p` silently ignores a settings
      file that fails validation, so this check is not optional by default (--no-doctor skips).

What it refuses:
    - To write anything without --apply.
    - To overwrite an unparseable settings.json.
    - A hook Python older than 3.8.

Rulebook: standard library only; runs on Python 3.8+ on Windows and Linux. Paths written into
settings.json use forward slashes, which every shell Claude Code may use accepts.
"""

import argparse
import datetime
import difflib
import json
import os
import platform
import shutil
import subprocess
import sys

KIT = os.path.dirname(os.path.abspath(__file__))
PROFILE = os.path.join(KIT, "profile")
BACKUP_DIR_NAME = "setup-kit-backups"
HOOK_FILES_SKIP = ("test_",)  # test files stay in the kit


# ---------------------------------------------------------------- target and python

def resolve_target(cli_value, env=None):
    """Return (path, reason)."""
    env = os.environ if env is None else env
    if cli_value:
        return os.path.abspath(os.path.expanduser(cli_value)), "--config-dir"
    if env.get("CLAUDE_CONFIG_DIR"):
        return os.path.abspath(os.path.expanduser(env["CLAUDE_CONFIG_DIR"])), "CLAUDE_CONFIG_DIR"
    return os.path.join(os.path.expanduser("~"), ".claude"), "the default (~/.claude)"


def default_hook_python():
    """A Python that outlives this run: the base interpreter when we run inside a venv
    (uv's throwaway environments live in a cache that can be cleaned)."""
    if sys.prefix != getattr(sys, "base_prefix", sys.prefix):
        base = getattr(sys, "_base_executable", None)
        if base and os.path.isfile(base):
            return base
    return sys.executable


def python_version(path):
    try:
        out = subprocess.run([path, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    try:
        major, minor = out.stdout.strip().split(".")
        return int(major), int(minor)
    except ValueError:
        return None


def fwd(path):
    return os.path.abspath(path).replace("\\", "/")


# ---------------------------------------------------------------- settings merge

def render_template(value, subs):
    """Replace {{NAME}} in every string of a JSON value."""
    if isinstance(value, str):
        for k, v in subs.items():
            value = value.replace("{{" + k + "}}", v)
        return value
    if isinstance(value, list):
        return [render_template(v, subs) for v in value]
    if isinstance(value, dict):
        return {k: render_template(v, subs) for k, v in value.items()}
    return value


def script_of(command):
    """The .py file name a hook command runs, e.g. 'question_gate.py'; None if none."""
    for part in command.replace('"', " ").replace("'", " ").split():
        if part.endswith(".py"):
            return os.path.basename(part.replace("\\", "/"))
    return None


def merge_hooks(user_hooks, kit_hooks, notes):
    merged = json.loads(json.dumps(user_hooks))
    for event, kit_groups in kit_hooks.items():
        groups = merged.setdefault(event, [])
        for kit_group in kit_groups:
            matcher = kit_group.get("matcher")
            for kit_hook in kit_group.get("hooks", []):
                kit_cmd = kit_hook.get("command", "")
                kit_script = script_of(kit_cmd)
                existing = [h for g in groups for h in g.get("hooks", [])
                            if h.get("command") == kit_cmd
                            or (kit_script and script_of(h.get("command", "")) == kit_script)]
                if existing:
                    if all(h.get("command") != kit_cmd for h in existing):
                        notes.append("kept yours: hooks.{} already runs {} (your command: {})".format(
                            event, kit_script, existing[0].get("command")))
                    continue
                target_group = next((g for g in groups if g.get("matcher") == matcher), None)
                if target_group is None:
                    target_group = {"matcher": matcher, "hooks": []} if matcher is not None else {"hooks": []}
                    groups.append(target_group)
                target_group.setdefault("hooks", []).append(kit_hook)
                notes.append("added: hooks.{}{} -> {}".format(
                    event, "[{}]".format(matcher) if matcher else "", kit_script or kit_cmd))
    return merged


def merge(user, kit, notes, path=""):
    """Merge kit settings into user settings. The user's values win; see the module doc."""
    merged = dict(user)
    for key, kit_value in kit.items():
        here = path + "." + key if path else key
        if key not in user:
            merged[key] = kit_value
            notes.append("added: {}".format(here))
            continue
        user_value = user[key]
        if here == "hooks" and isinstance(user_value, dict) and isinstance(kit_value, dict):
            merged[key] = merge_hooks(user_value, kit_value, notes)
        elif isinstance(user_value, dict) and isinstance(kit_value, dict):
            merged[key] = merge(user_value, kit_value, notes, here)
        elif isinstance(user_value, list) and isinstance(kit_value, list):
            extra = [v for v in kit_value if v not in user_value]
            merged[key] = user_value + extra
            if extra:
                notes.append("added to {}: {}".format(here, ", ".join(json.dumps(v) for v in extra)))
        elif user_value != kit_value:
            notes.append("kept yours: {} = {} (kit suggests {})".format(
                here, json.dumps(user_value), json.dumps(kit_value)))
    return merged


def api_key_warnings(user_settings, env=None):
    env = os.environ if env is None else env
    warnings = []
    names = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
    settings_env = user_settings.get("env") if isinstance(user_settings.get("env"), dict) else {}
    for name in names:
        if name in settings_env:
            warnings.append("{} is set in settings.json \"env\". On a subscription PC remove it: "
                            "Claude Code may bill that key instead.".format(name))
        if env.get(name):
            warnings.append("{} is set in this shell's environment. On a subscription PC unset it "
                            "(and remove it from your shell profile).".format(name))
    return warnings


# ---------------------------------------------------------------- the plan

class Action(object):
    def __init__(self, kind, rel, src=None, content=None, note=""):
        self.kind = kind          # new | update | same | keep-yours | merge
        self.rel = rel            # path relative to the target dir
        self.src = src            # kit file to copy, or None when content is given
        self.content = content    # text to write instead of copying src
        self.note = note


def kit_files():
    """(relative path in target, absolute kit path) for hooks and skills."""
    out = []
    for sub in ("hooks", "skills"):
        root = os.path.join(PROFILE, sub)
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for name in sorted(filenames):
                if sub == "hooks" and (name.startswith(HOOK_FILES_SKIP) or not name.endswith(".py")):
                    continue
                full = os.path.join(dirpath, name)
                rel = os.path.relpath(full, PROFILE).replace("\\", "/")
                out.append((rel, full))
    return out


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def plan(target, hook_python, replace_claude_md=False):
    """Return (actions, settings_diff_lines, notes, warnings). Writes nothing."""
    actions, notes, warnings = [], [], []

    for rel, src in kit_files():
        dst = os.path.join(target, rel)
        if not os.path.exists(dst):
            actions.append(Action("new", rel, src=src))
        elif read_bytes(dst) == read_bytes(src):
            actions.append(Action("same", rel, src=src))
        else:
            actions.append(Action("update", rel, src=src, note="kit-owned file; yours is backed up"))

    claude_src = os.path.join(PROFILE, "CLAUDE.md")
    claude_dst = os.path.join(target, "CLAUDE.md")
    if not os.path.exists(claude_dst):
        actions.append(Action("new", "CLAUDE.md", src=claude_src))
    elif read_bytes(claude_dst) == read_bytes(claude_src):
        actions.append(Action("same", "CLAUDE.md", src=claude_src))
    elif replace_claude_md:
        actions.append(Action("update", "CLAUDE.md", src=claude_src, note="--replace-claude-md"))
    else:
        actions.append(Action("keep-yours", "CLAUDE.md", note="yours stays; merge by hand from CLAUDE.setup-kit.md"))
        side = os.path.join(target, "CLAUDE.setup-kit.md")
        kind = "same" if os.path.exists(side) and read_bytes(side) == read_bytes(claude_src) else (
            "update" if os.path.exists(side) else "new")
        actions.append(Action(kind, "CLAUDE.setup-kit.md", src=claude_src))

    with open(os.path.join(PROFILE, "settings.json"), encoding="utf-8") as f:
        kit_settings = render_template(json.load(f), {"PYTHON": fwd(hook_python), "CONFIG_DIR": fwd(target)})
    settings_path = os.path.join(target, "settings.json")
    user_settings, before = {}, ""
    if os.path.exists(settings_path):
        with open(settings_path, encoding="utf-8") as f:
            before = f.read()
        try:
            user_settings = json.loads(before) if before.strip() else {}
        except ValueError as e:
            raise SystemExit("install: {} is not valid JSON ({}). Nothing was changed. Fix it first."
                             .format(settings_path, e))
        if not isinstance(user_settings, dict):
            raise SystemExit("install: {} does not hold a JSON object. Nothing was changed.".format(settings_path))
    merged = merge(user_settings, kit_settings, notes)
    after = json.dumps(merged, indent=2, ensure_ascii=False) + "\n"
    warnings += api_key_warnings(user_settings)
    if not os.path.exists(settings_path):
        actions.append(Action("new", "settings.json", content=after))
    elif json.loads(before or "{}") == merged:
        actions.append(Action("same", "settings.json", note="already holds everything the kit adds"))
    else:
        actions.append(Action("merge", "settings.json", content=after))
    diff = list(difflib.unified_diff(before.splitlines(), after.splitlines(),
                                     "settings.json (now)", "settings.json (after)", lineterm=""))
    if os.path.exists(settings_path) and json.loads(before or "{}") == merged:
        diff = []
    return actions, diff, notes, warnings


def apply(actions, target, stamp):
    backup_root = os.path.join(target, BACKUP_DIR_NAME, stamp)
    for a in actions:
        if a.kind in ("same", "keep-yours"):
            continue
        dst = os.path.join(target, a.rel)
        if os.path.exists(dst):
            bak = os.path.join(backup_root, a.rel)
            os.makedirs(os.path.dirname(bak), exist_ok=True)
            shutil.copy2(dst, bak)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if a.content is not None:
            with open(dst, "w", encoding="utf-8", newline="\n") as f:
                f.write(a.content)
        else:
            shutil.copyfile(a.src, dst)
    os.makedirs(os.path.join(target, "notes"), exist_ok=True)
    return backup_root if os.path.isdir(backup_root) else None


# ---------------------------------------------------------------- prerequisites

INSTALL_HINTS = {
    # Windows commands: winget ids as used by their projects. Linux: the projects' own docs.
    "git": {"Windows": "winget install --id Git.Git -e",
            "Linux": "sudo apt install git"},
    "uv": {"Windows": "winget install astral-sh.uv   (or: powershell -ExecutionPolicy ByPass -c \"irm https://astral.sh/uv/install.ps1 | iex\")",
           "Linux": "curl -LsSf https://astral.sh/uv/install.sh | sh"},
    "python": {"Windows": "uv python install 3.13",
               "Linux": "uv python install 3.13"},
    "claude": {"Windows": "irm https://claude.ai/install.ps1 | iex   (PowerShell; from the docs as recalled, unverified here: check code.claude.com/docs)",
               "Linux": "curl -fsSL https://claude.ai/install.sh | bash   (from the docs as recalled, unverified here)"},
    "gh": {"Windows": "winget install --id GitHub.cli -e",
           "Linux": "sudo apt install gh   (Ubuntu's package; GitHub's own apt repo has newer versions)"},
    "scrub": {"Windows": "uv tool install <path to your scrub checkout>   (or: install.py --install-scrub <path> --apply)",
              "Linux": "uv tool install <path to your scrub checkout>"},
}


def tool_version(cmd):
    exe = shutil.which(cmd[0])
    if not exe:
        return None
    try:
        out = subprocess.run([exe] + cmd[1:], capture_output=True, text=True, timeout=60,
                             encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return None
    text = (out.stdout or out.stderr).strip().splitlines()
    return text[0] if text else "(no output)"


def check_prereqs(hook_python):
    system = "Windows" if platform.system() == "Windows" else "Linux"
    rows = []
    for name, cmd, required in (
        ("git", ["git", "--version"], True),
        ("uv", ["uv", "--version"], True),
        ("claude", ["claude", "--version"], True),
        ("gh", ["gh", "--version"], False),
        ("scrub", ["scrub", "--version"], False),
    ):
        rows.append((name, tool_version(cmd), required))
    hv = python_version(hook_python)
    rows.insert(2, ("python", "{}.{} at {}".format(hv[0], hv[1], hook_python) if hv else None, True))
    missing = []
    print("Prerequisites:")
    for name, version, required in rows:
        tag = "ok     " if version else ("MISSING" if required else "absent ")
        print("  {} {:<7} {}".format(tag, name, version or ("(required)" if required else "(optional)")))
        if not version:
            missing.append(name)
            print("            install: {}".format(INSTALL_HINTS[name][system]))
    if hv and hv < (3, 8):
        print("  The hook Python must be 3.8 or newer.")
        missing.append("python")
    return missing


# ---------------------------------------------------------------- scrub, plugins, doctor

def ask_yes(question, assume_yes):
    if assume_yes:
        print(question + " [y/N] y (--yes)")
        return True
    try:
        return input(question + " [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def install_scrub(source, do_apply, assume_yes):
    cmd = ["uv", "tool", "install", source]
    print("scrub: would run: {}".format(" ".join(cmd)))
    if not do_apply:
        return 0
    if not ask_yes("Install scrub with uv now?", assume_yes):
        print("scrub: not installed (no confirmation).")
        return 0
    uv = shutil.which("uv")
    if not uv:
        print("scrub: uv is missing; install uv first.")
        return 1
    return subprocess.run([uv] + cmd[1:]).returncode


def plugin_commands():
    with open(os.path.join(PROFILE, "plugins.json"), encoding="utf-8") as f:
        spec = json.load(f)
    cmds = [["claude", "plugin", "marketplace", "add", m["source"]] for m in spec.get("marketplaces", [])]
    cmds += [["claude", "plugin", "install", p["id"]] for p in spec.get("plugins", []) if p.get("default", True)]
    return cmds


def run_plugins(target, do_apply):
    env = dict(os.environ, CLAUDE_CONFIG_DIR=target)
    status = 0
    for cmd in plugin_commands():
        print("plugins: {}{}".format("" if do_apply else "would run: ", " ".join(cmd)))
        if do_apply:
            exe = shutil.which("claude")
            if not exe:
                print("plugins: claude is not on PATH")
                return 1
            rc = subprocess.run([exe] + cmd[1:], env=env).returncode
            if rc != 0:
                print("plugins: that command exited {}".format(rc))
                status = rc
    return status


def run_doctor(target):
    exe = shutil.which("claude")
    if not exe:
        print("doctor: skipped, claude is not on PATH (settings not validated).")
        return None
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_CODE_") and k != "CLAUDECODE"}
    env["CLAUDE_CONFIG_DIR"] = target
    try:
        out = subprocess.run([exe, "doctor"], env=env, capture_output=True, text=True, encoding="utf-8",
                             errors="replace", stdin=subprocess.DEVNULL, timeout=120).stdout
    except (OSError, subprocess.SubprocessError) as e:
        print("doctor: could not run: {}".format(e))
        return None
    start = out.find("Invalid settings")
    if start < 0:
        print("doctor: `claude doctor` reports no invalid settings for {}.".format(target))
        return True
    end = out.find("\n\n", start)
    print("doctor: `claude doctor` found problems:\n" + out[start:end if end > 0 else None])
    return False


# ---------------------------------------------------------------- main

def main(argv=None):
    p = argparse.ArgumentParser(description="Install the setup kit's Claude Code profile. Dry run unless --apply.")
    p.add_argument("--config-dir", help="target Claude config dir (default: $CLAUDE_CONFIG_DIR, else ~/.claude)")
    p.add_argument("--apply", action="store_true", help="really write (otherwise: dry run)")
    p.add_argument("--hook-python", help="the Python that runs the hooks (default: this one, or its base)")
    p.add_argument("--replace-claude-md", action="store_true", help="replace your CLAUDE.md (backed up first)")
    p.add_argument("--install-scrub", metavar="SOURCE", help="uv tool install SOURCE (a scrub checkout path)")
    p.add_argument("--plugins", action="store_true", help="add the marketplaces and plugins in profile/plugins.json")
    p.add_argument("--yes", action="store_true", help="answer yes to confirmations")
    p.add_argument("--no-doctor", action="store_true", help="skip `claude doctor` after --apply")
    p.add_argument("--skip-prereqs", action="store_true", help="don't check prerequisites")
    args = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    target, why = resolve_target(args.config_dir)
    hook_python = os.path.abspath(args.hook_python) if args.hook_python else default_hook_python()
    print("Target config dir: {}  (chosen by {})".format(target, why))
    print("Hook Python:       {}".format(hook_python))
    print("Mode:              {}".format("APPLY" if args.apply else "dry run (nothing is written; add --apply)"))
    print()

    missing = [] if args.skip_prereqs else check_prereqs(hook_python)
    hv = python_version(hook_python)
    if not hv or hv < (3, 8):
        print("install: the hook Python {} is not usable (need 3.8+). Use --hook-python.".format(hook_python))
        return 2
    print()

    actions, diff, notes, warnings = plan(target, hook_python, args.replace_claude_md)
    print("Plan:")
    for a in actions:
        print("  {:<10} {}{}".format(a.kind, a.rel, "  ({})".format(a.note) if a.note else ""))
    if notes:
        print("\nsettings.json merge:")
        for n in notes:
            print("  " + n)
    if diff:
        print("\nsettings.json diff:")
        print("\n".join(diff))
    for w in warnings:
        print("\nWARNING: " + w)

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    status = 0
    if args.apply:
        backup = apply(actions, target, stamp)
        print("\nWritten. Backups of replaced files: {}".format(backup or "none (nothing was replaced)"))
    else:
        print("\nDry run: nothing was written.")

    if args.install_scrub:
        status = install_scrub(args.install_scrub, args.apply, args.yes) or status
    if args.plugins:
        status = run_plugins(target, args.apply) or status
    if args.apply and not args.no_doctor:
        if run_doctor(target) is False:
            status = status or 1
    if missing:
        print("\nMissing prerequisites: {}. See the install lines above.".format(", ".join(missing)))
    return status


if __name__ == "__main__":
    sys.exit(main())
