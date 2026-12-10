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


SETUP = (ROOT / "skills" / "sieve-setup" / "SKILL.md").read_text()
README = (ROOT / "README.md").read_text()


def test_setup_offers_to_create_the_daily_schedule_on_a_yes():
    step = re.search(r"\*\*Offer the daily run.*?(?=\n\d+\. \*\*|\n## )", SETUP, re.S)
    assert step, "setup has no 'Offer the daily run' step"
    s = step.group(0)
    assert "/sieve:sieve-daily-review" in s
    assert re.search(r"only on a yes", s, re.I)
    assert re.search(r"time the user (picks|chose)", s, re.I)
    assert re.search(r"scheduling tool", s, re.I)
    assert re.search(r"no scheduling tool", s, re.I) and re.search(r"exact (manual )?steps", s, re.I)
    assert re.search(r"read (it|the task) back", s, re.I)


def test_setup_offers_the_schedule_after_publishing():
    assert SETUP.index("Publish the page") < SETUP.index("Offer the daily run")


def test_setup_no_longer_refuses_to_create_the_daily_schedule():
    assert "never create the schedule yourself" not in SETUP


def test_readme_install_leads_with_the_two_slash_commands():
    install = README.split("## Install and first run", 1)[1]
    first = install.strip().splitlines()[0]
    a, b = first.find("/plugin marketplace add GenXJim/sieve"), first.find("/plugin install sieve@sieve")
    assert a != -1 and b > a, first
    assert "--marketplace GenXJim/sieve" not in README


def test_readme_says_buttons_only_act_while_the_runner_runs():
    install = README.split("## Install and first run", 1)[1].split("\n## ", 1)[0]
    assert re.search(r"Execute Decision\*\* and \*\*Check now\*\* only act while a Claude Code session (is running|runs) `/sieve:sieve-execute`", install)


# Gaps a fresh agent hit running setup as a new user on 10 Dec 2026 (SIEVE_CONFIG sandbox, eml_folder).

def _step(n):
    m = re.search(r"\n%s\. \*\*.*?(?=\n\d+b?\. \*\*|\n## )" % re.escape(n), SETUP, re.S)
    assert m, n
    return m.group(0)


def test_sandbox_config_moves_only_the_data_folder_default():
    s = _step("1")
    assert re.search(r"data folder default", s, re.I)
    assert re.search(r"compar\w+ folders? (still )?default to the real", s, re.I)
    assert "derive every default path" not in SETUP


def test_interview_asks_every_question_the_config_needs():
    s = _step("2")
    for q in (r"no-added-cost", r"inbox cleanup", r"popup", r"own projects"):
        assert re.search(q, s, re.I), q


def test_template_has_no_placeholder_project_target_and_keeps_the_cleanup_switch():
    s = _step("3")
    assert '"project"' not in s
    assert '"trash_read": false' in s
    assert re.search(r'"label"', s.split("```json", 1)[1].split("```", 1)[0])


def test_page_settings_use_the_newsletter_label():
    assert "the config keeps its slug" not in SETUP
    assert re.search(r"`name` is the newsletter's `label`", SETUP)


def test_plugin_root_fallback_is_explained():
    assert re.search(r"two folders up from this SKILL\.md", SETUP)


def test_eml_folder_is_created_only_after_the_yes():
    s2 = _step("2")
    assert not re.search(r"offer to create it \(an empty folder is fine\)", s2)
    assert re.search(r"created in step 4", s2)


def test_empty_eml_folder_tells_the_user_how_to_fill_it():
    s = _step("6")
    assert re.search(r"save .*\.eml", s, re.I)


def test_next_steps_can_say_nothing_is_scheduled():
    assert re.search(r"or that neither is", _step("7"))


def test_description_mentions_the_override():
    head = SETUP.split("---", 2)[1]
    assert "$SIEVE_CONFIG" in head
