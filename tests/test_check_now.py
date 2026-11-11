"""Check now: a button in the funnel header that asks for the daily review.

The page cannot start Claude. It writes runs/check = {status: "requested", requested_at} and a runner
(the siphon-execute skill) that polls the same database claims it. These tests play the runner from the
outside with window.__remote (tests/mock_claude.js), and drive the page with real clicks and key presses."""
import datetime as dt
import re
import time

import pytest
from playwright.sync_api import expect

from conftest import page_source, writes
from test_fluid import CONTRAST_JS, TABS, go, hscroll, rect, theme

IDLE = "Runs the daily review. Takes a minute or two."
REQUESTED = "Check requested. It starts when a Claude Code session is open."
RUNNING = "Checking…"
READ_ONLY = "This view can only read, so it cannot start a check."
INTERRUPTED = "The last check was interrupted. Press Check now to run it again."


def btn(page):
    return page.locator("#dkFun #chkNow")


def msg(page):
    """The one visible line under the button: the layer that is not visibility:hidden."""
    return page.evaluate("""() => { const v = [...document.querySelectorAll('#chkMsg > span')].filter(s => getComputedStyle(s).visibility === 'visible' && !s.hasAttribute('aria-hidden'));
        return v.map(s => s.textContent.trim()).join(' | '); }""")


def runner(page, doc, cid="check", coll="runs"):
    page.evaluate("([c, i, d]) => window.__remote(c, i, d)", [coll, cid, doc])
    page.wait_for_timeout(60)


def iso_ago(**kw):
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(**kw)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def seeded(doc):
    def mutate(seed):
        seed["runs"] = {"check": doc}
    return mutate


def requested(page):
    btn(page).click()
    page.wait_for_function("window.__writes.some(w => w.path === 'runs')")
    expect(page.locator("#chkMsg")).to_contain_text("Check requested")


# ---- the button is there, on every tab, once --------------------------------------------------

@pytest.mark.parametrize("tab", [t for t, _ in TABS])
def test_check_now_sits_in_the_funnel_header_on_every_tab(load, tab):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, tab)
    expect(btn(page)).to_be_visible()
    expect(btn(page)).to_have_text("Check now")
    expect(btn(page)).to_be_enabled()
    assert page.locator("#chkNow").count() == 1
    assert msg(page) == IDLE
    cls = btn(page).get_attribute("class").split()
    assert "askbtn" in cls and "alt" in cls                      # the secondary look, not the gold primary
    assert btn(page).locator(".premium-button-ring").count() == 1  # still dressed by the premium-button layer
    assert page.evaluate("document.querySelector('#chkNow').closest('#dkFun') !== null")


def test_the_page_still_asks_for_only_db_user_and_sample():
    uses = re.findall(r"\.use\(\s*[\"'](\w+)[\"']\s*\)", page_source().read_text())
    assert sorted(set(uses)) == ["db", "sample", "user"], uses


# ---- the click, the key, and what gets written --------------------------------------------------

def test_a_mouse_click_writes_requested_with_a_timestamp_and_locks_the_button(load):
    page = load(viewport={"width": 1440, "height": 900})
    before = time.time()
    btn(page).click()
    page.wait_for_function("window.__writes.some(w => w.path === 'runs')")
    ws = writes(page, "runs")
    assert len(ws) == 1
    w = ws[0]
    assert (w["op"], w["id"]) == ("set", "check")
    assert set(w["data"]) == {"status", "requested_at"}, w["data"]
    assert w["data"]["status"] == "requested"
    stamp = dt.datetime.fromisoformat(w["data"]["requested_at"].replace("Z", "+00:00")).timestamp()
    assert before - 2 <= stamp <= time.time() + 2, (before, stamp)
    expect(btn(page)).to_be_disabled()
    assert msg(page) == REQUESTED
    n = len(writes(page))
    btn(page).click(force=True)
    page.keyboard.press("Enter")
    page.wait_for_timeout(150)
    assert len(writes(page)) == n, "a disabled button wrote again"


def test_keyboard_tab_then_enter_requests_the_check(load):
    page = load(viewport={"width": 1440, "height": 900})
    page.locator("h1").click()
    for _ in range(40):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement && document.activeElement.id") == "chkNow":
            break
    else:
        raise AssertionError("Tab never reached Check now")
    ring = page.evaluate("(() => { const s = getComputedStyle(document.activeElement); return [s.outlineStyle, parseFloat(s.outlineWidth)]; })()")
    assert ring[0] not in ("none", "hidden") and ring[1] >= 2, ring
    page.keyboard.press("Enter")
    page.wait_for_function("window.__writes.some(w => w.path === 'runs')")
    w = writes(page, "runs")[0]
    assert (w["id"], w["data"]["status"]) == ("check", "requested")
    expect(btn(page)).to_be_disabled()


def test_enter_on_the_button_does_not_trip_the_deck_keys(load):
    page = load(viewport={"width": 1440, "height": 900})
    btn(page).focus()
    page.keyboard.press("Enter")
    page.wait_for_function("window.__writes.some(w => w.path === 'runs')")
    page.wait_for_timeout(150)
    assert [w["path"] for w in writes(page)] == ["runs"]


@pytest.mark.parametrize("tab", [t for t, _ in TABS])
def test_clicking_on_any_tab_writes_the_same_request_and_every_tab_shows_it(load, tab):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, tab)
    requested(page)
    assert [(w["id"], w["data"]["status"]) for w in writes(page, "runs")] == [("check", "requested")]
    for other, _ in TABS:
        go(page, other)
        expect(btn(page)).to_be_disabled()
        assert msg(page) == REQUESTED, other


def refuse_runs_writes(page, code):
    """Make the page's own db object reject writes to runs/, as a revoked or offline account would."""
    page.evaluate("""(code) => window.claude.use('db').then(db => { const real = db.collection.bind(db);
        db.collection = (p) => { const c = real(p); if (p !== 'runs') return c; const d = c.doc.bind(c);
          c.doc = (id) => Object.assign(d(id), { set: () => Promise.reject(Object.assign(new Error('refused'), { code })) }); return c; }; })""", code)


def test_a_failed_write_says_so_frees_the_button_and_claims_nothing(load):
    page = load(viewport={"width": 1440, "height": 900})
    refuse_runs_writes(page, "unavailable")
    btn(page).click()
    expect(page.locator("#notice")).to_contain_text("Could not request the check. Try again.")
    expect(btn(page)).to_be_enabled()
    assert msg(page) == IDLE
    assert writes(page, "runs") == []


def test_a_write_refused_for_permission_turns_into_the_read_only_state(load):
    page = load(viewport={"width": 1440, "height": 900})
    refuse_runs_writes(page, "invalid_argument")
    btn(page).click()
    expect(btn(page)).to_be_disabled()
    assert msg(page) == READ_ONLY


# ---- the runner plays its part ---------------------------------------------------------------

def test_running_shows_checking_and_keeps_the_button_locked(load):
    page = load(viewport={"width": 1440, "height": 900})
    requested(page)
    runner(page, {"status": "running", "requested_at": iso_ago(seconds=20), "claimed_by": "runner-" + iso_ago(seconds=5), "started_at": iso_ago(seconds=5)})
    assert msg(page) == RUNNING
    expect(btn(page)).to_be_disabled()


def test_done_shows_the_exact_counts_and_the_lists_refresh(load):
    page = load(viewport={"width": 1440, "height": 900})
    expect(page.locator("#dkLine")).to_have_text("6 tools worth a look · 8 ideas for you")
    requested(page)
    runner(page, {"status": "running", "claimed_by": "runner-x", "started_at": iso_ago(seconds=5)})
    new_p = {"id": "P-99", "title": "A brand new idea", "target": "claude", "recommend": "implement", "why": "w", "rank": -202611110}
    new_f = {"id": "F-99", "title": "A brand new tool", "kind": "tool", "cost": {"model": "free", "evidence": "e"}, "already_have": {"status": "none"}, "why_for_you": "y", "rank": -202611110}
    runner(page, new_p, cid="P-99", coll="proposals")
    runner(page, new_f, cid="F-99", coll="finds")
    runner(page, {"status": "done", "done_at": "2026-11-11T14:32:00", "new_ideas": 1, "new_tools": 1, "note": ""})
    assert msg(page) == "Checked 14:32: 1 new idea, 1 new tool"
    expect(btn(page)).to_be_enabled()
    expect(page.locator("#dkLine")).to_have_text("7 tools worth a look · 9 ideas for you")
    assert page.locator("#dkRail .dkrow[data-id='P-99']").count() == 1
    go(page, "finds")
    assert page.locator("#dkRail .dkrow[data-id='F-99']").count() == 1


def test_done_counts_are_pluralised_and_include_zero(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=seeded({"status": "done", "done_at": "2026-11-11T09:05:00", "new_ideas": 3, "new_tools": 0}))
    assert msg(page) == "Checked 09:05: 3 new ideas, 0 new tools"
    runner(page, {"status": "done", "done_at": "2026-11-11T23:59:00", "new_ideas": 0, "new_tools": 2})
    assert msg(page) == "Checked 23:59: 0 new ideas, 2 new tools"


def test_done_time_is_shown_in_the_viewers_local_time(load):
    page = load(viewport={"width": 1440, "height": 900})
    runner(page, {"status": "done", "done_at": "2026-11-11T14:32:00.000Z", "new_ideas": 2, "new_tools": 4})
    want = dt.datetime(2026, 11, 11, 14, 32, tzinfo=dt.timezone.utc).astimezone().strftime("%H:%M")
    assert msg(page) == "Checked %s: 2 new ideas, 4 new tools" % want


def test_a_done_doc_without_counts_claims_no_counts(load):
    page = load(viewport={"width": 1440, "height": 900})
    runner(page, {"status": "done", "done_at": "2026-11-11T14:32:00"})
    text = msg(page)
    assert "new idea" not in text and "new tool" not in text and not re.search(r"\d+ new", text), text
    assert text == "Checked 14:32. No counts were recorded."
    runner(page, {"status": "done", "done_at": "2026-11-11T14:32:00", "new_ideas": "lots", "new_tools": None})
    assert msg(page) == "Checked 14:32. No counts were recorded."
    runner(page, {"status": "done", "new_ideas": 2, "new_tools": 1})
    assert msg(page) == "Checked: 2 new ideas, 1 new tool"


def test_a_done_note_is_shown_as_text_never_as_markup(load):
    page = load(viewport={"width": 1440, "height": 900})
    runner(page, {"status": "done", "done_at": "2026-11-11T14:32:00", "new_ideas": 0, "new_tools": 0, "note": "<img src=x onerror=window.__pwned=1> 2 sources blocked"})
    assert "2 sources blocked" in msg(page) and "<img" in msg(page)
    assert page.evaluate("window.__pwned") is None
    assert page.locator("#chkMsg img").count() == 0


def test_failed_shows_the_note_and_the_button_is_usable_again(load):
    page = load(viewport={"width": 1440, "height": 900})
    requested(page)
    runner(page, {"status": "running", "claimed_by": "runner-x", "started_at": iso_ago(seconds=5)})
    runner(page, {"status": "failed", "note": "The Gmail connector did not answer."})
    assert msg(page) == "The Gmail connector did not answer."
    expect(btn(page)).to_be_enabled()
    n = len(writes(page, "runs"))
    btn(page).click()
    page.wait_for_function("n => window.__writes.filter(w => w.path === 'runs').length > n", arg=n)
    assert writes(page, "runs")[-1]["data"]["status"] == "requested"
    assert msg(page) == REQUESTED


def test_failed_without_a_note_says_no_reason_was_recorded(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=seeded({"status": "failed"}))
    assert msg(page) == "The check failed. No reason was recorded."
    expect(btn(page)).to_be_enabled()


def test_an_unknown_status_is_treated_as_idle(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=seeded({"status": "banana"}))
    assert msg(page) == IDLE
    expect(btn(page)).to_be_enabled()


def test_a_reload_while_requested_or_running_comes_back_locked(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=seeded({"status": "requested", "requested_at": iso_ago(minutes=2)}))
    assert msg(page) == REQUESTED
    expect(btn(page)).to_be_disabled()
    page2 = load(viewport={"width": 1440, "height": 900}, mutate=seeded({"status": "running", "claimed_by": "runner-x", "started_at": iso_ago(minutes=2)}))
    assert msg(page2) == RUNNING
    expect(btn(page2)).to_be_disabled()


# ---- read-only viewers -------------------------------------------------------------------------

@pytest.mark.parametrize("tab", [t for t, _ in TABS])
def test_a_read_only_viewer_sees_a_disabled_button_and_the_reason(load, tab):
    page = load(viewport={"width": 1440, "height": 900}, can_write=False)
    go(page, tab)
    expect(btn(page)).to_be_disabled()
    assert msg(page) == READ_ONLY
    btn(page).click(force=True)
    page.keyboard.press("Enter")
    page.wait_for_timeout(150)
    assert writes(page) == []


def test_a_read_only_viewer_still_sees_a_check_that_is_running(load):
    page = load(viewport={"width": 1440, "height": 900}, can_write=False, mutate=seeded({"status": "running", "claimed_by": "runner-x", "started_at": iso_ago(minutes=1)}))
    assert msg(page) == RUNNING
    expect(btn(page)).to_be_disabled()


# ---- stale running ------------------------------------------------------------------------------

def test_running_for_over_three_hours_is_shown_as_interrupted(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=seeded({"status": "running", "claimed_by": "runner-x", "started_at": iso_ago(hours=3, minutes=10)}))
    assert msg(page) == INTERRUPTED
    expect(btn(page)).to_be_enabled()
    assert writes(page) == [], "the page only shows it; the runner owns the write"


def test_running_for_under_three_hours_is_still_running(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=seeded({"status": "running", "claimed_by": "runner-x", "started_at": iso_ago(hours=2, minutes=50)}))
    assert msg(page) == RUNNING
    expect(btn(page)).to_be_disabled()


def test_a_check_that_crosses_three_hours_while_the_page_is_open_flips_to_interrupted(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=seeded({"status": "running", "claimed_by": "runner-x", "started_at": iso_ago(hours=2, minutes=59, seconds=57)}))
    assert msg(page) == RUNNING
    page.wait_for_function("document.querySelector('#chkNow') && !document.querySelector('#chkNow').disabled", timeout=9000)
    assert msg(page) == INTERRUPTED


def test_a_stale_running_doc_with_no_usable_clock_is_not_guessed_stale(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=seeded({"status": "running"}))
    assert msg(page) == RUNNING


# ---- layout: phone width, nothing moves ----------------------------------------------------------

STATES = {
    "idle": None,
    "requested": {"status": "requested", "requested_at": "2026-11-11T14:00:00"},
    "running": {"status": "running", "claimed_by": "runner-x", "started_at": None},
    "done": {"status": "done", "done_at": "2026-11-11T14:32:00", "new_ideas": 12, "new_tools": 7},
    "failed": {"status": "failed", "note": "The Gmail connector did not answer, so no mail was read. Connect it again and press Check now. " + "x" * 120},
}


def play(page, name):
    doc = STATES[name]
    if doc and doc.get("status") == "running":
        doc = dict(doc, started_at=iso_ago(minutes=1))
    runner(page, doc, cid="check") if doc else runner(page, None)
    page.wait_for_timeout(80)


@pytest.mark.parametrize("width", [390, 759, 761, 1440])
def test_no_sideways_scroll_in_any_state_on_any_tab(load, width):
    page = load(viewport={"width": width, "height": 900})
    for tab, _ in TABS:
        go(page, tab)
        for name in STATES:
            play(page, name)
            sw = hscroll(page)
            assert sw[0] <= sw[1], (tab, name, width, sw)
            r = page.evaluate("(() => { const r = document.querySelector('#dkFun').getBoundingClientRect(), b = document.querySelector('#chkNow').getBoundingClientRect(); return [r.left, r.right, b.left, b.right, innerWidth]; })()")
            assert r[0] >= 0 and r[1] <= r[4] and r[2] >= r[0] and r[3] <= r[1] + 0.5, (tab, name, width, r)


@pytest.mark.parametrize("width", [390, 1440])
def test_the_button_is_44_tall_with_radius_8_and_tappable(load, width):
    page = load(viewport={"width": width, "height": 900})
    for tab, _ in TABS:
        go(page, tab)
        h, rad, w = page.evaluate("(() => { const b = document.querySelector('#chkNow'); const r = b.getBoundingClientRect(); return [Math.round(r.height), getComputedStyle(b).borderTopLeftRadius, r.width]; })()")
        assert (h, rad) == (44, "8px") and w >= 44, (tab, h, rad, w)


@pytest.mark.parametrize("width", [390, 1440])
def test_going_idle_requested_running_done_moves_nothing(load, width):
    page = load(viewport={"width": width, "height": 900})
    for tab, _ in TABS:
        go(page, tab)
        play(page, "idle")
        sel = ["#dkFun", "#chkNow"] + (["#dkMain"] if tab in ("build", "finds") else ["#inbox"] if tab == "inbox" else ["#settings"])
        base = {s: rect(page, s) for s in sel}
        for name in ["requested", "running", "done", "idle"]:
            play(page, name)
            assert {s: rect(page, s) for s in sel} == base, (tab, name, width)


# ---- motion and contrast --------------------------------------------------------------------------

def test_no_state_starts_an_animation_or_a_loop(load):
    page = load(viewport={"width": 1440, "height": 900})
    for name in STATES:
        play(page, name)
        page.mouse.move(5, 5)
        assert page.evaluate("document.getAnimations().length") == 0, name


@pytest.mark.parametrize("tab", [t for t, _ in TABS])
def test_reduced_motion_nothing_moves_in_any_state(load, tab):
    page = load(viewport={"width": 1440, "height": 900})
    page.emulate_media(reduced_motion="reduce")
    go(page, tab)
    btn(page).hover()
    btn(page).click()
    page.wait_for_function("window.__writes.some(w => w.path === 'runs')")
    for name in ["requested", "running", "done", "failed", "idle"]:
        play(page, name)
        assert page.evaluate("document.getAnimations().length") == 0, name
        bad = page.evaluate("""() => [...document.querySelectorAll('#dkFun, #dkFun *')].filter(e => { const s = getComputedStyle(e);
            return parseFloat(s.transitionDuration) > 0 || s.animationName !== 'none'; }).map(e => e.tagName + '.' + e.className)""")
        assert bad == [], (name, bad)


def test_the_stylesheet_adds_no_keyframes_and_no_infinite_loop_for_the_check():
    css = re.search(r"<style>(.*?)</style>", page_source().read_text(), re.S).group(1)
    rules = [m for m in re.findall(r"([^{}]*chk[^{}]*)\{([^{}]*)\}", css)]
    assert rules, "no stylesheet rules for the check block"
    for sel, body in rules:
        assert "animation" not in body and "infinite" not in body, sel
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", body), sel


@pytest.mark.parametrize("mode", ["dark", "light"])
@pytest.mark.parametrize("state", list(STATES) + ["read-only"])
def test_the_new_text_has_contrast_of_at_least_4_5_in_every_state(load, mode, state):
    page = load(viewport={"width": 1440, "height": 900}, can_write=state != "read-only")
    theme(page, mode)
    if state != "read-only":
        play(page, state)
    rows = page.evaluate(CONTRAST_JS)
    ours = [r for r in rows if r[1].startswith(("Check", "Runs the", "This view", "The check", "The last", "The Gmail"))]
    assert ours, "the status line was not measured"
    assert [r for r in rows if r[2] < 4.5] == [], [r for r in rows if r[2] < 4.5]
    assert all(r[2] >= 4.5 for r in ours), ours


# ---- the live region -----------------------------------------------------------------------------

def test_state_changes_are_announced_in_a_polite_live_region(load):
    page = load(viewport={"width": 1440, "height": 900})
    assert page.locator("#chkLive").get_attribute("aria-live") == "polite"
    assert page.locator("#chkLive").inner_text() == ""
    requested(page)
    assert page.locator("#chkLive").inner_text() == REQUESTED
    runner(page, {"status": "running", "claimed_by": "runner-x", "started_at": iso_ago(seconds=1)})
    assert page.locator("#chkLive").inner_text() == RUNNING
    runner(page, {"status": "done", "done_at": "2026-11-11T14:32:00", "new_ideas": 2, "new_tools": 0})
    assert page.locator("#chkLive").inner_text() == "Checked 14:32: 2 new ideas, 0 new tools"
