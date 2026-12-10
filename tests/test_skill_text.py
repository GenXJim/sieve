"""The email cleanup rule is written down in four places; these assert the old wording is gone and the new rule
is stated plainly. Text assertions: they show the instructions say it, not that a runner followed them."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEXT = {n: (ROOT / n).read_text() for n in ["skills/sieve-daily-review/SKILL.md", "skills/sieve-execute/SKILL.md", "docs/SAFETY.md", "docs/DATA-MODEL.md", "README.md"]}
PAGE = (ROOT / "page" / "sieve.html").read_text()


def test_no_fourteen_day_wait_is_left_anywhere():
    for name, t in TEXT.items():
        assert not re.search(r"14[ -]days?|fourteen", t, re.I), name


def test_no_per_thread_yes_is_left_in_the_cleanup_rules():
    for name in ["skills/sieve-daily-review/SKILL.md", "skills/sieve-execute/SKILL.md", "docs/SAFETY.md"]:
        t = TEXT[name]
        assert not re.search(r"list the exact threads to the user", t, re.I), name
        assert not re.search(r"only after (a|an explicit) yes", t, re.I), name
        assert not re.search(r"explicit yes \(Gmail\)", t, re.I), name


def test_the_rule_says_the_execute_click_is_the_approval_and_keeps_its_limits():
    # Changed 10 Dec 2026: the cleanup procedure moved from the daily review to the runner, so the
    # review (scheduled, Check now or check-only) can never move mail. The limits are asserted on the runner.
    review = TEXT["skills/sieve-daily-review/SKILL.md"]
    run = TEXT["skills/sieve-execute/SKILL.md"]
    safe = TEXT["docs/SAFETY.md"]
    for t in (run, safe):
        assert "Execute" in t and re.search(r"no per-thread (yes|question)", t), t[:80]
    assert "Clear the inbox after Execute" in run and "no per-thread question" in run
    for t in (run, safe):
        assert re.search(r"never empt", t, re.I)
        assert "Check now" in t
    assert "safety.trash_read" in run
    assert "every idea and tool" in run and "every idea and tool" in safe
    assert "configured senders" in run and "configured senders" in safe
    assert "`dry` mode first" in run and "dry run first" in run


def test_the_review_never_moves_mail_and_has_a_check_only_mode():
    review = TEXT["skills/sieve-daily-review/SKILL.md"]
    assert "This review never moves mail" in review
    assert not re.search(r"trash_mail\.applescript|trash action|go to the Trash straight away", review)
    assert "check-only" in review and "No article reading, no database writes" in review
    assert "WITHOUT `--record`" in review
    run = TEXT["skills/sieve-execute/SKILL.md"]
    assert "trash_mail.applescript" in run and "skip the inbox cleanup in step 7" not in run


def test_the_settings_switch_says_it_plainly():
    assert "After you press Execute, finished newsletter emails go to the Trash. You can restore them from there." in PAGE
    assert "After you decide on everything in an issue" not in PAGE


def test_the_runner_writes_cleared_at_with_the_finished_state():
    run = TEXT["skills/sieve-execute/SKILL.md"]
    assert run.count('cleared_at: "<ISO>"') == 2          # the build result and the Try it result
    assert "cleared_at" in TEXT["docs/DATA-MODEL.md"]


def test_writes_go_in_batches_not_one_at_a_time():
    review = TEXT["skills/sieve-daily-review/SKILL.md"]
    model = TEXT["docs/DATA-MODEL.md"]
    for t in (review, model):
        assert not re.search(r"one write at a time", t, re.I)
        assert "up to 50" in t and "2 seconds between" in t
    assert "all or none" in review
