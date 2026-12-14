"""The replay harness (objective P3): types recorded histories through a predictor.

For each user, commands are replayed in order. Before each command, the harness "types"
it one character at a time, asking the target for suggestions exactly as the zsh plugin
does, and counts the keys a user would press. The target then learns the command, so
every prediction uses only earlier commands, as in live use.

Two ways of accepting suggestions are simulated, matching the interface:

``whole``  the suggestion is accepted only when it is the whole command (one key), as with
           the right arrow in zsh-autosuggestions and fish;
``tab``    the cta interface (D21): Tab accepts the next part of the suggestion (all of it
           if short, otherwise up to the first | && || ; or about halfway), and Down/Up
           choose one of the top five suggestions first (one key per step).

The simulated user accepts a suggestion only when the accepted text is what they were
going to type, and only when that saves keys. This is an attentive user, an upper bound
on real savings; the same model is applied to every target, so comparisons are fair.
No suggestion is shown at an empty prompt, as in the live interface.

The results file holds summary numbers only, never commands, so volunteers can send it.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import re
import statistics
import sys
import time
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from pathlib import Path

from cta import __version__
from cta.analysis import predictors as R
from cta.analysis.patterns import Summary, paired_difference, summarise
from cta.datasets import ctalog, kypo, schonlau, shell_history
from cta.datasets.model import CommandEvent, History
from cta.engine.core import Engine
from cta.engine.store import Store

HARNESS_VERSION = "1.0.0"
LIST_SIZE = 5

# --- Targets: anything that can suggest, list and learn ----------------------------------


class Target:
    name = "target"

    def begin(self, e: CommandEvent) -> None:
        """Called before the user starts typing ``e`` (its line is hidden)."""

    def complete(self, prefix: str, k: int) -> list[str]:
        raise NotImplementedError

    def suggest(self, prefix: str) -> str:
        found = self.complete(prefix, 1)
        return found[0] if found else ""

    def learn(self, e: CommandEvent) -> None:
        raise NotImplementedError


class EngineTarget(Target):
    """The live engine (cta.engine.core), driven through its request interface."""

    name = "engine"

    def __init__(self) -> None:
        self.engine = Engine(Store(":memory:"))
        self.timings: list[float] = []

    def complete(self, prefix: str, k: int) -> list[str]:
        t0 = time.perf_counter()
        r = self.engine.handle({"op": "complete", "prefix": prefix, "k": k})
        self.timings.append(time.perf_counter() - t0)
        return r["candidates"]

    def learn(self, e: CommandEvent) -> None:
        self.engine.handle({
            "op": "record", "line": e.line, "cwd": e.cwd, "session": e.session,
            "host": e.host, "git_branch": e.git_branch, "git_dirty": e.git_dirty,
            "exit": e.exit_status,
            "t": e.timestamp.timestamp() if e.timestamp else None,
        })


class PredictorTarget(Target):
    """A baseline predictor from the usage-pattern analysis (cta.analysis.predictors)."""

    def __init__(self, name: str, make: Callable[[], R.Predictor]) -> None:
        self.name = name
        self.predictor = make()
        self._ranking: list[str] = []

    def begin(self, e: CommandEvent) -> None:
        self._ranking = [c for c in self.predictor.rank(R.hide_command(e)) if "\n" not in c]

    def complete(self, prefix: str, k: int) -> list[str]:
        if not prefix.strip():
            return []
        out = []
        for c in self._ranking:
            if c.startswith(prefix) and c != prefix:
                out.append(c)
                if len(out) == k:
                    break
        return out

    def learn(self, e: CommandEvent) -> None:
        self.predictor.update(e)


TARGETS: dict[str, Callable[[], Target]] = {
    "engine": EngineTarget,
    "recency": lambda: PredictorTarget("recency", R.MostRecent),
    "match_prev_cmd": lambda: PredictorTarget("match_prev_cmd", R.MatchPrevCmd),
    "frecency": lambda: PredictorTarget("frecency", R.Frecency),
    "markov1": lambda: PredictorTarget("markov1", lambda: R.Markov(order=1)),
}
BASELINE = "recency"  # zsh-autosuggestions' default and fish

# --- How one Tab press splits a suggestion (mirrors __cta_chunk in the zsh plugin) -------

_TOKEN = re.compile(r"""\|\||&&|\|&|[|;]|(?:'[^']*'|"[^"]*"|[^\s|;&'"])+""")
_OPERATORS = {"|", "||", "&&", ";", "|&"}


def chunk(rest: str) -> str:
    """The part of a suggested remainder that one Tab accepts."""
    tokens = list(_TOKEN.finditer(rest))
    if len(tokens) <= 3:
        return rest
    take = next((i for i, t in enumerate(tokens) if i > 0 and t.group() in _OPERATORS), None)
    if take is None:
        take = (len(tokens) + 1) // 2
    return rest[: tokens[take - 1].end()]


# --- Simulation -------------------------------------------------------------------------


def keys_needed(line: str, target: Target, mode: str) -> int:
    """Keys a user presses to enter ``line`` with ``target``'s suggestions (Enter excluded)."""
    cost = 0
    pos = 0
    n = len(line)
    while pos < n:
        prefix = line[:pos]
        if pos > 0:
            if mode == "whole":
                if target.suggest(prefix) == line:
                    return cost + 1
            else:
                best_gain, best_cost, best_len = 0, 0, 0
                for j, cand in enumerate(target.complete(prefix, LIST_SIZE)):
                    part = chunk(cand[pos:])
                    if part and line.startswith(part, pos):
                        keys = j + 1  # j presses of Down, then Tab
                        if len(part) - keys > best_gain:
                            best_gain, best_cost, best_len = len(part) - keys, keys, len(part)
                if best_len:
                    cost += best_cost
                    pos += best_len
                    continue
        cost += 1
        pos += 1
    return cost


def replay_user(history: History, make: Callable[[], Target], modes: Iterable[str]
                ) -> tuple[dict[str, float], Target]:
    target = make()
    typed = {m: 0 for m in modes}
    needed = 0
    for e in history:
        # The shell records what was typed; surrounding spaces are never part of a command.
        e = dataclasses.replace(e, line=e.line.strip())
        if not e.line:
            continue
        target.begin(e)
        needed += len(e.line)
        for m in typed:
            typed[m] += keys_needed(e.line, target, m)
        target.learn(e)
    return {m: (1 - typed[m] / needed if needed else math.nan) for m in typed}, target


def run(histories: list[History], targets: list[str], modes: tuple[str, ...] = ("whole", "tab"),
        dataset: str = "unnamed", progress: Callable[[str], None] | None = None) -> dict:
    histories = [h for h in histories if len(h)]
    per_user: dict[str, dict[str, list[float]]] = {t: {m: [] for m in modes} for t in targets}
    timings: list[float] = []
    for i, h in enumerate(histories, 1):
        for t in targets:
            savings, target = replay_user(h, TARGETS[t], modes)
            for m in modes:
                per_user[t][m].append(savings[m])
            if isinstance(target, EngineTarget):
                timings += target.timings
        if progress:
            progress(f"{i}/{len(histories)} users")

    def fmt(s: Summary) -> dict:
        return {"mean": round(s.mean, 4), "ci95": [round(s.low, 4), round(s.high, 4)],
                "users": s.n}

    results: dict = {
        "harness_version": HARNESS_VERSION,
        "cta_version": __version__,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": {"name": dataset, "users": len(histories),
                    "commands": sum(len(h) for h in histories)},
        "simulation": {"modes": list(modes), "list_size": LIST_SIZE,
                       "user": "attentive: accepts only correct text that saves keys"},
        "keystroke_savings": {t: {m: fmt(summarise(per_user[t][m])) for m in modes}
                              for t in targets},
    }
    if BASELINE in targets:
        results["difference_from_" + BASELINE] = {
            t: {m: fmt(paired_difference(per_user[t][m], per_user[BASELINE][m])) for m in modes}
            for t in targets if t != BASELINE}
    if timings:
        ms = sorted(x * 1000 for x in timings)
        results["engine_latency_ms"] = {
            "median": round(statistics.median(ms), 3),
            "p95": round(ms[int(0.95 * (len(ms) - 1))], 3), "requests": len(ms),
            "note": "engine core only; the socket adds about 0.06 to 0.4 ms"}
    return results


# --- Datasets ---------------------------------------------------------------------------

DATASETS = ("kypo", "schonlau", "zsh", "bash", "ctalog", "cta")


def load(name: str, path: Path | None) -> list[History]:
    if name == "kypo":
        raw = path or Path("data/raw")
        return kypo.load(raw / "svabensky", "svabensky") + kypo.load(raw / "oslejsek", "oslejsek")
    if name == "schonlau":
        return schonlau.load(path or Path("data/raw/schonlau"))
    if name in ("zsh", "bash"):
        default = Path.home() / (".zsh_history" if name == "zsh" else ".bash_history")
        return [shell_history.load(path or default)]
    if name == "ctalog":
        return [ctalog.load(path or Path.home() / ".local/share/cta/log.jsonl")]
    if name == "cta":
        store = Store(path)  # default: the assistant's own store
        events = [CommandEvent("own", i, c.line, session=c.session, cwd=c.cwd, host=c.host,
                               exit_status=c.exit, git_branch=c.git_branch,
                               git_dirty=c.git_dirty)
                  for i, c in enumerate(store.commands())]
        store.close()
        return [History("own", events)]
    raise ValueError(f"unknown dataset {name!r}")


def report(results: dict) -> str:
    """A short human-readable summary of a results file."""
    d = results["dataset"]
    lines = [f"cta-replay {results['harness_version']}: {d['name']}, {d['users']} users, "
             f"{d['commands']} commands", "",
             f"{'target':16}" + "".join(f"{m:>26}" for m in results["simulation"]["modes"])]
    for t, by_mode in results["keystroke_savings"].items():
        cells = "".join(
            f"{v['mean']:>12.1%} ({v['ci95'][0]:.1%} to {v['ci95'][1]:.1%})".rjust(26)
            for v in by_mode.values())
        lines.append(f"{t:16}{cells}")
    if "engine_latency_ms" in results:
        lat = results["engine_latency_ms"]
        lines += ["", f"engine time per request: median {lat['median']} ms, "
                      f"95th percentile {lat['p95']} ms"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="cta-replay", description="Replay command histories through the assistant and "
        "measure keystrokes saved. The results file contains numbers only, never commands.")
    ap.add_argument("--dataset", choices=DATASETS, default="cta",
                    help="what to replay (default: the assistant's own store, for volunteers)")
    ap.add_argument("--path", type=Path, help="dataset location, if not the default")
    ap.add_argument("--targets", default="engine,recency,match_prev_cmd,frecency",
                    help="comma-separated: " + ", ".join(TARGETS))
    ap.add_argument("--users", type=int, help="replay only the first N users")
    ap.add_argument("--out", type=Path, help="results file (default: cta-results-DATE.json)")
    args = ap.parse_args(argv)

    targets = [t.strip() for t in args.targets.split(",") if t.strip()]
    unknown = [t for t in targets if t not in TARGETS]
    if unknown:
        ap.error(f"unknown target(s): {', '.join(unknown)}")
    histories = load(args.dataset, args.path)
    if args.users:
        histories = histories[: args.users]
    if not any(len(h) for h in histories):
        print("cta-replay: no commands to replay", file=sys.stderr)
        return 1

    def progress(msg: str) -> None:
        print(f"\r  replaying... {msg}", end="", file=sys.stderr, flush=True)

    results = run(histories, targets, dataset=args.dataset, progress=progress)
    print(file=sys.stderr)
    out = args.out or Path(f"cta-results-{datetime.now():%Y-%m-%d}.json")
    out.write_text(json.dumps(results, indent=2) + "\n")
    print(report(results))
    print(f"\nresults written to {out} (summary numbers only)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
