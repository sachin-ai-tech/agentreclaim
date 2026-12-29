#!/usr/bin/env python3
"""AgentReclaim — see what your AI agents left on your Windows PC.

Scan first. Nothing is deleted without your approval. Approved items move
to a quarantine folder you can undo. Permanent delete is never the default.
Local-only: no network, no telemetry, no account. Reads names, sizes and
dates only — never file contents, chats, settings or credentials.
"""
import argparse, csv, html, io, json, os, shutil, subprocess, sys, time
from pathlib import Path

VERSION = "0.1.0"
# (relative-to-home path, category, agent, verdict, reason, rebuild)
KNOWN = [
    (".claude/cache", "agent-cache", "Claude Code", "safe", "Agent cache, rebuilt automatically", "Rebuilt on next run"),
    (".claude/tmp", "agent-temp", "Claude Code", "safe", "Agent temp files", "Not needed again"),
    (".claude/debug", "agent-logs", "Claude Code", "review", "Old debug logs", "Not needed again"),
    (".codex/cache", "agent-cache", "Codex", "safe", "Agent cache, rebuilt automatically", "Rebuilt on next run"),
    (".codex/tmp", "agent-temp", "Codex", "safe", "Agent temp files", "Not needed again"),
    (".codex/log", "agent-logs", "Codex", "review", "Old agent logs", "Not needed again"),
    (".cursor/cache", "agent-cache", "Cursor", "safe", "Agent cache, rebuilt automatically", "Rebuilt on next run"),
    ("AppData/Local/npm-cache", "package-cache", "npm", "safe", "Downloaded packages, re-downloaded when needed", "npm install"),
    ("AppData/Local/pip/Cache", "package-cache", "pip", "safe", "Downloaded packages, re-downloaded when needed", "pip install"),
    ("AppData/Local/uv/cache", "package-cache", "uv", "safe", "Downloaded packages, re-downloaded when needed", "uv sync"),
    (".cache/huggingface", "ai-models", "Hugging Face", "review", "Downloaded AI models — large, slow to re-download", "Re-download from Hugging Face"),
    (".ollama/models", "ai-models", "Ollama", "review", "Local AI models — large, slow to re-download", "ollama pull"),
    (".lmstudio/models", "ai-models", "LM Studio", "review", "Local AI models — large, slow to re-download", "Re-download in LM Studio"),
    ("AppData/Local/Docker", "docker", "Docker", "review", "Docker data disk — never shrinks by itself; compact, do not delete by hand", "docker system prune"),
    ("AppData/Local/Temp", "temp", "Windows", "review", "Windows temp files; some may be in use", "Recreated by apps"),
]
PROJECT_JUNK = {  # folder name -> (verdict, reason, rebuild)
    "node_modules": ("safe", "Installed packages for one project", "npm install"),
    ".next": ("safe", "Build output", "npm run build"),
    ".turbo": ("safe", "Build cache", "Next build"),
    ".venv": ("review", "Python environment for one project", "python -m venv + pip install"),
    "target": ("review", "Rust/Java build output", "cargo build / mvn package"),
    "__pycache__": ("safe", "Python bytecode cache", "Next run"),
}
PROTECTED_PARTS = {"windows", "system32", "program files", "program files (x86)", ".git", ".ssh"}
NEVER_NAMES = {"credentials", "settings.json", "config.json", ".env", "memory", "transcripts", "sessions"}
DEV_PROCESSES = {"node.exe", "node", "python.exe", "python", "python3", "bun.exe", "deno.exe", "vite", "next-server"}
PROTECTED_PROCESSES = {"explorer.exe", "svchost.exe", "system", "registry", "csrss.exe", "winlogon.exe", "dwm.exe"}


def human(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:.1f} {u}" if u != "B" else f"{n} B"
        n /= 1024


def dir_size(p: Path, cap_files=200_000):
    total, files, newest = 0, 0, 0.0
    for root, dirs, names in os.walk(p, followlinks=False):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(root, d))]
        for name in names:
            fp = os.path.join(root, name)
            try:
                if os.path.islink(fp):
                    continue
                st = os.lstat(fp)
            except OSError:
                continue
            total += st.st_size; files += 1; newest = max(newest, st.st_mtime)
            if files >= cap_files:
                return total, files, newest, True
    return total, files, newest, False


def is_protected(p: Path, home: Path):
    try:
        rp = p.resolve()
    except OSError:
        return True
    if rp == home.resolve() or rp.parent == rp:
        return True
    parts = {x.lower() for x in rp.parts}
    if parts & PROTECTED_PARTS:
        return True
    if p.name.lower() in NEVER_NAMES:
        return True
    # refuse if any component from home down is a symlink
    cur = p
    while cur != cur.parent:
        if cur.is_symlink():
            return True
        if cur.resolve() == home.resolve():
            break
        cur = cur.parent
    return False


def scan(home: Path, roots, stale_days=30):
    items, now = [], time.time()
    def add(path, category, agent, verdict, reason, rebuild):
        if not path.is_dir() or path.is_symlink() or is_protected(path, home):
            return
        size, files, newest, truncated = dir_size(path)
        if size == 0:
            return
        age = int((now - newest) / 86400) if newest else 9999
        if category == "project-junk" and age < stale_days:
            verdict, reason = "keep", f"Project changed {age} days ago — probably still in use"
        items.append({"id": len(items) + 1, "path": str(path), "category": category,
                      "agent": agent, "verdict": verdict, "reason": reason, "rebuild": rebuild,
                      "bytes": size, "files": files, "age_days": age, "truncated": truncated})
    for rel, cat, agent, verdict, reason, rebuild in KNOWN:
        add(home / rel, cat, agent, verdict, reason, rebuild)
    for root in roots:
        root = Path(root).expanduser()
        if not root.is_dir() or root.is_symlink():
            continue
        for dirpath, dirs, _ in os.walk(root, followlinks=False):
            dirs[:] = [d for d in dirs if d != ".git" and not os.path.islink(os.path.join(dirpath, d))]
            for d in list(dirs):
                if d in PROJECT_JUNK:
                    verdict, reason, rebuild = PROJECT_JUNK[d]
                    add(Path(dirpath) / d, "project-junk", Path(dirpath).name, verdict, reason, rebuild)
                    dirs.remove(d)
    items.sort(key=lambda x: -x["bytes"])
    for i, it in enumerate(items, 1):
        it["id"] = i
    return items


def processes():
    """Leftover dev-server candidates with RAM. Read-only listing."""
    out = []
    try:
        if sys.platform.startswith("win"):
            raw = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=20).stdout
            for row in csv.reader(io.StringIO(raw)):
                if len(row) >= 5 and row[0].lower() in DEV_PROCESSES:
                    mem = row[4].replace(",", "").replace(" K", "").strip()
                    out.append({"name": row[0], "pid": int(row[1]), "ram_bytes": int(mem) * 1024 if mem.isdigit() else 0})
        else:
            raw = subprocess.run(["ps", "-eo", "pid,rss,comm"], capture_output=True, text=True, timeout=20).stdout
            for line in raw.splitlines()[1:]:
                parts = line.split(None, 2)
                if len(parts) == 3 and Path(parts[2]).name.lower() in DEV_PROCESSES:
                    out.append({"name": Path(parts[2]).name, "pid": int(parts[0]), "ram_bytes": int(parts[1]) * 1024})
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    return sorted(out, key=lambda x: -x["ram_bytes"])


def state_dir(home):
    d = home / ".agentreclaim"
    d.mkdir(exist_ok=True)
    return d


def clean(home, items, ids, approve):
    if not approve:
        print("Nothing moved. Re-run with --approve after reading the list.")
        return 2
    q = state_dir(home) / "quarantine" / time.strftime("%Y%m%d-%H%M%S")
    q.mkdir(parents=True, exist_ok=True)
    journal = []
    for it in items:
        if it["id"] not in ids:
            continue
        p = Path(it["path"])
        if it["verdict"] == "keep" or is_protected(p, home) or p.is_symlink() or not p.is_dir():
            print(f"SKIP #{it['id']} {p} (protected, in use, or gone)")
            continue
        dest = q / f"{it['id']}-{p.name}"
        n = 1
        while dest.exists():
            n += 1; dest = q / f"{it['id']}-{p.name}-{n}"
        shutil.move(str(p), str(dest))
        journal.append({"id": it["id"], "from": str(p), "to": str(dest), "bytes": it["bytes"]})
        print(f"Moved #{it['id']} {human(it['bytes'])}  {p}  -> quarantine (undo available)")
    (q / "journal.json").write_text(json.dumps(journal, indent=2))
    print(f"Quarantine: {q}\nUndo: agentreclaim undo")
    return 0


def undo(home):
    qroot = state_dir(home) / "quarantine"
    batches = sorted([d for d in qroot.iterdir() if d.is_dir()], reverse=True) if qroot.is_dir() else []
    for batch in batches:
        jf = batch / "journal.json"
        if not jf.is_file():
            continue
        entries = json.loads(jf.read_text())
        restored = 0
        for e in entries:
            src, dst = Path(e["to"]), Path(e["from"])
            if src.exists() and not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst)); restored += 1
                print(f"Restored {dst}")
        jf.unlink()
        print(f"Undo complete: {restored} item(s) restored.")
        return 0
    print("Nothing to undo.")
    return 0


def empty(home, approve):
    if not approve:
        print("Nothing deleted. Permanent delete needs --approve --empty.")
        return 2
    q = state_dir(home) / "quarantine"
    if q.is_dir():
        shutil.rmtree(q)
    print("Quarantine emptied. Space is now free.")
    return 0


def report_html(items, procs):
    rows = "".join(
        f"<tr><td>{i['id']}</td><td>{html.escape(i['agent'])}</td><td>{human(i['bytes'])}</td>"
        f"<td>{i['age_days']}d</td><td class='{i['verdict']}'>{i['verdict']}</td>"
        f"<td>{html.escape(i['reason'])}<br><small>{html.escape(i['path'])}</small></td></tr>"
        for i in items)
    prows = "".join(f"<tr><td>{html.escape(p['name'])}</td><td>{p['pid']}</td><td>{human(p['ram_bytes'])}</td></tr>" for p in procs)
    total = sum(i["bytes"] for i in items if i["verdict"] != "keep")
    return ("<!doctype html><meta charset=utf-8><title>AgentReclaim report</title>"
            "<style>body{font-family:Segoe UI,system-ui;margin:40px;color:#1a1a1a;background:#faf9f6}"
            "table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ddd;padding:8px;text-align:left}"
            ".safe{color:#137333;font-weight:600}.review{color:#b06000;font-weight:600}.keep{color:#a50e0e;font-weight:600}</style>"
            f"<h1>AgentReclaim</h1><p>Your AI agents left <b>{human(total)}</b> you can review. "
            "Nothing was deleted. Safe = rebuilt automatically. Review = your decision. Keep = probably in use.</p>"
            f"<table><tr><th>#</th><th>Left by</th><th>Size</th><th>Age</th><th>Verdict</th><th>Why</th></tr>{rows}</table>"
            f"<h2>Leftover dev servers (RAM)</h2><table><tr><th>Process</th><th>PID</th><th>RAM</th></tr>{prows}</table>"
            "<p><small>Local report. No data left this machine.</small></p>")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="agentreclaim", description="See what your AI agents left on your PC. Scan first, approve, undo anytime.")
    ap.add_argument("--version", action="version", version=f"AgentReclaim {VERSION}")
    ap.add_argument("--home", default=str(Path.home()), help="home folder to scan (default: yours)")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("scan", help="read-only scan and report (default)")
    s.add_argument("--root", action="append", default=[], help="project folder to scan for stale junk (repeatable)")
    s.add_argument("--stale-days", type=int, default=30)
    s.add_argument("--json", action="store_true")
    s.add_argument("--html", metavar="FILE", help="write a plain-English HTML report")
    c = sub.add_parser("clean", help="move approved items to quarantine (undoable)")
    c.add_argument("ids", nargs="+", type=int, help="item numbers from scan")
    c.add_argument("--root", action="append", default=[])
    c.add_argument("--approve", action="store_true", help="required: confirms you read the list")
    sub.add_parser("undo", help="restore the last quarantine batch")
    e = sub.add_parser("empty", help="permanently delete quarantine (frees space)")
    e.add_argument("--approve", action="store_true")
    sub.add_parser("processes", help="list leftover dev servers and RAM")
    args = ap.parse_args(argv)
    home = Path(args.home).expanduser()
    cmd = args.cmd or "scan"
    if cmd == "processes":
        for p in processes():
            print(f"{p['name']:<16} PID {p['pid']:<8} RAM {human(p['ram_bytes'])}")
        print("AgentReclaim never stops a process by itself. Close the ones you recognise in Task Manager.")
        return 0
    if cmd == "undo":
        return undo(home)
    if cmd == "empty":
        return empty(home, args.approve)
    roots = getattr(args, "root", []) or []
    items = scan(home, roots, getattr(args, "stale_days", 30))
    if cmd == "clean":
        return clean(home, items, set(args.ids), args.approve)
    procs = processes()
    if getattr(args, "json", False):
        print(json.dumps({"items": items, "processes": procs}, indent=2))
        return 0
    if getattr(args, "html", None):
        Path(args.html).write_text(report_html(items, procs), encoding="utf-8")
        print(f"Report written: {args.html}")
    total = sum(i["bytes"] for i in items if i["verdict"] != "keep")
    print(f"AgentReclaim — your AI agents left {human(total)} to review. Nothing deleted.\n")
    for i in items:
        print(f"#{i['id']:<3} {human(i['bytes']):>10}  {i['verdict']:<7} {i['agent']:<14} {i['age_days']}d  {i['path']}")
        print(f"     {i['reason']} · Rebuild: {i['rebuild']}")
    if procs:
        print(f"\nLeftover dev servers: {len(procs)} process(es), RAM {human(sum(p['ram_bytes'] for p in procs))} — run: agentreclaim processes")
    print("\nClean approved items (undoable): agentreclaim clean <numbers> --approve")
    return 0


if __name__ == "__main__":
    sys.exit(main())
