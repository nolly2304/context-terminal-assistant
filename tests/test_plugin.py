"""End-to-end: the zsh plugin talking to a real engine over its socket."""

import os
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from cta.engine.core import Engine
from cta.engine.redact import MASK
from cta.engine.server import EngineServer
from cta.engine.store import Store

PLUGIN = Path(__file__).resolve().parents[1] / "plugin" / "cta.plugin.zsh"

pytestmark = pytest.mark.skipif(
    not shutil.which("zsh") or not shutil.which("git"), reason="needs zsh and git")


@pytest.fixture
def engine(tmp_path):
    srv = EngineServer(tmp_path / "run" / "ctad.sock", Engine(Store(tmp_path / "cta.db")),
                       idle_timeout=60)
    t = threading.Thread(target=srv.serve, daemon=True)
    t.start()
    yield srv
    srv.shutdown()
    t.join(5)


def _zsh(tmp_path, sock, script, **extra):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {"HOME": str(home), "TERM": "dumb", "PATH": os.environ["PATH"],
           "CTA_SOCKET": str(sock), **extra}
    out = subprocess.run(["zsh", "-f", "-i"], input=f"source {PLUGIN}\n{script}\nexit\n",
                         text=True, env=env, cwd=tmp_path, capture_output=True, timeout=60)
    return out.stdout


def test_plugin_records_and_suggests(engine, tmp_path):
    out = _zsh(tmp_path, engine.path, """
echo hello
git --version >/dev/null
 echo hidden-by-leading-space
echo 'it''s "quoted" \\\\ here'
export API_TOKEN=abc123
false
_zsh_autosuggest_strategy_cta 'echo h'; print -r -- "S1:$suggestion"
_zsh_autosuggest_strategy_cta 'echo '\\''it'; print -r -- "S2:$suggestion"
_zsh_autosuggest_strategy_cta 'zzz'; print -r -- "S3:$suggestion"
print -r -- "STRATEGY:$ZSH_AUTOSUGGEST_STRATEGY"
""")
    lines = [c.line for c in engine.engine.store.commands()]
    assert lines[:2] == ["echo hello", "git --version >/dev/null"]
    assert "echo hidden-by-leading-space" not in lines
    assert f"export API_TOKEN={MASK}" in lines
    cmds = list(engine.engine.store.commands())
    failed = next(c for c in cmds if c.line == "false")
    assert failed.exit == 1 and cmds[0].exit == 0 and cmds[0].cwd == str(tmp_path)
    assert "S1:echo hello" in out
    assert "S2:echo 'it''s \"quoted\" \\\\ here'" in out
    assert "S3:\n" in out
    assert "STRATEGY:cta history" in out


def test_plugin_is_harmless_without_engine(tmp_path):
    # A socket nobody listens on, and a Python that cannot start the engine.
    out = _zsh(tmp_path, tmp_path / "missing.sock", """
echo still-works
_zsh_autosuggest_strategy_cta 'ec'; print -r -- "S:[$suggestion]"
""", CTA_PYTHON="false")
    assert "still-works" in out and "S:[]" in out


def test_tab_accepts_long_suggestions_in_two_parts(tmp_path):
    # __cta_chunk is the rule one Tab press follows; checked on the suggested remainder.
    out = _zsh(tmp_path, tmp_path / "missing.sock", r"""
for rest in ' status' ' commit -m "fix parser"' ' compose logs -f web | grep error' \
            ' -la /var/log/nginx /tmp /home' 'tus -s && git push origin main'; do
    __cta_chunk "$rest"; print -r -- "[$REPLY]"
done
""", CTA_PYTHON="false")
    assert "[ status]" in out                          # short: all at once
    assert '[ commit -m "fix parser"]' in out          # three words: all at once
    assert "[ compose logs -f web]" in out             # stops before the pipe
    assert "[ -la /var/log/nginx]" in out             # no operator: about halfway
    assert "[tus -s]" in out                           # stops before &&
