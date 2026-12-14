# Context-based Terminal Assistant

Honours Stage Project **LBS-26-1112** · Oluwapelumi Adunola · BSc Computer Science with Industrial Placement · Supervisor: Jan Springer

A terminal assistant that suggests commands as you type, for zsh on Linux first, then macOS, remote servers over SSH, and bash. It learns from your command history and local context (working directory, Git state, the last command and its exit status), and keeps everything on your machine. Traditional prediction techniques (heuristic frequency and recency ranking, POSIX-based command parsing, sequence models) are combined with an AI component, and the project measures how much each technique and each kind of context actually helps.

## Status

| Phase | Objective | Due | Status |
|---|---|---|---|
| Usage-pattern analysis and requirements | P1 | 13 Nov 2026 | [Analysis](docs/analysis/usage-patterns.md) done; [requirements](docs/requirements.md) approved (v0.6) |
| Technique and technology selection | P2 | 27 Nov 2026 | Done: [technology selection](docs/technology-selection.md), [architecture](docs/architecture.md) |
| Evaluation dataset and replay harness | P3 | 18 Dec 2026 | Done: [replay harness](docs/evaluation/replay.md) |
| Traditional prediction engine | P4 | 5 Feb 2027 | Not started |
| AI component and hybrid ranking | P5 | 19 Feb 2027 | Not started |
| Shell integration and privacy controls | P6 | 26 Feb 2027 | Iteration 1: recording, inline suggestions and privacy commands working |
| Offline evaluation | P7 | 26 Mar 2027 | Not started |
| Heuristic evaluation and user study | P8 | 9 Apr 2027 | Not started |

## Repository layout

```
src/cta/datasets/   loaders that convert each dataset into one common format
src/cta/analysis/   usage-pattern analysis and baseline predictors (P1)
src/cta/engine/     the engine: redaction, SQLite store, prediction, socket server
src/cta/cli.py      the `cta` command (start/stop, pause, exclude, forget, import)
plugin/             the zsh plugin
tests/              unit tests, run by CI on every push
scripts/            dataset download helpers and the context loggers (zsh and bash)
bench/              performance measurements (e.g. engine latency)
docs/               requirements, analysis, decisions, technology selection, architecture, evaluation, demo script
results/            replay results (summary numbers only)
docs/study/         blank information sheet, consent form and questionnaire (signed forms are never stored here)
retros/             a short retrospective at the end of each two-week iteration
data/               local datasets only — ignored by Git, never committed
```

## Getting started

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest

sh scripts/fetch_schonlau.sh          # then download the KYPO data, see data/README.md
cta-analyse                           # regenerates docs/analysis/usage-patterns.md
cta-analyse --own ~/.zsh_history      # optionally include your own history (output stays local)
```

## Using the assistant (zsh, iteration 1)

Needs zsh 5.8+, Python 3.9+ and [zsh-autosuggestions](https://github.com/zsh-users/zsh-autosuggestions). Nothing needs installing with pip. Add to `~/.zshrc`, after zsh-autosuggestions:

```sh
source /path/to/zsh-autosuggestions/zsh-autosuggestions.zsh
source /path/to/context-terminal-assistant/plugin/cta.plugin.zsh
```

Open a new terminal. The engine starts in the background, records each command with its context, and suggests the rest of the line as you type:

| Key | What it does |
|---|---|
| Tab | Accept the suggestion. A long one is accepted in two parts: press Tab again for the rest. With no suggestion, Tab completes as usual |
| ↓ / ↑ | Choose another suggestion from the list under the command line |
| → | Accept the whole suggestion at once |

Then:

```sh
cta import          # learn from your existing ~/.zsh_history (passwords removed)
cta status          # is it running, how many commands it holds
cta pause / resume  # stop or restart recording
cta exclude [DIR]   # never record in DIR (default: the current directory)
cta forget          # delete everything it has recorded
cta replay          # measure keystrokes saved on your own history (results file: numbers only)
```

Commands typed with a leading space are never recorded. Secrets (passwords in options, tokens, keys, credentials in URLs) are removed before anything is stored. Everything stays in `~/.local/share/cta/cta.db`, readable only by you.

### Context logger only

To only log commands with their context (for the data-volunteer study), source `scripts/cta-log.zsh` (or `scripts/cta-log.bash` in `~/.bashrc`) instead. The log is written to `~/.local/share/cta/log.jsonl`, readable only by you, and never leaves your machine.

## Data and privacy

This repository is public, so it contains code and aggregate results only. Command histories, participant data and consent forms are never committed (`.gitignore` enforces this). See [data/README.md](data/README.md) for the datasets used and their licences.
