import json
import os
import socket
import stat
import threading

import pytest

from cta.engine.core import Engine
from cta.engine.redact import MASK, redact
from cta.engine.server import EngineServer
from cta.engine.store import Command, Store

# --- Redaction (N4): every seeded secret must disappear -----------------------------

SECRETS = [
    ("mysql -u root -phunter2 shop", "hunter2"),
    ("mysqldump -u admin -p'S3cr3t!' db > db.sql", "S3cr3t!"),
    ("curl -u alice:wonderland https://api.example.com", "wonderland"),
    ("curl -H 'Authorization: Bearer abc.def.ghi' https://x", "abc.def.ghi"),
    ("git clone https://lumi:tok3n@github.com/me/repo.git", "tok3n"),
    ("export GITHUB_TOKEN=ghp_" + "a" * 36, "ghp_" + "a" * 36),
    ("DB_PASSWORD='p a s s' ./migrate", "p a s s"),
    ("aws configure set aws_secret_access_key wJalrXUtnFEMI", "wJalrXUtnFEMI"),
    ("app --password=letmein --user bob", "letmein"),
    ("app --api-key 12345abcde", "12345abcde"),
    ("npm config set _authToken npm_abc123", "npm_abc123"),
    ("tool --client-secret \"s e c\"", "s e c"),
    ("sshpass -p 'opensesame' ssh host", "opensesame"),
    ("echo AKIAABCDEFGHIJKLMNOP", "AKIAABCDEFGHIJKLMNOP"),
    ("OPENAI_KEY=sk-proj-" + "x" * 30 + " python run.py", "sk-proj-" + "x" * 30),
    ("http -A bearer -a eyJhbGciOiJI.eyJzdWIiOiIx.c2lnbmF0dXJl", "eyJhbGciOiJI.eyJzdWIiOiIx"),
    ("nmcli dev wifi connect Home password supersecret", "supersecret"),
    ("nmcli con modify Home wifi-sec.psk 'my psk'", "my psk"),
]


@pytest.mark.parametrize("line,secret", SECRETS)
def test_redact_removes_seeded_secrets(line, secret):
    out = redact(line)
    assert secret not in out
    assert MASK in out


def test_redact_keeps_ordinary_commands():
    for line in ["ls -la /tmp", "git commit -m 'fix parser'", "git log --author=lumi",
                 "docker login --password-stdin -u lumi", "nmap -p 22 10.0.0.1",
                 "ftp --passive host", "cd ~/projects && make test"]:
        assert redact(line) == line


def test_redact_keeps_the_command_shape():
    assert redact("mysql -u root -phunter2 shop") == f"mysql -u root -p{MASK} shop"
    assert redact("app --password=x --user bob") == f"app --password={MASK} --user bob"


# --- Store (F1, F12, N5) -----------------------------------------------------------------

def test_store_is_private_and_round_trips(tmp_path):
    s = Store(tmp_path / "d" / "cta.db")
    assert stat.S_IMODE(s.path.stat().st_mode) == 0o600
    assert stat.S_IMODE(s.path.parent.stat().st_mode) == 0o700
    s.add(Command("git status", t=1.5, cwd="/r", git_branch="main", git_dirty=True, exit=0))
    (c,) = list(s.commands())
    assert (c.line, c.cwd, c.git_branch, c.git_dirty, c.exit) == ("git status", "/r", "main",
                                                                   True, 0)
    s.forget_all()
    assert s.count() == 0


# --- Engine ------------------------------------------------------------------------------

def _engine(tmp_path):
    return Engine(Store(tmp_path / "cta.db"))


def test_engine_records_redacts_and_suggests(tmp_path):
    e = _engine(tmp_path)
    for line in ["git status", "git push origin main", "git status", "mysql -u r -psecret"]:
        assert e.handle({"op": "record", "line": line, "cwd": "/r", "exit": 0})["stored"]
    assert e.handle({"op": "suggest", "prefix": "git "})["suggestion"] == "git status"
    assert e.handle({"op": "suggest", "prefix": "git p"})["suggestion"] == "git push origin main"
    assert e.handle({"op": "suggest", "prefix": "zzz"})["suggestion"] == ""
    assert e.handle({"op": "suggest", "prefix": ""})["suggestion"] == ""
    assert [c.line for c in e.store.commands()][-1] == f"mysql -u r -p{MASK}"


def test_complete_lists_the_top_distinct_continuations(tmp_path):
    e = _engine(tmp_path)
    for line in ["git status", "git add .", "git status", "git commit -m 'x'", "git status",
                 "git add .", "ls"]:
        e.handle({"op": "record", "line": line})
    r = e.handle({"op": "complete", "prefix": "git ", "k": 2})
    assert r["candidates"] == ["git status", "git add ."]
    assert r["lines"] == "git status\ngit add ."
    assert list(r)[0] == "lines"  # the plugin relies on this order
    assert e.handle({"op": "complete", "prefix": ""})["candidates"] == []


def test_engine_learns_again_after_restart(tmp_path):
    e = _engine(tmp_path)
    e.handle({"op": "record", "line": "make test"})
    e.store.close()
    e2 = _engine(tmp_path)
    assert e2.handle({"op": "suggest", "prefix": "ma"})["suggestion"] == "make test"


def test_pause_exclude_and_forget(tmp_path):
    e = _engine(tmp_path)
    e.handle({"op": "pause"})
    assert not e.handle({"op": "record", "line": "ls"})["stored"]
    e.handle({"op": "resume"})
    e.handle({"op": "exclude", "dir": str(tmp_path / "private")})
    assert not e.handle({"op": "record", "line": "ls", "cwd": str(tmp_path / "private/x")})[
        "stored"]
    assert e.handle({"op": "record", "line": "ls", "cwd": str(tmp_path)})["stored"]
    e.handle({"op": "forget"})
    assert e.store.count() == 0
    assert e.handle({"op": "suggest", "prefix": "l"})["suggestion"] == ""


def test_import_history(tmp_path):
    hist = tmp_path / ".zsh_history"
    hist.write_text(": 1700000000:0;cd ~/work\n: 1700000005:0;export TOKEN=abc\n")
    e = _engine(tmp_path)
    assert e.handle({"op": "import", "path": str(hist)})["imported"] == 2
    assert [c.line for c in e.store.commands()] == ["cd ~/work", f"export TOKEN={MASK}"]


def test_bad_requests_get_errors(tmp_path):
    e = _engine(tmp_path)
    assert "error" in e.handle({"op": "nope"})
    assert "error" in e.handle({"op": "record"})


# --- Socket server -----------------------------------------------------------------------

@pytest.fixture
def server(tmp_path):
    srv = EngineServer(tmp_path / "s" / "ctad.sock", _engine(tmp_path), idle_timeout=60)
    t = threading.Thread(target=srv.serve, daemon=True)
    t.start()
    yield srv
    srv.shutdown()
    t.join(5)


def _ask(path, *reqs):
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(str(path))
        f = s.makefile("rwb", buffering=0)
        out = []
        for r in reqs:
            f.write((r if isinstance(r, bytes) else json.dumps(r).encode()) + b"\n")
            out.append(json.loads(f.readline()))
        return out


def test_server_answers_json_lines(server):
    assert stat.S_IMODE(os.stat(server.path.parent).st_mode) == 0o700
    ping, rec, sug, bad = _ask(server.path, {"op": "ping"},
                               {"op": "record", "line": "ssh lumi@server"},
                               {"op": "suggest", "prefix": "ss"}, b"not json")
    assert ping["version"] and rec["stored"]
    assert sug == {"suggestion": "ssh lumi@server"}
    assert "error" in bad


def test_server_stops_when_idle(tmp_path):
    srv = EngineServer(tmp_path / "ctad.sock", _engine(tmp_path), idle_timeout=0.2)
    t = threading.Thread(target=srv.serve, daemon=True)
    t.start()
    t.join(5)
    assert not t.is_alive() and not srv.path.exists()
