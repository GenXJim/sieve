"""The triage deck on the Build ideas tab, driven only with real key presses and mouse clicks.
Fixture: 8 proposals (P-01..P-08), P-03 already Implement (queued), P-07 already Don't, so 6 are
undecided and the queue order is P-01, P-02, P-04, P-05, P-06, P-08."""
import json
import re

import pytest
from playwright.sync_api import expect

from conftest import FIX, writes

UNDECIDED = ["P-01", "P-02", "P-04", "P-05", "P-06", "P-08"]


def j(name):
    return json.loads((FIX / name).read_text())


def current_id(page):
    return page.locator("#list article.card .id").first.inner_text()


def rail_ids(page):
    return page.locator("#dkRail .dkrow").evaluate_all("els => els.map(e => e.dataset.id)")


def picks_writes(page):
    return writes(page, "picks")


def decide_all(page):
    for key in ["a", "a", "l", "x", "x", "x"]:
        page.keyboard.press(key)
    page.wait_for_function("window.__writes.filter(w => w.path === 'picks').length >= 6")


def distinct_sources():
    urls = set()
    for p in j("proposals.json"):
        for s in p.get("sources", []):
            urls.add(s.get("url") or (s.get("newsletter", "") + s.get("item", "")))
    for f in j("finds.json"):
        s = f.get("source") or {}
        urls.add(s.get("url") or (s.get("newsletter", "") + s.get("item", "")))
    return len(urls)


# ---- funnel header -------------------------------------------------------------------------

def test_funnel_line_and_decided_count_come_from_the_fixture(load):
    page = load()
    nprop, nfind, ndec = len(j("proposals.json")), len(j("finds.json")), len(j("picks.json"))
    nread = distinct_sources()
    line = page.locator("#dkLine").inner_text()
    assert re.sub(r"\s+", " ", line) == "%d tools worth a look · %d ideas for you" % (nfind, nprop), line
    expect(page.locator("#dkDone")).to_have_text("%d of %d decided" % (ndec, nprop))
    # the Worth a look tab chip and the line agree
    expect(page.get_by_role("button", name="Worth a look (%d)" % nfind)).to_be_visible()
    assert page.errors == []


def test_funnel_numbers_follow_the_data_not_the_fixture(load):
    def shrink(seed):
        for k in ["F-04", "F-05", "F-06"]:
            del seed["finds"][k]
        for k in ["P-05", "P-06", "P-08"]:
            del seed["proposals"][k]
        seed["picks"]["P-01"] = {"choice": "later", "at": "2026-11-01T00:00:00.000Z"}
    page = load(mutate=shrink)
    urls = set()
    for p in j("proposals.json"):
        if p["id"] in ("P-05", "P-06", "P-08"):
            continue
        urls.update(s["url"] for s in p["sources"])
    urls.update(f["source"]["url"] for f in j("finds.json") if f["id"] not in ("F-04", "F-05", "F-06"))
    line = re.sub(r"\s+", " ", page.locator("#dkLine").inner_text())
    assert line == "3 tools worth a look · 5 ideas for you", line
    expect(page.locator("#dkDone")).to_have_text("3 of 5 decided")


def test_funnel_svg_has_one_gold_dot_and_a_chrome_funnel(load):
    page = load()
    gold = page.locator("#dkFun svg circle[fill='#EFD36D']")
    expect(gold).to_have_count(1)
    assert page.locator("#dkFun svg path[stroke='#C6CBD1']").count() == 1
    assert page.locator("#dkFun svg circle[fill='#C6CBD1']").count() >= 4
    assert page.locator("#dkFun svg").get_attribute("aria-hidden") == "true"


def test_funnel_is_on_every_tab_and_the_rail_on_the_deck_tabs(load):
    """Was: funnel and rail only on Build ideas. The funnel header is now carried across all four tabs; Worth a look has its own rail."""
    page = load()
    expect(page.locator("#dkFun")).to_be_visible()
    page.get_by_role("button", name=re.compile("^Worth a look")).click()
    expect(page.locator("#dkFun")).to_be_visible()
    expect(page.locator("#dkRail")).to_be_visible()
    expect(page.locator("#dkRail .dkrow")).to_have_count(5)
    expect(page.locator("#list article.card")).to_have_count(1)
    page.get_by_role("button", name="Settings").click()
    expect(page.locator("#deck")).to_be_hidden()
    expect(page.locator("#dkFun")).to_be_visible()
    page.get_by_role("button", name="Build ideas").click()
    expect(page.locator("#dkFun")).to_be_visible()
    assert current_id(page) == "P-01"


# ---- the deck ------------------------------------------------------------------------------

def show_all(page):
    """The page opens on To decide; ask for everything on the board with a real click."""
    page.get_by_role("button", name="All", exact=True).click()


def test_rail_has_one_row_per_proposal_and_the_first_undecided_is_current(load):
    page = load()
    assert rail_ids(page) == ["P-01", "P-02", "P-04", "P-05", "P-06", "P-08"]   # To decide: the two decided ones are not listed
    show_all(page)
    assert rail_ids(page) == ["P-%02d" % n for n in range(1, 9)]
    cur = page.locator("#dkRail .dkrow[aria-current='true']")
    expect(cur).to_have_count(1)
    assert cur.get_attribute("data-id") == "P-01"
    assert current_id(page) == "P-01"
    # decided rows are muted and say what was decided
    assert page.locator("#dkRail .dkrow[data-id='P-03']").get_attribute("data-state") == "decided"
    expect(page.locator("#dkRail .dkrow[data-id='P-03']")).to_contain_text("Implement")
    expect(page.locator("#dkRail .dkrow[data-id='P-07']")).to_contain_text("Don't")
    assert page.locator("#dkRail .dkrow[data-id='P-01']").get_attribute("data-state") == "open"


def test_card_shows_chips_verdict_tiles_fold_and_key_hints(load):
    page = load()
    p = j("proposals.json")[0]
    main = page.locator("#list article.card")
    expect(main.locator("h2")).to_have_text(p["title"])
    expect(main.locator(".top")).to_contain_text("Effort S")
    expect(main.locator(".verdict")).to_contain_text("Recommended: implement")
    expect(main.locator(".verdict")).to_contain_text(p["why"])
    tiles = main.locator(".dktile")
    expect(tiles).to_have_count(3)
    assert tiles.locator(".dklbl").all_text_contents() == ["Cost", "Overlap", "Proof"]
    expect(tiles.nth(0)).to_contain_text(p["costs_limits"])
    expect(tiles.nth(1)).to_contain_text(p["overlap"]["status"])
    expect(tiles.nth(2)).to_contain_text(p["acceptance_check"])
    # the fold keeps the rest, and Discuss is still on the card
    fold = main.locator("details.dkfold")
    expect(fold).to_have_count(1)
    fold.locator("summary").first.click()
    expect(fold).to_contain_text(p["improves"])
    expect(main.locator("summary", has_text="Discuss this idea")).to_be_visible()
    # buttons carry visible key hints
    acts = main.locator(".dkactions")
    assert acts.locator("kbd").all_inner_texts() == ["A", "L", "X", "Z"]
    expect(acts.get_by_role("button", name="Implement", exact=True)).to_be_visible()
    expect(acts.get_by_role("button", name="Later", exact=True)).to_be_visible()
    expect(acts.get_by_role("button", name="Don't implement", exact=True)).to_be_visible()
    expect(acts.get_by_role("button", name="Undo", exact=True)).to_be_disabled()


# ---- keys ----------------------------------------------------------------------------------

@pytest.mark.parametrize("key,choice", [("a", "implement"), ("l", "later"), ("x", "dont")])
def test_key_decides_writes_and_advances(load, key, choice):
    page = load()
    page.keyboard.press(key)
    page.wait_for_function("window.__writes.length >= 1")
    w = picks_writes(page)[-1]
    assert (w["op"], w["id"], w["data"]["choice"]) == ("set", "P-01", choice)
    assert set(w["data"]) == {"choice", "at"}
    assert current_id(page) == "P-02"
    assert page.locator("#dkRail .dkrow[data-id='P-01']").count() == 0     # decided: it leaves To decide at once
    show_all(page)
    assert page.locator("#dkRail .dkrow[data-id='P-01']").get_attribute("data-state") == "decided"
    expect(page.locator("#dkDone")).to_have_text("3 of 8 decided")
    expect(page.locator("#dkLive")).to_have_text(re.compile(r"^Decided .* for P-01\. 5 left\.$"))


def test_advance_skips_decided_ones(load):
    page = load()
    page.keyboard.press("a")   # P-01
    page.keyboard.press("a")   # P-02
    assert current_id(page) == "P-04"   # P-03 was already decided
    page.keyboard.press("l")
    assert current_id(page) == "P-05"


def test_buttons_work_by_mouse(load):
    page = load()
    page.locator("#list").get_by_role("button", name="Later", exact=True).click()
    page.wait_for_function("window.__writes.length >= 1")
    w = picks_writes(page)[-1]
    assert (w["id"], w["data"]["choice"]) == ("P-01", "later")
    assert current_id(page) == "P-02"
    page.locator("#list").get_by_role("button", name="Don't implement", exact=True).click()
    page.wait_for_function("window.__writes.length >= 2")
    assert (picks_writes(page)[-1]["id"], picks_writes(page)[-1]["data"]["choice"]) == ("P-02", "dont")


def test_z_undoes_the_last_decision(load):
    page = load()
    page.keyboard.press("a")
    page.keyboard.press("l")
    assert current_id(page) == "P-04"
    page.keyboard.press("z")
    page.wait_for_function("window.__writes.length >= 3")
    w = picks_writes(page)[-1]
    assert (w["op"], w["id"]) == ("delete", "P-02")
    assert current_id(page) == "P-02"
    expect(page.locator("#dkDone")).to_have_text("3 of 8 decided")
    page.keyboard.press("z")
    page.wait_for_function("window.__writes.length >= 4")
    assert (picks_writes(page)[-1]["op"], picks_writes(page)[-1]["id"]) == ("delete", "P-01")
    assert current_id(page) == "P-01"
    expect(page.locator("#dkDone")).to_have_text("2 of 8 decided")
    # nothing left to undo: no write
    page.keyboard.press("z")
    page.wait_for_timeout(150)
    assert len(picks_writes(page)) == 4


def test_undo_button_by_mouse(load):
    page = load()
    undo = page.locator("#list").get_by_role("button", name="Undo", exact=True)
    expect(undo).to_be_disabled()
    page.keyboard.press("x")
    expect(undo).to_be_enabled()   # the card moved on; this is the next card's button
    undo.click()
    page.wait_for_function("window.__writes.length >= 2")
    assert (picks_writes(page)[-1]["op"], picks_writes(page)[-1]["id"]) == ("delete", "P-01")
    assert current_id(page) == "P-01"


def test_j_k_and_arrows_move_without_writing(load):
    page = load()
    show_all(page)
    page.keyboard.press("j")
    assert current_id(page) == "P-02"
    page.keyboard.press("ArrowDown")
    assert current_id(page) == "P-03"      # decided ones can be looked at
    expect(page.locator("#list article.card")).to_contain_text("Your decision")
    page.keyboard.press("ArrowRight")
    assert current_id(page) == "P-04"
    page.keyboard.press("k")
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowLeft")
    assert current_id(page) == "P-01"
    page.keyboard.press("k")
    assert current_id(page) == "P-01"      # stops at the first
    assert writes(page) == []


def test_decision_keys_do_nothing_on_a_card_already_decided(load):
    page = load()
    show_all(page)
    page.keyboard.press("j"); page.keyboard.press("j")   # P-03, already Implement
    page.keyboard.press("x")
    page.wait_for_timeout(150)
    assert writes(page) == []
    assert current_id(page) == "P-03"


def test_clicking_a_rail_row_opens_that_idea(load):
    page = load()
    page.locator("#dkRail .dkrow[data-id='P-06']").click()
    assert current_id(page) == "P-06"
    assert page.locator("#dkRail .dkrow[aria-current='true']").get_attribute("data-id") == "P-06"
    page.keyboard.press("a")
    page.wait_for_function("window.__writes.length >= 1")
    assert picks_writes(page)[-1]["id"] == "P-06"
    assert current_id(page) == "P-08"      # next undecided after P-06


def test_keys_are_inert_while_typing_in_the_discuss_box(load):
    page = load()
    page.locator("#list summary", has_text="Discuss this idea").click()
    page.locator("#q-P-01").click()
    page.keyboard.type("a l x z j k")
    assert page.locator("#q-P-01").input_value() == "a l x z j k"
    page.wait_for_timeout(150)
    assert writes(page) == []
    assert current_id(page) == "P-01"
    # and an ordinary text input elsewhere on the page behaves the same
    page.evaluate("var i = document.createElement('input'); i.id='probe'; document.body.appendChild(i)")
    page.locator("#probe").click()
    page.keyboard.type("axl")
    page.wait_for_timeout(100)
    assert writes(page) == []


def test_keys_are_inert_with_ctrl_meta_or_alt_held(load):
    page = load()
    for combo in ["Control+a", "Meta+x", "Alt+l", "Control+z", "Meta+j"]:
        page.keyboard.press(combo)
    page.wait_for_timeout(150)
    assert writes(page) == []
    assert current_id(page) == "P-01"


def test_deck_keys_do_nothing_on_the_settings_tab(load):
    """Was parametrized over Worth a look, Inbox and Settings. Worth a look and Inbox now have their own A/L/X/Z/J/K (tests/test_fluid.py); Settings has no decisions."""
    page = load()
    page.get_by_role("button", name="Settings").click()
    before = len(writes(page))
    page.keyboard.press("a"); page.keyboard.press("x"); page.keyboard.press("z"); page.keyboard.press("j")
    page.wait_for_timeout(150)
    assert len(writes(page)) == before


def test_keys_do_nothing_in_a_read_only_view(load):
    page = load(can_write=False)
    page.keyboard.press("a")
    page.wait_for_timeout(150)
    assert writes(page) == []
    expect(page.locator("#list").get_by_role("button", name="Implement", exact=True)).to_be_disabled()


# ---- end state -----------------------------------------------------------------------------

def test_all_decided_screen_shows_counts_and_execute_decision(load):
    page = load()
    decide_all(page)
    end = page.locator("#dkEnd")
    expect(end).to_be_visible()
    expect(end).to_contain_text("All decided")
    # implement: P-03 (fixture) + P-01 + P-02; later: P-04; don't: P-07 (fixture) + P-05, P-06, P-08
    counts = {k: end.locator("[data-k='%s'] b" % k).inner_text() for k in ["implement", "later", "dont"]}
    assert counts == {"implement": "3", "later": "1", "dont": "4"}
    expect(page.locator("#dkDone")).to_have_text("8 of 8 decided")
    expect(page.locator("#list article.card")).to_have_count(0)
    expect(page.locator("#empty")).to_be_hidden()
    # exactly one Execute Decision button is on screen, and it is the one that queues the builds
    btn = page.get_by_role("button", name=re.compile("^Execute Decision"))
    expect(btn).to_have_count(1)
    expect(btn).to_have_text("Execute Decision (2)")
    btn.click()
    page.wait_for_function("window.__writes.filter(w => w.data && w.data.exec === 'requested' && (w.id === 'P-01' || w.id === 'P-02')).length === 2")
    expect(page.locator("#dkEnd")).to_be_visible()


def test_undo_from_the_all_decided_screen_brings_the_last_idea_back(load):
    page = load()
    decide_all(page)
    expect(page.locator("#dkEnd")).to_be_visible()
    page.keyboard.press("z")
    page.wait_for_function("window.__writes.some(w => w.op === 'delete')")
    expect(page.locator("#dkEnd")).to_be_hidden()
    assert current_id(page) == "P-08"
    expect(page.locator("#dkDone")).to_have_text("7 of 8 decided")


def test_rail_row_opens_a_decided_idea_from_the_end_screen_and_change_still_works(load):
    page = load()
    decide_all(page)
    show_all(page)
    page.locator("#dkRail .dkrow[data-id='P-07']").click()
    assert current_id(page) == "P-07"
    page.get_by_role("button", name=re.compile("^Change")).click()
    page.wait_for_function("window.__writes.some(w => w.op === 'delete' && w.id === 'P-07')")
    expect(page.locator("#list").get_by_role("button", name="Later", exact=True)).to_be_visible()
    expect(page.locator("#dkEnd")).to_be_hidden()


# ---- the one moment of motion --------------------------------------------------------------

WATCH = """() => { window.__dropSeen = 0;
  new MutationObserver(() => { if (document.getElementById('dkFun').classList.contains('drop')) window.__dropSeen++; })
    .observe(document.getElementById('dkFun'), { attributes: true, attributeFilter: ['class'] }); }"""


def test_page_is_still_when_nothing_has_been_decided(load):
    page = load()
    assert page.evaluate("document.getAnimations().length") == 0


def test_deciding_drops_the_gold_dot_and_ticks_the_counter(load):
    page = load()
    page.evaluate(WATCH)
    page.keyboard.press("a")
    page.wait_for_function("window.__dropSeen > 0")
    names = page.evaluate("""() => [getComputedStyle(document.querySelector('#dkFun .dkdot')).animationName,
                                    getComputedStyle(document.querySelector('#dkDone b')).animationName]""")
    anim = page.evaluate("document.getAnimations().map(a => a.animationName).filter(n => n && n.startsWith('dk-')).sort()")   # the card's own short fade and colour eases are not the signature moment
    assert anim == ["dk-drop", "dk-tick"], (names, anim)
    # a second decision plays it again
    page.wait_for_function("!document.getElementById('dkFun').classList.contains('drop')", timeout=3000)
    page.evaluate(WATCH)
    page.keyboard.press("l")
    page.wait_for_function("window.__dropSeen > 0")


def test_no_dot_animation_class_under_reduced_motion(load):
    page = load()
    page.emulate_media(reduced_motion="reduce")
    page.evaluate(WATCH)
    page.keyboard.press("a")
    page.wait_for_function("window.__writes.length >= 1")
    page.wait_for_timeout(200)
    assert page.evaluate("window.__dropSeen") == 0
    assert not page.evaluate("document.getElementById('dkFun').classList.contains('drop')")
    assert page.evaluate("document.getAnimations().length") == 0
    # the stylesheet is gated too: forcing the class by hand still animates nothing
    page.evaluate("document.getElementById('dkFun').classList.add('drop')")
    names = page.evaluate("""() => [getComputedStyle(document.querySelector('#dkFun .dkdot')).animationName,
                                    getComputedStyle(document.querySelector('#dkDone b')).animationName]""")
    assert names == ["none", "none"], names


# ---- layout --------------------------------------------------------------------------------

def box(page, sel):
    return page.evaluate("(s) => { const r = document.querySelector(s).getBoundingClientRect(); return {l: r.left, r: r.right, t: r.top, b: r.bottom}; }", sel)


def test_wide_layout_has_the_rail_beside_the_card(load):
    page = load(viewport={"width": 1440, "height": 900})
    rail, card = box(page, "#dkRail"), box(page, "#list article.card")
    assert rail["r"] <= card["l"], (rail, card)
    assert abs(rail["t"] - card["t"]) < 40, (rail, card)
    assert page.evaluate("getComputedStyle(document.querySelector('#dkRail ol')).flexDirection") == "column"


def test_phone_width_turns_the_rail_into_a_strip_above_the_card_with_no_sideways_scroll(load):
    page = load(viewport={"width": 390, "height": 844})
    rail, card = box(page, "#dkRail"), box(page, "#list article.card")
    assert rail["b"] <= card["t"], (rail, card)
    assert page.evaluate("getComputedStyle(document.querySelector('#dkRail ol')).flexDirection") == "row"
    assert page.evaluate("document.querySelector('#dkRail ol').scrollWidth") > 390   # it scrolls inside itself
    sw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert sw[0] <= sw[1], sw
    page.keyboard.press("j")
    decide_all(page)
    sw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert sw[0] <= sw[1], sw


def test_the_760_breakpoint(load):
    page = load(viewport={"width": 759, "height": 800})
    assert page.evaluate("getComputedStyle(document.querySelector('#dkRail ol')).flexDirection") == "row"
    page.set_viewport_size({"width": 761, "height": 800})
    assert page.evaluate("getComputedStyle(document.querySelector('#dkRail ol')).flexDirection") == "column"


def test_brand_tokens_hold_on_the_deck(load):
    page = load(scheme="dark", viewport={"width": 1440, "height": 900})
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(8, 8, 10)"
    cur = page.locator("#dkRail .dkrow[aria-current='true']")
    assert page.evaluate("(e) => getComputedStyle(e).borderTopColor", cur.element_handle()) == "rgb(201, 162, 39)"
    assert "Barlow Condensed" in page.evaluate("getComputedStyle(document.querySelector('#list h2')).fontFamily")
