"""The resident engine process: a Unix socket server, one per user (D14).

Protocol: one JSON object per line in each direction (architecture.md). The socket lives
in a directory only the user can open, and on Linux each connection is also checked to
come from the same user. The server stops by itself after a period with no requests.

Run with ``python -m cta.engine`` (``cta start`` does this in the background).
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import socketserver
import struct
import sys
import threading
import time
from pathlib import Path

from cta.engine.core import Engine
from cta.engine.store import Store

IDLE_TIMEOUT = 12 * 3600  # seconds without a request before the engine exits


def default_socket() -> Path:
    if os.environ.get("CTA_SOCKET"):
        return Path(os.environ["CTA_SOCKET"])
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    path = Path(base) / "cta" / "ctad.sock"
    if len(str(path)) > 100:  # Unix socket paths are limited to about 104 bytes
        tmp = os.environ.get("TMPDIR", "/tmp").rstrip("/") or "/tmp"
        path = Path(tmp) / f"cta-{os.getuid()}" / "ctad.sock"
    return path


def _peer_uid(conn: socket.socket) -> int | None:
    """The uid of the process at the other end, where the OS lets us ask (Linux)."""
    if not hasattr(socket, "SO_PEERCRED"):
        return None  # e.g. macOS: the 0700 directory is the protection there
    creds = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    _pid, uid, _gid = struct.unpack("3i", creds)
    return uid


class _Handler(socketserver.StreamRequestHandler):
    server: EngineServer

    def handle(self) -> None:
        uid = _peer_uid(self.connection)
        if uid is not None and uid != os.getuid():
            return
        for raw in self.rfile:
            self.server.touch()
            try:
                req = json.loads(raw)
                if not isinstance(req, dict):
                    raise ValueError("request must be a JSON object")
            except ValueError as e:
                reply = {"error": f"bad request: {e}"}
            else:
                if req.get("op") == "shutdown":
                    self._reply({"ok": True})
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return
                with self.server.lock:
                    reply = self.server.engine.handle(req)
            self._reply(reply)

    def _reply(self, reply: dict) -> None:
        line = json.dumps(reply, ensure_ascii=False, separators=(",", ":"))
        self.wfile.write(line.encode() + b"\n")
        self.wfile.flush()


class EngineServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def __init__(self, path: Path, engine: Engine, idle_timeout: float = IDLE_TIMEOUT):
        self.path = path
        self.engine = engine
        self.lock = threading.Lock()
        self.idle_timeout = idle_timeout
        self.last = time.monotonic()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        if path.exists():
            path.unlink()  # left over from an engine that did not shut down cleanly
        old = os.umask(0o177)
        try:
            super().__init__(str(path), _Handler)
        finally:
            os.umask(old)

    def touch(self) -> None:
        self.last = time.monotonic()

    def serve(self) -> None:
        watcher = threading.Thread(target=self._watch_idle, daemon=True)
        watcher.start()
        try:
            self.serve_forever(poll_interval=0.5)
        finally:
            self.server_close()
            if self.path.exists():
                self.path.unlink()

    def _watch_idle(self) -> None:
        while True:
            time.sleep(min(60.0, max(self.idle_timeout / 4, 0.05)))
            if time.monotonic() - self.last > self.idle_timeout:
                self.shutdown()
                return


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m cta.engine")
    ap.add_argument("--socket", type=Path, default=default_socket())
    ap.add_argument("--db", type=Path, default=None)
    ap.add_argument("--idle-timeout", type=float, default=IDLE_TIMEOUT)
    args = ap.parse_args(argv)
    store = Store(args.db)
    server = EngineServer(args.socket, Engine(store), args.idle_timeout)
    print(f"cta engine listening on {args.socket}", file=sys.stderr, flush=True)
    server.serve()


if __name__ == "__main__":
    main()
