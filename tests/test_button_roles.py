"""One treatment for every button. Every visible button and summary on every tab, at 1440 and 390, with a decided
card, the end screen and History open, is classified BY COMPUTED STYLE into exactly one role and compared with the
role the table below says it should have. A control whose label is not in the table fails: add it to the table and
decide its role.

PRIMARY    gold gradient, premium ring        Execute Decision, Execute N approved, Save settings, Ask, Implement
SECONDARY  dark, 1px border, premium ring     every other action (Later, Don't, Skip, Try it, Undo, Add, Check now ...)
QUIET      text-style: no border, no fill     Remove and every summary fold
CHIP       navigation pill                    the four tabs and the To decide / All switch
ROW        a queue row in the rail (a list item, not an action); 8px radius, 44px or taller
"""
import re

import pytest
from playwright.sync_api import expect

from conftest import writes
from test_clamp import long_all
from test_clear_board import cleared_seed, open_hist, rail
from test_fluid import hscroll

PRIMARY = [r"^Execute Decision( \(\d+\))?$", r"^Execute \d+ approved$", r"^Save settings$", r"^Ask$", r"^Implement$"]
SECONDARY = [r"^Don't implement the rest( \(\d+\))?$", r"^Check now$", r"^Later$", r"^Don't$", r"^Don't implement$", r"^Skip$", r"^Try it$",
             r"^Build our own$", r"^Undo$", r"^Skip for now$", r"^Keys$", r"^Queue \d+ tools to try$", r"^Add$", r"^Cancel$", r"^Change$",
             r"^Decide again$", r"^Back to summary$", r"^Stop$"]
QUIET = [r"^Remove$", r"^Details$", r"^Sources \(\d+\)$", r"^Discuss this idea( \(\d+\))?$", r"^More details$", r"^Source$", r"^Risks? ?(and conflicts)?$",
         r"^Cost: ", r"^Do we already have it\?", r"^Already have it\?", r"^How we would try it", r"^Clean-room plan", r"^The spec we are building from$",
         r"^History \(\d+\)$", r"^(More|Less)$"]
CHIP = [r"^Build ideas$", r"^Worth a look( \(\d+\))?$", r"^Inbox( \(\d+\))?$", r"^Settings$", r"^To decide \(\d+\)$", r"^All$"]
ROW = [r"^[PF]-\d+$"]
TABLE = [("primary", PRIMARY), ("secondary", SECONDARY), ("quiet", QUIET), ("chip", CHIP), ("row", ROW)]

ENUM_JS = """() => {
  const rows = [];
  document.querySelectorAll('button, summary').forEach((e) => {
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    if (s.visibility === 'hidden' || e.offsetParent === null || r.width === 0 || e.closest('[hidden]') || e.closest('.sr')) return;
    const direct = [...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim();
    const label = e.classList.contains('dkrow') ? e.dataset.id : direct || e.getAttribute('aria-label') || '';
    const ring = !!e.querySelector(':scope > .premium-button-ring');
    const transparent = (c) => /rgba\\(\\s*0,\\s*0,\\s*0,\\s*0\\)|transparent/.test(c);
    const grad = s.backgroundImage.indexOf('linear-gradient') === 0;
    let role = 'unclassified';
    if (e.classList.contains('dkrow')) role = 'row';
    else if (e.classList.contains('chip')) role = 'chip';
    else if (ring && grad) role = 'primary';
    else if (ring && !grad && !transparent(s.backgroundColor) && parseFloat(s.borderTopWidth) === 1) role = 'secondary';
    else if (!ring && parseFloat(s.borderTopWidth) === 0 && transparent(s.backgroundColor) && !grad) role = 'quiet';
    const premium = e.classList.contains('premium-button') || e.hasAttribute('data-premium-button');
    rows.push({ label, role, premium, tag: e.tagName, cls: e.className.toString().replace(/premium-button-static|premium-button/g, '').trim(), h: Math.round(r.height * 10) / 10, radius: s.borderTopLeftRadius,
      font: [s.fontFamily, s.fontSize, s.fontWeight, s.letterSpacing, s.textTransform].join('|'), disabled: !!e.disabled, opacity: s.opacity, cursor: s.cursor, left: r.left, right: r.right });
  });
  return rows;
}"""

# every primary or secondary button that takes up space in the page, seen or not (a visibility:hidden placeholder counts; one that is
# display:none, like Stop, is dressed when it is shown and the streaming scenario shows it): the ones without the premium layer
UNDRESSED_JS = """() => [...document.querySelectorAll('button.askbtn, button.pickbtn')].filter((e) => e.getClientRects().length > 0 && !e.classList.contains('premium-button') && !e.hasAttribute('data-premium-button'))
  .map((e) => [e.id || e.className, (e.textContent || '').trim().slice(0, 24), e.hasAttribute('hidden'), getComputedStyle(e).visibility])"""

FOCUS_JS = """() => [...document.querySelectorAll('button.premium-button')].filter((e) => !e.disabled && e.offsetParent !== null && getComputedStyle(e).visibility !== 'hidden' && !e.closest('[hidden]')).map((e) => {
  e.focus(); if (document.activeElement !== e) return null; const s = getComputedStyle(e); return [e.textContent.trim().slice(0, 20), s.outlineStyle, s.outlineWidth, s.outlineColor, s.outlineOffset]; }).filter(Boolean)"""


def expected_role(label):
    hits = [role for role, pats in TABLE if any(re.search(p, label) for p in pats)]
    return hits


def open_all_folds(page):
    page.evaluate("document.querySelectorAll('details').forEach(d => { d.open = true; })")
    page.mouse.move(1, 1)
    page.wait_for_timeout(400)


def approved_seed(seed):
    seed["picks"]["P-01"] = {"choice": "implement", "at": "2026-11-01T09:00:00.000Z"}
    seed["findpicks"]["F-01"] = {"choice": "try", "at": "2026-11-01T09:00:00.000Z"}
    cleared_seed(seed)


def tab(page, name):
    page.get_by_role("button", name=re.compile("^" + name)).click()
    page.wait_for_timeout(300)


def all_view(page):
    page.get_by_role("button", name="All", exact=True).click()


def sc_build(page):
    pass


def sc_build_decided_card(page):
    all_view(page)
    page.locator("#dkRail .dkrow[data-id='P-03']").click()          # decided: Change, Queued to build


def sc_build_end(page):
    for k in ["a", "a", "l", "x", "x", "x"]:
        page.keyboard.press(k)
    page.wait_for_function("window.__writes.length >= 6")
    all_view(page)
    page.locator("#dkRail .dkrow").first.click()                    # a card again, with Back to summary


def sc_build_end_screen(page):
    for k in ["a", "a", "l", "x", "x", "x"]:
        page.keyboard.press(k)
    page.wait_for_function("window.__writes.length >= 6")


def sc_build_history(page):
    open_hist(page)


def sc_finds(page):
    tab(page, "Worth a look")


def sc_finds_skipped(page):
    tab(page, "Worth a look")
    all_view(page)
    page.locator("#dkRail .dkrow[data-id='F-03']").click()          # skipped: Change + Decide again row


def sc_finds_decided(page):
    tab(page, "Worth a look")
    page.keyboard.press("b")
    page.wait_for_function("window.__writes.length >= 1")
    all_view(page)
    page.locator("#dkRail .dkrow[data-id='F-01']").click()


def sc_inbox(page):
    tab(page, "Inbox")
    page.get_by_role("button", name=re.compile("^Keys")).click()


def sc_settings(page):
    tab(page, "Settings")


def sc_inbox_nothing_approved(page):
    tab(page, "Inbox")                                # "Execute 0 approved" and "Queue 0 tools to try" are present but not shown


def sc_inbox_after_decisions(page):
    tab(page, "Inbox")
    for n, key in enumerate(["i", "u", "i", "l"], 1):
        page.keyboard.press(key)
        page.wait_for_function("n => window.__writes.length >= n", arg=n)
        page.wait_for_timeout(120)
    page.wait_for_timeout(300)                        # the buttons were rebuilt by each decision


def sc_build_streaming(page):
    page.evaluate("window.__answer = Array(300).fill('word').join(' ')")
    page.locator("#list details.thread > summary").click()
    page.locator("#q-P-01").fill("Long one")
    page.locator("#list details.thread").get_by_role("button", name="Ask", exact=True).click()
    expect(page.locator("#list details.thread").get_by_role("button", name="Stop")).to_be_visible()


def sc_finds_after_decision(page):
    tab(page, "Worth a look")
    page.keyboard.press("l")
    page.wait_for_function("window.__writes.length >= 1")
    page.wait_for_timeout(300)


def sc_long_collapsed(page):
    pass                                              # the More buttons of clamped text


def sc_long_expanded(page):
    for b in page.locator("button.more:visible").all():
        b.click()                                    # and the same buttons reading Less


SCENARIOS = [("build", sc_build, None), ("build-decided-card", sc_build_decided_card, None), ("build-card-after-all-decided", sc_build_end, None),
             ("build-end-screen", sc_build_end_screen, None), ("build-history", sc_build_history, cleared_seed), ("finds", sc_finds, None),
             ("finds-skipped", sc_finds_skipped, None), ("finds-decided", sc_finds_decided, None), ("inbox", sc_inbox, approved_seed),
             ("settings", sc_settings, None),
             ("inbox-nothing-approved", sc_inbox_nothing_approved, None), ("inbox-after-decisions", sc_inbox_after_decisions, None),
             ("build-streaming-stop-button", sc_build_streaming, None), ("finds-after-decision", sc_finds_after_decision, None),
             ("long-text-more", sc_long_collapsed, long_all), ("long-text-less", sc_long_expanded, long_all)]


@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("name,prep,mutate", SCENARIOS, ids=[s[0] for s in SCENARIOS])
def test_every_visible_button_and_summary_has_exactly_one_role_and_the_role_looks_right(load, name, prep, mutate, width):
    page = load(viewport={"width": width, "height": 900}, mutate=mutate)
    prep(page)
    open_all_folds(page)
    rows = page.evaluate(ENUM_JS)
    assert len(rows) >= 6, (name, rows)
    if name.startswith("long-text"):
        assert any(r["label"] == ("More" if name.endswith("more") else "Less") for r in rows), (name, [r["label"] for r in rows])
    problems = []
    for r in rows:
        want = expected_role(r["label"])
        if len(want) != 1:
            problems.append("label not in the role table (or in two roles): %r %s" % (r["label"], want))
            continue
        if r["role"] != want[0]:
            problems.append("%r should be %s but its computed style says %s (%s)" % (r["label"], want[0], r["role"], r["cls"]))
            continue
        role = want[0]
        if role in ("primary", "secondary") and not r["premium"]:
            problems.append("%r is %s but has no premium-button class (no ring, hover or press)" % (r["label"], role))
        if role in ("primary", "secondary"):
            if r["h"] != 44 or r["radius"] != "8px":
                problems.append("%r %s is %spx tall, radius %s" % (r["label"], role, r["h"], r["radius"]))
            if r["disabled"] and (float(r["opacity"]) != 0.5 or r["cursor"] != "not-allowed"):
                problems.append("%r disabled look: opacity %s cursor %s" % (r["label"], r["opacity"], r["cursor"]))
        elif role == "quiet":
            if r["h"] < 44 or r["radius"] != "8px":
                problems.append("%r quiet is %spx tall, radius %s" % (r["label"], r["h"], r["radius"]))
        elif role == "chip":
            if r["h"] != 44 or r["radius"] != "999px":
                problems.append("%r chip is %spx tall, radius %s" % (r["label"], r["h"], r["radius"]))
        elif role == "row":
            if r["h"] < 44 or r["radius"] != "8px":
                problems.append("%r row is %spx tall, radius %s" % (r["label"], r["h"], r["radius"]))
        if role != "row" and (r["left"] < -0.5 or r["right"] > width + 0.5):      # queue rows scroll sideways inside their own strip on a phone
            problems.append("%r sits outside the %spx viewport (%s..%s)" % (r["label"], width, r["left"], r["right"]))
    assert problems == [], (name, width, problems)
    assert page.evaluate(UNDRESSED_JS) == [], (name, width, page.evaluate(UNDRESSED_JS))
    fonts = {r["font"] for r in rows if r["role"] in ("primary", "secondary")}
    assert len(fonts) == 1, fonts                                   # one font for every primary and secondary button
    sw = hscroll(page)
    assert sw[0] <= sw[1], (name, width, sw)


def test_the_enumeration_sees_the_buttons_that_were_inconsistent(load):
    """Guards the guard: the Inbox Execute and Queue buttons, Remove and the summaries are all in the walk."""
    page = load(viewport={"width": 1440, "height": 900}, mutate=approved_seed)
    tab(page, "Inbox")
    labels = {r["label"]: r["role"] for r in page.evaluate(ENUM_JS)}
    assert labels.get("Execute 1 approved") == "primary" and labels.get("Queue 1 tools to try") == "secondary", labels
    tab(page, "Settings")
    labels = {r["label"]: r["role"] for r in page.evaluate(ENUM_JS)}
    assert labels.get("Remove") == "quiet" and labels.get("Save settings") == "primary" and labels.get("Add") == "secondary", labels


def test_a_button_that_is_in_no_role_is_caught(load):
    page = load(viewport={"width": 1440, "height": 900})
    page.evaluate("() => { const b = document.createElement('button'); b.textContent = 'Surprise'; document.querySelector('#deck').appendChild(b); }")
    rows = page.evaluate(ENUM_JS)
    odd = [r for r in rows if r["label"] == "Surprise"]
    assert odd and odd[0]["role"] == "unclassified" and expected_role("Surprise") == []


@pytest.mark.parametrize("scheme", ["dark", "light"])
def test_every_premium_button_shows_the_same_focus_ring(load, scheme):
    page = load(viewport={"width": 1440, "height": 900}, scheme=scheme, mutate=approved_seed)
    for prep in (sc_build, sc_inbox, sc_settings):
        prep(page)
        page.keyboard.press("Tab")
        rings = page.evaluate(FOCUS_JS)
        assert len(rings) >= 3, rings
        assert len({tuple(r[1:]) for r in rings}) == 1, rings
        assert rings[0][1] != "none" and float(rings[0][2].replace("px", "")) >= 2


def test_primary_and_secondary_lift_one_pixel_on_hover_and_settle_on_press(load):
    page = load(viewport={"width": 1440, "height": 900})
    ty = lambda sel: page.evaluate("(s) => new DOMMatrix(getComputedStyle(document.querySelector(s)).transform).m42", sel)
    page.keyboard.press("a")                       # one Implement queued, so Execute Decision is enabled
    page.wait_for_function("!document.querySelector('#execAll').disabled")
    for sel in ["#execAll", "#chkNow", "#list .pickbtn.pri", "#list .pickbtn:not(.pri)"]:
        btn = page.locator(sel).first
        btn.hover()
        page.wait_for_timeout(300)
        assert ty(sel) == -1, (sel, ty(sel))
        page.mouse.down()
        page.wait_for_timeout(300)
        assert abs(ty(sel)) < 0.15, (sel, "pressed", ty(sel))
        page.mouse.up()
        page.mouse.move(2, 2)
        page.wait_for_timeout(100)
    # the stylesheet defines hover and press for the primary and the secondary alike (a disabled one does not move)
    page2 = load(viewport={"width": 1440, "height": 900})
    assert page2.evaluate("document.querySelector('#execAll').disabled") is True
    page2.locator("#execAll").hover(force=True)
    page2.wait_for_timeout(300)
    assert page2.evaluate("new DOMMatrix(getComputedStyle(document.querySelector('#execAll')).transform).m42") == 0


def test_secondary_buttons_share_one_look_across_the_page(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=approved_seed)
    seen = {}
    for prep in (sc_build, sc_inbox, sc_settings):
        prep(page)
        page.mouse.move(1, 1)
        page.wait_for_timeout(300)
        for r in page.evaluate("""() => [...document.querySelectorAll('button.premium-button')].filter(e => !e.disabled && e.offsetParent !== null && getComputedStyle(e).visibility !== 'hidden' && !e.closest('[hidden]'))
            .map(e => { const s = getComputedStyle(e); return [e.textContent.trim().slice(0, 18), s.backgroundImage.startsWith('linear') ? 'primary' : 'secondary', s.backgroundColor, s.borderTopColor, s.color, s.fontWeight, s.fontSize, s.paddingLeft]; })"""):
            seen.setdefault(r[1], set()).add(tuple(r[2:]))
    assert len(seen["secondary"]) == 1, seen["secondary"]
    assert len(seen["primary"]) == 1, seen["primary"]
