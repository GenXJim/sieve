#!/usr/bin/env python3
"""YOU run this, once, to register the optional daily popup as a Claude Code hook.
Agents must not run it: it edits your settings file.

usage: python3 install_hook.py [--settings PATH] [--dry-run]

What it does:
  1. Copies popup.py and fp_config.py to <data dir>/bin/ (a stable path that
     survives plugin updates; the data dir comes from ~/.feature-picks/config.json).
  2. Adds ONE UserPromptSubmit command hook for that copy to the settings file
     (default ~/.claude/settings.json). Nothing else in the file is touched.
Safe to re-run: does nothing if the hook is already there. Saves a dated backup
first and writes the file only if the result is valid JSON. --dry-run prints
what it would change and writes nothing.
To remove it later, delete that one hook entry (or restore the backup).
"""
import argparse
import datetime
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fp_config  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--settings", default="~/.claude/settings.json")
ap.add_argument("--dry-run", action="store_true")
a = ap.parse_args()

path = os.path.expanduser(a.settings)
bindir = os.path.join(fp_config.data_dir(), "bin")
target = os.path.join(bindir, "popup.py")
CMD = 'python3 "%s"' % target
entry = {"type": "command", "command": CMD, "timeout": 5, "statusMessage": "feature picks check"}

with open(path) as f:
    cfg = json.loads(f.read())
groups = cfg.setdefault("hooks", {}).setdefault("UserPromptSubmit", [])
already = any(h.get("command") == CMD for g in groups for h in g.get("hooks", []))

if not a.dry_run:
    os.makedirs(bindir, exist_ok=True)
    for name in ("popup.py", "fp_config.py"):
        shutil.copy2(os.path.join(HERE, name), os.path.join(bindir, name))
if already:
    print("Already installed. Nothing changed.")
    sys.exit(0)
groups.append({"hooks": [entry]})
out = json.dumps(cfg, indent=2) + "\n"
json.loads(out)  # must parse before it replaces anything
if a.dry_run:
    print("Dry run. Would copy popup.py and fp_config.py to %s and add this hook to %s:" % (bindir, path))
    print(json.dumps(entry, indent=2))
    sys.exit(0)
backup = "%s.bak-%s-feature-picks" % (path, datetime.date.today().isoformat())
shutil.copy2(path, backup)
with open(path, "w") as f:
    f.write(out)
print("Installed. Backup: %s" % backup)
