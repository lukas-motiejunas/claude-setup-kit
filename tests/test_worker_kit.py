"""bin/ worker kit against the fake claude: run_worker, last_result, watch_worker, make_ledger."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import BIN, FAKES, calls


def kit(tmp_path, extra=""):
    """A kit.toml in tmp_path that runs the fake claude, plus one brief."""
    briefs, logs = tmp_path / "briefs", tmp_path / "logs"
    briefs.mkdir()
    (briefs / "lane-a.md").write_text("# Brief: make the thing\n\nDo it well.\n", encoding="utf-8")
    cfg = tmp_path / "kit.toml"
    cfg.write_text(
        "[paths]\nbriefs_dir = \"briefs\"\nlogs_dir = \"logs\"\n"
        "[claude]\ncommand = [{py}, {fake}]\nname_prefix = \"w-\"\nmodel = \"haiku\"\n"
        "permission_args = [\"--permission-mode\", \"acceptEdits\"]\nmax_budget_usd = 0.5\n"
        "[ledger]\noutput = \"ledger.md\"\n{extra}".format(
            py=json.dumps(sys.executable), fake=json.dumps(str(FAKES / "fake_claude.py")), extra=extra),
        encoding="utf-8")
    work = tmp_path / "work"
    work.mkdir()
    return cfg, briefs, logs, work


def run(script, *args):
    return subprocess.run([sys.executable, str(BIN / script), *args], capture_output=True, text=True,
                          encoding="utf-8")


def test_run_worker_dry_run_prints_the_plan_and_starts_nothing(tmp_path, fake_tools):
    cfg, briefs, logs, work = kit(tmp_path)
    out = run("run_worker.py", "lane-a", str(work), "--config", str(cfg))
    assert out.returncode == 0, out.stdout + out.stderr
    assert "dry run: nothing started" in out.stdout
    assert "--session-id" in out.stdout and "-n w-lane-a" in out.stdout and "--max-budget-usd 0.5" in out.stdout
    assert not calls(fake_tools) and not logs.exists() and not (briefs / "lane-a.session").exists()


def test_run_worker_go_sends_the_brief_on_stdin_and_records_everything(tmp_path, fake_tools):
    cfg, briefs, logs, work = kit(tmp_path)
    out = run("run_worker.py", "lane-a", str(work), "--config", str(cfg), "--go")
    assert out.returncode == 0, out.stdout + out.stderr
    assert "exit=0" in out.stdout and "FAKE RESULT for: # Brief: make the thing" in out.stdout
    assert "cost_usd 0.42" in out.stdout
    (call,) = calls(fake_tools)
    assert call["stdin"].startswith("# Brief: make the thing")
    assert Path(call["cwd"]).resolve() == work.resolve()
    argv = call["argv"]
    sid = (briefs / "lane-a.session").read_text(encoding="utf-8").strip()
    assert argv[argv.index("--session-id") + 1] == sid
    assert argv[:4] == ["-p", "--output-format", "stream-json", "--verbose"]
    assert ["--model", "haiku"] == argv[argv.index("--model"):argv.index("--model") + 2]
    assert "acceptEdits" in argv
    assert (logs / "lane-a.jsonl").read_text(encoding="utf-8").count('"type": "result"') == 1
    assert "fake stderr line" in (logs / "lane-a.err").read_text(encoding="utf-8")


def test_run_worker_refuses_to_overwrite_a_log_and_missing_inputs(tmp_path):
    cfg, briefs, logs, work = kit(tmp_path)
    assert run("run_worker.py", "lane-a", str(work), "--config", str(cfg), "--go").returncode == 0
    again = run("run_worker.py", "lane-a", str(work), "--config", str(cfg), "--go")
    assert again.returncode == 2 and "already holds a run" in again.stdout
    assert run("run_worker.py", "lane-a", str(work), "--config", str(cfg), "--go", "--overwrite").returncode == 0
    nobrief = run("run_worker.py", "nope", str(work), "--config", str(cfg), "--go")
    assert nobrief.returncode == 2 and "no brief" in nobrief.stdout
    nodir = run("run_worker.py", "lane-a", str(tmp_path / "missing"), "--config", str(cfg), "--go", "--overwrite")
    assert nodir.returncode == 2 and "no workdir" in nodir.stdout


def test_last_result_exit_codes(tmp_path):
    ok, err, none = tmp_path / "ok.jsonl", tmp_path / "err.jsonl", tmp_path / "none.jsonl"
    ok.write_text('{"type":"result","result":"all good","is_error":false,"total_cost_usd":1.5,"num_turns":4,'
                  '"duration_ms":120000}\n', encoding="utf-8")
    err.write_text('not json\n{"type":"result","result":"boom","is_error":true}\n', encoding="utf-8")
    none.write_text('{"type":"assistant","message":{"content":[]}}\n', encoding="utf-8")
    r = run("last_result.py", str(ok))
    assert r.returncode == 0 and "all good" in r.stdout and "cost_usd 1.5  turns 4  min 2.0" in r.stdout
    assert run("last_result.py", str(err)).returncode == 1
    r = run("last_result.py", str(none))
    assert r.returncode == 3 and "NO RESULT LINE" in r.stdout


def test_watch_worker_once_prints_one_line_per_event(tmp_path):
    cfg, briefs, logs, work = kit(tmp_path)
    run("run_worker.py", "lane-a", str(work), "--config", str(cfg), "--go")
    out = run("watch_worker.py", "lane-a", "--once", "--config", str(cfg))
    assert out.returncode == 0
    assert "say:  Reading the brief." in out.stdout
    assert "tool: Bash: git status --short" in out.stdout
    assert "=== DONE  cost $0.42  turns 3  1.5 min  is_error=False ===" in out.stdout


def test_watch_worker_once_without_a_log(tmp_path):
    cfg, *_ = kit(tmp_path)
    out = run("watch_worker.py", "ghost", "--once", "--config", str(cfg))
    assert out.returncode == 3 and "no log yet" in out.stdout


def test_make_ledger_takes_max_cost_and_sums_turns_and_minutes(tmp_path):
    cfg, briefs, logs, work = kit(tmp_path, extra='[ledger.tasks]\nlane-a = "the thing"\nlane-b = "never ran"\n')
    logs.mkdir()
    # a resumed worker: two result lines; cost is cumulative, turns and duration per segment
    (logs / "lane-a.jsonl").write_text(
        '{"type":"result","total_cost_usd":1.00,"num_turns":10,"duration_ms":600000}\n'
        '{"type":"result","total_cost_usd":1.75,"num_turns":5,"duration_ms":300000}\n', encoding="utf-8")
    out = run("make_ledger.py", "--config", str(cfg))
    assert out.returncode == 0, out.stderr
    text = (tmp_path / "ledger.md").read_text(encoding="utf-8")
    assert "| lane-a | the thing | 1.75 | 15 | 15.0 |" in text
    assert "| lane-b | never ran | no result line | | |" in text
    assert "| **total** | | **1.75** | **15** | **15** |" in text
    assert "API-equivalent" in text


def test_make_ledger_without_tasks_lists_every_log(tmp_path):
    cfg, briefs, logs, work = kit(tmp_path)
    logs.mkdir()
    for name in ("b-lane", "a-lane"):
        (logs / f"{name}.jsonl").write_text('{"type":"result","total_cost_usd":0.5,"num_turns":1,"duration_ms":60000}\n',
                                           encoding="utf-8")
    out = run("make_ledger.py", "--config", str(cfg), "--print")
    assert out.stdout.index("| a-lane |") < out.stdout.index("| b-lane |")
    assert not (tmp_path / "ledger.md").exists()


def test_a_tiny_measured_cost_never_prints_as_zero():
    sys.path.insert(0, str(BIN))
    import kitconfig
    assert kitconfig.money(0.00216) == "0.0022" and kitconfig.money(1.754) == "1.75" and kitconfig.money(0) == "0.00"


def test_kitconfig_refuses_unknown_keys(tmp_path):
    cfg = tmp_path / "kit.toml"
    cfg.write_text('[claude]\npermision_args = ["--x"]\n', encoding="utf-8")
    out = run("make_ledger.py", "--config", str(cfg), "--print")
    assert out.returncode != 0 and "unknown key claude.permision_args" in out.stderr


def test_the_example_config_loads():
    sys.path.insert(0, str(BIN))
    import kitconfig
    cfg = kitconfig.load(str(BIN / "kit.toml.example"))
    assert cfg.command == ["claude"] and cfg.permission_args == ["--permission-mode", "acceptEdits"]
