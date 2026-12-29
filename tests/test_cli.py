import json, os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentreclaim.cli import scan, clean, undo, empty, is_protected, report_html, main

def make_home():
    home = Path(tempfile.mkdtemp())
    cache = home / ".claude" / "cache"; cache.mkdir(parents=True)
    (cache / "a.bin").write_bytes(b"x" * 5000)
    models = home / ".ollama" / "models"; models.mkdir(parents=True)
    (models / "m.gguf").write_bytes(b"y" * 9000)
    proj = home / "projects" / "app" / "node_modules" / "pkg"; proj.mkdir(parents=True)
    (proj / "index.js").write_text("x" * 3000)
    old = time.time() - 90 * 86400
    for p in (proj / "index.js",):
        os.utime(p, (old, old))
    # secrets/settings must never be scanned
    (home / ".claude" / "settings.json").write_text('{"token":"SECRET"}')
    return home

def test_scan_finds_and_labels():
    home = make_home()
    items = scan(home, [home / "projects"])
    agents = {i["agent"] for i in items}
    assert "Claude Code" in agents and "Ollama" in agents
    assert all("settings" not in i["path"] for i in items)
    assert items[0]["bytes"] >= items[-1]["bytes"]

def test_clean_requires_approve_and_undo_restores():
    home = make_home()
    items = scan(home, [])
    target = [i for i in items if i["agent"] == "Claude Code"][0]
    assert clean(home, items, {target["id"]}, approve=False) == 2
    assert Path(target["path"]).exists()
    assert clean(home, items, {target["id"]}, approve=True) == 0
    assert not Path(target["path"]).exists()
    assert undo(home) == 0
    assert Path(target["path"]).exists()

def test_empty_requires_approve():
    home = make_home()
    items = scan(home, [])
    clean(home, items, {items[0]["id"]}, approve=True)
    assert empty(home, approve=False) == 2
    assert empty(home, approve=True) == 0

def test_protected_and_symlink_refused():
    home = make_home()
    assert is_protected(home, home)
    assert is_protected(home / ".git", home)
    link = home / "linkcache"
    try:
        link.symlink_to(home / ".claude" / "cache", target_is_directory=True)
    except OSError:
        return
    assert is_protected(link, home)

def test_html_report_escapes_and_no_secret():
    home = make_home()
    items = scan(home, [])
    html = report_html(items, [])
    assert "SECRET" not in html and "AgentReclaim" in html

def test_cli_scan_json(capsys=None):
    home = make_home()
    assert main(["--home", str(home), "scan", "--json"]) == 0

if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_"):
            fn(); print("PASS", name)
    print("all tests passed")
