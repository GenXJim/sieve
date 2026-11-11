"""'Build our own' on Worth a look cards and in the Inbox, driven only with real clicks and key presses."""
import json
import re

import pytest
from playwright.sync_api import expect

from conftest import FIX, writes

OWN = json.loads((FIX / "own_picks.json").read_text())
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


def use_own(seed):
    seed["findpicks"] = json.loads(json.dumps(OWN))


def to_finds(page):
    page.get_by_role("button", name=re.compile(r"^Worth a look")).click()


def fcard(page, fid):
    """Worth a look is a deck now: one large card beside a rail. Open the tool from the rail (as a person would), then return its card."""
    row = page.locator("#dkRail .dkrow[data-id='%s']" % fid)
    if row.count() and row.get_attribute("aria-current") != "true":
        row.click()
    return page.locator("#list article.card").filter(has=page.locator(".id", has_text=fid))


def fchip(page, name):
    return page.locator(".chip", has_text=name).first


def finds_page(load, **kw):
    page = load(mutate=kw.pop("mutate", None), **kw)
    to_finds(page)
    return page


def ids(page):
    """The tools in view, in order: the rail rows (the deck shows one of them as the large card)."""
    return page.locator("#dkRail .dkrow").evaluate_all("els => els.map(e => e.dataset.id)")


def all_proposals_decided(seed):
    for pid in seed["proposals"]:
        seed["picks"].setdefault(pid, {"choice": "dont", "at": "2026-11-01T00:00:00.000Z"})


def open_inbox(page):
    page.get_by_role("button", name=re.compile(r"^Inbox \(")).click()
    expect(page.locator("#ibRegion")).to_be_visible()


# ---- the click -------------------------------------------------------------

def test_button_sits_beside_the_other_three_with_a_neutral_token(load):
    page = finds_page(load)
    row = fcard(page, "F-01").locator(".picks")
    names = row.locator("button").all_text_contents()
    assert names == ["Try it", "Skip", "Later", "Build our own"]
    own = row.get_by_role("button", name="Build our own")
    assert own.get_attribute("data-v") == "own"
    bg = lambda loc: loc.evaluate("e => getComputedStyle(e).borderTopColor")
    assert bg(own) != bg(row.get_by_role("button", name="Try it"))
    assert page.errors == []


def test_click_writes_exactly_one_findpick_with_the_right_fields(load):
    page = finds_page(load)
    fcard(page, "F-01").get_by_role("button", name="Build our own").click()
    page.wait_for_function("window.__writes.length >= 1")
    page.wait_for_timeout(300)
    ws = writes(page)
    assert len(ws) == 1, ws
    w = ws[0]
    assert (w["op"], w["path"], w["id"]) == ("set", "findpicks", "F-01")
    d = w["data"]
    assert sorted(d) == ["at", "choice", "exec", "exec_at"], d
    assert d["choice"] == "own" and d["exec"] == "requested"
    assert ISO.match(d["at"]) and ISO.match(d["exec_at"])
    card = fcard(page, "F-01")
    expect(card).to_contain_text("Build our own")
    expect(card).to_contain_text("Queued. A Claude session writes a spec from public information first, then builds our own version.")


# ---- decided row ------------------------------------------------------------

def test_decided_row_label_and_queued_text(load):
    page = finds_page(load, mutate=use_own)
    c = fcard(page, "F-01")
    expect(c.locator(".dv")).to_have_text("Build our own")
    expect(c.locator(".hint")).to_have_text("Queued. A Claude session writes a spec from public information first, then builds our own version.")


@pytest.mark.parametrize("fid,text", [("F-02", "Writing a clean-room spec"), ("F-03", "Building our version"),
                                      ("F-05", "Build failed")])
def test_each_status_renders_its_text(load, fid, text):
    page = finds_page(load, mutate=use_own)
    expect(fcard(page, fid).locator(".picks.decided")).to_contain_text(text)
    expect(fcard(page, fid).locator(".picks.decided")).not_to_contain_text("Queued.")


def test_built_status_renders_under_decided(load):
    page = finds_page(load, mutate=use_own)
    fchip(page, "Decided (1)").click()
    expect(fcard(page, "F-04").locator(".picks.decided")).to_contain_text("Built")
    expect(fcard(page, "F-04").locator(".picks.decided")).not_to_contain_text("Queued.")


def test_proposal_and_note_render(load):
    page = finds_page(load, mutate=use_own)
    c = fcard(page, "F-03")
    expect(c).to_contain_text("Tracked as P-85 in Build ideas")
    expect(c).to_contain_text("Wiring the cut list into the shot board.")
    expect(fcard(page, "F-05")).to_contain_text("The public docs were too thin to specify.")
    expect(fcard(page, "F-05")).not_to_contain_text("Tracked as")


def test_own_spec_is_inside_a_details(load):
    page = finds_page(load, mutate=use_own)
    fchip(page, "Decided (1)").click()
    d = fcard(page, "F-04").locator("details", has=page.locator("summary", has_text="The spec we are building from"))
    expect(d).to_have_count(1)
    expect(d.locator("p")).to_be_hidden()
    d.locator("summary").click()
    expect(d).to_contain_text("Spec line one: read the cut list.")
    expect(d).to_contain_text("Spec line two: write the board.")
    assert fcard(page, "F-04").locator("details[open]").count() >= 1


def test_spec_text_is_not_parsed_as_html(load):
    def evil(seed):
        use_own(seed)
        seed["findpicks"]["F-02"]["own_spec"] = "<img src=x onerror=window.__pwned=1>"
        seed["findpicks"]["F-02"]["own_note"] = "<b>bold</b>"
    page = finds_page(load, mutate=evil)
    fcard(page, "F-02").locator("summary", has_text="The spec we are building from").click()
    expect(fcard(page, "F-02")).to_contain_text("<img src=x onerror=window.__pwned=1>")
    assert page.evaluate("window.__pwned") is None
    assert fcard(page, "F-02").locator(".picks b").count() == 0


@pytest.mark.parametrize("fid,enabled", [("F-01", True), ("F-02", True), ("F-05", True), ("F-03", False)])
def test_change_enabled_until_building_or_built(load, fid, enabled):
    page = finds_page(load, mutate=use_own)
    ch = fcard(page, fid).get_by_role("button", name="Change")
    if enabled:
        expect(ch).to_be_enabled()
    else:
        expect(ch).to_be_disabled()


def test_change_is_disabled_when_built(load):
    page = finds_page(load, mutate=use_own)
    fchip(page, "Decided (1)").click()
    expect(fcard(page, "F-04").get_by_role("button", name="Change")).to_be_disabled()


def test_change_deletes_the_pick_while_queued(load):
    page = finds_page(load, mutate=use_own)
    fcard(page, "F-01").get_by_role("button", name="Change").click()
    page.wait_for_function("window.__writes.some(w => w.op === 'delete')")
    w = writes(page)[-1]
    assert (w["path"], w["id"], w["op"]) == ("findpicks", "F-01", "delete")
    expect(fcard(page, "F-01").get_by_role("button", name="Build our own")).to_be_visible()


# ---- list, chips, tally -----------------------------------------------------

def test_built_leaves_the_main_list_and_counts_under_decided(load):
    page = finds_page(load, mutate=use_own)
    assert ids(page) == ["F-01", "F-02", "F-03", "F-05", "F-06"]
    expect(fchip(page, "Decided (1)")).to_be_visible()
    fchip(page, "Decided (1)").click()
    assert ids(page) == ["F-04"]


def test_queued_and_building_stay_in_the_main_list(load):
    page = finds_page(load, mutate=use_own)
    for fid in ["F-01", "F-02", "F-03", "F-05"]:
        assert fid in ids(page)


def test_building_our_own_chip_counts_unbuilt_picks_and_filters(load):
    page = finds_page(load, mutate=use_own)
    chip = fchip(page, "Building our own (4)")
    expect(chip).to_be_visible()
    chip.click()
    assert ids(page) == ["F-01", "F-02", "F-03", "F-05"]
    expect(chip).to_have_attribute("aria-pressed", "true")


def test_chip_count_drops_when_a_pick_becomes_built(load):
    page = finds_page(load, mutate=use_own)
    fcard(page, "F-06").get_by_role("button", name="Build our own").click()
    expect(fchip(page, "Building our own (5)")).to_be_visible()


def test_chip_absent_when_no_own_picks(load):
    page = finds_page(load)
    expect(page.locator(".chip", has_text="Building our own")).to_have_count(0)


def test_tally_does_not_call_an_own_pick_undecided(load):
    page = finds_page(load, mutate=use_own)
    expect(page.locator("#tally")).to_contain_text("1 undecided")
    expect(page.locator("#tally")).to_contain_text("5 build our own")


# ---- Execute Decision ignores own picks -------------------------------------

def test_exec_button_ignores_own_picks(load):
    page = finds_page(load, mutate=use_own)
    expect(page.locator("#execAll")).to_have_text("Execute Decision")
    expect(page.locator("#execAll")).to_be_disabled()
    expect(page.locator("#execMsg")).not_to_contain_text("being reviewed")


def test_exec_only_queues_try_picks_not_own(load):
    def mixed(seed):
        use_own(seed)
        seed["findpicks"]["F-06"] = {"choice": "try", "at": "2026-11-02T09:05:00.000Z"}
    page = finds_page(load, mutate=mixed)
    btn = page.get_by_role("button", name="Execute Decision (1)")
    expect(btn).to_be_enabled()
    btn.click()
    page.wait_for_function("window.__writes.length >= 1")
    page.wait_for_timeout(300)
    ws = writes(page)
    assert [(w["id"], w["data"]["choice"]) for w in ws] == [("F-06", "try")]


# ---- Inbox -------------------------------------------------------------------

def test_inbox_tool_has_button_with_B_hint_and_build_idea_does_not(load):
    page = load()
    open_inbox(page)
    expect(page.locator("#ibRegion .id").first).to_have_text("P-01")
    expect(page.locator("#ibRegion").get_by_role("button", name=re.compile("Build our own"))).to_have_count(0)
    page2 = load(mutate=all_proposals_decided)
    open_inbox(page2)
    b = page2.locator("#ibRegion").get_by_role("button", name=re.compile("^Build our own"))
    expect(b).to_have_count(1)
    expect(b.locator("kbd")).to_have_text("B")
    assert b.get_attribute("aria-keyshortcuts") == "B"
    assert b.get_attribute("data-v") == "own"


def test_inbox_legend_lists_B(load):
    page = load()
    open_inbox(page)
    page.keyboard.press("?")
    expect(page.locator("#ibLegend")).to_contain_text("Build our own")
    expect(page.locator("#ibLegend kbd", has_text=re.compile("^B$"))).to_have_count(1)


def test_inbox_key_b_on_a_tool_writes_announces_and_advances(load):
    page = load(mutate=all_proposals_decided)
    open_inbox(page)
    assert page.locator("#ibRegion .id").first.inner_text() == "F-01"
    page.keyboard.press("b")
    page.wait_for_function("window.__writes.length >= 1")
    page.wait_for_timeout(200)
    ws = writes(page)
    assert len(ws) == 1
    w = ws[0]
    assert (w["path"], w["id"], w["op"]) == ("findpicks", "F-01", "set")
    d = w["data"]
    assert sorted(d) == ["at", "choice", "exec", "exec_at"] and d["choice"] == "own" and d["exec"] == "requested"
    expect(page.locator("#ibLive")).to_have_text("Decided Build our own for F-01. 4 left.")
    assert page.locator("#ibRegion .id").first.inner_text() == "F-02"
    expect(page.get_by_role("button", name="Inbox (4)")).to_be_visible()
    assert page.evaluate("document.activeElement.id") == "ibRegion"


def test_inbox_button_click_does_the_same(load):
    page = load(mutate=all_proposals_decided)
    open_inbox(page)
    page.locator("#ibRegion").get_by_role("button", name=re.compile("^Build our own")).click()
    page.wait_for_function("window.__writes.length >= 1")
    assert writes(page)[-1]["data"]["choice"] == "own"


def test_inbox_key_b_is_ignored_on_a_build_idea(load):
    page = load()
    open_inbox(page)
    page.keyboard.press("b")
    page.wait_for_timeout(300)
    assert writes(page) == []
    assert page.locator("#ibRegion .id").first.inner_text() == "P-01"
    expect(page.locator("#ibLive")).to_have_text("")


def test_inbox_key_b_ignored_while_a_summary_has_focus(load):
    page = load(mutate=all_proposals_decided)
    open_inbox(page)
    page.locator("#ibRegion summary", has_text="More details").click()
    page.locator("#ibRegion summary", has_text="Source").click()
    page.keyboard.press("b")
    page.wait_for_timeout(200)
    assert writes(page) == []


def test_inbox_undo_deletes_the_own_pick(load):
    page = load(mutate=all_proposals_decided)
    open_inbox(page)
    page.keyboard.press("b")
    page.keyboard.press("u")
    page.wait_for_function("window.__writes.some(w => w.op === 'delete')")
    w = writes(page)[-1]
    assert (w["path"], w["id"], w["op"]) == ("findpicks", "F-01", "delete")
    assert page.locator("#ibRegion .id").first.inner_text() == "F-01"
    expect(page.locator("#ibLive")).to_have_text("Undid Build our own for F-01. 5 left.")
    expect(page.get_by_role("button", name="Inbox (5)")).to_be_visible()


def test_inbox_own_pick_counts_as_decided(load):
    page = load(mutate=use_own)
    expect(page.get_by_role("button", name="Inbox (7)")).to_be_visible()  # 6 build ideas + F-06
    open_inbox(page)
    assert page.locator("#ibRegion .id").first.inner_text() == "P-01"


# ---- layout ------------------------------------------------------------------

def no_hscroll(page):
    sw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert sw[0] <= sw[1], sw


def test_no_horizontal_scroll_at_375(load):
    def long(seed):
        use_own(seed)
        seed["findpicks"]["F-04"]["own_spec"] = "A" * 300 + " " + "https://example.com/" + "x" * 200
        seed["findpicks"]["F-03"]["own_note"] = "n" * 250
    page = finds_page(load, viewport={"width": 375, "height": 800}, mutate=long)
    no_hscroll(page)
    fchip(page, "Decided (1)").click()
    fcard(page, "F-04").locator("summary", has_text="The spec we are building from").click()
    no_hscroll(page)
    fchip(page, "All").click()
    no_hscroll(page)
    page2 = load(viewport={"width": 375, "height": 800})
    to_finds(page2)
    no_hscroll(page2)
    open_inbox(page2)
    page2.keyboard.press("?")
    for _ in range(6):
        page2.keyboard.press("s")
    no_hscroll(page2)


def lum(rgb):
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = [int(x) for x in re.findall(r"\d+", rgb)[:3]]
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b):
    la, lb = sorted([lum(a), lum(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("scheme", ["dark", "light"])
def test_own_card_is_readable_in_both_schemes(load, scheme):
    page = finds_page(load, scheme=scheme, mutate=use_own)
    c = fcard(page, "F-03")
    surface = c.evaluate("e => getComputedStyle(e).backgroundColor")
    dv = c.locator(".dv")
    assert contrast(dv.evaluate("e => getComputedStyle(e).color"), dv.evaluate("e => getComputedStyle(e).backgroundColor")) >= 4.5
    hint = c.locator(".hint").first
    assert contrast(hint.evaluate("e => getComputedStyle(e).color"), surface) >= 4.5
    if scheme == "dark":
        assert surface == "rgb(15, 15, 18)"
    # the undecided button too
    b = fcard(page, "F-06").get_by_role("button", name="Build our own")
    assert contrast(b.evaluate("e => getComputedStyle(e).color"), b.evaluate("e => getComputedStyle(e).backgroundColor")) >= 4.5
    assert b.evaluate("e => parseFloat(getComputedStyle(e).borderTopWidth)") >= 1
    assert b.evaluate("e => e.getBoundingClientRect().height") >= 44


def test_inbox_button_is_readable_in_dark(load):
    page = load(scheme="dark", mutate=all_proposals_decided)
    open_inbox(page)
    b = page.locator("#ibRegion").get_by_role("button", name=re.compile("^Build our own"))
    assert contrast(b.evaluate("e => getComputedStyle(e).color"), b.evaluate("e => getComputedStyle(e).backgroundColor")) >= 4.5
    assert b.evaluate("e => e.getBoundingClientRect().height") >= 44


# ---- re-deciding a skipped pick --------------------------------------------

def test_skipped_card_offers_build_our_own_without_pressing_change(load):
    page = finds_page(load)
    page.locator(".chip", has_text="Skipped").first.click()
    cards = page.locator("#list article.card")
    assert cards.count() >= 1
    card = cards.first
    fid = card.locator(".id").inner_text()
    redo = card.locator(".redecide")
    assert redo.get_by_role("button").all_text_contents() == ["Try it", "Later", "Build our own"]
    redo.get_by_role("button", name="Build our own").click()
    page.wait_for_timeout(300)
    w = [x for x in writes(page, "findpicks") if x["id"] == fid]
    assert w and w[-1]["data"]["choice"] == "own" and w[-1]["data"]["exec"] == "requested"


def test_card_hint_and_undo_for_a_find(load):
    page = finds_page(load)
    card = fcard(page, "F-01")
    card.get_by_role("button", name="Build our own").hover()
    expect(card.locator(".btnhint")).to_contain_text("No install, no spend")
    card.get_by_role("button", name="Build our own").click()
    expect(page.locator("#notice")).to_contain_text("Queued F-01")
    page.locator("#notice").get_by_role("button", name="Undo").click()
    page.wait_for_function("window.__writes.some(w => w.op === 'delete' && w.id === 'F-01')")
