"""Execute clears the board. Once the user presses Execute Decision (or Don't implement the rest), Don't and
Later picks leave the deck at once; Implement picks stay until their build finishes. Cleared items wait in a
collapsed History list at the bottom, where Decide again still works. Nothing is deleted: the page adds
cleared_at to the pick. Driven with real clicks and key presses; the runner is played with window.__remote."""
import json
import re

import pytest
from playwright.sync_api import expect

from conftest import FIX, writes
from test_fluid import TABS, go, hscroll

ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


def rail(page):
    return page.locator("#dkRail .dkrow").evaluate_all("els => els.map(e => e.dataset.id)")


def show_all(page):
    page.get_by_role("button", name="All", exact=True).click()


def remote(page, coll, cid, doc):
    page.evaluate("([c, i, d]) => window.__remote(c, i, d)", [coll, cid, doc])
    page.wait_for_timeout(80)


def hist(page):
    return page.locator("#hist")


def hist_ids(page):
    return page.locator("#hist .hrow").evaluate_all("els => els.map(e => e.dataset.id)")


def open_hist(page):
    page.locator("#hist > summary").click()


def decide_three_and_execute(page):
    """A: P-01 implement, L: P-02 later, X: P-04 dont, then the real Execute Decision button."""
    page.keyboard.press("a"); page.keyboard.press("l"); page.keyboard.press("x")
    page.wait_for_function("window.__writes.length >= 3")
    page.get_by_role("button", name="Execute Decision (1)").click()
    page.wait_for_function("window.__writes.length >= 7")


def clears(page):
    return [w for w in writes(page, "picks") if "cleared_at" in w["data"]]


# ---- Execute Decision ----------------------------------------------------------------------------

def test_execute_clears_dont_and_later_at_once_and_keeps_the_implement_pick(load):
    page = load(viewport={"width": 1440, "height": 900})
    decide_three_and_execute(page)
    show_all(page)
    ids = rail(page)
    assert "P-02" not in ids and "P-04" not in ids and "P-07" not in ids, ids       # later, don't, and the fixture's don't
    assert "P-01" in ids and "P-03" in ids, ids                                     # queued builds stay until they finish
    assert page.locator("#dkRail .dkrow[data-id='P-01']").get_attribute("data-state") == "decided"


def test_execute_adds_cleared_at_by_merge_and_deletes_nothing(load):
    page = load(viewport={"width": 1440, "height": 900})
    decide_three_and_execute(page)
    ws = writes(page, "picks")
    assert not [w for w in ws if w["op"] == "delete"], "nothing is deleted"
    got = {w["id"]: w["data"] for w in clears(page)}
    assert sorted(got) == ["P-02", "P-04", "P-07"], got
    for pid, d in got.items():
        assert ISO.match(d["cleared_at"]), d
    assert got["P-02"]["choice"] == "later" and got["P-04"]["choice"] == "dont" and got["P-07"]["choice"] == "dont"
    assert got["P-07"]["at"] == "2026-11-01T10:01:00.000Z", "the earlier fields are carried over, not dropped"
    p01 = [w for w in ws if w["id"] == "P-01"][-1]["data"]
    assert p01["exec"] == "requested" and "cleared_at" not in p01


def test_implement_leaves_only_when_the_runner_finishes_the_build(load):
    page = load(viewport={"width": 1440, "height": 900})
    decide_three_and_execute(page)
    show_all(page)
    remote(page, "picks", "P-01", {"choice": "implement", "at": "2026-11-11T10:00:00.000Z", "exec": "building", "claimed_by": "runner-x"})
    assert "P-01" in rail(page)                                     # building: still on the board
    remote(page, "picks", "P-01", {"choice": "implement", "at": "2026-11-11T10:00:00.000Z", "exec": "done", "exec_note": "Built in 4 files; tests pass.", "done_at": "2026-11-11T11:00:00.000Z"})
    assert "P-01" not in rail(page)
    assert "P-01" in hist_ids(page)
    open_hist(page)
    row = page.locator("#hist .hrow[data-id='P-01']")
    expect(row).to_contain_text("Auto summary of daily picks")
    expect(row).to_contain_text("Implement")
    expect(row).to_contain_text("Built in 4 files; tests pass.")


@pytest.mark.parametrize("state", ["failed", "partial"])
def test_a_failed_or_partial_build_also_leaves_with_its_note(load, state):
    page = load(viewport={"width": 1440, "height": 900})
    page.keyboard.press("a")
    page.get_by_role("button", name="Execute Decision (1)").click()
    page.wait_for_function("window.__writes.some(w => w.data.exec === 'requested')")
    remote(page, "picks", "P-01", {"choice": "implement", "at": "2026-11-11T10:00:00.000Z", "exec": state, "exec_note": "Acceptance check did not pass."})
    show_all(page)
    assert "P-01" not in rail(page)
    open_hist(page)
    expect(page.locator("#hist .hrow[data-id='P-01']")).to_contain_text("Acceptance check did not pass.")


def test_header_counts_show_what_is_still_to_decide(load):
    page = load(viewport={"width": 1440, "height": 900})
    expect(page.locator("#dkLine")).to_have_text("6 tools worth a look · 8 ideas for you")
    expect(page.locator("#dkDone")).to_have_text("2 of 8 decided")
    decide_three_and_execute(page)
    # on the board: P-01 (building), P-03 (queued), P-05, P-06, P-08 (undecided); P-02, P-04, P-07 are cleared
    expect(page.locator("#dkLine")).to_have_text("6 tools worth a look · 5 ideas for you")
    expect(page.locator("#dkDone")).to_have_text("2 of 5 decided")
    expect(page.get_by_role("button", name=re.compile("^To decide"))).to_have_text("To decide (3)")


def test_when_nothing_is_left_the_calm_all_decided_screen_shows(load):
    page = load(viewport={"width": 1440, "height": 900})
    for key in ["a", "a", "l", "x", "x", "x"]:
        page.keyboard.press(key)
    page.wait_for_function("window.__writes.length >= 6")
    page.get_by_role("button", name="Execute Decision (2)").click()
    page.wait_for_function("window.__writes.some(w => w.id === 'P-02' && w.data.exec === 'requested')")
    for pid in ["P-01", "P-02", "P-03"]:
        remote(page, "picks", pid, {"choice": "implement", "at": "2026-11-11T10:00:00.000Z", "exec": "done", "exec_note": "Built."})
    expect(page.locator("#dkEnd")).to_be_visible()
    expect(page.locator("#dkEnd")).to_contain_text("All decided")
    expect(page.locator("#empty")).to_be_hidden()
    expect(page.locator("#dkDone")).to_have_text("Nothing left to decide")
    assert len(hist_ids(page)) == 8
    expect(hist(page).locator("summary")).to_have_text("History (8)")


def test_dont_implement_the_rest_clears_too(load):
    page = load(viewport={"width": 1440, "height": 900})
    page.keyboard.press("l")                                           # P-01 later
    page.wait_for_function("window.__writes.length >= 1")
    page.get_by_role("button", name=re.compile("^Don't implement the rest")).click()
    page.wait_for_function("window.__writes.filter(w => w.data && w.data.bulk).length === 3")
    ws = writes(page, "picks")
    bulk = {w["id"]: w["data"] for w in ws if w["data"].get("bulk")}
    assert sorted(bulk) == ["P-05", "P-06", "P-08"] and all(ISO.match(d["cleared_at"]) and d["choice"] == "dont" for d in bulk.values()), bulk
    page.wait_for_function("window.__writes.filter(w => w.data && w.data.cleared_at).length >= 5")
    cleared = sorted({w["id"] for w in clears(page)})
    assert cleared == ["P-01", "P-05", "P-06", "P-07", "P-08"], cleared      # the Later and the old Don't go too
    show_all(page)
    assert rail(page) == ["P-02", "P-03", "P-04"], rail(page)               # undecided P-02, P-04 and the queued P-03 remain
    assert not [w for w in ws if w["op"] == "delete"]


def test_a_read_only_view_clears_nothing(load):
    page = load(viewport={"width": 1440, "height": 900}, can_write=False)
    page.keyboard.press("a")
    page.wait_for_timeout(150)
    assert writes(page) == []
    expect(page.locator("#execAll")).to_be_disabled()


# ---- History -------------------------------------------------------------------------------------

def cleared_seed(seed):
    seed["picks"]["P-02"] = {"choice": "later", "at": "2026-11-05T09:00:00.000Z", "cleared_at": "2026-11-09T12:00:00.000Z"}
    seed["picks"]["P-05"] = {"choice": "dont", "at": "2026-11-05T09:01:00.000Z", "cleared_at": "2026-11-09T12:00:00.000Z"}
    seed["picks"]["P-06"] = {"choice": "implement", "at": "2026-11-05T09:02:00.000Z", "exec": "done", "exec_note": "Built; tests pass.", "done_at": "2026-11-10T12:00:00.000Z", "cleared_at": "2026-11-10T12:00:00.000Z"}


def test_history_is_a_collapsed_list_of_cleared_items_with_title_verdict_date_and_note(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=cleared_seed)
    assert hist_ids(page) == ["P-06", "P-02", "P-05"]      # newest first, then by id
    assert page.evaluate("document.querySelector('#hist').open") is False
    expect(hist(page).locator("summary")).to_have_text("History (3)")
    open_hist(page)
    assert page.evaluate("document.querySelector('#hist').open") is True
    r2 = page.locator("#hist .hrow[data-id='P-02']")
    expect(r2).to_contain_text("Paid clip finder")
    expect(r2).to_contain_text("Later")
    expect(r2).to_contain_text("9 Nov 2026")
    r6 = page.locator("#hist .hrow[data-id='P-06']")
    expect(r6).to_contain_text("Chat badge counts")
    expect(r6).to_contain_text("Implement")
    expect(r6).to_contain_text("10 Nov 2026")
    expect(r6).to_contain_text("Built; tests pass.")
    expect(page.locator("#hist .hrow[data-id='P-05']")).to_contain_text("Don't implement")
    assert "P-02" not in rail(page) and "P-05" not in rail(page)
    show_all(page)
    assert not {"P-02", "P-05", "P-06"} & set(rail(page))
    expect(page.locator("#dkLine")).to_have_text("6 tools worth a look · 5 ideas for you")


def test_history_sits_at_the_bottom_and_is_hidden_when_empty(load):
    page = load(viewport={"width": 1440, "height": 900})
    expect(hist(page)).to_be_hidden()
    page = load(viewport={"width": 1440, "height": 900}, mutate=cleared_seed)
    expect(hist(page)).to_be_visible()
    h, d = page.evaluate("[document.querySelector('#hist').getBoundingClientRect().top, document.querySelector('#deck').getBoundingClientRect().bottom]")
    assert h >= d - 1, (h, d)
    for tab in ["inbox", "settings"]:
        go(page, tab)
        expect(hist(page)).to_be_hidden()


def test_decide_again_from_history_deletes_the_pick_and_the_idea_returns(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=cleared_seed)
    expect(page.get_by_role("button", name=re.compile("^To decide"))).to_have_text("To decide (3)")
    open_hist(page)
    page.locator("#hist .hrow[data-id='P-02']").get_by_role("button", name=re.compile("^Decide again")).click()
    page.wait_for_function("window.__writes.some(w => w.op === 'delete')")
    w = writes(page)[-1]
    assert (w["path"], w["id"], w["op"]) == ("picks", "P-02", "delete")
    page.wait_for_function("document.querySelectorAll('#hist .hrow').length === 2")
    assert hist_ids(page) == ["P-06", "P-05"]
    expect(page.get_by_role("button", name=re.compile("^To decide"))).to_have_text("To decide (4)")
    assert "P-02" in rail(page)
    expect(hist(page).locator("summary")).to_have_text("History (2)")


def test_a_finished_build_cannot_be_decided_again(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=cleared_seed)
    open_hist(page)
    # positive control first: the open list is on screen and its other rows do offer the button (a closed fold hides its buttons from the role query, so an absence alone proves nothing)
    expect(page.locator("#hist .hrow[data-id='P-02']").get_by_role("button", name=re.compile("^Decide again"))).to_be_visible()
    expect(page.locator("#hist .hrow[data-id='P-06'] .hnote")).to_be_visible()
    expect(page.locator("#hist .hrow[data-id='P-06']").get_by_role("button")).to_have_count(0)


def test_history_text_is_never_parsed_as_html(load):
    def evil(seed):
        cleared_seed(seed)
        seed["picks"]["P-06"]["exec_note"] = "<img src=x onerror=window.__pwned=1><b>bold</b>"
    page = load(viewport={"width": 1440, "height": 900}, mutate=evil)
    open_hist(page)
    expect(page.locator("#hist .hrow[data-id='P-06']")).to_contain_text("<img src=x onerror=window.__pwned=1>")
    assert page.evaluate("window.__pwned") is None and page.locator("#hist .hrow[data-id='P-06'] b").count() == 1   # only the verdict label


# ---- Worth a look ----------------------------------------------------------------------------------

def test_worth_a_look_execute_clears_skip_and_later_and_keeps_try_until_its_result(load):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, "finds")
    page.keyboard.press("a"); page.keyboard.press("l"); page.keyboard.press("x")     # F-01 try, F-02 later, F-04 skip
    page.wait_for_function("window.__writes.length >= 3")
    page.get_by_role("button", name="Execute Decision (1)").click()
    page.wait_for_function("window.__writes.filter(w => w.data && w.data.cleared_at).length >= 3")
    got = {w["id"]: w["data"] for w in writes(page, "findpicks") if "cleared_at" in w["data"]}
    assert sorted(got) == ["F-02", "F-03", "F-04"], got                              # F-03 was already skipped in the fixture
    assert not [w for w in writes(page) if w["op"] == "delete"]
    show_all(page)
    assert rail(page) == ["F-01", "F-05", "F-06"], rail(page)
    assert hist_ids(page) == ["F-02", "F-03", "F-04"]
    remote(page, "findpicks", "F-01", {"choice": "try", "at": "2026-11-11T10:00:00.000Z", "exec": "requested", "result": "Free, MIT, reads only its own folder. Fits.", "tried_at": "2026-11-11T11:00:00.000Z"})
    assert "F-01" not in rail(page) and "F-01" in hist_ids(page)
    open_hist(page)
    expect(page.locator("#hist .hrow[data-id='F-01']")).to_contain_text("Free, MIT, reads only its own folder. Fits.")
    expect(page.locator("#hist .hrow[data-id='F-01']")).to_contain_text("Try it")
    expect(page.locator("#dkLine")).to_have_text("2 tools worth a look · 8 ideas for you")


def test_worth_a_look_history_decide_again_works(load):
    def seed_(seed):
        seed["findpicks"]["F-03"]["cleared_at"] = "2026-11-09T12:00:00.000Z"
    page = load(viewport={"width": 1440, "height": 900}, mutate=seed_)
    go(page, "finds")
    assert hist_ids(page) == ["F-03"]
    open_hist(page)
    page.locator("#hist .hrow[data-id='F-03']").get_by_role("button", name=re.compile("^Decide again")).click()
    page.wait_for_function("window.__writes.some(w => w.op === 'delete')")
    assert (writes(page)[-1]["path"], writes(page)[-1]["id"]) == ("findpicks", "F-03")
    expect(hist(page)).to_be_hidden()
    assert hist_ids(page) == []


# ---- layout and motion -----------------------------------------------------------------------------

@pytest.mark.parametrize("width", [390, 759, 1440])
def test_history_open_causes_no_sideways_scroll_and_moves_nothing_above_it(load, width):
    def long(seed):
        cleared_seed(seed)
        seed["picks"]["P-06"]["exec_note"] = "n" * 240
    page = load(viewport={"width": width, "height": 900}, mutate=long)
    top = lambda s: page.evaluate("(s) => Math.round(document.querySelector(s).getBoundingClientRect().top + scrollY)", s)
    before = {s: top(s) for s in ["#dkFun", "#dkMain", "#hist"]}
    open_hist(page)
    page.wait_for_timeout(300)
    assert {s: top(s) for s in before} == before
    sw = hscroll(page)
    assert sw[0] <= sw[1], (width, sw)


def test_the_page_stays_still_and_history_adds_no_keyframes(load):
    page = load(viewport={"width": 1440, "height": 900}, mutate=cleared_seed)
    page.emulate_media(reduced_motion="reduce")
    open_hist(page)
    assert page.evaluate("document.getAnimations().length") == 0
