# /// script
# requires-python = ">=3.9"
# ///
"""Use one person's GitHub token for gh and git, per repo, without the token being printed,
copied or stored anywhere new.

Promises:
  - The token stays in the file its owner chose. It is read at the moment a command needs it,
    into the child process only (gh gets it as GH_TOKEN; git gets it from the credential helper
    over a pipe). This tool never writes it to disk, to git config, or to the screen.
  - Every line of gh output is passed through a redactor: the token, if it ever appears, is
    shown as ***.
  - The git credential helper answers ONLY for https://github.com/<owner>/... where <owner> is
    the GitHub login the token belongs to (it asks GitHub once, at install). For anyone else's
    repo on the same PC it answers nothing, so git falls through and fails loudly instead of
    pushing with the wrong person's token.
  - It is switched on per repo (`enable`), in that repo's own .git/config. Global git config
    and other repos are never touched.
  - Several people or accounts can coexist: each is a "profile" (default name: default).
Refuses:
  - to run any command before its owner ran `install` for that profile (the one-time "log in");
  - a token file inside a git working tree (it would be one `git add -A` away from a commit);
  - to answer for another host, another owner, or a non-https request.

Rulebook: git-credential(1) helper protocol (key=value lines on stdin; "get" answers with
username/password); `credential.<url>.useHttpPath=true` makes git send the repo path; gh reads
GH_TOKEN from its environment (gh help environment).

Commands:
  gh_token_wrapper.py install --token-file F [--profile P]   owner runs this once; prints only the login
  gh_token_wrapper.py enable <repo> [--profile P] [--name N --email E]   per repo: helper (+ identity)
  gh_token_wrapper.py disable <repo>                          remove the helper from that repo
  gh_token_wrapper.py gh [--profile P] [--] <gh args...>      any gh command as the owner, redacted
  gh_token_wrapper.py status [--profile P]                    what is configured; never the token
  gh_token_wrapper.py uninstall [--profile P]                 forget the profile (the token file stays)
  (git itself calls `gh_token_wrapper.py credential --profile P get`; nobody runs that by hand.)

Where profiles live: $GH_TOKEN_WRAPPER_HOME, else %APPDATA%\\gh-token-wrapper on Windows,
else ~/.config/gh-token-wrapper. A profile file holds the token FILE's path and the owner,
never the token.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

HOST = "github.com"
HELPER_KEY = "credential.https://github.com.helper"
PATH_KEY = "credential.https://github.com.useHttpPath"


def home():
    if os.environ.get("GH_TOKEN_WRAPPER_HOME"):
        return Path(os.environ["GH_TOKEN_WRAPPER_HOME"])
    if os.name == "nt" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "gh-token-wrapper"
    return Path.home() / ".config" / "gh-token-wrapper"


def gh_command():
    """The gh program as a list. Tests set GH_TOKEN_WRAPPER_GH to a JSON list (a fake gh)."""
    raw = os.environ.get("GH_TOKEN_WRAPPER_GH")
    return json.loads(raw) if raw else ["gh"]


def profile_path(profile):
    if not profile.replace("-", "").replace("_", "").isalnum():
        sys.exit("gh-token-wrapper: a profile name is letters, digits, - and _ only")
    return home() / f"{profile}.json"


def load(profile):
    p = profile_path(profile)
    if not p.is_file():
        sys.exit(f"gh-token-wrapper: profile '{profile}' is not installed. Its owner runs: "
                 f"gh_token_wrapper.py install --token-file <file> --profile {profile}")
    return json.loads(p.read_text(encoding="utf-8"))


def read_token(cfg):
    try:
        tok = Path(cfg["token_file"]).read_text(encoding="utf-8").strip()
    except OSError as e:
        sys.exit(f"gh-token-wrapper: cannot read the token file ({e.__class__.__name__})")
    if not tok:
        sys.exit("gh-token-wrapper: the token file is empty")
    return tok


def redact(text, tok):
    return text.replace(tok, "***") if tok else text


def run_gh(args, tok):
    env = dict(os.environ, GH_TOKEN=tok)
    for name in ("GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "GH_HOST"):
        env.pop(name, None)  # only this token, only github.com
    return subprocess.run(gh_command() + list(args), env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def inside_git_worktree(path):
    try:
        out = subprocess.run(["git", "-C", str(path.parent), "rev-parse", "--is-inside-work-tree"],
                             capture_output=True, text=True)
    except OSError:
        return False
    return out.returncode == 0 and out.stdout.strip() == "true"


def take(args, flag, default=None):
    """Pop `--flag value` from args; return value or default."""
    if flag in args:
        i = args.index(flag)
        if i + 1 >= len(args):
            sys.exit(f"gh-token-wrapper: {flag} needs a value")
        value = args[i + 1]
        del args[i:i + 2]
        return value
    return default


# ------------------------------------------------------------------------- commands

def cmd_install(args):
    profile = take(args, "--profile", "default")
    token_file = take(args, "--token-file")
    if not token_file:
        sys.exit("gh-token-wrapper: install needs --token-file <file>")
    p = Path(token_file).expanduser().resolve()
    if not p.is_file():
        sys.exit(f"gh-token-wrapper: no such file: {p}")
    if inside_git_worktree(p):
        sys.exit(f"gh-token-wrapper: {p} is inside a git working tree. Move the token file outside "
                 "every repo first (nothing was saved).")
    if os.name != "nt" and p.stat().st_mode & 0o077:
        print(f"warning: {p} can be read by other users; consider: chmod 600 '{p}'")
    tok = p.read_text(encoding="utf-8").strip()
    r = run_gh(["api", "user", "--jq", ".login"], tok)
    if r.returncode != 0:
        sys.stderr.write(redact(r.stderr, tok))
        sys.exit("gh-token-wrapper: GitHub refused the token (nothing was saved)")
    owner = r.stdout.strip()
    target = profile_path(profile)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"token_file": str(p), "owner": owner, "host": HOST}, indent=1),
                      encoding="utf-8")
    print(f"gh-token-wrapper: profile '{profile}' installed for GitHub user '{owner}'. "
          f"The token stays only in {p}.")
    return 0


def cmd_gh(args):
    # Shape: gh [--profile P] [--] <gh args...>. Only a LEADING --profile is ours; everything
    # after it (and after an optional "--") goes to gh untouched.
    profile = "default"
    if len(args) >= 2 and args[0] == "--profile":
        profile, args = args[1], args[2:]
    if args and args[0] == "--":
        args = args[1:]
    cfg = load(profile)
    tok = read_token(cfg)
    r = run_gh(args, tok)
    sys.stdout.write(redact(r.stdout, tok))
    sys.stderr.write(redact(r.stderr, tok))
    return r.returncode


def cmd_credential(args):
    profile = take(args, "--profile", "default")
    op = args[0] if args else ""
    request = {}
    for line in sys.stdin.read().splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            request[k] = v
    if op != "get":
        return 0  # store / erase: we keep nothing, so there is nothing to do
    cfg = load(profile)
    path = request.get("path", "")
    if request.get("protocol") != "https" or request.get("host", "").lower() != cfg.get("host", HOST):
        return 0
    if not path.lower().startswith(cfg["owner"].lower() + "/"):
        return 0  # someone else's repo: answer nothing; git falls through and fails loudly
    sys.stdout.write(f"username=x-access-token\npassword={read_token(cfg)}\n")
    return 0


def git_config(repo, *args, check=True):
    return subprocess.run(["git", "-C", str(repo), "config", "--local", *args],
                          capture_output=True, text=True, check=check)


def cmd_enable(args):
    profile = take(args, "--profile", "default")
    name = take(args, "--name")
    email = take(args, "--email")
    if len(args) != 1:
        sys.exit("gh-token-wrapper: enable needs exactly one repo path")
    repo = Path(args[0]).resolve()
    cfg = load(profile)
    me = Path(__file__).resolve().as_posix()
    python = Path(sys.executable).as_posix()
    helper = f'!"{python}" "{me}" credential --profile {profile}'
    # An empty value first resets inherited helpers for this URL, so only ours answers here.
    git_config(repo, "--replace-all", HELPER_KEY, "")
    git_config(repo, "--add", HELPER_KEY, helper)
    git_config(repo, PATH_KEY, "true")
    if name:
        git_config(repo, "user.name", name)
    if email:
        git_config(repo, "user.email", email)
    print(f"gh-token-wrapper: {repo} now authenticates to github.com/{cfg['owner']}/... with profile "
          f"'{profile}' (repo-local config; global git config untouched)")
    return 0


def cmd_disable(args):
    if len(args) != 1:
        sys.exit("gh-token-wrapper: disable needs exactly one repo path")
    repo = Path(args[0]).resolve()
    git_config(repo, "--unset-all", HELPER_KEY, check=False)
    git_config(repo, "--unset-all", PATH_KEY, check=False)
    print(f"gh-token-wrapper: helper removed from {repo} (user.name/email left as they are)")
    return 0


def cmd_status(args):
    profile = take(args, "--profile", "default")
    p = profile_path(profile)
    if not p.is_file():
        print(f"profile '{profile}': not installed ({p})")
        return 0
    cfg = json.loads(p.read_text(encoding="utf-8"))
    print(f"profile '{profile}': owner '{cfg['owner']}', token file {cfg['token_file']} "
          f"(exists: {Path(cfg['token_file']).is_file()})")
    return 0


def cmd_uninstall(args):
    profile = take(args, "--profile", "default")
    p = profile_path(profile)
    if p.exists():
        p.unlink()
    print(f"gh-token-wrapper: profile '{profile}' removed. Repos enabled with it now fail to push "
          "until it is installed again; the token file was not touched.")
    return 0


COMMANDS = {"install": cmd_install, "gh": cmd_gh, "credential": cmd_credential, "enable": cmd_enable,
            "disable": cmd_disable, "status": cmd_status, "uninstall": cmd_uninstall}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if not argv or argv[0] not in COMMANDS:
        print(__doc__)
        return 2
    return COMMANDS[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main())
