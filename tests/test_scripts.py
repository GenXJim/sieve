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
    r = run(SCRIPTS / "parse_news.py", EML, tmp_path / "out", env={"SIEVE_CONFIG": str(cfg)})
    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith("digest | 1 | Issue 42: a new tool |")
    md = (tmp_path / "out" / "digest-1.md").read_text()
    assert "A tool that does a thing." in md
    assert "Read the tool page :: https://example.org/tool" in md
    assert "example.org/unsubscribe" not in md  # unsubscribe links are dropped from the link list
    assert "color:red" not in md  # style blocks are dropped


def test_parse_news_unconfigured_sender_uses_domain(tmp_path):
    r = run(SCRIPTS / "parse_news.py", EML, tmp_path / "out", env={"SIEVE_CONFIG": str(tmp_path / "none.json")})
    assert r.stdout.startswith("example | 1 |"), r.stdout


def test_installer_dry_run_writes_nothing_then_installs_once(tmp_path):
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"theme": "dark", "hooks": {"Stop": []}}))
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"data_dir": str(tmp_path / "data")}))
    env = {"SIEVE_CONFIG": str(cfg)}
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
    r = run(SCRIPTS / "popup.py", env={"SIEVE_CONFIG": str(cfg)})
    assert r.returncode == 0 and r.stdout == ""
    assert not (tmp_path / "popup-state.json").exists()


def test_feedback_link_is_hidden_until_a_url_is_set():
    import re
    src = (ROOT / "page" / "sieve.html").read_text()
    m = re.search(r'var FEEDBACK_URL = "([^"]*)";', src)
    assert m, "FEEDBACK_URL constant missing"
    assert 'id="feedback" hidden' in src
    assert m.group(1) == "" or m.group(1).startswith("https://")


# ---- fp_config.from_settings: the page's settings/main doc -> the config shape ----

def _settings_module():
    sys.path.insert(0, str(SCRIPTS))
    try:
        import importlib
        import fp_config
        return importlib.reload(fp_config)
    finally:
        sys.path.remove(str(SCRIPTS))


def _doc():
    return json.loads((ROOT / "tests" / "fixtures" / "settings.json").read_text())


def test_from_settings_keeps_only_what_is_switched_on_and_slugs_names():
    cfg = _settings_module().from_settings(_doc())
    assert cfg["newsletters"] == [{"name": "tldr", "sender_match": "tldrnewsletter"},
                                  {"name": "the-rundown-ai", "sender_match": "therundown"}]
    assert cfg["intake"]["method"] == "gmail"
    assert cfg["existing_features_dirs"] == [str(__import__("pathlib").Path("~/.claude").expanduser()),
                                             str(__import__("pathlib").Path("~/.codex").expanduser())]
    assert [s["id"] for s in cfg["web_sources"]] == ["cc-changelog", "codex-changelog"]
    assert cfg["no_added_cost_rule"] is True and cfg["trash_read"] is True and cfg["popup"] is False


def test_from_settings_second_input_flips_the_flags():
    mod = _settings_module()
    doc = _doc()
    doc["safety"] = {"trash_read": False, "free_only": False, "popup": True}
    doc["intake"] = {"method": "mail_app"}
    for n in doc["newsletters"]:
        n["on"] = True
    cfg = mod.from_settings(doc)
    assert cfg["no_added_cost_rule"] is False and cfg["trash_read"] is False and cfg["popup"] is True
    assert cfg["intake"]["method"] == "mail_app"
    assert [n["name"] for n in cfg["newsletters"]] == ["tldr", "the-rundown-ai", "futuretools"]


def test_from_settings_base_keeps_setup_only_fields_and_bad_docs_raise():
    mod = _settings_module()
    base = {"version": 1, "data_dir": "/data", "artifact_url": "https://claude.ai/artifact/x",
            "intake": {"method": "gmail", "eml_folder": "/mail", "mail_account": "", "mail_mailbox": ""}}
    cfg = mod.from_settings(_doc(), base=base)
    assert cfg["data_dir"] == "/data" and cfg["artifact_url"] == "https://claude.ai/artifact/x"
    assert cfg["intake"]["eml_folder"] == "/mail" and cfg["intake"]["method"] == "gmail"
    assert base["data_dir"] == "/data" and "web_sources" not in base  # the base is not mutated
    import pytest
    for bad in (None, [], "x", {"intake": {"method": "pigeon"}}, {"newsletters": [{"name": "  ", "on": True}]},
                {"sources": [{"id": "a", "url": "http://insecure.example", "on": True}]},
                {"compare_dirs": [{"path": "../up", "on": True}]}):
        with pytest.raises(ValueError):
            mod.from_settings(bad)


def _eml(mid, subj, href="https://example.org/a"):
    head = "From: Example Digest <news@digest.example.org>\nSubject: %s\nDate: Mon, 07 Dec 2026 07:00:00 +0000\n" % subj
    if mid:
        head += "Message-ID: %s\n" % mid
    return head + 'Content-Type: text/html; charset=utf-8\n\n<p>Body</p><p><a href="%s">Story</a></p>\n' % href


def test_parse_news_drops_a_repeated_message_id(tmp_path):
    src = tmp_path / "eml"
    src.mkdir()
    (src / "1.eml").write_text(_eml("<a@x>", "First"))
    (src / "2.eml").write_text(_eml("<b@x>", "Second"))
    (src / "3.eml").write_text(_eml("<a@x>", "First"))   # Mail handed back message 1 again
    (src / "4.eml").write_text(_eml("", "No id"))         # no Message-ID: never treated as a duplicate
    (src / "5.eml").write_text(_eml("", "No id"))
    r = run(SCRIPTS / "parse_news.py", src, tmp_path / "out", env={"SIEVE_CONFIG": str(tmp_path / "none.json")})
    assert r.returncode == 0, r.stderr
    assert [l.split(" | ")[1] for l in r.stdout.splitlines()] == ["1", "2", "4", "5"]
    assert "skipped 3: duplicate of 1 (<a@x>)" in r.stderr
    assert not (tmp_path / "out" / "example-3.md").exists()


def test_mail_extractor_keeps_each_message_id_once():
    src = (SCRIPTS / "mail_app" / "extract_mail.applescript").read_text()
    assert "set seenIds to {}" in src and "seenIds contains hid" in src and "message id of m" in src


def test_mail_extractor_waits_for_mail_to_finish_syncing():
    src = (SCRIPTS / "mail_app" / "extract_mail.applescript").read_text()
    assert "check for new mail" in src and "steady" in src
    assert src.index("steady ≥ 2") < src.index("every message of mb whose date received")
