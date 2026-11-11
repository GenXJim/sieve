"""Describes what the page does TODAY, with real input only. These must pass on the
baseline page and on every later version of it."""
import re

from playwright.sync_api import expect

from conftest import writes

ids = lambda page: page.locator("#list article.card .id").all_inner_texts()


def card(page, pid):
    return page.locator("#list article.card").filter(has=page.locator(".id", has_text=pid))


def chip(page, name):
    return page.locator("#chips .chip", has_text=name).first


def show_all(page):
    """The page opens on To decide; ask for everything on the board with a real click."""
    page.get_by_role("button", name="All", exact=True).click()


def test_list_loads_recommended_first(load):
    page = load()
    # deck: the rail lists what is still to decide; the card on screen is the first of them. All shows every proposal.
    rail = lambda: page.locator("#dkRail .dkrow").evaluate_all("els => els.map(e => e.dataset.id)")
    assert rail() == ["P-01", "P-02", "P-04", "P-05", "P-06", "P-08"]
    assert ids(page) == ["P-01"]
    expect(chip(page, "To decide")).to_have_text("To decide (6)")
    show_all(page)
    assert rail() == ["P-01", "P-02", "P-03", "P-04", "P-05", "P-06", "P-07", "P-08"]
    expect(page.locator("#empty")).to_be_hidden()
    assert page.errors == []
    assert page.blocked, "the fonts request should have been attempted and blocked"
    # undecided cards offer the three choices
    expect(card(page, "P-01").get_by_role("button", name="Implement", exact=True)).to_be_visible()


def test_implement_writes_and_moves_to_decided(load):
    page = load()
    expect(chip(page, "To decide")).to_have_text("To decide (6)")
    card(page, "P-01").get_by_role("button", name="Implement", exact=True).click()
    page.wait_for_function("window.__writes.length >= 1")
    w = writes(page, "picks")[-1]
    assert (w["op"], w["id"], w["data"]["choice"]) == ("set", "P-01", "implement")
    assert ids(page) == ["P-02"]   # the deck advances to the next undecided idea
    expect(chip(page, "To decide")).to_have_text("To decide (5)")
    show_all(page)
    page.locator("#dkRail .dkrow[data-id='P-01']").click()
    c = card(page, "P-01")
    expect(c).to_contain_text("Your decision")
    expect(c.get_by_role("button", name=re.compile("^Change"))).to_be_visible()


def test_execute_decision_requests_build(load):
    page = load()
    expect(page.locator("#execAll")).to_be_disabled()
    card(page, "P-01").get_by_role("button", name="Implement", exact=True).click()
    btn = page.get_by_role("button", name="Execute Decision (1)")
    expect(btn).to_be_enabled()
    btn.click()
    page.wait_for_function("window.__writes.some(w => w.data && w.data.exec === 'requested' && w.id === 'P-01')")
    w = [x for x in writes(page, "picks") if x["id"] == "P-01"][-1]
    assert w["data"]["choice"] == "implement" and w["data"]["exec"] == "requested"
    expect(page.locator("#execAll")).to_have_text("Execute Decision")
    expect(page.locator("#execAll")).to_be_disabled()
    show_all(page)
    page.locator("#dkRail .dkrow[data-id='P-01']").click()   # the deck had moved on to P-02
    expect(card(page, "P-01")).to_contain_text("Queued to build")


def test_dont_rest_bulk_and_caught_up(load):
    def settle_p03(seed):
        seed["picks"]["P-03"]["exec"] = "done"
    page = load(mutate=settle_p03)
    expect(page.get_by_role("button", name="Don't implement the rest (3)")).to_be_enabled()
    for pid in ["P-01", "P-02", "P-04"]:
        card(page, pid).get_by_role("button", name="Implement", exact=True).click()
        expect(card(page, pid)).to_have_count(0)
    page.get_by_role("button", name="Don't implement the rest (3)").click()
    page.wait_for_function("window.__writes.filter(w => w.data && w.data.bulk).length === 3")
    bulk = [w for w in writes(page, "picks") if w["data"].get("bulk")]
    assert sorted(w["id"] for w in bulk) == ["P-05", "P-06", "P-08"]
    assert all(w["data"]["choice"] == "dont" for w in bulk)
    expect(page.locator("#notice")).to_contain_text("3 ideas marked Don't implement")
    expect(page.locator("#list article.card")).to_have_count(0)
    expect(page.locator("#dkEnd")).to_contain_text("All decided")   # was: the empty line "you are caught up"


def test_change_from_decided_deletes_pick(load):
    page = load()
    show_all(page)
    page.locator("#dkRail .dkrow[data-id='P-07']").click()   # the deck opens on the first decided idea; pick P-07
    c = card(page, "P-07")
    expect(c).to_contain_text("Your decision")
    c.get_by_role("button", name=re.compile("^Change")).click()
    page.wait_for_function("window.__writes.length >= 1")
    w = writes(page, "picks")[-1]
    assert (w["op"], w["id"]) == ("delete", "P-07")
    expect(chip(page, "To decide")).to_have_text("To decide (7)")
    expect(card(page, "P-07").get_by_role("button", name="Implement", exact=True)).to_be_visible()   # was: it left the Decided filter; under All it stays and offers the choices again


def test_worth_a_look_try_and_execute(load):
    page = load()
    page.get_by_role("button", name="Worth a look (6)").click()
    assert page.locator("#dkRail .dkrow").evaluate_all("els => els.map(e => e.dataset.id)") == ["F-01", "F-02", "F-04", "F-05", "F-06"]   # was: five cards; now five rail rows and one large card
    expect(page.locator("#list article.card")).to_have_count(1)
    expect(chip(page, "To decide")).to_have_text("To decide (5)")
    first = card(page, "F-01")
    first.get_by_role("button", name="Try it", exact=True).click()
    page.wait_for_function("window.__writes.length >= 1")
    w = writes(page, "findpicks")[-1]
    assert (w["op"], w["id"], w["data"]["choice"]) == ("set", "F-01", "try")
    expect(card(page, "F-01")).to_contain_text("Your decision")
    btn = page.get_by_role("button", name="Execute Decision (1)")
    expect(btn).to_be_enabled()
    btn.click()
    page.wait_for_function("window.__writes.some(w => w.path === 'findpicks' && w.data && w.data.exec === 'requested')")
    w = [x for x in writes(page, "findpicks") if x["id"] == "F-01"][-1]       # the last write is now the clearing of the skipped F-03
    assert w["data"]["exec"] == "requested"


def test_discuss_streams_answer_and_saves_thread(load):
    page = load()
    c = card(page, "P-01")
    c.locator("summary", has_text="Discuss this idea").click()
    ta = page.locator("#q-P-01")
    ta.click()
    page.keyboard.type("Is this worth building?")
    c.get_by_role("button", name="Ask", exact=True).click()
    expect(c.locator(".msg.assistant")).to_contain_text("Canned answer from the fake model", timeout=5000)
    page.wait_for_function("window.__writes.filter(w => w.path === 'threads').length >= 2")
    ws = writes(page, "threads")
    assert ws[0]["id"] == "P-01" and [m["role"] for m in ws[0]["data"]["messages"]] == ["user"]
    assert [m["role"] for m in ws[-1]["data"]["messages"]] == ["user", "assistant"]
    assert "Is this worth building?" in ws[-1]["data"]["messages"][0]["content"]
    assert len(page.evaluate("window.__samples")) == 1


def test_discuss_needs_claude_code_shows_waiting(load):
    page = load()
    c = card(page, "P-01")
    c.locator("summary", has_text="Discuss this idea").click()
    page.locator("#q-P-01").click()
    page.keyboard.type("Does the repo already do this?")
    c.get_by_label("Have Claude Code check the code and answer here").check()
    c.get_by_role("button", name="Ask", exact=True).click()
    page.wait_for_function("window.__writes.some(w => w.path === 'threads')")
    w = writes(page, "threads")[-1]
    assert w["data"]["needs_code"] is True
    expect(card(page, "P-01").locator("summary .badge")).to_have_text("Waiting on Claude Code")
    assert page.evaluate("window.__samples.length") == 0


def test_no_horizontal_scroll_at_375(load):
    page = load(viewport={"width": 375, "height": 800})
    sw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert sw[0] <= sw[1], sw
    page.get_by_role("button", name="Worth a look (6)").click()
    sw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert sw[0] <= sw[1], sw


def test_dark_scheme_background_is_not_white(load):
    page = load(scheme="dark")
    bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert bg != "rgb(255, 255, 255)"
    assert bg == "rgb(8, 8, 10)"


def test_tab_reaches_pick_button_and_enter_activates(load):
    page = load()
    page.locator("h1").click()
    for _ in range(80):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement && document.activeElement.dataset.v === 'implement' && document.activeElement.closest('article') && document.activeElement.closest('article').querySelector('.id').textContent"):
            break
    else:
        raise AssertionError("Tab never reached an Implement button")
    focused_id = page.evaluate("document.activeElement.closest('article').querySelector('.id').textContent")
    assert focused_id == "P-01"
    page.keyboard.press("Enter")
    page.wait_for_function("window.__writes.length >= 1")
    w = writes(page, "picks")[-1]
    assert (w["id"], w["data"]["choice"]) == ("P-01", "implement")
