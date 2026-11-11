"""Button by button: every control on every tab does what its label promises. Each case below is run three
ways against the mock database: a real mouse click, Tab-style focus then Enter, and focus then Space. The case
says what the button must do (the write it makes, the state it changes, or why it is disabled).

The table, one line per control (the case name is the control):

TABS            Build ideas, Worth a look, Inbox, Settings      switch the view, write nothing
SWITCH          To decide (N), All                              change what the rail lists, write nothing
BUILD           Implement / Later / Don't, Undo, Execute Decision, Don't implement the rest, rail rows, Details,
                Sources, Discuss, Ask (empty and with a question), Stop, Change, Back to summary, History, Decide again
WORTH A LOOK    Try it / Skip / Later / Build our own, Execute Decision, Undo (toast), Change, Decide again row,
                More details, rail rows
INBOX           Keys, Implement / Don't / Later, Try it / Skip / Build our own, Skip for now, Undo, Execute N approved,
                Queue N tools, rail rows
SETTINGS        switches, email source, Remove, Add (valid and invalid), Save settings, Cancel
HEADER          Check now
DISABLED        Execute Decision with nothing queued, Undo with nothing to undo, Check now while requested,
                Don't implement the rest with nothing to decline, every write control in a read-only view
"""
import re

import pytest
from playwright.sync_api import expect

from conftest import writes
from test_clear_board import cleared_seed

GESTURES = ["click", "enter", "space"]
CASES = []


def case(name, mutate=None, can_write=True, width=1100, no_enter=False):
    def deco(fn):
        CASES.append((name, fn, mutate, can_write, width, no_enter))
        return fn
    return deco


def fire(page, loc, how):
    if how == "click":
        loc.click()
    else:
        page.wait_for_timeout(150)                       # a saved pick redraws the card once; focus after that, as a person tabbing would
        loc.focus()
        assert loc.evaluate("e => e === document.activeElement"), "the control could not take keyboard focus"
        page.keyboard.press("Enter" if how == "enter" else "Space")


def n_writes(page, path=None):
    return len(writes(page, path))


def wait_writes(page, n, path=None):
    page.wait_for_function("([n, p]) => window.__writes.filter(w => !p || w.path === p).length >= n", arg=[n, path])


def last(page, path):
    return writes(page, path)[-1]


def tab(page, name):
    page.get_by_role("button", name=re.compile("^" + name)).click()
    page.wait_for_timeout(250)


def rail(page):
    return page.locator("#dkRail .dkrow").evaluate_all("els => els.map(e => e.dataset.id)")


def hist_count(page):
    return page.locator("#hist .hrow").count()


def btn(page, name, **kw):
    return page.get_by_role("button", name=name, **kw)


def stay_quiet(page, loc, how):
    """A disabled control: the click and the key do nothing at all."""
    expect(loc).to_be_disabled()
    before = n_writes(page)
    loc.click(force=True)
    loc.focus()
    page.keyboard.press("Enter" if how != "space" else "Space")
    page.wait_for_timeout(150)
    assert n_writes(page) == before


# ===== tabs and the switch =====================================================================

@case("Tab: Worth a look")
def _(page, go):
    go(btn(page, re.compile("^Worth a look")))
    assert rail(page)[0] == "F-01" and n_writes(page) == 0
    expect(btn(page, re.compile("^Worth a look"))).to_have_attribute("aria-pressed", "true")


@case("Tab: Inbox")
def _(page, go):
    go(btn(page, re.compile("^Inbox")))
    expect(page.locator("#inbox")).to_be_visible()
    assert n_writes(page) == 0


@case("Tab: Settings")
def _(page, go):
    go(btn(page, re.compile("^Settings")))
    expect(page.locator("#settings")).to_be_visible()
    assert n_writes(page) == 0


@case("Tab: Build ideas (back from Settings)")
def _(page, go):
    tab(page, "Settings")
    go(btn(page, re.compile("^Build ideas")))
    expect(page.locator("#deck")).to_be_visible()
    expect(page.locator("#settings")).to_be_hidden()


@case("Switch: All, then To decide")
def _(page, go):
    go(btn(page, "All", exact=True))
    assert len(rail(page)) == 8
    expect(btn(page, "All", exact=True)).to_have_attribute("aria-pressed", "true")
    go(btn(page, re.compile("^To decide")))
    assert len(rail(page)) == 6 and n_writes(page) == 0


# ===== Build ideas ==============================================================================

@case("Build: Implement")
def _(page, go):
    go(page.locator("#list .pickbtn", has_text="Implement").first)
    wait_writes(page, 1, "picks")
    w = last(page, "picks")
    assert (w["op"], w["id"], w["data"]["choice"]) == ("set", "P-01", "implement")


@case("Build: Later")
def _(page, go):
    go(page.locator("#list .pickbtn", has_text="Later"))
    wait_writes(page, 1, "picks")
    assert (last(page, "picks")["id"], last(page, "picks")["data"]["choice"]) == ("P-01", "later")


@case("Build: Don't")
def _(page, go):
    go(page.locator("#list .pickbtn[data-v='dont']"))
    wait_writes(page, 1, "picks")
    assert (last(page, "picks")["id"], last(page, "picks")["data"]["choice"]) == ("P-01", "dont")


@case("Build: Undo is disabled with nothing to undo, then undoes the last decision")
def _(page, go):
    stay_quiet(page, page.locator("#list .askbtn", has_text="Undo"), "click")
    page.keyboard.press("a")
    wait_writes(page, 1)
    expect(page.locator("#list .askbtn", has_text="Undo")).to_be_enabled()
    go(page.locator("#list .askbtn", has_text="Undo"))
    wait_writes(page, 2)
    w = last(page, "picks")
    assert (w["op"], w["id"]) == ("delete", "P-01")
    assert rail(page)[0] == "P-01"


def _nothing_queued(seed):
    del seed["picks"]["P-03"]


@case("Build: Execute Decision is disabled with nothing queued and says why", mutate=_nothing_queued)
def _(page, go):
    stay_quiet(page, page.locator("#execAll"), "click")
    expect(page.locator("#execMsg")).to_have_text("Pick Implement on a card first.")


@case("Build: Execute Decision is disabled when the only pick is already queued, and says so")
def _(page, go):
    stay_quiet(page, page.locator("#execAll"), "click")
    expect(page.locator("#execMsg")).to_contain_text("1 queued. No second confirmation needed")


@case("Build: Execute Decision queues the builds and clears Don't and Later")
def _(page, go):
    page.keyboard.press("a"); page.keyboard.press("x")
    wait_writes(page, 2)
    expect(btn(page, "Execute Decision (1)")).to_be_enabled()
    go(btn(page, "Execute Decision (1)"))
    wait_writes(page, 4)
    ws = writes(page, "picks")
    assert [w for w in ws if w["id"] == "P-01"][-1]["data"]["exec"] == "requested"
    assert {w["id"] for w in ws if "cleared_at" in w["data"]} == {"P-02", "P-07"}      # X decided P-02, the next idea after P-01
    expect(page.locator("#execAll")).to_be_disabled()


@case("Build: Don't implement the rest marks the three it does not recommend")
def _(page, go):
    go(btn(page, re.compile("^Don't implement the rest")))
    page.wait_for_function("window.__writes.filter(w => w.data && w.data.bulk).length === 3")
    assert sorted(w["id"] for w in writes(page, "picks") if w["data"].get("bulk")) == ["P-05", "P-06", "P-08"]
    expect(page.locator("#notice")).to_contain_text("3 ideas marked Don't implement")


def _declined(seed):
    for pid in ["P-05", "P-06", "P-08"]:
        seed["picks"][pid] = {"choice": "dont", "at": "2026-11-01T00:00:00.000Z"}


@case("Build: Don't implement the rest is disabled when there is nothing to decline", mutate=_declined)
def _(page, go):
    stay_quiet(page, btn(page, re.compile("^Don't implement the rest")), "click")


@case("Build: rail row opens that idea")
def _(page, go):
    go(page.locator("#dkRail .dkrow[data-id='P-06']"))
    assert page.locator("#list article .id").first.inner_text() == "P-06"
    assert n_writes(page) == 0


@case("Build: Details folds open and shut")
def _(page, go):
    d = page.locator("#list details.dkfold")
    go(d.locator("> summary"))
    expect(d).to_have_attribute("open", "")
    go(d.locator("> summary"))
    assert d.get_attribute("open") is None


@case("Build: Sources folds open")
def _(page, go):
    page.locator("#list details.dkfold > summary").click()          # Sources sits inside Details
    page.wait_for_timeout(350)
    go(page.locator("#list summary", has_text="Sources"))
    page.wait_for_timeout(300)
    expect(page.locator("#list details:not(.dkfold)", has=page.locator("summary", has_text="Sources"))).to_have_attribute("open", "")


@case("Build: Discuss this idea opens the thread box")
def _(page, go):
    go(page.locator("#list details.thread > summary"))
    expect(page.locator("#q-P-01")).to_be_visible()


@case("Build: Ask with an empty question says so and writes nothing")
def _(page, go):
    page.locator("#list details.thread > summary").click()
    go(page.locator("#list details.thread").get_by_role("button", name="Ask", exact=True))
    expect(page.locator("#list details.thread .tstatus")).to_have_text("Type a question first.")
    assert n_writes(page) == 0


@case("Build: Ask with a question saves the thread and shows the answer")
def _(page, go):
    page.locator("#list details.thread > summary").click()
    page.locator("#q-P-01").fill("Is this worth building?")
    go(page.locator("#list details.thread").get_by_role("button", name="Ask", exact=True))
    expect(page.locator("#list details.thread .msg.assistant")).to_contain_text("Canned answer", timeout=5000)
    page.wait_for_function("window.__writes.filter(w => w.path === 'threads').length >= 2")


@case("Build: Stop cuts the answer short")
def _(page, go):
    page.evaluate("window.__answer = Array(200).fill('word').join(' ')")
    page.locator("#list details.thread > summary").click()
    page.locator("#q-P-01").fill("Long one")
    page.locator("#list details.thread").get_by_role("button", name="Ask", exact=True).click()
    stop = page.locator("#list details.thread").get_by_role("button", name="Stop")
    expect(stop).to_be_visible()
    go(stop)
    expect(page.locator("#list details.thread .msg.assistant")).to_contain_text("(Stopped.)", timeout=5000)


@case("Build: Change on a decided idea deletes the pick")
def _(page, go):
    tab(page, "Build ideas")
    btn(page, "All", exact=True).click()
    page.locator("#dkRail .dkrow[data-id='P-07']").click()
    go(page.locator("#list").get_by_role("button", name=re.compile("^Change")))
    wait_writes(page, 1)
    w = last(page, "picks")
    assert (w["op"], w["id"]) == ("delete", "P-07")


def _building(seed):
    seed["picks"]["P-03"]["exec"] = "building"


@case("Build: Change is disabled while the build is running", mutate=_building)
def _(page, go):
    btn(page, "All", exact=True).click()
    page.locator("#dkRail .dkrow[data-id='P-03']").click()
    stay_quiet(page, page.locator("#list").get_by_role("button", name=re.compile("^Change")), "click")


def _all_but_one(seed):
    for pid in ["P-02", "P-04", "P-05", "P-06", "P-08"]:
        seed["picks"][pid] = {"choice": "dont", "at": "2026-11-01T00:00:00.000Z"}


@case("Build: Back to summary returns to the All decided screen", mutate=_all_but_one)
def _(page, go):
    page.keyboard.press("a")                                   # P-01 was the last undecided one
    wait_writes(page, 1)
    expect(page.locator("#dkEnd")).to_be_visible()
    btn(page, "All", exact=True).click()
    page.locator("#dkRail .dkrow[data-id='P-02']").click()
    go(btn(page, "Back to summary"))
    expect(page.locator("#dkEnd")).to_be_visible()


@case("Build: Execute Decision on the All decided screen queues the builds", mutate=_all_but_one)
def _(page, go):
    page.keyboard.press("a")
    wait_writes(page, 1)
    expect(page.locator("#dkEnd")).to_be_visible()
    page.wait_for_timeout(250)                                  # let the saved pick redraw the screen first
    go(page.locator("#dkExec"))
    wait_writes(page, 2)
    assert [w for w in writes(page, "picks") if w["id"] == "P-01"][-1]["data"]["exec"] == "requested"


@case("History: the summary opens the list", mutate=cleared_seed)
def _(page, go):
    go(page.locator("#hist > summary"))
    expect(page.locator("#hist")).to_have_attribute("open", "")
    expect(page.locator("#hist .hrow[data-id='P-02']")).to_be_visible()


@case("History: Decide again", mutate=cleared_seed)
def _(page, go):
    page.locator("#hist > summary").click()
    go(page.locator("#hist .hrow[data-id='P-02']").get_by_role("button", name=re.compile("^Decide again")))
    wait_writes(page, 1)
    w = last(page, "picks")
    assert (w["op"], w["id"]) == ("delete", "P-02")
    page.wait_for_function("document.querySelectorAll('#hist .hrow').length === 2")


# ===== Check now ================================================================================

@case("Header: Check now requests a check and locks until the runner answers")
def _(page, go):
    go(btn(page, "Check now"))
    wait_writes(page, 1, "runs")
    assert last(page, "runs")["data"]["status"] == "requested"
    stay_quiet(page, btn(page, "Check now"), "click")
    expect(page.locator("#chkMsg")).to_contain_text("Check requested")


def _requested(seed):
    seed["runs"] = {"check": {"status": "requested", "requested_at": "2026-11-11T10:00:00.000Z"}}


@case("Header: Check now is disabled while a check is already requested", mutate=_requested)
def _(page, go):
    stay_quiet(page, btn(page, "Check now"), "click")


# ===== Worth a look =============================================================================

def finds(page):
    tab(page, "Worth a look")


@case("Worth a look: Try it")
def _(page, go):
    finds(page)
    go(page.locator("#list .pickbtn", has_text="Try it"))
    wait_writes(page, 1)
    w = last(page, "findpicks")
    assert (w["id"], w["data"]["choice"]) == ("F-01", "try")


@case("Worth a look: Skip")
def _(page, go):
    finds(page)
    go(page.locator("#list .pickbtn", has_text="Skip"))
    wait_writes(page, 1)
    assert (last(page, "findpicks")["id"], last(page, "findpicks")["data"]["choice"]) == ("F-01", "skip")


@case("Worth a look: Later")
def _(page, go):
    finds(page)
    go(page.locator("#list .pickbtn", has_text="Later"))
    wait_writes(page, 1)
    assert (last(page, "findpicks")["id"], last(page, "findpicks")["data"]["choice"]) == ("F-01", "later")


@case("Worth a look: Build our own queues a spec and a build")
def _(page, go):
    finds(page)
    go(page.locator("#list .pickbtn", has_text="Build our own"))
    wait_writes(page, 1)
    d = last(page, "findpicks")["data"]
    assert d["choice"] == "own" and d["exec"] == "requested"


@case("Worth a look: Execute Decision after Try it queues the review")
def _(page, go):
    finds(page)
    stay_quiet(page, page.locator("#execAll"), "click")
    expect(page.locator("#execMsg")).to_have_text("Pick Try it on a tool first.")
    page.locator("#list .pickbtn", has_text="Try it").click()
    wait_writes(page, 1)
    go(btn(page, "Execute Decision (1)"))
    page.wait_for_function("window.__writes.some(w => w.id === 'F-01' && w.data.exec === 'requested')")


@case("Worth a look: Undo in the toast takes the decision back")
def _(page, go):
    finds(page)
    page.locator("#list .pickbtn", has_text="Later").click()
    wait_writes(page, 1)
    go(page.locator("#notice").get_by_role("button", name="Undo"))
    page.wait_for_function("window.__writes.some(w => w.op === 'delete' && w.id === 'F-01')")


@case("Worth a look: Change on a decided tool deletes the pick")
def _(page, go):
    finds(page)
    page.locator("#list .pickbtn", has_text="Later").click()
    wait_writes(page, 1)
    go(page.locator("#list").get_by_role("button", name="Change"))
    page.wait_for_function("window.__writes.some(w => w.op === 'delete' && w.id === 'F-01')")


@case("Worth a look: Decide again on a skipped tool offers Try it")
def _(page, go):
    finds(page)
    btn(page, "All", exact=True).click()
    page.locator("#dkRail .dkrow[data-id='F-03']").click()
    go(page.locator("#list .redecide").get_by_role("button", name="Try it"))
    wait_writes(page, 1)
    assert (last(page, "findpicks")["id"], last(page, "findpicks")["data"]["choice"]) == ("F-03", "try")


@case("Worth a look: Decide again on a skipped tool offers Build our own")
def _(page, go):
    finds(page)
    btn(page, "All", exact=True).click()
    page.locator("#dkRail .dkrow[data-id='F-03']").click()
    go(page.locator("#list .redecide").get_by_role("button", name="Build our own"))
    wait_writes(page, 1)
    d = last(page, "findpicks")["data"]
    assert d["choice"] == "own" and d["exec"] == "requested"


@case("Worth a look: More details folds open")
def _(page, go):
    finds(page)
    go(page.locator("#list details.moredet > summary"))
    expect(page.locator("#list details.moredet")).to_have_attribute("open", "")


@case("Worth a look: rail row opens that tool")
def _(page, go):
    finds(page)
    go(page.locator("#dkRail .dkrow[data-id='F-05']"))
    assert page.locator("#list article .id").first.inner_text() == "F-05"


# ===== Inbox ====================================================================================

def inbox(page):
    tab(page, "Inbox")


@case("Inbox: Keys shows and hides the key list")
def _(page, go):
    inbox(page)
    expect(page.locator("#ibLegend")).to_be_hidden()
    go(btn(page, re.compile("^Keys")))
    expect(page.locator("#ibLegend")).to_be_visible()
    expect(btn(page, re.compile("^Keys"))).to_have_attribute("aria-expanded", "true")
    go(btn(page, re.compile("^Keys")))
    expect(page.locator("#ibLegend")).to_be_hidden()


@case("Inbox: Implement")
def _(page, go):
    inbox(page)
    go(page.locator("#ibRegion .pickbtn", has_text="Implement").first)
    wait_writes(page, 1)
    assert (last(page, "picks")["id"], last(page, "picks")["data"]["choice"]) == ("P-01", "implement")


@case("Inbox: Don't implement")
def _(page, go):
    inbox(page)
    go(page.locator("#ibRegion .pickbtn[data-v='dont']"))
    wait_writes(page, 1)
    assert (last(page, "picks")["id"], last(page, "picks")["data"]["choice"]) == ("P-01", "dont")


@case("Inbox: Later")
def _(page, go):
    inbox(page)
    go(page.locator("#ibRegion .pickbtn[data-v='later']"))
    wait_writes(page, 1)
    assert (last(page, "picks")["id"], last(page, "picks")["data"]["choice"]) == ("P-01", "later")


@case("Inbox: Skip for now moves on and writes nothing")
def _(page, go):
    inbox(page)
    go(btn(page, re.compile("^Skip for now")))
    assert page.locator("#ibRegion article .id").first.inner_text() == "P-02"
    assert n_writes(page) == 0


@case("Inbox: Undo is disabled with nothing to undo, then undoes")
def _(page, go):
    inbox(page)
    stay_quiet(page, page.locator("#ibRegion").get_by_role("button", name=re.compile("^Undo")), "click")
    page.keyboard.press("i")
    wait_writes(page, 1)
    go(page.locator("#ibRegion").get_by_role("button", name=re.compile("^Undo")))
    wait_writes(page, 2)
    assert (last(page, "picks")["op"], last(page, "picks")["id"]) == ("delete", "P-01")


def _tools_first(seed):
    for pid in seed["proposals"]:
        seed["picks"].setdefault(pid, {"choice": "dont", "at": "2026-11-01T00:00:00.000Z"})


@case("Inbox: Try it on a tool", mutate=_tools_first)
def _(page, go):
    inbox(page)
    go(page.locator("#ibRegion .pickbtn[data-v='implement']"))
    wait_writes(page, 1)
    assert (last(page, "findpicks")["id"], last(page, "findpicks")["data"]["choice"]) == ("F-01", "try")


@case("Inbox: Skip on a tool", mutate=_tools_first)
def _(page, go):
    inbox(page)
    go(page.locator("#ibRegion .pickbtn[data-v='dont']"))
    wait_writes(page, 1)
    assert (last(page, "findpicks")["id"], last(page, "findpicks")["data"]["choice"]) == ("F-01", "skip")


@case("Inbox: Build our own on a tool", mutate=_tools_first)
def _(page, go):
    inbox(page)
    go(page.locator("#ibRegion .pickbtn[data-v='own']"))
    wait_writes(page, 1)
    d = last(page, "findpicks")["data"]
    assert d["choice"] == "own" and d["exec"] == "requested"


def _approved(seed):
    seed["picks"]["P-01"] = {"choice": "implement", "at": "2026-11-01T09:00:00.000Z"}
    seed["findpicks"]["F-01"] = {"choice": "try", "at": "2026-11-01T09:00:00.000Z"}


@case("Inbox: Execute N approved queues the builds", mutate=_approved)
def _(page, go):
    inbox(page)
    go(btn(page, "Execute 1 approved"))
    page.wait_for_function("window.__writes.some(w => w.path === 'picks' && w.id === 'P-01' && w.data.exec === 'requested')")


@case("Inbox: Queue N tools to try queues the reviews", mutate=_approved)
def _(page, go):
    inbox(page)
    go(btn(page, "Queue 1 tools to try"))
    page.wait_for_function("window.__writes.some(w => w.path === 'findpicks' && w.id === 'F-01' && w.data.exec === 'requested')")


@case("Inbox: rail row brings that item to the front")
def _(page, go):
    inbox(page)
    go(page.locator("#ibRail .dkrow[data-id='P-06']"))
    assert page.locator("#ibRegion article .id").first.inner_text() == "P-06"
    assert n_writes(page) == 0


# ===== Settings =================================================================================

def settings(page):
    tab(page, "Settings")


@case("Settings: a switch turns a newsletter off and marks the page unsaved", no_enter=True)      # a checkbox answers Space, not Enter, natively
def _(page, go):
    settings(page)
    sw = page.locator("#settings section[data-sec='newsletters'] input.swi").first
    go(sw)
    expect(page.locator("#dkDone")).to_have_text("Unsaved changes")
    assert n_writes(page) == 0


@case("Settings: Email source radio changes the choice", no_enter=True)
def _(page, go):
    settings(page)
    go(page.get_by_role("radio", name=re.compile("Folder of saved emails")))
    expect(page.get_by_role("radio", name=re.compile("Folder of saved emails"))).to_be_checked()


@case("Settings: Remove takes the row out and marks the page unsaved")
def _(page, go):
    settings(page)
    go(page.get_by_role("button", name="Remove TLDR"))
    expect(page.locator("#settings [data-row][data-name='TLDR']")).to_have_count(0)
    expect(page.locator("#dkDone")).to_have_text("Unsaved changes")


@case("Settings: Add newsletter adds a row")
def _(page, go):
    settings(page)
    page.locator("#sf-nl").fill("Ben's Bites")
    go(page.get_by_role("button", name="Add newsletter"))
    expect(page.locator("#settings [data-row][data-name=\"Ben's Bites\"]")).to_have_count(1)


@case("Settings: Add newsletter with nothing typed shows the error")
def _(page, go):
    settings(page)
    go(page.get_by_role("button", name="Add newsletter"))
    expect(page.locator("#serr-nl")).to_have_text("Type a newsletter name first.")


@case("Settings: Add web address rejects a non-https address")
def _(page, go):
    settings(page)
    page.locator("#sf-web").fill("http://example.com")
    go(page.get_by_role("button", name="Add web address"))
    expect(page.locator("#serr-web")).to_contain_text("https://")


@case("Settings: Add folder adds a path")
def _(page, go):
    settings(page)
    page.locator("#sf-dir").fill("~/Projects/demo")
    go(page.get_by_role("button", name="Add folder"))
    expect(page.locator("#settings [data-row][data-path='~/Projects/demo']")).to_have_count(1)


@case("Settings: Save settings is disabled until something changes, then writes settings/main")
def _(page, go):
    settings(page)
    stay_quiet(page, page.get_by_role("button", name="Save settings"), "click")
    page.locator("#settings section[data-sec='newsletters'] input.swi").first.click()
    go(page.get_by_role("button", name="Save settings"))
    wait_writes(page, 1, "settings")
    w = last(page, "settings")
    assert (w["id"], w["op"]) == ("main", "set")
    expect(page.locator("#dkDone")).to_have_text("All changes saved")


@case("Settings: Cancel throws the edits away")
def _(page, go):
    settings(page)
    stay_quiet(page, page.get_by_role("button", name="Cancel"), "click")
    page.get_by_role("button", name="Remove TLDR").click()
    go(page.get_by_role("button", name="Cancel"))
    expect(page.locator("#settings [data-row][data-name='TLDR']")).to_have_count(1)
    expect(page.locator("#dkDone")).to_have_text("All changes saved")
    assert n_writes(page) == 0


# ===== read-only viewer =========================================================================

@case("Read-only: every write control is disabled with a reason, the tabs still work", can_write=False)
def _(page, go):
    for sel in ["#list .pickbtn.pri", "#list .pickbtn[data-v='later']", "#list .pickbtn[data-v='dont']", "#execAll", "#dontAll", "#chkNow"]:
        stay_quiet(page, page.locator(sel).first, "click")
    expect(page.locator("#chkMsg")).to_contain_text("This view can only read")
    tab(page, "Worth a look")
    for sel in ["#list .pickbtn"]:
        for i in range(page.locator(sel).count()):
            expect(page.locator(sel).nth(i)).to_be_disabled()
    tab(page, "Settings")
    stay_quiet(page, page.get_by_role("button", name="Save settings"), "click")
    expect(page.locator("#sMark")).to_contain_text("can only read")
    tab(page, "Inbox")
    for b in page.locator("#ibRegion .ibactions .pickbtn").all():
        expect(b).to_be_disabled()
    go(btn(page, re.compile("^Keys")))                          # reading controls still work
    expect(page.locator("#ibLegend")).to_be_visible()
    assert n_writes(page) == 0


@pytest.mark.parametrize("how", GESTURES)
@pytest.mark.parametrize("name,fn,mutate,can_write,width,no_enter", CASES, ids=[c[0] for c in CASES])
def test_button(load, name, fn, mutate, can_write, width, no_enter, how):
    if how == "enter" and no_enter:
        pytest.skip("a checkbox or radio is activated by Space, not Enter")
    page = load(viewport={"width": width, "height": 900}, mutate=mutate, can_write=can_write)
    fn(page, lambda loc: fire(page, loc, how))
    assert page.errors == []


def test_a_background_update_does_not_take_keyboard_focus_off_a_button(load):
    """A runner write or a second tab redraws the deck; the button the user is on must still have focus."""
    page = load(viewport={"width": 1100, "height": 900}, mutate=_all_but_one)
    page.keyboard.press("a")
    expect(page.locator("#dkEnd")).to_be_visible()
    expect(page.locator("#dkExec")).to_be_enabled()            # the saved pick has arrived and the screen was redrawn
    page.locator("#dkExec").focus()
    for coll, cid, doc in [("picks", "P-03", {"choice": "implement", "at": "2026-11-01T10:00:00.000Z", "exec": "building", "claimed_by": "runner-x"}),
                           ("threads", "P-02", {"messages": [{"role": "user", "content": "hi"}], "needs_code": False})]:
        page.evaluate("([c, i, d]) => window.__remote(c, i, d)", [coll, cid, doc])
        page.wait_for_timeout(150)
        assert page.evaluate("document.activeElement && document.activeElement.id") == "dkExec", coll
    page.keyboard.press("Enter")
    page.wait_for_function("window.__writes.some(w => w.data && w.data.exec === 'requested')")
