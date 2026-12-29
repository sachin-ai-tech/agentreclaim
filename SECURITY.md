# Security

AgentReclaim is local-only: no network, no telemetry, no account. It reads names, sizes and dates only — never file contents, chats, settings or credentials.

Safety rules: scan is read-only; clean requires `--approve`; approved items move to a quarantine folder with a journal and `undo`; permanent delete needs `--approve --empty`; protected folders (Windows, Program Files, `.git`, `.ssh`, settings/memory/transcripts) and symlinks are refused; processes are listed, never stopped.

Report a vulnerability via a GitHub issue without pasting secrets or personal paths.
