# Demo script (screencast)

A two-minute screencast of the assistant, recorded on macOS with QuickTime. The supervisor asked for one on 10 Dec 2026, as material for the reports; the final showcase video can reuse it.

## Before recording (10 minutes)

1. **Update and restart:** `cd ~/context-terminal-assistant && git pull && cta stop && exec zsh`
2. **Make the text big:** in Terminal, press **Cmd +** three or four times (about 18 pt), and make the window about two-thirds of the screen.
3. **Pick a clean theme:** Terminal → Settings → Profiles → **Pro** (dark) or **Basic** (light), then **Default**. Suggestions show in cyan, which reads on both.
4. **Teach it the demo commands.** Run each once, so they come up when you need them:
   ```
   cd ~/context-terminal-assistant
   git status
   git log --oneline -5
   git log --oneline --graph --all | head -20
   git fetch --prune
   ls -la
   ```
5. **Quiet the screen:** turn on Do Not Disturb, and close other windows.
6. Run `clear`.

## Recording

Press **Cmd + Shift + 5**, choose **Record Selected Portion**, drag the box around the Terminal window, and click **Record**. Stop with the stop button in the menu bar. QuickTime saves a `.mov` file on the Desktop.

Lines starting with a **space and #** are captions: the viewer reads them, nothing runs, and the leading space means the assistant does not record them, which is part of the demo. Type at a normal pace and pause for about two seconds after each step so viewers can see what happened.

| # | Type | What the viewer sees |
|---|---|---|
| 1 | ` # Context-based Terminal Assistant: it suggests commands as you type` (Enter) | The title |
| 2 | ` # 1. A suggestion appears in colour; Tab accepts it` (Enter) | |
| 3 | `git s` … pause … **Tab**, **Enter** | `tatus` appears in cyan, Tab completes `git status`, it runs |
| 4 | ` # 2. Your usual options are listed; Down chooses, Tab accepts` (Enter) | |
| 5 | `git ` … pause … **↓** **↓** … **Tab**, **Enter** | The list of your git commands; the › moves; the chosen one runs |
| 6 | ` # 3. Long commands are accepted in two parts` (Enter) | |
| 7 | `git log --oneline --g` … pause … **Tab** … pause … **Tab**, **Enter** | First Tab adds `raph --all` and stops before the pipe; second Tab adds the rest, `\| head -20` |
| 8 | ` # 4. With no suggestion, Tab still completes files` (Enter) | |
| 9 | `cat REA` **Tab**, then **Ctrl+C** | Completes to `README.md` |
| 10 | ` # 5. Passwords are never stored` (Enter) | |
| 11 | `export API_TOKEN=abc123` (Enter) | A made-up token |
| 12 | `sqlite3 ~/.local/share/cta/cta.db "select line from commands order by id desc limit 2"` (Enter) | The stored line reads `export API_TOKEN=<redacted>` |
| 13 | ` # 6. Everything stays on this computer, and you control it` (Enter) | |
| 14 | `cta status` (Enter) | Running, number of commands, recording |
| 15 | `cta pause` (Enter), `cta resume` (Enter) | Recording paused and resumed |

Tip: paste step 12 instead of typing it (copy it from this file before you start).

## After recording

- Watch it once. If a step went wrong, record again: it takes two minutes.
- Name it `Demo.mov` and upload it to your university OneDrive. Share the link with the supervisor together with the interim report draft (4 to 8 January).
