---
name: agentreclaim
description: Scan a Windows PC for disk and RAM leftovers from AI coding agents and explain them in plain English. Read-only by default; never delete without explicit user approval.
---

# AgentReclaim

When the user says their disk is full, their PC is slow after using AI agents, or asks what Claude Code / Codex / Cursor left behind:

1. Run `agentreclaim scan` (add `--root <projects folder>` when known). This is read-only.
2. Show the user the total, the biggest items, and the verdicts: safe / review / keep. Explain in plain words.
3. Run `agentreclaim processes` to show leftover dev servers and RAM. Never stop a process yourself.
4. Only if the user explicitly approves specific item numbers, run `agentreclaim clean <numbers> --approve`. Items go to quarantine, not permanent delete.
5. Tell the user `agentreclaim undo` restores everything, and `agentreclaim empty --approve` frees the space permanently.

Never touch chats, settings, memory, credentials, source code, or `.git`. Never use `--empty` unless the user clearly asks to free the space for good.
