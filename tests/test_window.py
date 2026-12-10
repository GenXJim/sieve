"""Catch-up window and missed-day record (scripts/window.py), plus the popup line that shows the gap."""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"


def _mod():
    sys.path.insert(0, str(SCRIPTS))
    try:
        import importlib
        import window
        return importlib.reload(window)
    finally:
        sys.path.remove(str(SCRIPTS))


def _ledger(*dates):
    return {"issues": [{"subject": "s%d" % i, "date": d, "from": "x"} for i, d in enumerate(dates)]}


def test_window_known_answers():
    w = _mod()
    import datetime
    today = datetime.date(2026, 12, 10)
    # ran yesterday, newest issue yesterday: the 3-day floor, nothing missed
    r = w.compute(_ledger("Wed, 09 Dec 2026 12:00:00 +0000"), "2026-12-09: 2 new issues\n", today)
    assert r["days"] == 3 and r["missed_days"] == 0 and r["uncovered_days"] == 0
    # last run 29 Nov, newest issue 28 Nov: window reaches back to 28 Nov (13 days), 10 days missed
    r = w.compute(_ledger("Sat, 28 Nov 2026 16:05:13 +0000", "Fri, 27 Nov 2026 15:02:17 +0000"),
                  "2026-11-28: x\n2026-11-29: 1 new issue\n2026-11-29 step 8: y\n", today)
    assert r["days"] == 13 and r["missed_days"] == 10 and r["last_run"] == "2026-11-29"
    assert r["newest_issue"] == "2026-11-28" and r["uncovered_days"] == 0
    # a 30-day gap is capped at 14 days and the rest is reported as uncovered
    r = w.compute(_ledger("Tue, 10 Nov 2026 08:00:00 +0000"), "2026-11-10: x\n", today)
    assert r["days"] == 14 and r["missed_days"] == 29 and r["uncovered_days"] == 17


def test_window_edges_two_days_is_not_a_gap_and_first_run_missed_nothing():
    w = _mod()
    import datetime
    today = datetime.date(2026, 12, 10)
    r = w.compute(_ledger(), "", today)
    assert r == {"days": 3, "newest_issue": None, "last_run": None, "missed_days": 0, "uncovered_days": 0}
    assert w.compute(_ledger(), "2026-12-08: x\n", today)["missed_days"] == 0   # 2 days old: not late
    assert w.compute(_ledger(), "2026-12-07: x\n", today)["missed_days"] == 2   # 3 days old: 8 and 9 Dec missed
    assert w.compute(_ledger("garbage", ""), "", today)["days"] == 3            # unparseable dates are ignored


def test_record_writes_runs_log_and_pending_without_resetting_counts(tmp_path):
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"data_dir": str(tmp_path)}))
    (tmp_path / "ledger.json").write_text(json.dumps(_ledger("Sat, 28 Nov 2026 16:05:13 +0000")))
    (tmp_path / "runs.log").write_text("2026-11-29: 1 new issue\n")
    (tmp_path / "pending.json").write_text(json.dumps({"count": 4, "implement": 1, "finds": 2, "titles": ["a"]}))
    env = {"SIEVE_CONFIG": str(cfg), "PATH": "/usr/bin:/bin"}
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "window.py"), "--today", "2026-12-10", "--record"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["days"] == 13
    assert (tmp_path / "runs.log").read_text().splitlines()[-1] == "2026-12-10: missed 10 days since 2026-11-29"
    p = json.loads((tmp_path / "pending.json").read_text())
    assert p["count"] == 4 and p["titles"] == ["a"] and p["missed_days"] == 10 and p["missed_since"] == "2026-11-29"
    # without --record nothing is written
    before = (tmp_path / "runs.log").read_text()
    subprocess.run([sys.executable, "-I", str(SCRIPTS / "window.py"), "--today", "2026-12-10"], env=env, capture_output=True)
    assert (tmp_path / "runs.log").read_text() == before


def test_popup_message_names_the_gap():
    sys.path.insert(0, str(SCRIPTS))
    try:
        import importlib
        import popup
        popup = importlib.reload(popup)
    finally:
        sys.path.remove(str(SCRIPTS))
    msg = popup.message({"count": 0, "implement": 0, "missed_days": 10, "missed_since": "2026-11-29"})
    assert "did not run for 10 days (last run 2026-11-29)" in msg
    assert "did not run" not in popup.message({"count": 2, "implement": 1})


def test_the_review_uses_the_window_script():
    t = (ROOT / "skills" / "sieve-daily-review" / "SKILL.md").read_text()
    assert "scripts/window.py" in t and "--record" in t
    assert "last 3 days" not in t
