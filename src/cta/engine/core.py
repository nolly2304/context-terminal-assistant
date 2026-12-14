"""The engine: answers requests from the shell, independent of how they arrive.

Each request is a dict with an ``op`` field and each reply is a dict (architecture.md,
"Socket protocol"). Keeping this separate from the socket server means the replay
harness and the tests drive exactly the same code as the live shell.

Iteration 1 ranks whole lines by frecency, the same predictor the baselines were
measured with (cta.analysis.predictors), so the live tool and the evaluation agree.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from cta import __version__
from cta.analysis.predictors import Frecency
from cta.datasets import shell_history
from cta.datasets.model import CommandEvent
from cta.engine.redact import redact
from cta.engine.store import Command, Store


class Engine:
    def __init__(self, store: Store) -> None:
        self.store = store
        self._rebuild()

    # Model -------------------------------------------------------------------

    def _rebuild(self) -> None:
        self.model = Frecency()
        self._n = 0
        self._ranking: list[str] | None = None
        for c in self.store.commands():
            self._learn(c.line)

    def _learn(self, line: str) -> None:
        self.model.update(CommandEvent("me", self._n, line))
        self._n += 1
        self._ranking = None  # recomputed on the next suggestion

    def _ranked(self) -> list[str]:
        if self._ranking is None:
            ranked = self.model.rank(CommandEvent("me", self._n, ""))
            self._ranking = [c for c in ranked if "\n" not in c]
        return self._ranking

    # Settings ----------------------------------------------------------------

    @property
    def paused(self) -> bool:
        return self.store.get("paused") == "1"

    @property
    def excluded(self) -> list[str]:
        return json.loads(self.store.get("excluded", "[]") or "[]")

    def _is_excluded(self, cwd: str | None) -> bool:
        if not cwd:
            return False
        here = Path(cwd)
        return any(here == Path(d) or Path(d) in here.parents for d in self.excluded)

    # Operations --------------------------------------------------------------

    def handle(self, req: dict[str, Any]) -> dict[str, Any]:
        op = req.get("op")
        method = getattr(self, f"op_{op}", None) if isinstance(op, str) else None
        if method is None:
            return {"error": f"unknown op: {op!r}"}
        try:
            return method(req)
        except (KeyError, TypeError, ValueError) as e:
            return {"error": f"bad request: {e}"}

    def op_ping(self, req: dict[str, Any]) -> dict[str, Any]:
        return {"version": __version__, "commands": self.store.count(), "paused": self.paused,
                "excluded": self.excluded}

    def op_record(self, req: dict[str, Any]) -> dict[str, Any]:
        line = str(req["line"]).strip()
        if not line or self.paused or self._is_excluded(req.get("cwd")):
            return {"ok": True, "stored": False}
        line = redact(line)
        dirty = req.get("git_dirty")
        self.store.add(Command(
            line=line, t=_num(req.get("t")), session=req.get("session"), host=req.get("host"),
            cwd=req.get("cwd"), git_branch=req.get("git_branch"),
            git_dirty=None if dirty is None else bool(dirty), exit=_int(req.get("exit")),
        ))
        self._learn(line)
        return {"ok": True, "stored": True}

    def op_suggest(self, req: dict[str, Any]) -> dict[str, Any]:
        prefix = str(req.get("prefix", ""))
        if not prefix.strip():
            return {"suggestion": ""}
        for c in self._ranked():
            if c.startswith(prefix) and c != prefix:
                return {"suggestion": c}
        return {"suggestion": ""}

    def op_complete(self, req: dict[str, Any]) -> dict[str, Any]:
        """The top ``k`` distinct lines that continue ``prefix``, for the dropdown list.

        ``lines`` repeats them joined by newlines, first in the reply, so the zsh plugin can
        read them without a JSON parser (no candidate ever contains a newline).
        """
        prefix = str(req.get("prefix", ""))
        k = max(1, min(int(req.get("k", 5)), 20))
        found: list[str] = []
        if prefix.strip():
            for c in self._ranked():
                if c.startswith(prefix) and c != prefix:
                    found.append(c)
                    if len(found) == k:
                        break
        return {"lines": "\n".join(found), "candidates": found}

    def op_pause(self, req: dict[str, Any]) -> dict[str, Any]:
        self.store.set("paused", "1")
        return {"ok": True, "paused": True}

    def op_resume(self, req: dict[str, Any]) -> dict[str, Any]:
        self.store.set("paused", None)
        return {"ok": True, "paused": False}

    def op_exclude(self, req: dict[str, Any]) -> dict[str, Any]:
        d = os.path.abspath(str(req["dir"]))
        dirs = sorted(set(self.excluded) | {d})
        self.store.set("excluded", json.dumps(dirs))
        return {"ok": True, "excluded": dirs}

    def op_include(self, req: dict[str, Any]) -> dict[str, Any]:
        d = os.path.abspath(str(req["dir"]))
        dirs = [x for x in self.excluded if x != d]
        self.store.set("excluded", json.dumps(dirs))
        return {"ok": True, "excluded": dirs}

    def op_forget(self, req: dict[str, Any]) -> dict[str, Any]:
        self.store.forget_all()
        self._rebuild()
        return {"ok": True, "commands": 0}

    def op_import(self, req: dict[str, Any]) -> dict[str, Any]:
        """Import an existing ~/.zsh_history or ~/.bash_history (F14), redacted."""
        history = shell_history.load(Path(str(req["path"])).expanduser())
        n = 0
        for e in history:
            line = redact(e.line.strip())
            if not line:
                continue
            t = e.timestamp.timestamp() if e.timestamp else None
            self.store.add(Command(line=line, t=t, session="import"))
            self._learn(line)
            n += 1
        return {"ok": True, "imported": n}


def _num(v: Any) -> float | None:
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def _int(v: Any) -> int | None:
    try:
        return None if v is None else int(v)
    except (TypeError, ValueError):
        return None
