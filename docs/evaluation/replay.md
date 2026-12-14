# Replay harness (P3)

**Status:** harness version 1.0.0, 14 Dec 2026. Code: [`src/cta/replay.py`](../../src/cta/replay.py). Results: [`results/`](../../results/).

The harness replays recorded command histories through the assistant, one keystroke at a time, and counts how many keys a user would have pressed. It is how every later claim about the engine (P4), the AI component (P5) and the final evaluation (P7) is measured, and it is the tool data volunteers run on their own computers.

## How it works

For each user, commands are replayed in the order they were typed. Before each command, the harness types it one character at a time and, after every character, asks the target for its suggestions exactly as the zsh plugin does (`suggest` and `complete`, up to five). Only after the command is finished does the target learn it, so every prediction uses earlier commands only, as in live use.

Two ways of accepting suggestions are simulated:

| Mode | What the simulated user can do | Matches |
|---|---|---|
| `whole` | Accept the suggestion with one key, only when it is the whole command | The right arrow in zsh-autosuggestions and fish |
| `tab` | Press Tab to accept the next part of the suggestion (D21), after Down/Up to pick one of the top five; one key per press | The cta interface |

The simulated user is **attentive**: they accept a suggestion only when the accepted text is exactly what they were about to type, and only when that saves keys. Real users miss some suggestions, so the figures are an upper bound; the same user is applied to every target, so differences between targets are fair. No suggestion is shown at an empty prompt, as in the live interface. Lines are trimmed of surrounding spaces. Keystroke savings is `1 − keys pressed / characters in the commands`, averaged per user, with a 95% confidence interval; targets are compared by paired differences over the same users.

**Targets:** `engine` is the real engine (redaction, store and ranking, run in memory); the baselines are the predictors from the usage-pattern analysis: `recency` (zsh-autosuggestions' default `history` strategy, and fish), `match_prev_cmd` (zsh-autosuggestions' other strategy), `frecency` and `markov1`.

**Results files** record the harness version, the engine version, the dataset size and the summary figures. They never contain commands, so volunteers can send them. The engine's time per request is also recorded.

## Results on KYPO (227 users, 13,704 commands)

| Target | `whole` | `tab` |
|---|---|---|
| engine (iteration 1: frecency) | 12.4% (11.2 to 13.7) | 24.4% (22.7 to 26.2) |
| recency (zsh-autosuggestions, fish) | 12.5% (11.2 to 13.8) | 24.5% (22.7 to 26.2) |
| match_prev_cmd (zsh-autosuggestions) | 12.4% (11.1 to 13.8) | 24.5% (22.7 to 26.3) |
| frecency | 12.5% (11.2 to 13.8) | 24.5% (22.7 to 26.3) |
| Markov-1 | 12.3% (11.0 to 13.6) | 24.5% (22.7 to 26.2) |

Findings:

1. **The cta interface doubles the savings.** Accepting suggestions in parts and choosing from the list saves 24.5% of keystrokes against 12.5% when only whole commands can be accepted, for the same predictions.
2. **Ranking alone makes no difference.** No method differs from recency by more than 0.25 points, and none significantly (all paired 95% intervals include zero). This confirms the analysis: the gain for P4 must come from better word-level prediction, not line ranking.
3. **Redaction has a small, deliberate cost.** The engine is the same frecency ranking, but it scores 0.04 points lower in `tab` mode (−0.24 to +0.16, not significant). The whole difference comes from commands it refused to remember because they contained a secret, such as a password hash assigned to a variable: it stored `NEWPASSWD=<redacted>` and so never suggested the password back.
4. **The engine is fast.** Its median time per request was 0.001 ms (95th percentile 0.003 ms) over 470,442 requests, far inside the 50 ms budget (N1); the socket adds 0.06 to 0.4 ms.

## Results on Schonlau (50 users, 726,900 commands)

The Schonlau data records program names only (`ls`, `cat`, `make`), over several months per user, so `whole` and `tab` behave almost the same.

| Target | `whole` | `tab` |
|---|---|---|
| engine (iteration 1: frecency) | 47.1% (45.2 to 49.0) | 47.1% (45.2 to 49.0) |
| recency (zsh-autosuggestions, fish) | 46.6% (44.6 to 48.5) | 46.9% (45.0 to 48.9) |
| match_prev_cmd (zsh-autosuggestions) | 52.2% (50.3 to 54.0) | 52.4% (50.6 to 54.3) |
| frecency | 47.1% (45.2 to 49.0) | 47.1% (45.2 to 49.0) |
| Markov-1 | 52.5% (50.6 to 54.4) | 52.7% (50.8 to 54.6) |

Over long histories the previous command matters: Markov-1 beats recency by 5.8 points (5.1 to 6.5) and match_prev_cmd by 5.5 (4.8 to 6.2), both significant, while frecency gains only 0.2. Part of this comes from chains of programs launched by scripts, which the dataset cannot separate from typed commands, so it is an upper bound; but it confirms that iteration 2 should weight candidates by the previous command. The engine answered 1,792,109 requests with a median of 0.003 ms (95th percentile 0.024 ms).

## Why these differ from the analysis

These figures are lower than the usage-pattern analysis (12.8% for whole lines, about 30% with its word model) because the harness models the real interface: no suggestion at an empty prompt, and only parts of actual suggestions can be accepted, rather than any word predicted from statistics.

## Effect on the P4 target

The requirements set the P4 target relative to the strongest baseline (+3 percentage points). From now on that baseline is measured with this harness, in `tab` mode, so the engine and baselines are compared under the same interface (decision D22). **On KYPO the strongest baseline is 24.5%, so the iteration 2 engine must reach at least 27.5%**, with a paired interval above zero. KYPO is the main test because it has full command lines; on Schonlau the engine must at least match Markov-1 (52.7%).

## Running it

```sh
cta replay                                   # volunteers: your own history, results file of numbers only
cta-replay --dataset kypo --path data/raw    # the public datasets (see data/README.md)
cta-replay --dataset schonlau
cta-replay --dataset zsh --path ~/.zsh_history --targets engine,recency
```
