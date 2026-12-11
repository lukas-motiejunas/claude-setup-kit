"""bin/gh_token_wrapper.py against a fake gh. No real token, no network.

The fake token is generated at test time, so no token-shaped string ever sits in a file.
"""

import json
import os
import secrets
import subprocess
import sys

import pytest

from conftest import BIN, FAKES, git, make_repo

WRAPPER = BIN / "gh_token_wrapper.py"


@pytest.fixture
def env(tmp_path, monkeypatch):
    token = "fake_" + secrets.token_hex(16)
    e = dict(os.environ,
             GH_TOKEN_WRAPPER_HOME=str(tmp_path / "wrapper-home"),
             GH_TOKEN_WRAPPER_GH=json.dumps([sys.executable, str(FAKES / "fake_gh.py")]),
             FAKE_GH_GOOD_TOKEN=token, FAKE_GH_LOGIN="Octo-Owner")
    token_dir = tmp_path / "secrets"  # NOT a git repo
    token_dir.mkdir()
    (token_dir / "token.txt").write_text(token + "\n", encoding="utf-8")
    return e, token, token_dir / "token.txt"


def wrap(e, *args, stdin=None):
    return subprocess.run([sys.executable, str(WRAPPER), *args], env=e, input=stdin,
                          capture_output=True, text=True, encoding="utf-8")


def install(e, token_file, profile="default"):
    return wrap(e, "install", "--token-file", str(token_file), "--profile", profile)


def test_install_saves_the_owner_and_never_the_token(env):
    e, token, token_file = env
    out = install(e, token_file)
    assert out.returncode == 0, out.stderr
    assert "Octo-Owner" in out.stdout and token not in out.stdout + out.stderr
    saved = (os.path.join(e["GH_TOKEN_WRAPPER_HOME"], "default.json"))
    text = open(saved, encoding="utf-8").read()
    assert token not in text and json.loads(text)["owner"] == "Octo-Owner"


def test_install_refuses_a_bad_token_and_redacts_it(env, tmp_path):
    e, token, token_file = env
    bad = tmp_path / "bad.txt"
    bad.write_text("fake_wrong_" + secrets.token_hex(8), encoding="utf-8")
    out = install(e, bad)
    assert out.returncode != 0 and "refused the token" in out.stderr
    assert bad.read_text() not in out.stderr and "***" in out.stderr
    assert not os.path.exists(os.path.join(e["GH_TOKEN_WRAPPER_HOME"], "default.json"))


def test_install_refuses_a_token_file_inside_a_git_repo(env, tmp_path):
    e, token, _ = env
    repo = make_repo(tmp_path / "repo")
    inside = repo / "token.txt"
    inside.write_text(token, encoding="utf-8")
    out = install(e, inside)
    assert out.returncode != 0 and "inside a git working tree" in out.stderr


def test_nothing_runs_before_install(env):
    e, *_ = env
    out = wrap(e, "gh", "echo-token")
    assert out.returncode != 0 and "is not installed" in out.stderr


def test_gh_gets_only_this_token_and_output_is_redacted(env):
    e, token, token_file = env
    install(e, token_file)
    e2 = dict(e, GITHUB_TOKEN="other-token", GH_HOST="ghe.example.invalid")
    out = wrap(e2, "gh", "--", "echo-token")
    assert out.returncode == 0 and out.stdout.strip() == "the token is ***"
    assert wrap(e2, "gh", "env-check").stdout.strip() == "GH_TOKEN"


def credential(e, protocol="https", host="github.com", path="octo-owner/repo.git", profile="default"):
    request = "protocol={}\nhost={}\npath={}\n\n".format(protocol, host, path)
    return wrap(e, "credential", "--profile", profile, "get", stdin=request)


def test_credential_answers_only_for_the_owner_on_github_https(env):
    e, token, token_file = env
    install(e, token_file)
    ok = credential(e)
    assert ok.stdout == "username=x-access-token\npassword={}\n".format(token)
    for kwargs in ({"path": "someone-else/repo.git"}, {"path": "octo-owner-fork/repo.git"},
                   {"host": "gitlab.com"}, {"protocol": "http"}, {"path": ""}):
        assert credential(e, **kwargs).stdout == "", kwargs


def test_credential_store_and_erase_do_nothing(env):
    e, token, token_file = env
    install(e, token_file)
    for op in ("store", "erase"):
        out = wrap(e, "credential", "--profile", "default", op,
                   stdin="protocol=https\nhost=github.com\npassword=x\n\n")
        assert out.returncode == 0 and out.stdout == ""


def test_enable_is_repo_local_and_disable_removes_it(env, tmp_path):
    e, token, token_file = env
    install(e, token_file, profile="work")
    repo = make_repo(tmp_path / "r")
    out = wrap(e, "enable", str(repo), "--profile", "work", "--name", "Test Person", "--email", "t@example.invalid")
    assert out.returncode == 0, out.stderr
    helpers = git(repo, "config", "--local", "--get-all", "credential.https://github.com.helper").stdout.splitlines()
    assert helpers[0] == "" and "credential --profile work" in helpers[1]
    assert git(repo, "config", "--local", "credential.https://github.com.useHttpPath").stdout.strip() == "true"
    assert git(repo, "config", "--local", "user.name").stdout.strip() == "Test Person"
    # git itself can call the helper it was given, and gets the token only for the owner
    helper_cmd = helpers[1][1:]  # strip the leading "!"
    # shell=True on purpose: git runs a "!" helper through a shell; this is the string we wrote.
    answer = subprocess.run(helper_cmd + " get", shell=True, env=e, capture_output=True, text=True,
                            input="protocol=https\nhost=github.com\npath=Octo-Owner/x.git\n\n")
    assert answer.stdout.endswith("password={}\n".format(token))
    wrap(e, "disable", str(repo))
    assert git(repo, "config", "--local", "--get-all", "credential.https://github.com.helper", check=False).stdout == ""


def test_status_never_prints_the_token(env):
    e, token, token_file = env
    install(e, token_file)
    out = wrap(e, "status")
    assert "Octo-Owner" in out.stdout and token not in out.stdout
    assert "not installed" in wrap(e, "status", "--profile", "nobody").stdout


def test_uninstall_forgets_the_profile_but_keeps_the_token_file(env):
    e, token, token_file = env
    install(e, token_file)
    wrap(e, "uninstall")
    assert token_file.exists()
    assert wrap(e, "gh", "echo-token").returncode != 0


def test_bad_profile_names_are_refused(env):
    e, token, token_file = env
    out = install(e, token_file, profile="../escape")
    assert out.returncode != 0 and "profile name" in out.stderr
