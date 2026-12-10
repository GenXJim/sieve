"""How many days of mail the daily review should read, and how many days it missed.

usage: python3 -I window.py [--today YYYY-MM-DD] [--record]

Reads <data_dir>/ledger.json and <data_dir>/runs.log (data_dir from the config).

- days: from the newest issue date in the ledger to today, inclusive, never
  fewer than MIN_DAYS and never more than MAX_DAYS. An empty ledger gives
  MIN_DAYS. So a review that was switched off for a week catches up instead of
  silently dropping the issues that fell outside a fixed 3-day window.
- last_run: the newest date that starts a line of runs.log ("YYYY-MM-DD: ...").
- missed_days: whole days with no run between last_run and today. It is 0 when
  the last run was yesterday or today, or when there is no run at all (a first
  run missed nothing). A gap only counts when last_run is over 2 days old.
- uncovered_days: days between the newest ledger issue and the start of the
  capped window (only when that gap is longer than MAX_DAYS); issues from
  those days are not read.

Prints one JSON object. With --record and missed_days > 0 it appends
"<today>: missed N days since <last_run>" to runs.log and stores
{"missed_days": N, "missed_since": last_run} in pending.json, so the popup
(and anyone reading pending.json) shows the gap. It never resets other keys.
Reads no mail and touches no network.
"""
import datetime
import email.utils
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fp_config  # noqa: E402

MIN_DAYS = 3
MAX_DAYS = 14
GAP_DAYS = 2  # a run is "late" only when the last one is over this many days old


def _issue_date(s):
    try:
        d = email.utils.parsedate_to_datetime(s)
        return d.date() if d else None
    except (TypeError, ValueError, IndexError):
        pass
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s or "")
    return datetime.date(*map(int, m.groups())) if m else None


def newest_issue(ledger):
    dates = [_issue_date(i.get("date", "")) for i in (ledger or {}).get("issues", [])]
    dates = [d for d in dates if d]
    return max(dates) if dates else None


def last_run(log_text):
    found = re.findall(r"^(\d{4}-\d{2}-\d{2})\b", log_text or "", re.M)
    return max(datetime.date.fromisoformat(d) for d in found) if found else None


def compute(ledger, log_text, today):
    newest = newest_issue(ledger)
    days = MIN_DAYS if newest is None else (today - newest).days + 1
    days = max(MIN_DAYS, min(MAX_DAYS, days))
    run = last_run(log_text)
    gap = (today - run).days if run else 0
    missed = gap - 1 if gap > GAP_DAYS else 0
    uncovered = max(0, (today - newest).days + 1 - MAX_DAYS) if newest else 0
    return {"days": days, "newest_issue": newest.isoformat() if newest else None,
            "last_run": run.isoformat() if run else None, "missed_days": missed, "uncovered_days": uncovered}


def _load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def main(argv):
    today = datetime.date.today()
    if "--today" in argv:
        today = datetime.date.fromisoformat(argv[argv.index("--today") + 1])
    d = fp_config.data_dir()
    log_path = os.path.join(d, "runs.log")
    try:
        log_text = open(log_path).read()
    except OSError:
        log_text = ""
    res = compute(_load(os.path.join(d, "ledger.json"), {"issues": []}), log_text, today)
    if "--record" in argv and res["missed_days"] > 0:
        line = "%s: missed %d days since %s" % (today.isoformat(), res["missed_days"], res["last_run"])
        if res["uncovered_days"]:
            line += " (%d of them are older than the %d-day window and were not read)" % (res["uncovered_days"], MAX_DAYS)
        with open(log_path, "a") as f:
            f.write(line + "\n")
        pp = os.path.join(d, "pending.json")
        p = _load(pp, {"count": 0, "implement": 0, "finds": 0, "titles": []})
        p["missed_days"], p["missed_since"] = res["missed_days"], res["last_run"]
        with open(pp + ".tmp", "w") as f:
            json.dump(p, f)
        os.replace(pp + ".tmp", pp)
    print(json.dumps(res))


if __name__ == "__main__":
    main(sys.argv[1:])
