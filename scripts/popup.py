#!/usr/bin/env python3
"""UserPromptSubmit hook: once per calendar day, on your first prompt, show a
native macOS window if the daily review left new feature ideas unseen.

State files live in the data dir from ~/.sieve/config.json:
  pending.json      {"count": N, "implement": M, "finds": K, "titles": [...],
                     "missed_days": D, "missed_since": "YYYY-MM-DD"}       written by the daily review
  popup-state.json  {"last_shown": "YYYY-MM-DD"}                               written here

The hook returns at once (the window is a detached child), prints nothing, and
never blocks or alters the prompt. "Open Sieve" opens the artifact URL
from the config and clears the pending count; "Later" keeps it for tomorrow.
macOS only (uses osascript); on any other system it does nothing.
Run with --demo to see the window with sample text without touching state.
"""
import datetime
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fp_config  # noqa: E402

ASK = """on run argv
  tell application "System Events"
    activate
    set r to display dialog (item 1 of argv) with title "Sieve" buttons {"Later", "Open Sieve"} default button "Open Sieve" giving up after 120
    return (button returned of r) & "|" & (gave up of r)
  end tell
end run"""


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def save(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def message(p):
    n, m = int(p.get("count", 0)), int(p.get("implement", 0))
    lines = ["%d new feature idea%s from your newsletters." % (n, "s" if n != 1 else "")]
    lines.append("%d recommended to build." % m if m else "None are recommended to build; the rest are already tucked away.")
    k = int(p.get("finds", 0))
    if k:
        lines.append("%d tool%s or skill%s worth a look." % (k, "s" if k != 1 else "", "s" if k != 1 else ""))
    miss = int(p.get("missed_days", 0) or 0)
    if miss:
        lines.append("The daily review did not run for %d day%s (last run %s)." % (miss, "s" if miss != 1 else "", p.get("missed_since") or "unknown"))
    for t in (p.get("titles") or [])[:3]:
        lines.append("  - " + str(t)[:90])
    return "\n".join(lines)


def dialog(p, demo, cfg):
    d = fp_config.data_dir(cfg)
    try:
        r = subprocess.run(["osascript", "-e", ASK, message(p)], capture_output=True, text=True, timeout=180)
        out = r.stdout.strip()
    except Exception:
        return
    opened = out.startswith("Open Sieve")
    code = None
    url = cfg.get("artifact_url") or ""
    if opened and url.startswith("https://"):
        code = subprocess.run(["open", url]).returncode
    try:
        with open(os.path.join(d, "popup.log"), "a") as lg:
            lg.write("%s demo=%s answer=%r open_exit=%s\n" % (datetime.datetime.now().isoformat(timespec="seconds"), demo, out, code))
    except Exception:
        pass
    if opened and not demo:
        pp = os.path.join(d, "pending.json")
        p = load(pp, p)
        p["count"], p["implement"], p["finds"], p["titles"] = 0, 0, 0, []
        p.pop("missed_days", None)
        p.pop("missed_since", None)
        save(pp, p)


def main():
    if sys.platform != "darwin":
        return
    cfg = fp_config.load()
    d = fp_config.data_dir(cfg)
    if len(sys.argv) > 1 and sys.argv[1] == "--dialog":
        dialog(json.loads(sys.argv[2]), sys.argv[3] == "demo", cfg)
        return
    demo = "--demo" in sys.argv
    if not demo:
        try:
            sys.stdin.read()
        except Exception:
            pass
    today = datetime.date.today().isoformat()
    state_path = os.path.join(d, "popup-state.json")
    state, pend = load(state_path, {}), load(os.path.join(d, "pending.json"), {"count": 0})
    if demo:
        pend = {"count": 6, "implement": 1, "titles": ["Sample idea one", "Sample idea two"]}
    elif state.get("last_shown") == today or (int(pend.get("count", 0)) <= 0 and int(pend.get("missed_days", 0) or 0) <= 0):
        return
    if not demo:
        state["last_shown"] = today
        os.makedirs(d, exist_ok=True)
        save(state_path, state)
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "--dialog", json.dumps(pend), "demo" if demo else "real"],
                     start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
