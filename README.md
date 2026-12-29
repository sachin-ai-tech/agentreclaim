# AgentReclaim

![AgentReclaim](assets/banner.png)

**Your AI agents ate your disk. See exactly what — and get it back safely.**

Claude Code, Codex, Cursor, npm, Docker and local AI models quietly leave gigabytes behind on Windows: caches, temp files, stale `node_modules`, old models, dev servers still holding RAM. AgentReclaim finds them, explains every item in plain English, and moves only what you approve to a quarantine you can undo.

![Demo](assets/demo.png)

## How to use

**1. Install** (Python 3.9+, no dependencies):

```powershell
pipx install git+https://github.com/sachin-ai-tech/agentreclaim
```

**2. Scan** — read-only, nothing is deleted:

```powershell
agentreclaim scan --root C:\projects
```

**3. Read the report.** Every item says who left it, how big it is, how old it is, and one verdict:

- **safe** — rebuilt or re-downloaded automatically
- **review** — your decision (for example local AI models: large, slow to re-download)
- **keep** — probably still in use

Want a page you can share? `agentreclaim scan --html report.html`

**4. Approve the numbers you want cleaned:**

```powershell
agentreclaim clean 3 4 5 --approve
```

Approved items move to a quarantine folder with a journal. **Nothing is permanently deleted.**

**5. Undo anytime, or free the space when you are sure:**

```powershell
agentreclaim undo              # put everything back
agentreclaim empty --approve   # permanently delete the quarantine
```

**Leftover dev servers eating RAM?**

```powershell
agentreclaim processes
```

AgentReclaim lists them. It never stops a process by itself — you close the ones you recognise in Task Manager.

## Let your agent run it

AgentReclaim ships an agent skill (`skills/agentreclaim/SKILL.md`). Install it and just say *"my disk is full"* — your agent runs the read-only scan, explains the report, and cleans only the numbers you approve.

```powershell
npx skills add sachin-ai-tech/agentreclaim --skill agentreclaim
```

## Safety

- **Scan first, always.** Cleaning requires `--approve` and explicit item numbers.
- **Undo by default.** Quarantine + journal; permanent delete is a separate, explicit step.
- **Never touched:** your chats, settings, memory, credentials, source code, `.git`, Windows and Program Files. Symlinks are refused.
- **Local-only.** No network, no telemetry, no account. It reads names, sizes and dates — never file contents.
- **Processes are listed, never killed.**

## Why another cleanup tool?

Honest answer: Windows cleanup tools exist. AgentReclaim is different in focus, not in claiming to be first: it is built for people who build with AI agents (not only professional developers), attributes every gigabyte to the agent or tool that left it, shows leftover dev-server RAM next to disk, explains verdicts in plain English, and can be driven by your agent through the included skill — with the agent allowed to look, never to delete on its own.

## Honest limits

- Sizes are measured on your machine; very large folders are capped and marked truncated.
- Docker and model folders are flagged **review**: compact or remove them with their own tools (`docker system prune`, `ollama rm`) when you decide.
- A "safe" cache still costs a re-download or rebuild next time. That is the trade, stated per item.
- Windows-first paths; the scanner also runs on macOS/Linux for the common agent folders.

## Development

```powershell
python tests/test_cli.py
```

Zero runtime dependencies. MIT licensed. Free and open source.

## Roadmap

- Recycle Bin option on Windows
- Per-agent growth history ("what grew this week")
- Worktree awareness with git-state checks
- One-file Windows executable
