"""Shared config loader for the Siphon scripts.

The config file is ~/.siphon/config.json, written by the
siphon-setup skill. Override its location with SIPHON_CONFIG
(used by the tests). Nothing here talks to the network.
"""
import json
import os

DEFAULT_PATH = "~/.siphon/config.json"
DEFAULTS = {
    "version": 1,
    "data_dir": "~/.siphon",
    "newsletters": [],            # [{"name": "tldr", "sender_match": "tldrnewsletter"}]
    "intake": {"method": "gmail"},  # gmail | eml_folder | mail_app
    "artifact_url": "",
    "existing_features_dirs": ["~/.claude", "~/.codex"],
}


def config_path():
    return os.path.expanduser(os.environ.get("SIPHON_CONFIG") or DEFAULT_PATH)


def load():
    cfg = json.loads(json.dumps(DEFAULTS))
    try:
        with open(config_path()) as f:
            cfg.update(json.load(f))
    except FileNotFoundError:
        pass
    return cfg


def data_dir(cfg=None):
    cfg = cfg or load()
    return os.path.expanduser(cfg.get("data_dir") or DEFAULTS["data_dir"])


def sender_name(sender, cfg=None):
    """Short name for a From header: the configured name whose sender_match
    appears in it, else the sender's domain label, else 'newsletter'."""
    cfg = cfg or load()
    low = (sender or "").lower()
    for n in cfg.get("newsletters", []):
        if n.get("sender_match", "").lower() in low and n.get("sender_match"):
            return n.get("name") or n["sender_match"]
    if "@" in low:
        dom = low.split("@")[-1].strip("> ").split(".")
        if len(dom) >= 2:
            return "".join(c for c in dom[-2] if c.isalnum()) or "newsletter"
    return "newsletter"


_METHODS = ("gmail", "eml_folder", "mail_app")


def _slug(name):
    out, dash = "", False
    for ch in (name or "").lower():
        if ch.isalnum():
            out += ch
            dash = False
        elif out and not dash:
            out += "-"
            dash = True
    return out.strip("-")


def from_settings(doc, base=None):
    """Convert the Settings tab's document (artifact db: settings/main) into the
    config shape the other scripts and skills read.

    doc    {newsletters:[{name, sender_match, on, status}], intake:{method},
            sources:[{id, name, url, on}], compare_dirs:[{path, on}],
            safety:{trash_read, free_only, popup}, updated}
    base   an existing config dict (for example from load()). Its setup-only
           fields (data_dir, artifact_url, the intake folder and mail account) are
           kept; the settings doc wins everywhere it speaks. Never mutated.

    Only entries switched on are returned. Names become slugs (lowercase letters,
    digits, hyphens), paths get ~ expanded, free_only becomes no_added_cost_rule,
    and trash_read / popup / web_sources are added as new keys. A malformed doc
    raises ValueError rather than guessing. The `status` field is Claude's, not
    part of the config, and is ignored here. Touches no file and no network.
    """
    if not isinstance(doc, dict):
        raise ValueError("settings doc must be an object")
    cfg = json.loads(json.dumps(base if base is not None else DEFAULTS))
    cfg.setdefault("intake", {})

    news = []
    for n in doc.get("newsletters") or []:
        if not isinstance(n, dict) or not str(n.get("name") or "").strip():
            raise ValueError("newsletter without a name")
        if n.get("on", True):
            slug = _slug(n["name"])
            if not slug:
                raise ValueError("newsletter name has no letters or digits: %r" % n["name"])
            news.append({"name": slug, "sender_match": str(n.get("sender_match") or slug.replace("-", ""))})
    cfg["newsletters"] = news

    method = (doc.get("intake") or {}).get("method", "gmail")
    if method not in _METHODS:
        raise ValueError("unknown intake method: %r" % (method,))
    cfg["intake"]["method"] = method

    web = []
    for s in doc.get("sources") or []:
        url = s.get("url") if isinstance(s, dict) else None
        if not isinstance(url, str) or not url.lower().startswith("https://") or any(c.isspace() for c in url):
            raise ValueError("web source needs an https:// address: %r" % (url,))
        if s.get("on", True):
            web.append({"id": str(s.get("id") or url), "name": str(s.get("name") or url), "url": url})
    cfg["web_sources"] = web

    dirs = []
    for d in doc.get("compare_dirs") or []:
        path = d.get("path") if isinstance(d, dict) else None
        if not isinstance(path, str) or not path.strip() or ".." in path:
            raise ValueError("bad folder path: %r" % (path,))
        if d.get("on", True):
            dirs.append(os.path.expanduser(path.strip()))
    cfg["existing_features_dirs"] = dirs

    safety = doc.get("safety") or {}
    cfg["no_added_cost_rule"] = bool(safety.get("free_only", True))
    cfg["trash_read"] = bool(safety.get("trash_read", True))
    cfg["popup"] = bool(safety.get("popup", False))
    return cfg
