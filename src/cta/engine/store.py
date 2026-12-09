"""The local store: one SQLite file, readable only by its owner (F1, F12, N5).

Only redacted command lines are written here. Nothing derived (scores, counts) is stored:
the engine rebuilds its models from the ``commands`` table at start-up, so deleting that
table removes everything the assistant has learned.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS commands (
    id         INTEGER PRIMARY KEY,
    t          REAL,
    session    TEXT,
    host       TEXT,
    cwd        TEXT,
    git_branch TEXT,
    git_dirty  INTEGER,
    exit       INTEGER,
    line       TEXT NOT NULL,
    program    TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


@dataclass
class Command:
    line: str
    t: float | None = None
    session: str | None = None
    host: str | None = None
    cwd: str | None = None
    git_branch: str | None = None
    git_dirty: bool | None = None
    exit: int | None = None

    @property
    def program(self) -> str:
        words = self.line.split()
        return words[0] if words else ""


def default_path() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(os.environ.get("CTA_DB") or Path(base) / "cta" / "cta.db")


class Store:
    def __init__(self, path: str | Path | None = None) -> None:
        if str(path) == ":memory:":  # used by the replay harness: nothing touches the disk
            self.path = Path(":memory:")
            self.db = sqlite3.connect(":memory:", check_same_thread=False)
            self.db.executescript(SCHEMA)
            return
        self.path = Path(path) if path else default_path()
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not self.path.exists():
            # Create the file with owner-only permissions before SQLite opens it.
            os.close(os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600))
        os.chmod(self.path, 0o600)
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    # Commands ---------------------------------------------------------------

    def add(self, c: Command) -> None:
        dirty = None if c.git_dirty is None else int(c.git_dirty)
        self.db.execute(
            "INSERT INTO commands (t, session, host, cwd, git_branch, git_dirty, exit, line,"
            " program) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (c.t, c.session, c.host, c.cwd, c.git_branch, dirty, c.exit, c.line, c.program),
        )
        self.db.commit()

    def commands(self) -> Iterator[Command]:
        rows = self.db.execute(
            "SELECT line, t, session, host, cwd, git_branch, git_dirty, exit"
            " FROM commands ORDER BY id"
        )
        for line, t, session, host, cwd, branch, dirty, ex in rows:
            yield Command(line, t, session, host, cwd, branch,
                          None if dirty is None else bool(dirty), ex)

    def count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM commands").fetchone()[0]

    def forget_all(self) -> None:
        """Delete every stored command (F12). Settings such as exclusions are kept."""
        self.db.execute("DELETE FROM commands")
        self.db.commit()
        self.db.execute("VACUUM")  # do not leave deleted lines in free pages

    # Settings ---------------------------------------------------------------

    def get(self, key: str, default: str | None = None) -> str | None:
        row = self.db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def set(self, key: str, value: str | None) -> None:
        if value is None:
            self.db.execute("DELETE FROM settings WHERE key = ?", (key,))
        else:
            self.db.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
        self.db.commit()
