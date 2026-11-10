"""Scripts: parser, config sender naming, and the hook installer on a temp copy."""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
EML = ROOT / "tests" / "fixtures" / "eml"


def run(*args, env=None):
    import os
    e = dict(os.environ, **(env or {}))
    return subprocess.run([sys.executable, "-I", *map(str, args)], capture_output=True, text=True, env=e)


def test_parse_news_text_and_links(tmp_path):
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"newsletters": [{"name": "digest", "sender_match": "digest.example"}]}))
    r = run(SCRIPTS / "parse_news.py", EML, tmp_path / "out", env={"SIPHON_CONFIG": str(cfg)})
    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith("digest | 1 | Issue 42: a new tool |")
    md = (tmp_path / "out" / "digest-1.md").read_text()
    assert "A tool that does a thing." in md
    assert "Read the tool page :: https://example.org/tool" in md
    assert "example.org/unsubscribe" not in md  # unsubscribe links are dropped from the link list
    assert "color:red" not in md  # style blocks are dropped


def test_parse_news_unconfigured_sender_uses_domain(tmp_path):
    r = run(SCRIPTS / "parse_news.py", EML, tmp_path / "out", env={"SIPHON_CONFIG": str(tmp_path / "none.json")})
    assert r.stdout.startswith("example | 1 |"), r.stdout


def test_installer_dry_run_writes_nothing_then_installs_once(tmp_path):
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"theme": "dark", "hooks": {"Stop": []}}))
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"data_dir": str(tmp_path / "data")}))
    env = {"SIPHON_CONFIG": str(cfg)}
    before = settings.read_text()
    r = run(SCRIPTS / "install_hook.py", "--settings", settings, "--dry-run", env=env)
    assert r.returncode == 0 and "Dry run" in r.stdout
    assert settings.read_text() == before and not (tmp_path / "data").exists()
    r = run(SCRIPTS / "install_hook.py", "--settings", settings, env=env)
    assert "Installed" in r.stdout, r.stdout + r.stderr
    after = json.loads(settings.read_text())
    assert after["theme"] == "dark" and after["hooks"]["Stop"] == []
    assert len(after["hooks"]["UserPromptSubmit"]) == 1
    assert (tmp_path / "data" / "bin" / "popup.py").exists()
    r = run(SCRIPTS / "install_hook.py", "--settings", settings, env=env)
    assert "Already installed" in r.stdout
    assert len(json.loads(settings.read_text())["hooks"]["UserPromptSubmit"]) == 1
    assert list(tmp_path.glob("settings.json.bak-*"))


def test_popup_does_nothing_when_nothing_pending(tmp_path):
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"data_dir": str(tmp_path)}))
    (tmp_path / "pending.json").write_text(json.dumps({"count": 0}))
    r = run(SCRIPTS / "popup.py", env={"SIPHON_CONFIG": str(cfg)})
    assert r.returncode == 0 and r.stdout == ""
    assert not (tmp_path / "popup-state.json").exists()


def test_feedback_link_is_hidden_until_a_url_is_set():
    import re
    src = (ROOT / "page" / "siphon.html").read_text()
    m = re.search(r'var FEEDBACK_URL = "([^"]*)";', src)
    assert m, "FEEDBACK_URL constant missing"
    assert 'id="feedback" hidden' in src
    assert m.group(1) == "" or m.group(1).startswith("https://")
