"""The ``cta`` command: start and stop the engine, and the privacy controls (F12, F14).

    cta start | stop | status
    cta pause | resume            stop or restart recording
    cta exclude [DIR] | include [DIR]
    cta forget                    delete every stored command (asks first)
    cta import [FILE]             import ~/.zsh_history (default) or another history file
    cta suggest PREFIX            show what the engine would suggest
    cta replay [OPTIONS]          measure keystrokes saved on your own history (cta.replay)
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from cta.engine.server import default_socket


class EngineUnavailable(Exception):
    pass


def request(req: dict[str, Any], sock: Path | None = None, timeout: float = 5.0) -> dict:
    path = str(sock or default_socket())
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(path)
            s.sendall(json.dumps(req).encode() + b"\n")
            data = b""
            while not data.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                data += chunk
    except OSError as e:
        raise EngineUnavailable(str(e)) from e
    return json.loads(data)


def start(sock: Path | None = None, wait: float = 5.0) -> bool:
    """Start the engine in the background unless it is already running."""
    sock = sock or default_socket()
    try:
        request({"op": "ping"}, sock, timeout=1)
        return False
    except EngineUnavailable:
        pass
    log = sock.parent / "ctad.log"
    sock.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    env = dict(os.environ)
    src = str(Path(__file__).resolve().parents[1])  # so it runs without being installed
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    with os.fdopen(os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "ab") as out:
        subprocess.Popen([sys.executable, "-m", "cta.engine", "--socket", str(sock)],
                         stdin=subprocess.DEVNULL, stdout=out, stderr=out, env=env,
                         start_new_session=True)
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        try:
            request({"op": "ping"}, sock, timeout=1)
            return True
        except EngineUnavailable:
            time.sleep(0.05)
    raise EngineUnavailable(f"the engine did not start; see {log}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="cta", description="Context-based terminal assistant")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("start", help="start the engine in the background")
    sub.add_parser("stop", help="stop the engine")
    sub.add_parser("status", help="show whether the engine is running and what it holds")
    sub.add_parser("pause", help="stop recording commands")
    sub.add_parser("resume", help="start recording commands again")
    for name, text in (("exclude", "never record commands typed in DIR"),
                       ("include", "undo exclude for DIR")):
        p = sub.add_parser(name, help=text)
        p.add_argument("dir", nargs="?", default=".")
    p = sub.add_parser("forget", help="delete every stored command")
    p.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    p = sub.add_parser("import", help="import an existing shell history")
    p.add_argument("file", nargs="?", default=str(Path.home() / ".zsh_history"))
    p = sub.add_parser("suggest", help="show the suggestion for a typed prefix")
    p.add_argument("prefix")
    sub.add_parser("replay", add_help=False,
                   help="measure keystrokes saved on your own history (numbers only)")
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["replay"]:
        from cta import replay
        return replay.main(argv[1:])
    args = ap.parse_args(argv)

    try:
        if args.cmd == "start":
            print("engine started" if start() else "engine already running")
            return 0
        if args.cmd == "stop":
            return _stop()
        if args.cmd == "status":
            r = request({"op": "ping"})
            state = "paused" if r["paused"] else "recording"
            print(f"engine {r['version']} running: {r['commands']} commands stored, {state}")
            for d in r["excluded"]:
                print(f"  excluded: {d}")
            return 0
        if args.cmd == "forget" and not args.yes:
            answer = input("Delete every stored command? This cannot be undone. [y/N] ")
            if answer.strip().lower() not in ("y", "yes"):
                print("nothing deleted")
                return 1
        start()
        if args.cmd in ("pause", "resume", "forget"):
            r = request({"op": args.cmd})
        elif args.cmd in ("exclude", "include"):
            r = request({"op": args.cmd, "dir": os.path.abspath(args.dir)})
        elif args.cmd == "import":
            r = request({"op": "import", "path": os.path.abspath(args.file)}, timeout=120)
        else:
            r = request({"op": "suggest", "prefix": args.prefix})
            print(r.get("suggestion", ""))
            return 0
    except EngineUnavailable as e:
        print(f"cta: engine not available ({e})", file=sys.stderr)
        return 2
    if "error" in r:
        print(f"cta: {r['error']}", file=sys.stderr)
        return 1
    messages = {
        "pause": "recording paused", "resume": "recording resumed",
        "forget": "all stored commands deleted",
    }
    if args.cmd in messages:
        print(messages[args.cmd])
    elif args.cmd == "import":
        print(f"imported {r['imported']} commands")
    else:
        print("excluded directories: " + (", ".join(r["excluded"]) or "none"))
    return 0


def _stop() -> int:
    """Stop the engine by asking it to exit; it removes its socket as it goes."""
    try:
        request({"op": "ping"}, timeout=1)
    except EngineUnavailable:
        print("engine not running")
        return 0
    request({"op": "shutdown"})
    print("engine stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
