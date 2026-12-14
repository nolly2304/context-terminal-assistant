# Requirements specification

**Project:** LBS-26-1112 Context-based Terminal Assistant · **Objective:** P1 · **Status:** v0.6, 8 Dec 2026. v0.5 approved by Jan Springer on 3 Dec; this version makes the minor edits he suggested

Priorities use MoSCoW: **Must** (needed for the project to succeed), **Should** (expected, but the project still succeeds without it), **Could** (only if time allows), **Won't** (out of scope). Each requirement traces to a PDD objective and to a delivery stage (§2). Evidence refers to the [usage-pattern analysis](analysis/usage-patterns.md).

## Changes since v0.5, following the feedback of 3 Dec

1. **§13 now records the technology selection as completed.** P2 finished on 25 Nov, so the section is renamed and its last column reads "Decision". The full comparison stays in [technology-selection.md](technology-selection.md).
2. **F10 stays a Must, with its wording made unambiguous.** Building and evaluating AI re-ranking is a primary objective (P5), so it is required. "Used only if ready" referred to timing on each keystroke (N2), not to the schedule: the AI result is shown only if it arrives within 300 ms, so it never delays the traditional suggestion. If the evaluation finds no improvement, re-ranking ships switched off by default and that is reported as the result.
3. **Key dates (§2) show the current status**: P1 and P2 complete, Task 5 architecture done, and the next deadlines.

## 1. Users and situations

| Situation | Example | What it needs |
|---|---|---|
| Developer on their own Linux machine | Long-term use of zsh in many project folders | Learns personal habits; directory and Git context |
| Engineer on a remote Linux server over SSH | Running `systemctl`, `journalctl`, `nmcli`, `docker` on a server | Works on the server's own shell; nothing leaves the server |
| Newcomer to a system | First hour on an unfamiliar server (closest to the KYPO data) | Useful with little history; completes options and arguments, not just whole lines |

## 2. Minimum core and stages

The **core** is what must be delivered and evaluated for the project to succeed. Stages after it are added in this order; if time runs short they are dropped from the end, so the core is never put at risk. The order puts the cheapest stage first (macOS uses the same shell) and the hardest last (inline suggestions in bash need an add-on).

| Stage | What it adds | Planned | If late |
|---|---|---|---|
| **Core** | Zsh on a local Linux machine: recording with context (F1); traditional engine with whole-line, word-by-word and next-word prediction (F5–F7); inline suggestions as you type, plus Tab completion (F2, F3, F4); AI re-ranking (F10, F11) and on-request generation (F20); privacy controls (F12); offline evaluation with the replay harness (P3, P7); heuristic evaluation and user study run on the core (P8) | Iterations 1–3, 30 Nov – 19 Feb | Cannot be dropped |
| **Stage 2** | macOS (N8). Zsh is the default shell there, so this is mainly testing | Iteration 4, by 26 Feb | Linux only |
| **Stage 3** | Use on a remote Linux server over SSH, with zsh installed on the server (F18, N6) | Iteration 4, by 26 Feb | Described as future work; user study runs on a local Linux VM |
| **Stage 4** | Bash (F19): the context logger already supports bash; suggestions through a key binding and Tab completion, and inline via ble.sh | Only if ahead, by 26 Mar | Bash users can still contribute data through the logger |

Inside the core, only the Must requirements cannot be dropped. Its Should items (F3, F8, F9, F14, F20) are dropped first if the core runs late.

| Key dates | |
|---|---|
| P1 requirements | Complete: v0.4 approved 26 Nov, v0.5 approved 3 Dec (about two weeks past the planned 13 Nov) |
| P2 technique and technology selection | Complete, 25 Nov ([technology-selection.md](technology-selection.md)) |
| Task 5 architecture and design | Complete, 1 Dec ([architecture.md](architecture.md)) |
| Iteration 1 and P3 replay harness | 18 Dec |
| Interim report | 14 Jan |
| Heuristic evaluation | 22–26 Feb |
| User study sessions | 1–19 Mar, before Easter (28 Mar 2027) |
| Offline evaluation | 1–26 Mar |
| Secondary objectives | 29 Mar – 9 Apr, if on track |
| **Secondary** | S1 destructive-command warnings (F15), S2 natural-language mode (F16), S3 local vs hosted model comparison, S4 packaging | After the offline evaluation, 29 Mar – 9 Apr, only if on track | Dropped |

## 3. Functional requirements

| ID | Requirement | Priority | Stage | Objective |
|---|---|---|---|---|
| F1 | Record each command with its context (§7) into a local store as it is run, using zsh's `preexec` and `precmd` hooks | Must | Core | P6 |
| F2 | Show the best suggestion inline, greyed out after the cursor, as the user types, through zsh's line editor (ZLE) | Must | Core | P6 |
| F3 | List the top candidates (up to five) under the command line as the user types; Down and Up choose one, Tab accepts it (D21) | Should | Core | P6 |
| F4 | Accept a suggestion only with an explicit key (Tab, or the right arrow); a long suggestion can be accepted in two parts; never run anything automatically (D21) | Must | Core | P6 |
| F5 | Suggest whole command lines that match what has been typed | Must | Core | P4 |
| F6 | Complete the current word (program, subcommand, option or argument). POSIX utility syntax separates options from operands, e.g. `ls -la /tmp` is options `-la` and operand `/tmp`. Tools with their own subcommand grammar (`nmcli`, `git`, `docker`) also need subcommand awareness, taken from zsh's completion definitions and from the subcommands seen in history: `nmcli dev wifi list` is subcommand `device` (abbreviated, which nmcli itself accepts), then object `wifi` and action `list` | Must | Core | P4 |
| F7 | Predict the next word from the words typed so far with an n-gram language model over command words, e.g. after `nmcli device wifi` suggest `connect` or `list` | Must | Core | P4 |
| F8 | Context-aware history recall: a better Ctrl+R that ranks past commands by relevance to the current context, using the shell history file and the local store | Should | Core | P4 |
| F9 | Suggest a likely next command at an empty prompt | Should | Core | P4 |
| F10 | AI re-ranking: a small language model re-orders the traditional engine's top candidates. On each keystroke its result is shown only if it arrives within 300 ms (N2), so it never delays the traditional suggestion. It is built and evaluated in full; if it does not improve results, it ships switched off by default | Must | Core | P5 |
| F11 | AI component runs locally by default; a hosted model is used only after the user opts in, and only after secrets are redacted | Must | Core | P5 |
| F12 | Let the user exclude directories or commands from recording, pause recording, and delete all stored data with one command | Must | Core | P6 |
| F13 | Each predictor and context signal can be switched on or off by configuration, for evaluation | Must | Core | P3, P7 |
| F14 | Import existing `~/.zsh_history` (and `~/.bash_history`) so suggestions are useful from day one | Should | Core | P4 |
| F15 | Warn before accepting a destructive or high-risk command (e.g. `rm -rf /`, `dd`, `mkfs`) | Could | Secondary | S1 |
| F16 | Natural-language mode: describe a task ("rename all .jpeg files to .jpg"), get a command | Could | Secondary | S2 |
| F17 | fish, PowerShell or Windows support | Won't | — | — |
| F18 | Install and run entirely on a remote Linux server, as described in §5 | Should | 3 | P6 |
| F19 | Bash support: suggestions through a readline key binding and Tab completion (`complete`), and inline via ble.sh | Could | 4 | P6 |
| F20 | On-request AI generation: when the user presses a key, a small language model writes a command from what has been typed and the context. It never generates on every keystroke | Should | Core | P5 |

## 4. Non-functional requirements

| ID | Requirement | Priority | Stage | How it is checked |
|---|---|---|---|---|
| N1 | Traditional suggestions: median ≤ 50 ms, 95th percentile ≤ 100 ms, measured on the machine where the shell runs, from key press to suggestion ready. Over SSH this excludes network time, which affects every keystroke equally with or without the assistant | Must | Core | Timing in the replay harness and in the shell |
| N2 | AI re-ranking never delays the traditional suggestion: it replaces it only if ready within 300 ms. On-request generation responds within 2 s on the development laptop | Must | Core | Timing |
| N3 | No network traffic in the default configuration | Must | Core | Network monitoring during a scripted session |
| N4 | Secrets are redacted before anything is stored or sent (passwords in flags, tokens, keys, credentials in URLs) | Must | Core | Test suite of seeded secrets: all must be redacted |
| N5 | Local store readable only by the user (file mode 0600) | Must | Core | Automated test |
| N6 | Works with zsh 5.8 or later on Linux. On a remote server it needs zsh, Python 3 and no extra network access. Installing zsh normally needs sudo; without it, zsh can be built in the user's home directory, or the server can use bash (Stage 4). On a shared server each user runs their own background process and store under their own account; nothing system-wide is installed | Must (local) / Should (SSH) | Core / 3 | CI on Linux; manual SSH test |
| N7 | Records and suggests standard POSIX command syntax, whichever shell is used | Must | Core | Tests |
| N8 | Works on macOS with its default zsh | Should | 2 | Manual test |
| N9 | Background process ≤ 200 MB resident memory without a local model, so it fits a small server | Should | Core | Measured |
| N10 | All core modules covered by unit tests; CI runs on every push | Must | Core | CI |

## 5. Where each component runs

| Component | Local use | Over SSH |
|---|---|---|
| Shell integration (zsh line editor widgets, Tab completion) | Laptop | Server (zsh installed there) |
| Recorder and local store | Laptop | Server |
| Traditional engine | Laptop | Server |
| AI component | Laptop | Server, only if it has enough memory; otherwise switched off. Never on the laptop for a remote shell by default |

Over SSH, only the normal terminal traffic crosses the connection: keystrokes one way and screen output the other, exactly as without the assistant. History and context never leave the server. Sending context back to the laptop's model through an SSH tunnel is possible, but would only be an opt-in with redaction, and is not planned. Details are in the one-page SSH sketch.

## 6. Datasets and the signals they record

| Dataset | Users | Commands | Full command line | Directory | Host | Time | Exit status | Git state | Use |
|---|---|---|---|---|---|---|---|---|---|
| Schonlau et al. (2001) | 50 | 750,000 | No (program name only) | No | No | No | No | No | Long-term repetition and sequences |
| Švábenský et al. (2021), KYPO | 175 | 10,956 bash | Yes | Yes | Yes | Yes | No | No | Newcomer case: prediction and word-by-word completion |
| Ošlejšek et al. (2023), KYPO | 52 | 2,748 bash | Yes | Yes | Yes | Yes | No | No | As above |
| My own shell history, Oct 2026 onwards | 1 | grows | Yes | No | No | If timestamps on | No | No | Personal long-term use |
| My own use with the context logger, from Nov 2026 | 1 | grows | Yes | Yes | Yes | Yes | **Yes** | **Yes** | The only source for exit status and Git state |
| Volunteers with the context logger (§8) | target 5–10 | grows | Yes | Yes | Yes | Yes | Yes | Yes | Generalise the context results |

**KYPO stands for the newcomer case** (§1): each trainee does one short exercise in a few directories. It does not represent long-term use, which comes from Schonlau (program names only) and the logger data.

**Consequence for risk R4.** The context comparison in P7 can test directory, host and time on 227 public users, but exit status and Git state only on my own logged use plus volunteers. R4 (too little or unrepresentative data) is raised from likelihood 3 to 4 (score 16). Mitigation: the context logger (`scripts/cta-log.zsh`, with a bash version) runs on my machines from now, giving about five months of data before P7, and volunteers are recruited in December. Contingency: report exit status and Git state as a single-user case study, and say so.

**Volunteers are beneficial, not essential.** Every evaluation in P7 can be run on the public datasets and my own logged data alone. Volunteers widen the evidence for exit status and Git state; if few or none take part, those signals are reported as a single-user case study and nothing else changes.

## 7. Candidate context signals

| # | Signal | Recorded by | Evidence so far | Decision |
|---|---|---|---|---|
| C1 | What has been typed so far (characters and words) | All | The core of suggestion. On KYPO, word-by-word completion raises keystrokes saved from 13.1% to 29.9% (+16.8 pp, significant) | Must |
| C2 | Previous command(s) | All | On Schonlau, a first-order sequence model predicts the next program far better than frecency (57.6% vs 21.3% top-1, +36.4 pp, significant), though script-launched chains inflate this. On KYPO, using the previous command predicts the next command better than zsh-autosuggestions' own previous-command strategy `match_prev_cmd` (11.2% vs 7.7% top-1, +3.5 pp, significant), but saves no more keystrokes (13.0% vs 12.9%, not significant) | Must |
| C3 | Working directory | KYPO, logger | On KYPO, filtering by directory *lowered* top-1 accuracy by 1.4 pp (significant): a median of 3 directories in short sessions leaves too little data per directory. This reflects the newcomer case KYPO stands for. To be used as a re-weighting signal, and re-tested on long-term use | Should |
| C4 | Host (machine) | KYPO, logger | No gain on KYPO (median 1 host per trainee); matters when one history spans a laptop and servers | Should |
| C5 | Exit status of the last command | Logger only | Not in any public dataset. A failed command is often retried or corrected | Should |
| C6 | Git state (in a repository, branch, uncommitted changes) | Logger only | Not in any public dataset. Strong prior for `git` commands | Should |
| C7 | Time since the last command (session start) | KYPO, logger | Not yet analysed | Could |
| C8 | Files in the working directory | Live only | For completing file arguments, e.g. in rename commands | Could |

## 8. Data handling and release

- **Released (public repository):** code, the replay harness, download scripts for the public datasets, and aggregate results only. The public datasets themselves are not redistributed; anyone can download them from their original sources.
- **Never released or submitted:** my own logs and any volunteer's history. They stay on the owner's machine or on university-approved storage, are not in the repository, and are deleted by September 2027. The PDD's "anonymised datasets" deliverable is replaced by "the replay harness and aggregate results".
- **Volunteers (agreed 19 Nov; beneficial, not essential, see §6):** volunteers run the logger and the replay harness on their own machine and send me only the summary results (accuracy and keystrokes saved per signal), never their commands. They are participants, so they sign a consent form, and they answer a short questionnaire (the 10-item System Usability Scale plus a few questions on whether the assistant helped).
- **Costs of this design:** I cannot inspect or re-analyse volunteer data; a bug in the harness means every volunteer must rerun it; and examiners cannot reproduce volunteer results. To reduce these, the harness is tested on the public datasets before it goes to volunteers, each result file records the harness version, volunteers keep their logs until the project ends so they can rerun it, and volunteer results are reported separately from the public-data results, which examiners can reproduce.

## 9. Baselines

| Baseline | What it does | How it is compared |
|---|---|---|
| zsh-autosuggestions, `history` strategy (default), and fish | Suggest the most recent past command that starts with what has been typed | Simulated in the replay harness. On KYPO: 12.8% of keystrokes saved; 6.2% top-1 next command |
| zsh-autosuggestions, `match_prev_cmd` strategy | Prefers the most recent match that followed the previous command | Simulated. On KYPO: 12.9% of keystrokes saved; 7.7% top-1 next command. The comparison for C2 |
| Word-by-word completion by position (Task 3) | Completes each word from words seen in the same position, on top of any of the rankings above | On KYPO: 29.9–30.1% of keystrokes saved, whichever ranking is used. The strongest measured baseline |
| ble.sh auto-complete (bash) | The same history-based strategy, in bash | Same simulation; the likely base for Stage 4 |
| Plain zsh | Tab completion and Ctrl+R history search only | The "without assistant" condition in the user study |
| McFly, Atuin | Ranked history search with some context | Compared with F8 on features; McFly's ranking can be simulated if time allows |

## 10. Evaluation design notes

- **Unit of analysis is the user.** Each measure is computed per user, then compared between methods with paired tests across users, so one user's many sessions are not treated as independent. For my own logged use (one user), the unit is the day, results are reported as a case study, and no general claim is made from it.
- **What counts as success.** Success is a working prototype that realises the core (§2) and an honest evaluation of it. Comparisons with other tools are reported and discussed, but coming out level with, or slightly behind, a mature tool is not a failure.
- **User study results are descriptive.** With 8–12 participants, task times, keystrokes and SUS are reported with medians, ranges and effect sizes, not significance tests.

## 11. Example tasks

Used in the replay evaluation and the user study. Chosen because the commands are long, hard to remember, or easy to get wrong.

| Task | Typical commands |
|---|---|
| Network management | `nmcli device status`, `nmcli device wifi list`, `nmcli device wifi connect <SSID> password <pw>`, `nmcli connection show` |
| Renaming many files by a pattern | `rename 's/\.jpeg$/.jpg/' *.jpeg`, or `for f in *.jpeg; do mv -- "$f" "${f%.jpeg}.jpg"; done` |
| Version control | `git status`, `git add`, `git commit -m "…"`, `git push origin <branch>` |
| Services and logs on a server | `systemctl status <service>`, `journalctl -u <service> --since today`, `tail -f /var/log/syslog` |

Renaming is a useful test because Linux has two different `rename` tools with different syntax (the Perl version and the util-linux version), so the right suggestion depends on the system.

## 12. Evaluation targets

Targets are relative to the baselines measured in Task 3 (§9). All baselines are re-measured on the same held-out sessions in P7, and differences are reported as paired differences with 95% confidence intervals.

| Measure | Measured baseline (KYPO) | Target |
|---|---|---|
| Keystrokes saved, traditional engine (P4) | 29.9–30.1% (word-by-word by position) | At least 3 pp more than the strongest baseline, with the interval excluding zero |
| Next-command top-1 at an empty prompt (F9) | 11.2% (sequence model); 7.7% (`match_prev_cmd`) | Engine at least matches the sequence model |
| AI re-ranking, F10 (hybrid vs traditional engine) | — | The difference is the research question: reported with its interval. A measured null result is a valid outcome |
| AI generation, F20 | — | Share of example tasks (§11) where the generated command is correct, reported descriptively |
| Each context signal (C3–C6) | — | Effect reported with its interval; no target set |
| Latency | — | As N1 and N2 |
| Privacy | — | As N3 and N4 |
| Usability | Plain zsh | SUS ≥ 68; fewer keystrokes and shorter task times than plain zsh (descriptive) |

**Why 3 percentage points.** On KYPO, once word-by-word completion is added, the existing ranking methods differ from each other by at most 0.2 pp (not significant), so further gains have to come from better word prediction: the subcommand-aware parser (F6) and the n-gram model (F7). With 227 users, a paired difference of about 0.2–0.3 pp is already statistically detectable, so detection is not the limit; the target is about practical value. 3 pp is a tenth more than the 30% the strongest baseline saves, and on the average KYPO command of 23 characters it is about 0.7 fewer keystrokes per command, which a user would notice. A smaller improvement that is statistically significant is still reported as a positive, but partial, result. The target is not a condition for the project's success (§10).

## 13. Technology selection (completed in P2)

P2 was completed on 25 Nov. This table summarises the options considered and the decision taken for each component; the comparison, measurements and reasoning are in [technology-selection.md](technology-selection.md).

| Component | Options considered | Decision |
|---|---|---|
| Shell integration | Own zsh line-editor (ZLE) widgets; a custom strategy for zsh-autosuggestions; zsh's completion system for Tab | zsh-autosuggestions strategy for inline suggestions; completion function for Tab; own widget for F20 |
| Engine process | Python started per keystroke; resident Python process; resident compiled process (e.g. Rust) | Resident Python process (measured 0.06–0.4 ms per query against 37–46 ms per start) |
| Shell–engine link | Unix socket via zsh's `zsocket`; a helper program; `coproc` | Unix socket via `zsocket` |
| Data storage | JSON lines files; SQLite (Python `sqlite3`) | SQLite for the local store; JSON lines kept for the logger and exports |
| Traditional prediction | Recency, frequency, frecency; Markov and n-gram models; POSIX parsing with learned subcommands | Frecency, previous command and context weights for lines; n-gram over parsed words |
| Local language model | Qwen2.5-Coder-0.5B, SmolLM2-360M, ~1B models; llama.cpp runtime | Qwen2.5-Coder-0.5B via llama.cpp, provisional until timed on the development laptop |
| Hosted language model | A commercial model API | Opt-in only, for F20 |
| Testing and CI | pytest; GitHub Actions on Linux with zsh and bash | Both in use |

