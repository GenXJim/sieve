"""Shared config loader for the Feature Picks scripts.

The config file is ~/.feature-picks/config.json, written by the
feature-picks-setup skill. Override its location with FEATURE_PICKS_CONFIG
(used by the tests). Nothing here talks to the network.
"""
import json
import os

DEFAULT_PATH = "~/.feature-picks/config.json"
DEFAULTS = {
    "version": 1,
    "data_dir": "~/.feature-picks",
    "newsletters": [],            # [{"name": "tldr", "sender_match": "tldrnewsletter"}]
    "intake": {"method": "gmail"},  # gmail | eml_folder | mail_app
    "artifact_url": "",
    "existing_features_dirs": ["~/.claude", "~/.codex"],
}


def config_path():
    return os.path.expanduser(os.environ.get("FEATURE_PICKS_CONFIG") or DEFAULT_PATH)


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
