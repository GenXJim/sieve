"""Settings tab, driven only with real clicks, typing and key presses on the built page."""
import json
import re

from playwright.sync_api import expect

from conftest import FIX, writes

SAVED = json.loads((FIX / "settings.json").read_text())
GREEN = "rgb(120, 185, 147)"  # --go, #78B993
STOP = "rgb(214, 109, 99)"    # --stop, #D66D63
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


def no_settings(seed):
    seed["settings"] = {}


def settings_page(load, **kw):
    page = load(**kw)
    page.get_by_role("button", name="Settings").click()
    expect(page.locator("#settings")).to_be_visible()
    return page


def sec(page, name):
    return page.locator('#settings section[data-sec="%s"]' % name)


def err(page, name):
    return page.locator('#settings [data-err="%s"]' % name)


def bg(loc):
    """The colour once the 150ms ease has finished (the switch now eases between its two colours)."""
    loc.page.wait_for_timeout(260)
    return loc.evaluate("e => getComputedStyle(e).backgroundColor")


def save_btn(page):
    return page.get_by_role("button", name="Save settings")


def ui_state(page):
    """Read the whole form back off the DOM, the way a person sees it."""
    return page.evaluate("""() => {
      const q = (s, r) => Array.from((r || document).querySelectorAll(s));
      const sw = (e) => e.checked;
      const rows = (name) => q('#settings section[data-sec="' + name + '"] [data-row]');
      return {
        newsletters: rows('newsletters').map(r => ({name: r.dataset.name, on: sw(r.querySelector('input[role=switch]'))})),
        method: (q('#settings input[type=radio]').find(r => r.checked) || {}).value || null,
        sources: rows('sources').map(r => ({url: r.dataset.url, on: sw(r.querySelector('input[role=switch]'))})),
        dirs: rows('dirs').map(r => ({path: r.dataset.path, on: sw(r.querySelector('input[role=switch]'))})),
        safety: Object.fromEntries(q('#settings section[data-sec="safety"] input[role=switch]').map(i => [i.dataset.key, i.checked])),
      };
    }""")


def doc_view(doc):
    return {
        "newsletters": [{"name": n["name"], "on": n["on"]} for n in doc["newsletters"]],
        "method": doc["intake"]["method"],
        "sources": [{"url": s["url"], "on": s["on"]} for s in doc["sources"]],
        "dirs": [{"path": d["path"], "on": d["on"]} for d in doc["compare_dirs"]],
        "safety": doc["safety"],
    }


def last_doc(page):
    ws = writes(page, "settings")
    assert ws, "nothing was written"
    return ws[-1]["data"]


# ---- the tab ---------------------------------------------------------------

def test_settings_is_the_fourth_tab(load):
    page = load()
    names = page.locator("#sections button").all_text_contents()
    assert names == ["Build ideas", "Worth a look (6)", "Inbox (11)", "Settings"], names
    page.get_by_role("button", name="Settings").click()
    expect(page.locator("#settings")).to_be_visible()
    expect(page.locator("#list")).to_be_hidden()
    for n in ["Newsletters to read", "Where your email comes from", "Websites and changelogs", "What to compare ideas against", "Safety"]:
        expect(page.locator("#settings h2", has_text=n)).to_be_visible()
    assert page.errors == []


def test_saved_doc_fills_the_form(load):
    page = settings_page(load)
    assert ui_state(page) == doc_view(SAVED)
    chips = sec(page, "newsletters").locator(".schip").all_text_contents()
    assert chips == ["Found at the last daily check", "not checked yet", "Not found at the last daily check"]
    expect(page.locator("#sMark")).to_have_text("All changes saved")
    assert writes(page) == []  # opening the tab writes nothing
    assert "verified" not in page.locator("#settings").inner_text().lower()


def test_absent_doc_shows_defaults_marked_unsaved_and_save_writes_them(load):
    page = settings_page(load, mutate=no_settings)
    st = ui_state(page)
    assert [n["name"] for n in st["newsletters"]]  # a starter list is shown
    assert st["method"] == "gmail"
    assert len(st["sources"]) >= 4
    assert [d["path"] for d in st["dirs"]] == ["~/.claude", "~/.codex"]
    assert st["safety"] == {"trash_read": True, "free_only": True, "popup": False}
    expect(page.locator("#sMark")).to_contain_text("not saved yet")
    save_btn(page).click()
    page.wait_for_function("window.__writes.length >= 1")
    doc = last_doc(page)
    assert doc_view(doc) == st
    assert sorted(doc) == ["compare_dirs", "intake", "newsletters", "safety", "sources", "updated"]
    assert all(n["status"] == "unchecked" for n in doc["newsletters"])
    expect(page.locator("#sMark")).to_have_text("All changes saved")


# ---- toggles ---------------------------------------------------------------

def test_switch_turns_green_on_with_mouse_and_grey_off(load):
    page = settings_page(load)
    sw = page.get_by_role("switch", name="Read FutureTools")
    assert not sw.is_checked()
    off = bg(sw)
    assert off != GREEN
    sw.click()
    assert sw.is_checked()
    assert bg(sw) == GREEN
    expect(page.locator("#sMark")).to_have_text("Unsaved changes")
    sw.click()
    assert not sw.is_checked() and bg(sw) == off
    expect(page.locator("#sMark")).to_have_text("All changes saved")


def test_switch_with_space_key_and_visible_focus(load):
    page = settings_page(load)
    sw = page.get_by_role("switch", name="Read FutureTools")
    for _ in range(40):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement && document.activeElement.getAttribute('aria-label')") == "Read FutureTools":
            break
    else:
        raise AssertionError("never reached the switch by Tab")
    ring = sw.evaluate("e => { const s = getComputedStyle(e); return [s.outlineStyle, s.outlineWidth]; }")
    assert ring[0] != "none" and ring[1] != "0px", ring
    page.keyboard.press("Space")
    assert sw.is_checked() and bg(sw) == GREEN
    page.keyboard.press("Space")
    assert not sw.is_checked() and bg(sw) != GREEN


def test_touch_target_is_44px(load):
    page = settings_page(load)
    for name in ["Read TLDR", "Move read newsletters to Trash"]:
        box = page.get_by_role("switch", name=name).locator("xpath=ancestor::label[1]").bounding_box()
        assert box["width"] >= 44 and box["height"] >= 44, (name, box)
    box = page.get_by_role("button", name="Add newsletter").bounding_box()
    assert box["height"] >= 44


# ---- add / remove / validation ---------------------------------------------

def test_add_newsletter_by_button_and_by_enter(load):
    page = settings_page(load)
    box = page.get_by_label("Add a newsletter")
    box.click()
    page.keyboard.type("Ben's Bites")
    page.get_by_role("button", name="Add newsletter").click()
    expect(page.get_by_role("switch", name="Read Ben's Bites")).to_be_checked()
    assert box.input_value() == ""
    expect(page.locator("#sMark")).to_have_text("Unsaved changes")
    box.click()
    page.keyboard.type("Superhuman")
    page.keyboard.press("Enter")
    expect(page.get_by_role("switch", name="Read Superhuman")).to_be_checked()
    chips = sec(page, "newsletters").locator(".schip").all_text_contents()
    assert chips[-2:] == ["not checked yet", "not checked yet"]
    assert writes(page) == []  # nothing is written until Save
    save_btn(page).click()
    page.wait_for_function("window.__writes.length >= 1")
    names = [n["name"] for n in last_doc(page)["newsletters"]]
    assert names == ["TLDR", "The Rundown AI", "FutureTools", "Ben's Bites", "Superhuman"]


def test_newsletter_validation_inline_and_cleared_on_edit(load):
    page = settings_page(load)
    box = page.get_by_label("Add a newsletter")
    add = page.get_by_role("button", name="Add newsletter")
    add.click()
    e = err(page, "newsletters")
    expect(e).to_have_text(re.compile(r"\S"))
    assert e.evaluate("e => getComputedStyle(e).fontSize") == "13px"
    assert e.evaluate("e => getComputedStyle(e).color") == STOP
    box.click(); page.keyboard.type("  tldr ")
    page.keyboard.press("Enter")
    expect(e).to_contain_text("already")
    page.keyboard.type("x")  # editing clears it
    expect(e).to_have_text("")
    assert len(sec(page, "newsletters").locator("[data-row]").all()) == 3
    assert writes(page) == []


def test_web_address_must_be_https(load):
    page = settings_page(load)
    box = page.get_by_label("Add a web address")
    e = err(page, "sources")
    for bad in ["http://example.com/feed", "example.com", "ftp://example.com", "https://", "https:// two words"]:
        box.fill(bad)
        page.keyboard.press("Enter")
        expect(e).to_contain_text("https://")
        assert len(sec(page, "sources").locator("[data-row]").all()) == 3, bad
    box.fill("https://example.com/changelog")
    expect(e).to_have_text("")
    page.get_by_role("button", name="Add web address").click()
    row = sec(page, "sources").locator("[data-row]").last
    assert row.get_attribute("data-url") == "https://example.com/changelog"
    expect(row.get_by_role("switch")).to_be_checked()
    box.fill("https://EXAMPLE.com/changelog")
    page.keyboard.press("Enter")
    expect(e).to_contain_text("already")


def test_folder_path_rules(load):
    page = settings_page(load)
    box = page.get_by_label("Add a project folder path")
    e = err(page, "dirs")
    page.get_by_role("button", name="Add folder").click()
    expect(e).to_have_text(re.compile(r"\S"))
    for bad in ["../secrets", "~/a/../b", "a..b"]:
        box.fill(bad)
        page.keyboard.press("Enter")
        expect(e).to_contain_text("..")
    box.fill("~/.CLAUDE")
    page.keyboard.press("Enter")
    expect(e).to_contain_text("already")
    box.fill("~/work/site")
    page.keyboard.press("Enter")
    assert sec(page, "dirs").locator("[data-row]").last.get_attribute("data-path") == "~/work/site"
    assert len(sec(page, "dirs").locator("[data-row]").all()) == 4


def test_remove_an_item(load):
    page = settings_page(load)
    page.get_by_role("button", name="Remove FutureTools", exact=True).click()
    assert [n["name"] for n in ui_state(page)["newsletters"]] == ["TLDR", "The Rundown AI"]
    expect(page.locator("#sMark")).to_have_text("Unsaved changes")
    page.get_by_role("button", name="Remove Hacker News (AI search)", exact=True).click()
    assert len(ui_state(page)["sources"]) == 2
    assert writes(page) == []


# ---- email source ----------------------------------------------------------

def test_email_source_choice_by_click_and_arrow_keys(load):
    page = settings_page(load)
    assert ui_state(page)["method"] == "gmail"
    cards = page.locator("#settings section[data-sec='intake'] input[type=radio]")
    assert cards.count() == 3
    page.get_by_text("Folder of saved emails").click()
    assert ui_state(page)["method"] == "eml_folder"
    expect(page.locator("#sMark")).to_have_text("Unsaved changes")
    page.get_by_role("radio", name=re.compile("Folder of saved emails")).focus()
    page.keyboard.press("ArrowDown")
    assert ui_state(page)["method"] == "mail_app"
    expect(page.locator("#settings")).to_contain_text("Mac only")
    save_btn(page).click()
    page.wait_for_function("window.__writes.length >= 1")
    assert last_doc(page)["intake"] == {"method": "mail_app"}


# ---- save / cancel ---------------------------------------------------------

def test_save_writes_the_whole_doc_exactly_as_shown(load):
    page = settings_page(load)
    page.get_by_role("switch", name="Read FutureTools").click()
    page.get_by_role("switch", name="Daily popup").click()
    page.get_by_role("switch", name="Move read newsletters to Trash").click()
    page.get_by_label("Add a newsletter").fill("Ben's Bites")
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Remove The Rundown AI", exact=True).click()
    shown = ui_state(page)
    save_btn(page).click()
    page.wait_for_function("window.__writes.length >= 1")
    page.wait_for_timeout(200)
    ws = writes(page)
    assert len(ws) == 1
    w = ws[0]
    assert (w["op"], w["path"], w["id"]) == ("set", "settings", "main")
    doc = w["data"]
    assert doc_view(doc) == shown
    assert ISO.match(doc["updated"]) and doc["updated"] != SAVED["updated"]
    # status is Claude's field: the page carries it through and never invents one
    by = {n["name"]: n["status"] for n in doc["newsletters"]}
    assert by == {"TLDR": "found", "FutureTools": "not_found", "Ben's Bites": "unchecked"}
    for s in doc["sources"]:
        assert sorted(s) == ["id", "name", "on", "url"]
    expect(page.locator("#sMark")).to_have_text("All changes saved")
    assert ui_state(page) == shown


def test_cancel_reverts_to_the_last_saved_copy(load):
    page = settings_page(load)
    before = ui_state(page)
    page.get_by_role("switch", name="Read FutureTools").click()
    page.get_by_label("Add a newsletter").fill("Ben's Bites")
    page.keyboard.press("Enter")
    page.get_by_text("Folder of saved emails").click()
    page.get_by_role("button", name="Remove TLDR", exact=True).click()
    assert ui_state(page) != before
    page.get_by_role("button", name="Cancel").click()
    assert ui_state(page) == before
    expect(page.locator("#sMark")).to_have_text("All changes saved")
    assert writes(page) == []


def test_cancel_with_nothing_saved_returns_to_defaults(load):
    page = settings_page(load, mutate=no_settings)
    before = ui_state(page)
    page.get_by_role("switch", name="Daily popup").click()
    page.get_by_role("button", name="Cancel").click()
    assert ui_state(page) == before
    expect(page.locator("#sMark")).to_contain_text("not saved yet")


def test_read_only_view_disables_save_and_says_why(load):
    page = settings_page(load, can_write=False)
    page.get_by_role("switch", name="Daily popup").click()
    expect(save_btn(page)).to_be_disabled()
    expect(page.locator("#sMark")).to_contain_text("can only read")
    assert writes(page) == []


def test_unsaved_changes_survive_an_outside_update(load):
    page = settings_page(load)
    page.get_by_role("switch", name="Daily popup").click()
    # Claude's daily review writes a status while the page is open
    page.evaluate("""() => {
      const d = JSON.parse(JSON.stringify(window.__seed.settings.main));
      d.newsletters[1].status = 'found';
      return window.claude.use('db').then(db => db.collection('settings').doc('main').set(d));
    }""")
    page.wait_for_timeout(150)
    assert page.get_by_role("switch", name="Daily popup").is_checked()
    chips = sec(page, "newsletters").locator(".schip").all_text_contents()
    assert chips[1] == "Found at the last daily check"
    page.evaluate("window.__writes.length = 0")
    save_btn(page).click()
    page.wait_for_function("window.__writes.length >= 1")
    assert last_doc(page)["newsletters"][1]["status"] == "found"


# ---- keys ------------------------------------------------------------------

def test_inbox_keys_do_nothing_while_typing_in_settings(load):
    page = load()
    page.get_by_role("button", name=re.compile(r"^Inbox \(")).click()
    expect(page.locator("#ibRegion")).to_be_visible()
    page.get_by_role("button", name="Settings").click()
    for label in ["Add a newsletter", "Add a web address", "Add a project folder path"]:
        box = page.get_by_label(label)
        box.click()
        page.keyboard.type("bildus?")
        assert box.input_value() == "bildus?"
        box.fill("")
    assert writes(page) == []
    assert page.evaluate("document.getElementById('ibLegend').hidden") is True


def test_inbox_keys_still_work_after_visiting_settings(load):
    page = load()
    page.get_by_role("button", name="Settings").click()
    page.get_by_role("button", name=re.compile(r"^Inbox \(")).click()
    page.locator("#ibRegion").focus()
    page.keyboard.press("l")
    page.wait_for_function("window.__writes.length >= 1")
    assert writes(page)[0]["path"] == "picks"


# ---- layout ----------------------------------------------------------------

def test_phone_width_has_no_sideways_scroll(load):
    page = settings_page(load, viewport={"width": 375, "height": 800}, scheme="dark")
    page.get_by_label("Add a web address").fill("https://example.com/" + "long-path-" * 12)
    page.keyboard.press("Enter")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    expect(save_btn(page)).to_be_visible()
    assert page.errors == []


# ---- independent read-back --------------------------------------------------

def test_a_fresh_context_shows_exactly_what_was_saved(load):
    first = settings_page(load)
    first.get_by_role("switch", name="Read FutureTools").click()
    first.get_by_label("Add a project folder path").fill("~/work/site")
    first.keyboard.press("Enter")
    first.get_by_text("Mail app (Mac only)").click()
    first.get_by_label("Add a web address").fill("https://example.com/feed")
    first.keyboard.press("Enter")
    shown = ui_state(first)
    save_btn(first).click()
    first.wait_for_function("window.__writes.length >= 1")
    doc = last_doc(first)

    def reseed(seed):
        seed["settings"] = {"main": doc}

    second = settings_page(load, mutate=reseed)
    assert ui_state(second) == shown == doc_view(doc)
