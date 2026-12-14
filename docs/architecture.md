# Architecture and design (Task 5)

**Status:** 1 Dec 2026. Builds on the [requirements](requirements.md) (v0.5) and the [technology selection](technology-selection.md). This describes the core (zsh on Linux); later stages reuse it unchanged except for the shell layer.

## Components

```
 zsh (one per terminal)                         ctad: resident engine (one per user)
┌──────────────────────────────┐   Unix socket  ┌─────────────────────────────────────────┐
│ cta.plugin.zsh               │  (zsocket,     │ server     one JSON request per line     │
│  • preexec/precmd hooks ─────┼── record ─────►│ redact     remove secrets before storing  │
│  • zsh-autosuggestions       │                │ store      SQLite, file mode 0600         │
│    strategy "cta" ───────────┼── suggest ────►│ parser     POSIX options + subcommands    │
│  • Tab completer _cta ───────┼── complete ───►│ predictors frecency, previous command,    │
│  • widget cta-generate ──────┼── generate ───►│            context weights, n-gram words  │
│    (F20, on request)         │◄── reply ──────│ ranker     combines the predictors        │
└──────────────────────────────┘                │ ai         re-rank (F10) / generate (F20) │
                                                │            optional, llama.cpp            │
 cta (command-line tool)                        └─────────────────────────────────────────┘
  pause · exclude · forget · import · export            ▲ same library, no socket
                                                         │
 cta-replay (evaluation harness, P3) ────────────────────┘ runs predictors on datasets offline
```

| Component | Responsibility | Requirements |
|---|---|---|
| `cta.plugin.zsh` | Records each command and its context; asks the engine for suggestions; starts the engine if it is not running | F1, F2, F3, F4, F20 |
| `ctad` (engine) | Answers requests within 50 ms; keeps the models in memory and updates them as commands are recorded | F5–F10, N1, N2, N9 |
| `redact` | Replaces passwords in flags, tokens, keys and credentials in URLs with placeholders before anything is stored or sent | N4, F11 |
| `store` | SQLite database holding the redacted history and context | F1, F12, N5 |
| `cta` command-line tool | Pause recording, exclude directories, delete everything, import `~/.zsh_history`, export for the harness | F12, F14 |
| `cta-replay` | Replays datasets keystroke by keystroke against any predictor, using the engine's own library, so evaluation and live use run the same code | F13, P3, P7 |

## How a suggestion is produced

1. The user types a character. zsh-autosuggestions calls the `cta` strategy in a background subshell, so typing never waits.
2. The strategy sends `{"op":"suggest","prefix":"nmcli dev","cwd":"…","session":"…"}` over the socket with `zsocket` (measured: 0.4 ms round trip).
3. The engine parses the prefix, gets whole-line candidates (ranked by frecency, previous command and context) and a word completion from the n-gram model, picks the best continuation, and replies `{"suggestion":"nmcli device wifi list"}`.
4. The plugin shows the rest in colour, with up to five alternatives listed under the command line. The user presses Tab to accept it (a long one in two parts), Down and Up to choose another, or keeps typing.

**AI re-ranking (F10)** runs in a background thread inside the engine and never delays step 3. Its ordering for the current prefix is used from the next request once ready. Replacing a suggestion that is already on screen is investigated in Iteration 3. **AI generation (F20)** is a separate request, sent only when the user presses its key.

## Recording a command

`preexec` saves the command line and the context at the time it was typed; `precmd` adds the exit status and sends `{"op":"record",…}` to the engine. The engine redacts the line, stores it, and updates its models. Commands typed with a leading space, commands in excluded directories, and anything typed while recording is paused are never sent. This follows the tested context logger (`scripts/cta-log.zsh`).

## Socket protocol

One JSON object per line in each direction. Every request carries `op`; unknown fields are ignored, so the protocol can grow.

| `op` | Request fields | Reply |
|---|---|---|
| `suggest` | `prefix`, `cwd`, `session` | `suggestion` (may be empty) |
| `complete` | `prefix`, `cwd`, `session`, `k` | `lines` and `candidates` (top k, for the list under the command line) |
| `record` | `line`, `cwd`, `session`, `host`, `git_branch`, `git_dirty`, `exit`, `t` | `ok` |
| `generate` | `prefix`, `cwd`, `session` | `command` (F20) |
| `ping` | — | `version`, number of stored commands, paused, excluded directories |
| `pause`, `resume`, `forget`, `exclude`, `include`, `import` | `dir` or `path` where needed | `ok` (privacy controls used by the `cta` command) |
| `shutdown` | — | `ok`, then the engine exits |

## Data store

SQLite file at `~/.local/share/cta/cta.db`, mode 0600, in a directory with mode 0700. The socket is `~/.local/state/cta/ctad.sock`; if that path is longer than a Unix socket allows (about 104 bytes), `$TMPDIR/cta-<uid>/ctad.sock` is used instead.

| Table | Columns |
|---|---|
| `commands` | `id`, `t`, `session`, `host`, `cwd`, `git_branch`, `git_dirty`, `exit`, `line` (redacted), `program` |
| `settings` | `key`, `value` (paused, excluded directories, model on or off) |

The models (frecency scores, previous-command counts, n-gram counts, learned subcommands) are rebuilt from `commands` when the engine starts and updated in memory as commands arrive. Nothing derived is stored, so deleting `commands` removes everything (F12).

## Security and privacy

- The socket lives in a directory only the user can open, and the engine checks that each connection comes from the same user (`SO_PEERCRED`).
- No network access unless the user opts in to a hosted model (N3); the hosted path receives only redacted text.
- The engine never runs commands; it only returns text (F4).

## Lifetime

One engine per user, shared by all their terminals. The plugin starts it on the first prompt if `ping` fails; it stops after a period with no requests. If the engine is unavailable, suggestions fall back to zsh-autosuggestions' own `history` strategy, so the shell never breaks.

## Build order

| Iteration | Builds |
|---|---|
| 1 (30 Nov – 18 Dec) | `redact`, `store`, `record` path, engine server with `ping` and `suggest` (frecency only), plugin hooks and strategy, `cta` pause/forget/import; repeat the latency benchmark on the development laptop |
| Task 6 (to 18 Dec) | `cta-replay` on the public datasets and logger output |
| 2 (11 Jan – 5 Feb) | `parser`, n-gram word model, previous-command and context weights, `complete` and Tab |
| 3 (25 Jan – 19 Feb) | `ai`: re-ranking (F10), `generate` and its widget (F20) |
| 4 (8 – 26 Feb) | macOS, SSH, exclusions, remaining privacy controls |
