"""Inbox view, driven only with real clicks and key presses."""
import re

from playwright.sync_api import expect

from conftest import writes

REGION = "#ibRegion"


def open_inbox(page):
    page.get_by_role("button", name=re.compile(r"^Inbox \(")).click()
    expect(page.locator(REGION)).to_be_visible()


def current_id(page):
    return page.locator(REGION + " article .id").first.inner_text()


def all_proposals_decided(seed):
    for pid in seed["proposals"]:
        seed["picks"].setdefault(pid, {"choice": "dont", "at": "2026-11-01T00:00:00.000Z"})


def test_chip_count_and_first_item(load):
    page = load()
    expect(page.get_by_role("button", name="Inbox (11)")).to_be_visible()
    open_inbox(page)
    assert current_id(page) == "P-01"
    expect(page.locator(".ibreason")).to_contain_text("Recommended: implement")
    expect(page.locator(".ibreason")).to_contain_text("Because it fits how you already work.")
    expect(page.locator("#ibProg")).to_have_text("1 of 11")
    assert page.locator(REGION).get_attribute("role") == "region"
    assert page.locator(REGION).get_attribute("aria-label") == "Decision inbox"
    assert page.locator(REGION).get_attribute("tabindex") == "-1"
    assert page.errors == []


def test_press_i_writes_pick_advances_announces_and_focuses(load):
    page = load()
    open_inbox(page)
    page.keyboard.press("i")
    page.wait_for_function("window.__writes.length >= 1")
    w = writes(page, "picks")[-1]
    assert (w["op"], w["id"], w["data"]["choice"]) == ("set", "P-01", "implement")
    expect(page.locator("#ibLive")).to_have_text("Decided Implement for P-01. 10 left.")
    assert current_id(page) == "P-02"
    expect(page.locator("#ibProg")).to_have_text("2 of 11")
    expect(page.get_by_role("button", name="Inbox (10)")).to_be_visible()
    assert page.evaluate("document.activeElement.id") == "ibRegion"


def test_undo_restores_item_and_deletes_pick(load):
    page = load()
    open_inbox(page)
    page.keyboard.press("i")
    page.keyboard.press("d")
    expect(page.locator(REGION + " article .id").first).to_have_text("P-04")
    page.keyboard.press("u")
    page.wait_for_function("window.__writes.some(w => w.op === 'delete')")
    assert [(w["op"], w["id"]) for w in writes(page, "picks")] == [("set", "P-01"), ("set", "P-02"), ("delete", "P-02")]
    assert current_id(page) == "P-02"
    expect(page.locator("#ibProg")).to_have_text("2 of 11")
    page.keyboard.press("u")
    page.wait_for_function("window.__writes.filter(w => w.op === 'delete').length === 2")
    assert current_id(page) == "P-01"
    expect(page.locator("#ibProg")).to_have_text("1 of 11")
    # the stack is now empty: a further undo writes nothing
    n = len(page.evaluate("window.__writes"))
    page.keyboard.press("u")
    page.wait_for_timeout(150)
    assert len(page.evaluate("window.__writes")) == n


def test_undo_keeps_only_last_ten(load):
    page = load()
    open_inbox(page)
    for _ in range(11):
        page.keyboard.press("l")
    expect(page.locator(".ibempty")).to_be_visible()
    for _ in range(12):
        page.keyboard.press("u")
    page.wait_for_function("window.__writes.filter(w => w.op === 'delete').length === 10")
    page.wait_for_timeout(150)
    assert len([w for w in page.evaluate("window.__writes") if w["op"] == "delete"]) == 10
    assert current_id(page) == "P-02", "P-01 fell off the end of the stack and stays decided"
    expect(page.locator("#ibProg")).to_have_text("2 of 11")


def test_skip_moves_to_end_without_write(load):
    page = load()
    open_inbox(page)
    page.keyboard.press("s")
    assert current_id(page) == "P-02"
    assert page.evaluate("window.__writes.length") == 0
    expect(page.locator("#ibProg")).to_have_text("1 of 11")
    for _ in range(10):
        page.keyboard.press("s")
    assert current_id(page) == "P-01", "after 11 skips in total the queue is back where it started"
    page.keyboard.press("s")
    assert current_id(page) == "P-02"
    assert page.evaluate("window.__writes.length") == 0


def test_keys_ignored_while_typing_in_discuss(load):
    page = load()
    open_inbox(page)
    page.locator(REGION + " summary", has_text="Discuss this idea").click()
    page.locator("#q-P-01").click()
    page.keyboard.type("idlsu? D")
    assert page.locator("#q-P-01").input_value() == "idlsu? D"
    assert page.evaluate("window.__writes.length") == 0
    assert current_id(page) == "P-01"
    expect(page.locator("#ibLegend")).to_be_hidden()
    # the same keys work again once focus is back on the page
    page.locator("h1").click()
    page.keyboard.press("i")
    page.wait_for_function("window.__writes.length === 1")


def test_ctrl_and_meta_combinations_are_ignored(load):
    page = load()
    open_inbox(page)
    page.keyboard.press("Control+i")
    page.keyboard.press("Alt+d")
    page.keyboard.press("Meta+l")
    page.wait_for_timeout(100)
    assert page.evaluate("window.__writes.length") == 0


def test_legend_toggles_with_question_mark(load):
    page = load()
    open_inbox(page)
    expect(page.locator("#ibLegend")).to_be_hidden()
    page.keyboard.press("?")
    expect(page.locator("#ibLegend")).to_be_visible()
    expect(page.locator("#ibLegend")).to_contain_text("Undo the last decision")
    page.keyboard.press("?")
    expect(page.locator("#ibLegend")).to_be_hidden()
    # the Keys button does the same by mouse
    page.get_by_role("button", name="Keys").click()
    expect(page.locator("#ibLegend")).to_be_visible()


def test_buttons_work_by_mouse_and_show_key_hints(load):
    page = load()
    open_inbox(page)
    btn = page.locator(REGION).get_by_role("button", name="Later", exact=True)
    expect(btn.locator("kbd")).to_have_text("L")
    btn.click()
    page.wait_for_function("window.__writes.length === 1")
    assert writes(page, "picks")[-1]["data"]["choice"] == "later" and writes(page, "picks")[-1]["id"] == "P-01"
    page.locator(REGION).get_by_role("button", name="Undo", exact=True).click()
    page.wait_for_function("window.__writes.length === 2")
    assert writes(page, "picks")[-1]["op"] == "delete"
    page.locator(REGION).get_by_role("button", name="Skip for now").click()
    assert current_id(page) == "P-02"


def test_touch_targets_are_44px(load):
    page = load()
    open_inbox(page)
    heights = page.evaluate("Array.from(document.querySelectorAll('#ibRegion .ibbtn, #ibKeys')).map(b => b.getBoundingClientRect().height)")
    assert heights and min(heights) >= 44, heights


def test_finds_follow_proposals_and_use_tool_wording(load):
    page = load(mutate=all_proposals_decided)
    open_inbox(page)
    assert current_id(page) == "F-01"
    expect(page.locator(".ibreason")).to_contain_text("It could speed up the cut-list step.")
    expect(page.locator(REGION).get_by_role("button", name="Try it", exact=True)).to_be_visible()
    expect(page.locator(REGION).get_by_role("button", name="Skip", exact=True)).to_be_visible()
    expect(page.locator("#ibProg")).to_have_text("1 of 5")
    page.keyboard.press("i")
    page.wait_for_function("window.__writes.length === 1")
    w = writes(page, "findpicks")[-1]
    assert (w["id"], w["data"]["choice"]) == ("F-01", "try")
    expect(page.locator("#ibLive")).to_have_text("Decided Try it for F-01. 4 left.")
    page.keyboard.press("d")
    page.wait_for_function("window.__writes.length === 2")
    assert writes(page, "findpicks")[-1]["data"]["choice"] == "skip"


def test_empty_state(load):
    def everything_decided(seed):
        all_proposals_decided(seed)
        for fid in seed["finds"]:
            seed["findpicks"].setdefault(fid, {"choice": "skip", "at": "2026-11-01T00:00:00.000Z"})
    page = load(mutate=everything_decided)
    expect(page.get_by_role("button", name="Inbox (0)")).to_be_visible()
    open_inbox(page)
    expect(page.locator(REGION)).to_contain_text("Inbox zero. Nothing is waiting for a decision.")
    assert page.locator(REGION + " article").count() == 0


def test_execute_approved_button(load):
    page = load()
    open_inbox(page)
    expect(page.get_by_role("button", name=re.compile("^Execute .* approved"))).to_have_count(0)
    page.keyboard.press("i")
    btn = page.get_by_role("button", name="Execute 1 approved")
    expect(btn).to_be_visible()
    btn.click()
    page.wait_for_function("window.__writes.some(w => w.data && w.data.exec === 'requested' && w.id === 'P-01')")
    w = [x for x in writes(page, "picks") if x["id"] == "P-01"][-1]
    assert w["data"]["choice"] == "implement" and w["data"]["exec"] == "requested"
    expect(page.get_by_role("button", name=re.compile("^Execute .* approved"))).to_have_count(0)


def test_queue_tools_button(load):
    def one_tool_to_try(seed):
        seed["findpicks"]["F-01"] = {"choice": "try", "at": "2026-11-01T00:00:00.000Z"}
    page = load(mutate=one_tool_to_try)
    open_inbox(page)
    btn = page.get_by_role("button", name="Queue 1 tools to try")
    expect(btn).to_be_visible()
    btn.click()
    page.wait_for_function("window.__writes.some(w => w.path === 'findpicks' && w.data.exec === 'requested')")
    w = [x for x in writes(page, "findpicks") if x["id"] == "F-01"][-1]       # the skipped F-03 is cleared in the same press
    assert w["data"]["exec"] == "requested"
    expect(page.get_by_role("button", name=re.compile("^Queue .* tools"))).to_have_count(0)


def test_leaving_inbox_restores_other_sections(load):
    page = load()
    open_inbox(page)
    page.keyboard.press("i")
    page.get_by_role("button", name="Build ideas").click()
    expect(page.locator("#inbox")).to_be_hidden()
    expect(page.locator("#dkRail .dkrow")).to_have_count(5)   # was 8: To decide lists the six undecided, minus P-01 just decided with I; the deck shows one card beside the rail
    expect(page.locator("#list article.card")).to_have_count(1)
    expect(page.locator("#execRow")).to_be_visible()
    page.get_by_role("button", name=re.compile("^Worth a look")).click()
    expect(page.locator("#dkRail .dkrow")).to_have_count(5)   # was: five cards in a list; now five rail rows and one large card
    expect(page.locator("#list article.card")).to_have_count(1)
    # keys do nothing outside the inbox
    page.keyboard.press("d")
    page.wait_for_timeout(100)
    assert len(writes(page)) == 1


def test_no_horizontal_scroll_at_375(load):
    page = load(viewport={"width": 375, "height": 800})
    open_inbox(page)
    page.keyboard.press("?")
    sw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert sw[0] <= sw[1], sw
    for _ in range(7):
        page.keyboard.press("s")
    sw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert sw[0] <= sw[1], sw


def test_dark_mode_inbox_uses_tokens(load):
    page = load(scheme="dark")
    open_inbox(page)
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(8, 8, 10)"
    reason_bg = page.evaluate("getComputedStyle(document.querySelector('.ibreason')).backgroundColor")
    assert reason_bg == "rgb(18, 38, 27)"
    assert page.evaluate("getComputedStyle(document.querySelector('.ibreason')).borderLeftWidth") == page.evaluate("getComputedStyle(document.querySelector('.ibreason')).borderTopWidth")
