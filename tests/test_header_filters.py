"""A quick look, not a time suck: one short header line, and above the deck only the four tabs, one
two-option switch (To decide / All) and the Execute buttons. Driven with real clicks and key presses."""
import re

import pytest
from playwright.sync_api import expect

from conftest import writes
from test_fluid import TABS, go, hscroll

SUB = "AI newsletter ideas, checked against your setup."
REMOVED = ["Recommended: implement", "Recommended: don't", "Undecided", "Decided", "Paywalled", "Waiting on Claude Code", "Declined", "Any target",
           "claude", "project", "codex", "Free only", "To try", "Skipped"]


def switch(page):
    return page.locator("#chips button").evaluate_all("els => els.map(e => [e.textContent, e.getAttribute('aria-pressed')])")


def rail(page):
    return page.locator("#dkRail .dkrow").evaluate_all("els => els.map(e => e.dataset.id)")


def test_the_header_is_one_short_line_with_no_instructions(load):
    page = load(viewport={"width": 1440, "height": 900})
    assert page.locator("header .sub").inner_text() == SUB
    assert page.locator("header p").count() == 1
    text = page.locator("header").inner_text()
    assert "execute my picks" not in text.lower() and "Discuss" not in text


def test_there_is_no_tally_line_on_any_tab(load):
    page = load(viewport={"width": 1440, "height": 900})
    for tab, _ in TABS:
        go(page, tab)
        assert page.locator("#tally").count() == 0, tab
        assert not re.search(r"\bto implement\b.*\bundecided\b", page.locator("#bar").inner_text(), re.S), tab


@pytest.mark.parametrize("tab", ["build", "finds"])
def test_the_only_filter_is_a_two_option_switch_defaulting_to_to_decide(load, tab):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, tab)
    labels = [t for t, _ in switch(page)]
    assert labels == ["To decide (%d)" % (6 if tab == "build" else 5), "All"], labels
    assert [p for _, p in switch(page)] == ["true", "false"]
    names = page.locator("#bar button").evaluate_all("els => els.map(e => e.textContent.trim())")
    for gone in REMOVED:
        assert not any(n == gone or n.startswith(gone + " (") for n in names), (gone, names)
    assert page.locator("#chips").get_attribute("role") == "group"


@pytest.mark.parametrize("tab", ["inbox", "settings"])
def test_inbox_and_settings_show_no_switch(load, tab):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, tab)
    assert page.locator("#chips button").count() == 0
    expect(page.locator("#chips")).to_be_hidden()


def test_the_switch_changes_what_the_rail_lists_with_a_real_click(load):
    page = load(viewport={"width": 1440, "height": 900})
    assert len(rail(page)) == 6 and "P-03" not in rail(page)        # P-03 is Implement in the fixture
    page.get_by_role("button", name="All", exact=True).click()
    assert len(rail(page)) == 8 and "P-03" in rail(page)
    assert switch(page) == [["To decide (6)", "false"], ["All", "true"]]
    page.get_by_role("button", name=re.compile("^To decide")).click()
    assert len(rail(page)) == 6


def test_the_switch_works_from_the_keyboard(load):
    page = load(viewport={"width": 1440, "height": 900})
    page.get_by_role("button", name=re.compile("^To decide")).focus()
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.textContent") == "All"
    page.keyboard.press("Enter")
    assert len(rail(page)) == 8


def test_the_deck_keys_still_decide_and_the_count_follows(load):
    page = load(viewport={"width": 1440, "height": 900})
    assert switch(page)[0][0] == "To decide (6)"
    for key, want, n in [("a", "implement", 5), ("l", "later", 4), ("x", "dont", 3)]:
        page.keyboard.press(key)
        page.wait_for_function("k => window.__writes.length >= k", arg={"a": 1, "l": 2, "x": 3}[key])
        assert writes(page, "picks")[-1]["data"]["choice"] == want
        assert switch(page)[0][0] == "To decide (%d)" % n, key
        assert len(rail(page)) == n
    page.keyboard.press("z")
    assert switch(page)[0][0] == "To decide (4)"
    page.get_by_role("button", name="All", exact=True).click()
    assert len(rail(page)) == 8


def test_worth_a_look_switch_and_keys(load):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, "finds")
    page.keyboard.press("a")
    page.wait_for_function("window.__writes.length >= 1")
    assert switch(page)[0][0] == "To decide (4)"
    assert "F-01" not in rail(page)
    page.get_by_role("button", name="All", exact=True).click()
    assert "F-01" in rail(page)


def test_worth_a_look_all_lists_everything_so_a_skipped_tool_can_be_brought_back(load):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, "finds")
    page.get_by_role("button", name="All", exact=True).click()
    assert rail(page) == ["F-01", "F-02", "F-03", "F-04", "F-05", "F-06"]   # everything, the skipped F-03 included, so it can be brought back


def test_paywalled_waiting_and_target_remain_as_badges_on_the_card(load):
    page = load(viewport={"width": 1440, "height": 900})
    page.get_by_role("button", name="All", exact=True).click()
    tags = set()
    for pid in rail(page):
        page.locator("#dkRail .dkrow[data-id='%s']" % pid).click()
        tags |= set(page.locator("#list article.card .tag").all_inner_texts())
    assert "claude" in tags and "Paywalled" in tags, tags


# ---- how much room the controls take ----------------------------------------------------------

ROWS_JS = """() => { const sel = ['#sections .chip', '#chips .chip', '#execAll', '#dontAll'];
  const boxes = []; sel.forEach(s => document.querySelectorAll(s).forEach(e => { if (e.offsetParent === null) return; const r = e.getBoundingClientRect(); boxes.push([r.top, r.bottom]); }));
  boxes.sort((a, b) => a[0] - b[0]); const rows = [];
  boxes.forEach(b => { const last = rows[rows.length - 1]; if (last && b[0] < last[1] - 4) { last[1] = Math.max(last[1], b[1]); } else rows.push([b[0], b[1]]); });
  const bar = document.querySelector('#bar').getBoundingClientRect(), fun = document.querySelector('#dkFun').getBoundingClientRect();
  return { rows: rows.length, bar: [bar.top, bar.bottom], fun: [fun.top, fun.bottom] }; }"""


@pytest.mark.parametrize("tab", ["build", "finds"])
@pytest.mark.parametrize("width,most", [(1440, 2), (390, 4)])
def test_nothing_above_the_deck_takes_more_than_the_row_budget(load, tab, width, most):
    page = load(viewport={"width": width, "height": 900})
    go(page, tab)
    m = page.evaluate(ROWS_JS)
    assert m["rows"] <= most, (tab, width, m)


@pytest.mark.parametrize("width", [1440, 390])
def test_execute_buttons_sit_directly_under_the_switch(load, width):
    page = load(viewport={"width": width, "height": 900})
    for tab in ["build", "finds"]:
        go(page, tab)
        sw, ex = rect_of(page, "#chips"), rect_of(page, "#execAll")
        assert ex[1] >= sw[3] - 1 and ex[1] - sw[3] <= 24, (tab, width, sw, ex)   # below the switch, nothing in between


def rect_of(page, sel):
    return page.evaluate("(s) => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left, r.top, r.width, r.bottom]; }", sel)


@pytest.mark.parametrize("width", [390, 759, 761, 1440])
def test_no_sideways_scroll_with_the_new_controls(load, width):
    page = load(viewport={"width": width, "height": 900})
    for tab, _ in TABS:
        go(page, tab)
        sw = hscroll(page)
        assert sw[0] <= sw[1], (tab, width, sw)
        if tab in ("build", "finds"):
            page.get_by_role("button", name="All", exact=True).click()
            sw = hscroll(page)
            assert sw[0] <= sw[1], (tab, width, "All", sw)
