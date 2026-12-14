import json
import shutil
import subprocess
from pathlib import Path

import pytest

from cta import replay as RP
from cta.datasets.model import CommandEvent, History
from cta.engine.store import Command, Store


def _history(*lines, user="u"):
    return History(user, [CommandEvent(user, i, line) for i, line in enumerate(lines)])


@pytest.mark.parametrize("rest,part", [
    (" status", " status"),
    (' commit -m "fix parser"', ' commit -m "fix parser"'),
    (" compose logs -f web | grep error", " compose logs -f web"),
    (" -la /var/log/nginx /tmp /home", " -la /var/log/nginx"),
    ("tus -s && git push origin main", "tus -s"),
])
def test_chunk_matches_the_zsh_plugin(rest, part):
    # Same cases as tests/test_plugin.py::test_tab_accepts_long_suggestions_in_two_parts
    assert RP.chunk(rest) == part


def test_keys_needed_by_hand():
    t = RP.TARGETS["recency"]()
    for line in ["git status", "git add ."]:
        e = CommandEvent("u", 0, line)
        t.begin(e)
        t.learn(e)
    t.begin(CommandEvent("u", 2, "git status"))
    # whole: type "g" (1), suggestion is "git add ." (most recent); type "git s" (5 keys)
    # and "git status" is the only match: accept (1) -> 6 keys
    assert RP.keys_needed("git status", t, "whole") == 6
    # tab: after "g", the list is ["git add .", "git status"]; Down + Tab accepts
    # "it status" (2 keys) -> 3 keys
    assert RP.keys_needed("git status", t, "tab") == 3
    # A new command saves nothing
    assert RP.keys_needed("ls -la", t, "tab") == len("ls -la")


def test_results_hold_numbers_only():
    secret = "mysql -u root -phunter2 shop"
    hs = [_history("ls", "cd /srv/app", "ls", secret, "cd /srv/app", user="a"),
          _history("make test", "make test", "git push", user="b")]
    res = RP.run(hs, ["engine", "recency"], dataset="test")
    text = json.dumps(res)
    for line in ("cd /srv/app", "make test", "hunter2", "mysql"):
        assert line not in text
    assert res["harness_version"] == RP.HARNESS_VERSION
    assert res["dataset"] == {"name": "test", "users": 2, "commands": 8}
    s = res["keystroke_savings"]["recency"]["tab"]
    assert 0 < s["mean"] < 1 and s["users"] == 2
    assert "engine" in res["difference_from_recency"]
    assert res["engine_latency_ms"]["requests"] > 0


def test_replay_own_store_from_the_cta_command(tmp_path):
    db = tmp_path / "cta.db"
    store = Store(db)
    for line in ["git status", "git add .", "git status", "git commit -m wip", "git status"]:
        store.add(Command(line))
    store.close()
    out = tmp_path / "results.json"
    src = Path(__file__).resolve().parents[1] / "src"
    py = shutil.which("python3") or "python3"
    r = subprocess.run([py, "-m", "cta.cli", "replay", "--path", str(db), "--out", str(out)],
                       env={"PYTHONPATH": str(src), "PATH": "/usr/bin:/bin"},
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    res = json.loads(out.read_text())
    assert res["dataset"]["name"] == "cta" and res["dataset"]["commands"] == 5
    assert "git" not in out.read_text()
