"""A quick look, not a reading assignment. Real items are long, so the long parts are clamped:

  Cost / Overlap / Proof tiles and the verdict line   2 lines
  rail titles                                          2 lines, full title in the title attribute and in the card header
  the card header title on a phone                     3 lines
  Worth a look and Inbox cards                         the same clamp on their text

Anything clamped shows an ellipsis AND a More button (a real button: Tab, Enter, Space) that shows all of it in place.
The text below is invented for these tests; none of it is copied from a real item."""
import re

import pytest
from playwright.sync_api import expect

from conftest import writes
from test_fluid import CONTRAST_JS, hscroll, theme

WHY = ("A small bundler that gathers loose snippets into one tidy file would remove a chore from every session, and the user already keeps "
       "a snippets folder, so the first version needs no new service. It is the kind of change that pays back after two or three uses.")
OVERLAP = ("Searched the two comparison folders for 'snippet', 'bundle' and 'collect' and read the five nearest hits. One script in the notes folder "
           "joins files by name but ignores tags, another prints a list without writing anything, and a third is a stale draft from last spring that "
           "no command refers to. None of them does the whole job, so the overlap is partial: roughly a third of the behaviour exists, and the "
           "tag handling and the single output file are new work that would sit beside the old scripts instead of replacing them.")
PROOF = ("Run the bundler on the sample folder of twelve snippets, open the single output file, and confirm that every snippet appears once, in tag "
         "order, with its heading intact. Then run it a second time and confirm that the file is byte for byte the same, so nothing drifts.")
COST = ("Free to build with the tools already installed. Needs about two hours, no paid service, no new account, and no change to existing settings; "
        "the only limit is that very large folders will take a few seconds longer to scan than the sample does.")
TITLE = "A snippet bundler that gathers loose notes, tags them, and writes one tidy file you can paste anywhere"
HUGE_TITLE = " ".join(["Gather"] + ["loose"] * 12 + ["snippets"] + ["into"] * 3 + ["one", "single", "tidy", "searchable", "file", "with", "tags", "and", "headings", "intact"] * 3)


def long_p(seed):
    seed["proposals"]["P-90"] = {
        "id": "P-90", "title": TITLE, "target": "claude", "recommend": "implement", "rank": -9999, "effort": "S", "what_it_does": WHY, "improves": WHY, "why": WHY + " " + WHY,
        "overlap": {"status": "partial", "evidence": OVERLAP}, "costs_limits": COST, "acceptance_check": PROOF, "paywalled": "no", "risks": "Low.", "depth_note": "full article",
        "sources": [{"newsletter": "Example", "item": "an item", "url": "https://example.com/90"}]}
    seed["proposals"]["P-91"] = dict(seed["proposals"]["P-90"], id="P-91", title=HUGE_TITLE, rank=-9998)
    seed["proposals"]["P-92"] = dict(seed["proposals"]["P-01"], id="P-92", title="Short one", rank=-9997, why="Short reason.",
                                     overlap={"status": "none", "evidence": "None found."}, costs_limits="Free.", acceptance_check="Run once.")


def long_f(seed):
    seed["finds"]["F-90"] = {"id": "F-90", "title": TITLE, "kind": "tool", "rank": -9999, "cost": {"model": "free", "evidence": "Pricing page checked."}, "license": "MIT",
                             "what_it_is": WHY, "why_for_you": WHY, "already_have": {"status": "none", "evidence": "Nothing similar."}, "try_it": "Read the docs.",
                             "risk": "Unknown maintainer.", "source": {"newsletter": "Example", "item": "an item", "url": "https://example.com/f90"}, "depth_note": "full page"}


def long_all(seed):
    long_p(seed)
    long_f(seed)


MEASURE = """(sel) => [...document.querySelectorAll(sel)].filter(e => e.getClientRects().length).map(e => {
  const s = getComputedStyle(e), lh = parseFloat(s.lineHeight) || parseFloat(s.fontSize) * 1.5, nxt = e.nextElementSibling;
  return { cls: e.className, clamp: s.webkitLineClamp, overflow: s.overflow, display: s.display, h: e.clientHeight, sh: e.scrollHeight, lh, lines: Math.round(e.clientHeight / lh),
           clamped: e.scrollHeight > e.clientHeight + 1, more: !!(nxt && nxt.classList.contains('more') && !nxt.hidden), moreText: nxt && nxt.classList.contains('more') ? nxt.textContent : null,
           expanded: nxt && nxt.getAttribute && nxt.getAttribute('aria-expanded'), open: e.classList.contains('open') }; })"""


def cl(page, sel=".cl"):
    return page.evaluate(MEASURE, sel)


def tile(page, label):
    return page.locator("#list .dktile[data-k='%s']" % label)


def more_in(loc):
    return loc.locator("button.more")


def go_to(page, pid):
    page.locator("#dkRail .dkrow[data-id='%s']" % pid).click()
    page.wait_for_timeout(250)


def how_to_press(page, loc, how):
    if how == "click":
        loc.click()
    else:
        loc.focus()
        assert loc.evaluate("e => e === document.activeElement")
        page.keyboard.press("Enter" if how == "enter" else "Space")


# ---- the tiles ------------------------------------------------------------------------------------

@pytest.mark.parametrize("width", [1440, 390])
def test_cost_overlap_and_proof_show_two_lines_with_an_ellipsis_and_a_more_button(load, width):
    page = load(viewport={"width": width, "height": 900}, mutate=long_p)
    assert page.locator("#list article .id").first.inner_text() == "P-90"
    for label in ["Cost", "Overlap", "Proof"]:
        t = tile(page, label)
        txt = t.locator(".dktx")
        m = cl(page, "#list .dktile[data-k='%s'] .dktx" % label)[0]
        assert m["clamp"] == "2" and m["overflow"] == "hidden" and m["display"] in ("-webkit-box", "flow-root"), (label, m)
        assert m["lines"] <= 2 and m["h"] <= 2 * m["lh"] + 1, (label, m)
        assert m["clamped"], (label, "the long text must really be cut", m)     # scrollHeight > clientHeight: the ellipsis is showing
        assert m["more"] and m["moreText"] == "More" and m["expanded"] == "false", (label, m)
        expect(t.locator(".dkval")).to_be_visible()                              # the headline word stays
        expect(more_in(t)).to_be_visible()


def test_a_short_tile_has_no_more_button(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=long_p)
    go_to(page, "P-92")
    for m in cl(page, "#list .dktx"):
        assert not m["clamped"] and not m["more"], m
    assert page.locator("#list .dktile button.more:visible").count() == 0


@pytest.mark.parametrize("how", ["click", "enter", "space"])
@pytest.mark.parametrize("label", ["Cost", "Overlap", "Proof"])
def test_more_shows_the_whole_tile_text_in_place_and_less_puts_it_back(load, label, how):
    page = load(viewport={"width": 1440, "height": 900}, mutate=long_p)
    t = tile(page, label)
    how_to_press(page, more_in(t), how)
    m = cl(page, "#list .dktile[data-k='%s'] .dktx" % label)[0]
    assert m["open"] and not m["clamped"] and m["lines"] > 2, m
    assert m["moreText"] == "Less" and m["expanded"] == "true"
    assert (t.locator(".dktx").inner_text().replace("\n", " ")).startswith(("Searched", "Run the", "Free to")), label
    how_to_press(page, more_in(t), how)
    m = cl(page, "#list .dktile[data-k='%s'] .dktx" % label)[0]
    assert not m["open"] and m["clamped"] and m["lines"] <= 2 and m["moreText"] == "More", m


def test_expanding_moves_nothing_above_or_beside_it_and_the_stage_does_not_ratchet(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=long_p)
    rects = lambda: page.evaluate("""() => { const r = (s) => { const b = document.querySelector(s).getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top + scrollY), Math.round(b.width)]; };
        return { rail: r('#dkRail'), card: r('#list article'), h2: r('#list article h2'), verdict: r('#list .verdict'), tile0: r('#list .dktile'), stage: document.querySelector('#dkMain').style.minHeight }; }""")
    before = rects()
    more_in(tile(page, "Overlap")).click()
    after = rects()
    for k in ["rail", "card", "h2", "verdict", "tile0"]:
        assert after[k] == before[k], (k, before[k], after[k])
    assert after["stage"] == before["stage"], "the stage height is held by the collapsed cards, never by an open one"
    page.evaluate("window.__remote('threads', 'P-02', { messages: [{ role: 'user', content: 'hi' }], needs_code: false })")      # any saved change redraws the card
    page.wait_for_timeout(250)
    assert rects()["stage"] == before["stage"], "a redraw while a text is open must not raise the held height"
    assert cl(page, "#list .dktile[data-k='Overlap'] .dktx")[0]["open"], "and the redraw keeps it open"
    go_to(page, "P-92")
    assert page.evaluate("document.querySelector('#dkMain').style.minHeight") == before["stage"]
    go_to(page, "P-90")
    assert cl(page, "#list .dktile[data-k='Overlap'] .dktx")[0]["open"], "an expanded tile stays open when you come back to the card"


# ---- the verdict line -------------------------------------------------------------------------------

@pytest.mark.parametrize("how", ["click", "enter", "space"])
def test_the_verdict_line_is_two_lines_and_expands(load, how):
    page = load(viewport={"width": 1440, "height": 900}, mutate=long_p)
    m = cl(page, "#list .verdict")[0]
    assert m["clamp"] == "2" and m["lines"] <= 2 and m["clamped"] and m["more"], m
    expect(page.locator("#list .verdict strong")).to_have_text("Recommended: implement")        # the label survives the clamp
    how_to_press(page, page.locator("#list .verdict + button.more"), how)
    m = cl(page, "#list .verdict")[0]
    assert m["open"] and not m["clamped"] and m["lines"] > 2 and m["moreText"] == "Less", m


# ---- the rail --------------------------------------------------------------------------------------

@pytest.mark.parametrize("width", [1440, 390])
def test_rail_titles_are_two_lines_with_the_full_title_in_a_title_attribute_and_the_card_header(load, width):
    page = load(viewport={"width": width, "height": 900}, mutate=long_p)
    rows = page.evaluate("""() => [...document.querySelectorAll('#dkRail .dkrow')].map(b => { const t = b.querySelector('.dkt'), s = getComputedStyle(t), lh = parseFloat(s.lineHeight) || 16;
        return { id: b.dataset.id, clamp: s.webkitLineClamp, lines: Math.round(t.clientHeight / lh), cut: t.scrollHeight > t.clientHeight + 1, title: b.title, full: t.textContent }; })""")
    assert {r["id"] for r in rows} >= {"P-90", "P-91", "P-92"}
    for r in rows:
        assert r["clamp"] == "2" and r["lines"] <= 2, r
        assert r["title"] == r["full"], r                                   # the whole title is one hover away
    assert [r for r in rows if r["id"] == "P-90"][0]["cut"] and [r for r in rows if r["id"] == "P-91"][0]["cut"]
    go_to(page, "P-90")
    expect(page.locator("#list article h2")).to_contain_text(TITLE)           # and in the card header (the whole text is in the page)
    if width == 1440:
        assert cl(page, "#list article h2")[0]["clamped"] is False


def test_the_card_header_title_is_three_lines_on_a_phone_and_expands(load):
    page = load(viewport={"width": 390, "height": 900}, mutate=long_p)
    go_to(page, "P-91")
    m = cl(page, "#list article h2")[0]
    assert m["clamp"] == "3" and m["lines"] <= 3 and m["clamped"] and m["more"], m
    more_in(page.locator("#list article")).first.click()
    m = cl(page, "#list article h2")[0]
    assert m["open"] and not m["clamped"] and m["lines"] > 3, m
    page.set_viewport_size({"width": 1440, "height": 900})
    page.wait_for_timeout(400)
    m = cl(page, "#list article h2")[0]
    assert not m["clamped"], "on a wide screen the title is not clamped at all"


# ---- Worth a look and the Inbox --------------------------------------------------------------------

def test_worth_a_look_clamps_its_text_and_title_the_same_way(load):
    page = load(viewport={"width": 390, "height": 900}, mutate=long_f)
    page.get_by_role("button", name=re.compile("^Worth a look")).click()
    page.wait_for_timeout(300)
    assert page.locator("#list article .id").first.inner_text() == "F-90"
    ms = cl(page, "#list .cl")
    assert len(ms) >= 3, ms                                                     # title, What it is, Why for you
    for m in ms:
        assert m["lines"] <= 3 and (m["clamp"] in ("2", "3")), m
        assert m["clamped"] and m["more"], m
    row = page.evaluate("(() => { const b = document.querySelector('#dkRail .dkrow[data-id=F-90]'); const t = b.querySelector('.dkt'); return [getComputedStyle(t).webkitLineClamp, b.title === t.textContent]; })()")
    assert row == ["2", True], row
    para = page.locator("#list article p", has=page.locator(".lbl", has_text="What it is"))
    more_in(para).click()
    assert not [m for m in cl(page, "#list article p .cl") if m["open"] and m["clamped"]]
    assert any(m["open"] for m in cl(page, "#list article p .cl"))


def test_the_inbox_clamps_its_reason_strip_and_its_card_text(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=long_p)
    page.get_by_role("button", name=re.compile("^Inbox")).click()
    page.wait_for_timeout(300)
    assert page.locator("#ibRegion article .id").first.inner_text() == "P-90"
    reason = cl(page, "#ibRegion .ibreason .cl")[0]
    assert reason["clamp"] == "2" and reason["lines"] <= 2 and reason["clamped"] and reason["more"], reason
    paras = cl(page, "#ibRegion article p .cl")
    assert len(paras) >= 4 and all(p["lines"] <= 2 and p["clamped"] and p["more"] for p in paras), paras
    for m in paras + [reason]:
        assert m["clamp"] == "2"
    page.locator("#ibRegion .ibreason + * , #ibRegion .ibreason button.more").first.click()
    assert cl(page, "#ibRegion .ibreason .cl")[0]["open"]


def test_every_clamped_thing_on_every_tab_has_a_working_more_button(load):
    """The rule behind all of it: nothing is cut without a way to read it."""
    page = load(viewport={"width": 390, "height": 900}, mutate=long_all)
    for tab in ["Build ideas", "Worth a look", "Inbox"]:
        page.get_by_role("button", name=re.compile("^" + tab)).click()
        page.wait_for_timeout(300)
        for pid in (["P-90", "P-91"] if tab != "Worth a look" else ["F-90"]):
            sel = "#dkRail .dkrow[data-id='%s']" % pid if tab != "Inbox" else "#ibRail .dkrow[data-id='%s']" % pid
            page.locator(sel).click()
            page.wait_for_timeout(250)
            cut = [m for m in cl(page) if m["clamped"]]
            assert cut, (tab, pid)
            assert all(m["more"] for m in cut), (tab, pid, [m for m in cut if not m["more"]])


# ---- layout and colour -------------------------------------------------------------------------------

@pytest.mark.parametrize("width", [390, 760, 1440])
def test_no_sideways_scroll_with_long_text_collapsed_and_expanded(load, width):
    page = load(viewport={"width": width, "height": 900}, mutate=long_all)
    for tab in ["Build ideas", "Worth a look", "Inbox"]:
        page.get_by_role("button", name=re.compile("^" + tab)).click()
        page.wait_for_timeout(300)
        sw = hscroll(page)
        assert sw[0] <= sw[1], (tab, width, "collapsed", sw)
        for b in page.locator("button.more:visible").all():
            b.click()
        sw = hscroll(page)
        assert sw[0] <= sw[1], (tab, width, "expanded", sw)


@pytest.mark.parametrize("mode", ["dark", "light"])
def test_contrast_stays_at_4_5_with_long_text_collapsed_and_expanded(load, mode):
    page = load(viewport={"width": 1440, "height": 900}, mutate=long_all)
    theme(page, mode)
    rows = page.evaluate(CONTRAST_JS)
    assert [r for r in rows if r[2] < 4.5] == [], [r for r in rows if r[2] < 4.5]
    for b in page.locator("button.more:visible").all():
        b.click()
    rows = page.evaluate(CONTRAST_JS)
    assert [r for r in rows if r[2] < 4.5] == [], [r for r in rows if r[2] < 4.5]
    assert any(r[1] in ("More", "Less") for r in rows), "the More buttons were measured"


def test_no_new_animation_for_the_clamp(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=long_p)
    more_in(tile(page, "Overlap")).click()
    assert page.evaluate("document.getAnimations().filter(a => a.animationName).length") == 0     # no keyframe animation; the button's own 150ms colour ease on hover is the page's usual one
    page.emulate_media(reduced_motion="reduce")
    more_in(tile(page, "Cost")).click()
    assert page.evaluate("document.getAnimations().length") == 0
    assert writes(page) == []


# ---- "What it does" and the rule that no default block runs past three lines -------------------------

@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("how", ["click", "enter", "space"])
def test_what_it_does_is_two_lines_with_more_on_a_build_card(load, width, how):
    page = load(viewport={"width": width, "height": 900}, mutate=long_p)
    para = page.locator("#list article p", has=page.locator(".lbl", has_text="What it does"))
    m = cl(page, "#list article p .cl")[0]
    assert m["clamp"] == "2" and m["lines"] <= 2 and m["clamped"] and m["more"], m
    how_to_press(page, more_in(para), how)
    m = cl(page, "#list article p .cl")[0]
    assert m["open"] and not m["clamped"] and m["lines"] > 2 and m["moreText"] == "Less", m


BLOCKS = """() => { const out = []; const a = document.querySelector('#list article, #ibRegion article'); if (!a) return out;
  a.querySelectorAll('p, .dktx, h2').forEach((e) => { if (!e.getClientRects().length || e.closest('details:not([open])') || e.querySelector('.cl') || e.classList.contains('cl')) return;
    const lbl = e.querySelector(':scope > .lbl'), s = getComputedStyle(e), lh = parseFloat(s.lineHeight) || parseFloat(s.fontSize) * 1.5, h = e.getBoundingClientRect().height - (lbl ? lbl.getBoundingClientRect().height : 0);
    out.push([(lbl ? lbl.textContent : e.className || e.tagName).slice(0, 24), Math.round(h / lh)]); });
  return out; }"""


@pytest.mark.parametrize("width", [1440, 390])
def test_no_visible_block_of_text_runs_past_three_lines_unless_it_is_clamped(load, width):
    page = load(viewport={"width": width, "height": 900}, mutate=long_all)
    seen = 0
    for tab, rail in [("Build ideas", "#dkRail"), ("Worth a look", "#dkRail"), ("Inbox", "#ibRail")]:
        page.get_by_role("button", name=re.compile("^" + tab)).click()
        page.wait_for_timeout(300)
        ids = page.evaluate("(r) => [...document.querySelectorAll(r + ' .dkrow')].map(b => b.dataset.id)", rail)
        for pid in ids:
            page.locator("%s .dkrow[data-id='%s']" % (rail, pid)).click()
            page.wait_for_timeout(200)
            for label, lines in page.evaluate(BLOCKS):
                seen += 1
                assert lines <= 3, (tab, pid, width, label, lines)
    assert seen > 20
