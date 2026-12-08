# Context-based Terminal Assistant

Honours Stage Project **LBS-26-1112** · Oluwapelumi Adunola · BSc Computer Science with Industrial Placement · Supervisor: Jan Springer

A terminal assistant that suggests commands as you type, for zsh on Linux first, then macOS, remote servers over SSH, and bash. It learns from your command history and local context (working directory, Git state, the last command and its exit status), and keeps everything on your machine. Traditional prediction techniques (heuristic frequency and recency ranking, POSIX-based command parsing, sequence models) are combined with an AI component, and the project measures how much each technique and each kind of context actually helps.

## Status

| Phase | Objective | Due | Status |
|---|---|---|---|
| Usage-pattern analysis and requirements | P1 | 13 Nov 2026 | [Analysis](docs/analysis/usage-patterns.md) done; [requirements](docs/requirements.md) approved (v0.6) |
| Technique and technology selection | P2 | 27 Nov 2026 | Done: [technology selection](docs/technology-selection.md), [architecture](docs/architecture.md) |
| Evaluation dataset and replay harness | P3 | 18 Dec 2026 | Not started |
| Traditional prediction engine | P4 | 5 Feb 2027 | Not started |
| AI component and hybrid ranking | P5 | 19 Feb 2027 | Not started |
| Shell integration and privacy controls | P6 | 26 Feb 2027 | Not started |
| Offline evaluation | P7 | 26 Mar 2027 | Not started |
| Heuristic evaluation and user study | P8 | 9 Apr 2027 | Not started |

## Repository layout

```
src/cta/datasets/   loaders that convert each dataset into one common format
src/cta/analysis/   usage-pattern analysis and baseline predictors (P1)
tests/              unit tests, run by CI on every push
scripts/            dataset download helpers and the context loggers (zsh and bash)
bench/              performance measurements (e.g. engine latency)
docs/               requirements, analysis, decisions, technology selection, architecture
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

To record your own commands with their context (directory, Git state, exit status), add this to `~/.zshrc`:

```sh
source /path/to/context-terminal-assistant/scripts/cta-log.zsh
```

For bash, add `source /path/to/context-terminal-assistant/scripts/cta-log.bash` to `~/.bashrc` instead.

The log is written to `~/.local/share/cta/log.jsonl`, readable only by you, and never leaves your machine. Commands typed with a leading space are not recorded.

## Data and privacy

This repository is public, so it contains code and aggregate results only. Command histories, participant data and consent forms are never committed (`.gitignore` enforces this). See [data/README.md](data/README.md) for the datasets used and their licences.
