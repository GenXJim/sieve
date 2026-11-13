"""Fluid and on-brand: every tab, driven with real key presses, clicks, resizes and media emulation.

Measured, not described: CSS parsed for stray colours, computed styles for contrast / radii / padding /
durations, sampled frames for glide and fold, bounding boxes for layout jumps and sideways scroll."""
import json
import pathlib
import re

import pytest
from playwright.sync_api import expect

from conftest import FIX, page_source, writes

TABS = [("build", "Build ideas"), ("finds", "Worth a look"), ("inbox", "Inbox"), ("settings", "Settings")]
WIDTHS = [390, 759, 761, 1180, 1440]
CSS = re.search(r"<style>(.*?)</style>", page_source().read_text(), re.S).group(1)
CSS_NC = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)


def go(page, tab):
    name = dict(TABS)[tab]
    page.get_by_role("button", name=re.compile("^" + name)).click()
    page.wait_for_timeout(260)   # let the fade finish so sampled values are settled


def theme(page, which):
    page.evaluate("t => { if (t === 'light') document.documentElement.setAttribute('data-theme', 'light'); else document.documentElement.removeAttribute('data-theme'); }", which)


# ---- tokens in the stylesheet --------------------------------------------------------------

def blocks(css):
    """Split the stylesheet into (selector, body) at depth 0 and inside @media."""
    out, i, n = [], 0, len(css)
    stack = []
    start = 0
    while i < n:
        c = css[i]
        if c == "{":
            sel = css[start:i].strip()
            stack.append((sel, i + 1))
            start = i + 1
        elif c == "}":
            sel, b = stack.pop()
            if not any(css[b:i].count("{") for _ in [0]):
                out.append((sel, css[b:i]))
            start = i + 1
        i += 1
    return out


def test_no_hex_colour_outside_the_token_blocks():
    stray = []
    for sel, body in blocks(CSS_NC):
        if sel.startswith(":root"):
            continue
        for m in re.finditer(r"#[0-9a-fA-F]{3,8}\b", sel + "{" + body):
            stray.append((sel[:60], m.group(0)))
    assert stray == [], stray


def test_no_rgb_literals_outside_the_premium_button_block_and_tokens():
    stray = []
    for sel, body in blocks(CSS_NC):
        if sel.startswith(":root") or "premium" in sel or sel.startswith("@keyframes"):
            continue
        if re.search(r"\brgba?\(", body):
            stray.append(sel[:60])
    assert stray == [], stray


def test_svg_funnel_colours_are_token_values():
    root = "".join(b for s, b in blocks(CSS_NC) if s == ":root").upper()
    html = page_source().read_text()
    svg = re.search(r"<svg viewBox.*?</svg>", html, re.S).group(0)
    for h in set(re.findall(r"#[0-9A-Fa-f]{6}", svg)):
        assert h.upper() in root, h


def test_every_radius_is_a_radius_token():
    vals = re.findall(r"border-radius:\s*([^;}]+)", CSS_NC)
    bad = [v.strip() for v in vals if not re.match(r"^(var\(--r-[a-z]+\)|inherit)$", v.strip())]
    assert bad == [], bad
    toks = dict(re.findall(r"--(r-[a-z]+):\s*([^;]+);", CSS_NC))
    assert set(toks) >= {"r-xs", "r-md", "r-lg", "r-pill"}, toks


def test_every_font_family_resolves_to_a_font_token(load):
    page = load()
    tok = page.evaluate("""() => ['--display', '--font', '--mono'].map(k => { const p = document.createElement('span'); p.style.fontFamily = 'var(' + k + ')'; document.body.appendChild(p);
        const f = getComputedStyle(p).fontFamily; p.remove(); return f; })""")
    for tab, _ in TABS:
        go(page, tab)
        fams = page.evaluate("""() => { const out = new Set();
            document.querySelectorAll('body *').forEach(e => { if (e.closest('svg') || e.closest('[hidden]')) return;
              if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) return;
              out.add(getComputedStyle(e).fontFamily); }); return [...out]; }""")
        assert set(fams) <= set(tok), (tab, set(fams) - set(tok))


def test_headings_are_barlow_condensed_uppercase_on_every_tab(load):
    page = load()
    for tab, _ in TABS:
        go(page, tab)
        hs = page.evaluate("""() => [...document.querySelectorAll('h1, h2, .fundone, .dkval')].filter(e => e.offsetParent !== null)
            .map(e => { const s = getComputedStyle(e); return [e.className || e.tagName, s.fontFamily, s.textTransform]; })""")
        assert hs, tab
        for name, fam, tt in hs:
            assert "Barlow Condensed" in fam and tt == "uppercase", (tab, name, fam, tt)


# ---- panels, spacing, buttons ---------------------------------------------------------------

PANELS = "article.card, .scard, .dkend, .ibempty"
STRIPS = ".fun, .ibreason, .iblegend, .dktile, .note"


def test_panels_share_radius_and_padding_on_every_tab(load):
    page = load(viewport={"width": 1440, "height": 900})
    seen = set()
    for tab, _ in TABS:
        go(page, tab)
        if tab == "inbox":
            page.keyboard.press("?")
        for sel, pads in [(PANELS, ("20px",)), (STRIPS, ("12px",))]:
            got = page.evaluate("""(sel) => [...document.querySelectorAll(sel)].filter(e => e.offsetParent !== null).map(e => {
                const s = getComputedStyle(e); return [e.className.split(' ')[0] || e.tagName, s.borderTopLeftRadius, s.paddingLeft, s.paddingTop]; })""", sel)
            for name, rad, pl, pt in got:
                seen.add(name)
                assert rad in ("10px", "8px"), (tab, name, rad)
                assert pl in pads and pl == pt, (tab, name, pl, pt)
        rail = page.evaluate("[...document.querySelectorAll('.rail')].filter(e => e.offsetParent !== null).map(e => getComputedStyle(e).borderTopLeftRadius)")
        assert all(r == "10px" for r in rail), rail
    assert {"card", "scard", "fun", "dktile"} <= seen, seen


def test_panel_padding_is_16_and_strips_12_at_phone_width(load):
    page = load(viewport={"width": 390, "height": 844})
    for tab, _ in TABS:
        go(page, tab)
        got = page.evaluate("""(sel) => [...document.querySelectorAll(sel)].filter(e => e.offsetParent !== null).map(e => [e.className.split(' ')[0], getComputedStyle(e).paddingLeft])""", PANELS)
        assert got and all(p == "16px" for _, p in got), (tab, got)
        got = page.evaluate("""(sel) => [...document.querySelectorAll(sel)].filter(e => e.offsetParent !== null).map(e => [e.className.split(' ')[0], getComputedStyle(e).paddingLeft])""", STRIPS)
        assert got and all(p == "12px" for _, p in got), (tab, got)


def test_buttons_have_one_height_and_one_radius_and_chips_one_height(load):
    page = load(viewport={"width": 1440, "height": 900})
    for tab, _ in TABS:
        go(page, tab)
        got = page.evaluate("""() => [...document.querySelectorAll('button.pickbtn, button.askbtn, button.ibbtn')].filter(e => e.offsetParent !== null)
            .map(e => [e.className, Math.round(e.getBoundingClientRect().height), getComputedStyle(e).borderTopLeftRadius])""")
        for cls, h, r in got:
            assert h == 44 and r == "8px", (tab, cls, h, r)
        tabs = page.evaluate("[...document.querySelectorAll('#sections .chip')].map(e => Math.round(e.getBoundingClientRect().height))")
        assert set(tabs) == {44}, (tab, tabs)
        filt = page.evaluate("[...document.querySelectorAll('#chips .chip')].map(e => Math.round(e.getBoundingClientRect().height))")
        assert len(set(filt)) <= 1 and (not filt or filt[0] == 44), (tab, filt)   # was 36: the To decide / All switch now has the tabs' height


# ---- contrast -------------------------------------------------------------------------------

CONTRAST_JS = r"""() => {
  const parse = (s) => { const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const over = (top, bot) => { const a = top[3]; return [top[0] * a + bot[0] * (1 - a), top[1] * a + bot[1] * (1 - a), top[2] * a + bot[2] * (1 - a), 1]; };
  const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const page = parse(getComputedStyle(document.body).backgroundColor);
  const stops = (img) => { /* linear-gradient(angle, c [pos], ...) -> [[pos 0..1, rgb]] with unspecified positions spread evenly */
    const inner = img.slice(img.indexOf('(') + 1, img.lastIndexOf(')'));
    const parts = inner.split(/,(?![^(]*\))/).map((x) => x.trim()).filter((x) => /rgb/.test(x));
    const st = parts.map((x) => { const c = parse(x), m = x.match(/\)\s*([\d.]+)%/); return [m ? parseFloat(m[1]) / 100 : null, c]; });
    st[0][0] = st[0][0] == null ? 0 : st[0][0]; st[st.length - 1][0] = st[st.length - 1][0] == null ? 1 : st[st.length - 1][0];
    for (let i = 1; i < st.length - 1; i++) if (st[i][0] == null) { let j = i; while (st[j][0] == null) j++; st[i][0] = st[i - 1][0] + (st[j][0] - st[i - 1][0]) / (j - i + 1); }
    return st;
  };
  const at = (st, t) => { for (let i = 1; i < st.length; i++) if (t <= st[i][0] || i === st.length - 1) { const a = st[i - 1], b = st[i], u = Math.max(0, Math.min(1, (t - a[0]) / ((b[0] - a[0]) || 1))); return [0, 1, 2, 3].map((k) => a[1][k] + (b[1][k] - a[1][k]) * u); } };
  const bgCandidates = (e) => {
    /* walk up collecting layers until an opaque one. A vertical gradient is sampled only where the glyphs sit (the text's own box). */
    let layers = [], n = e;
    while (n && n.nodeType === 1) {
      const s = getComputedStyle(n);
      if (s.backgroundImage && s.backgroundImage.indexOf('linear-gradient') >= 0) {
        const r = document.createRange(), tn = [...e.childNodes].filter((x) => x.nodeType === 3 && x.textContent.trim()); r.setStartBefore(tn[0]); r.setEndAfter(tn[tn.length - 1]); const tb = r.getBoundingClientRect(), nb = n.getBoundingClientRect(), st = stops(s.backgroundImage);
        const f0 = (tb.top - nb.top) / nb.height, f1 = (tb.bottom - nb.top) / nb.height, g = [];
        for (let k = 0; k <= 4; k++) g.push(at(st, f0 + (f1 - f0) * k / 4));
        layers.push({ grad: g }); break;
      }
      const c = parse(s.backgroundColor);
      if (c && c[3] > 0) { layers.push({ c }); if (c[3] === 1) break; }
      n = n.parentElement;
    }
    let bases = [page];
    for (let i = layers.length - 1; i >= 0; i--) {
      const L = layers[i];
      if (L.grad) bases = L.grad.map((g) => over(g, bases[0]));
      else bases = bases.map((b) => over(L.c, b));
    }
    return bases;
  };
  const opac = (e) => { let o = 1; for (let n = e; n && n.nodeType === 1; n = n.parentElement) o *= parseFloat(getComputedStyle(n).opacity); return o; };
  const out = [];
  document.querySelectorAll('body *').forEach((e) => {
    if (e.closest('svg') || e.closest('[hidden]') || e.closest('.sr') || e.offsetParent === null && getComputedStyle(e).position !== 'fixed') return;
    if (e.disabled || e.closest('button:disabled') || e.closest('[aria-disabled=true]')) return;
    if (!([...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()))) return;
    const s = getComputedStyle(e), fg = parse(s.color); if (!fg) return;
    const o = opac(e);
    let worst = 99;
    bgCandidates(e).forEach((b) => { const f = over([fg[0], fg[1], fg[2], fg[3] * o], b); worst = Math.min(worst, ratio(f, b)); });
    out.push([e.tagName.toLowerCase() + '.' + (e.className || '').toString().split(' ')[0], (e.textContent || '').trim().slice(0, 28), Math.round(worst * 100) / 100, s.fontSize]);
  });
  return out;
}"""


def contrast_failures(page):
    rows = page.evaluate(CONTRAST_JS)
    assert len(rows) > 15
    return [r for r in rows if r[2] < 4.5]


@pytest.mark.parametrize("mode", ["dark", "light"])
@pytest.mark.parametrize("tab", [t for t, _ in TABS])
def test_text_contrast_is_at_least_4_5_on_every_tab(load, tab, mode):
    page = load(viewport={"width": 1440, "height": 900})
    theme(page, mode)
    go(page, tab)
    assert contrast_failures(page) == []


@pytest.mark.parametrize("mode", ["dark", "light"])
def test_contrast_holds_on_decided_and_hover_states(load, mode):
    page = load(viewport={"width": 1440, "height": 900})
    theme(page, mode)
    # a Don't, a Later and an Implement shown on the deck, then the end screen
    for key in ["x", "l", "a"]:
        page.keyboard.press(key)
    page.get_by_role("button", name="All", exact=True).click()   # decided ideas leave To decide; All is where they are looked at
    for pid in ["P-02", "P-03", "P-07"]:
        page.locator("#dkRail .dkrow[data-id='%s']" % pid).click()
        page.wait_for_timeout(250)
        assert contrast_failures(page) == [], pid
    go(page, "finds")
    page.locator("#dkRail .dkrow").first.click()
    page.get_by_role("button", name="Build our own").click()
    page.wait_for_timeout(300)
    assert contrast_failures(page) == []


# ---- the stylesheet's motion budget -----------------------------------------------------------

def test_the_only_keyframes_are_the_card_the_tab_the_dot_the_counter_and_the_premium_ring():
    names = set(re.findall(r"@keyframes\s+([\w-]+)", CSS_NC))
    assert names == {"dk-drop", "dk-tick", "fx-card", "fx-tab", "premium-ring-rotate"}, names
    infinite = [sel[:50] for sel, body in blocks(CSS_NC) if "infinite" in body]
    assert len(infinite) == 1 and "premium-button" in infinite[0], infinite


DURATIONS_JS = """() => {
  const sec = (v) => v.split(',').map((x) => { x = x.trim(); return x.endsWith('ms') ? parseFloat(x) / 1000 : parseFloat(x); });
  const out = [];
  document.querySelectorAll('body *, body').forEach((e) => {
    for (const ps of ['', '::before', '::after', '::details-content']) {
      const s = getComputedStyle(e, ps || null);
      const td = sec(s.transitionDuration), dl = sec(s.transitionDelay), ad = sec(s.animationDuration), an = s.animationName.split(',').map((x) => x.trim());
      const it = s.animationIterationCount.split(',').map((x) => x.trim());
      out.push([e.tagName.toLowerCase() + '.' + (e.className || '').toString().split(' ')[0] + ps, Math.max(...td), Math.max(...dl), an, ad, it, s.transitionProperty]);
    }
  });
  return out;
}"""


def test_declared_transition_and_animation_durations_stay_inside_the_limits(load):
    page = load(viewport={"width": 1440, "height": 900})
    for tab, _ in TABS:
        go(page, tab)
        for name, td, dl, an, ad, it, prop in page.evaluate(DURATIONS_JS):
            assert td <= 0.22 and dl <= 0.05, (tab, name, td, dl, prop)
            for n, d, i in zip(an, ad, it):
                if n == "none":
                    continue
                if n == "premium-ring-rotate":
                    assert i == "infinite" and "premium-button-ring" in name, (name, n)
                    continue
                assert i == "1", (tab, name, n, i)
                if n in ("dk-drop", "dk-tick"):
                    continue
                assert d <= 0.22, (tab, name, n, d)


def test_the_gold_dot_drop_is_the_only_animation_over_220ms_and_runs_once(load):
    page = load(viewport={"width": 1440, "height": 900})
    page.keyboard.press("a")
    page.wait_for_function("document.getAnimations().some(a => a.animationName === 'dk-drop')")
    longs = page.evaluate("""() => document.getAnimations().filter(a => a.effect.getComputedTiming().duration > 220)
        .map(a => [a.animationName, a.effect.getComputedTiming().iterations])""")
    assert sorted(x[0] for x in longs) == ["dk-drop", "dk-tick"] or [x[0] for x in longs] == ["dk-drop"], longs
    assert all(x[1] == 1 for x in longs), longs


def test_nothing_loops_at_rest_and_nothing_runs_at_load(load):
    page = load(viewport={"width": 1440, "height": 900})
    assert page.evaluate("document.getAnimations().length") == 0
    for tab, _ in TABS:
        go(page, tab)
        assert page.evaluate("document.getAnimations().length") == 0, tab


# ---- motion that is actually there ----------------------------------------------------------

def test_advancing_a_card_fades_and_slides_in_under_220ms(load):
    page = load(viewport={"width": 1440, "height": 900})
    page.keyboard.press("a")
    info = page.evaluate("""() => { const a = document.getAnimations().filter(x => x.animationName === 'fx-card');
        return a.map(x => [x.effect.getComputedTiming().duration, x.effect.target.tagName, getComputedStyle(x.effect.target).opacity]); }""")
    assert info, "no card animation after pressing A"
    assert all(d <= 220 for d, _, _ in info), info
    assert any(float(o) < 1 for _, _, o in info), info    # caught mid-flight: it did not snap
    page.wait_for_timeout(300)
    assert page.evaluate("document.getAnimations().length") <= 2  # only the gold dot moment may remain


def test_switching_tabs_fades_the_incoming_view_in_under_180ms(load):
    page = load(viewport={"width": 1440, "height": 900})
    for tab, name in TABS[1:] + TABS[:1]:
        page.get_by_role("button", name=re.compile("^" + name)).click()
        info = page.evaluate("""() => document.getAnimations().filter(x => x.animationName === 'fx-tab')
            .map(x => x.effect.getComputedTiming().duration)""")
        assert info and max(info) <= 180, (tab, info)
        page.wait_for_timeout(250)


def test_rail_highlight_glides_between_rows(load):
    page = load(viewport={"width": 1440, "height": 900})
    page.evaluate("""() => { window.__ys = []; const g = document.querySelector('#dkRail .dkglide');
        const tick = () => { window.__ys.push(Math.round(g.getBoundingClientRect().top * 10) / 10); if (window.__ys.length < 40) requestAnimationFrame(tick); };
        window.__tick = tick; }""")
    start = page.evaluate("document.querySelector('#dkRail .dkglide').getBoundingClientRect().top")
    page.keyboard.press("j")
    page.evaluate("window.__tick()")
    page.wait_for_timeout(500)
    ys = page.evaluate("window.__ys")
    end = page.evaluate("document.querySelector('#dkRail .dkglide').getBoundingClientRect().top")
    assert end > start + 20, (start, end)
    mid = [y for y in ys if start + 2 < y < end - 2]
    assert mid, ("highlight jumped", ys)
    cur = page.evaluate("document.querySelector('#dkRail .dkrow[aria-current=true]').getBoundingClientRect().top")
    assert abs(end - cur) <= 6, (end, cur)
    assert page.evaluate("parseFloat(getComputedStyle(document.querySelector('#dkRail .dkglide')).transitionDuration)") <= 0.22


def test_details_fold_animates_height_and_ends_fully_open(load):
    page = load(viewport={"width": 1440, "height": 900})
    page.evaluate("""() => { const d = document.querySelector('#list details.dkfold'); window.__hs = []; window.__d = d; }""")
    closed = page.evaluate("window.__d.getBoundingClientRect().height")
    page.locator("#list details.dkfold > summary").click()
    page.evaluate("""() => { const t0 = performance.now(); const f = () => { window.__hs.push([Math.round(performance.now() - t0), Math.round(window.__d.getBoundingClientRect().height)]); if (performance.now() - t0 < 450) requestAnimationFrame(f); }; f(); }""")
    page.wait_for_timeout(600)
    hs = page.evaluate("window.__hs")
    full = hs[-1][1]
    assert full > closed + 40, (closed, full)
    mid = [h for t, h in hs if closed + 3 < h < full - 3]
    assert mid, ("fold snapped", hs)
    settled = [t for t, h in hs if h >= full - 1]
    assert settled and settled[0] <= 320, hs
    assert page.evaluate("getComputedStyle(window.__d, '::details-content').transitionDuration") != "0s"


def test_switch_knob_eases_across(load):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, "settings")
    sw = page.locator("#settings input.swi").first
    page.evaluate("""() => { window.__xs = []; const i = document.querySelector('#settings input.swi');
        window.__t = () => { window.__xs.push(new DOMMatrix(getComputedStyle(i, '::after').transform).m41); if (window.__xs.length < 30) requestAnimationFrame(window.__t); }; }""")
    before = sw.is_checked()
    sw.click()
    page.evaluate("window.__t()")
    page.wait_for_timeout(400)
    xs = page.evaluate("window.__xs")
    lo, hi = (0, 20) if not before else (20, 0)
    assert any(min(lo, hi) + 1 < x < max(lo, hi) - 1 for x in xs), xs
    assert sw.is_checked() != before
    assert page.evaluate("parseFloat(getComputedStyle(document.querySelector('#settings input.swi')).transitionDuration)") > 0


def test_buttons_keep_the_premium_ring_that_rotates_on_hover(load):
    page = load(viewport={"width": 1440, "height": 900})
    b = page.locator("#list .pickbtn").first
    b.hover()
    page.wait_for_timeout(100)
    names = page.evaluate("document.getAnimations().map(a => a.animationName)")
    assert "premium-ring-rotate" in names, names
    assert page.locator("#list .pickbtn .premium-button-ring").count() >= 1


# ---- reduced motion -------------------------------------------------------------------------

@pytest.mark.parametrize("tab", [t for t, _ in TABS])
def test_reduced_motion_zeroes_every_transition_and_animation(load, tab):
    page = load(viewport={"width": 1440, "height": 900})
    page.emulate_media(reduced_motion="reduce")
    go(page, tab)
    rows = page.evaluate(DURATIONS_JS)
    bad = [(n, td, an) for n, td, dl, an, ad, it, prop in rows if td > 0 or any(a != "none" for a in an)]
    assert bad == [], bad[:5]


def test_reduced_motion_no_animation_after_real_gestures(load):
    page = load(viewport={"width": 1440, "height": 900})
    page.emulate_media(reduced_motion="reduce")
    page.keyboard.press("a"); page.keyboard.press("j")
    page.locator("#list details.dkfold > summary").click()
    page.locator("#list article.card button:visible").first.hover()      # :visible, since a More button that has nothing to expand is hidden and now comes first
    for tab, name in TABS:
        page.get_by_role("button", name=re.compile("^" + name)).click()
        assert page.evaluate("document.getAnimations().length") == 0, tab
    go(page, "settings")
    page.locator("#settings input.swi").first.click()
    assert page.evaluate("document.getAnimations().length") == 0
    # the fold opens in one step: the height after the click is already the final height
    go(page, "build")
    page.locator("#list details.dkfold > summary").click()
    h1 = page.evaluate("document.querySelector('#list details.dkfold').getBoundingClientRect().height")
    page.wait_for_timeout(300)
    h2 = page.evaluate("document.querySelector('#list details.dkfold').getBoundingClientRect().height")
    assert h1 == h2


# ---- focus rings ----------------------------------------------------------------------------

@pytest.mark.parametrize("tab", [t for t, _ in TABS])
def test_every_focusable_thing_shows_a_ring_when_reached_by_keyboard(load, tab):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, tab)
    page.locator("h1").click()
    seen, bad = set(), []
    for _ in range(60):
        page.keyboard.press("Tab")
        r = page.evaluate("""() => { const e = document.activeElement; if (!e || e === document.body) return null;
            const s = getComputedStyle(e); return [e.tagName + '.' + (e.className || '').toString().split(' ')[0], s.outlineStyle, parseFloat(s.outlineWidth), s.outlineColor]; }""")
        if r is None:
            continue
        seen.add(r[0])
        if r[1] in ("none", "hidden") or r[2] < 2:
            bad.append(r)
    assert bad == [], bad
    assert len(seen) >= 3, seen


# ---- layout ---------------------------------------------------------------------------------

def hscroll(page):
    return page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")


@pytest.mark.parametrize("width", WIDTHS)
def test_no_sideways_scroll_on_any_tab(load, width):
    page = load(viewport={"width": width, "height": 900})
    for tab, _ in TABS:
        go(page, tab)
        sw = hscroll(page)
        assert sw[0] <= sw[1], (tab, width, sw)
        for s in page.locator("#deck summary:visible, #inbox summary:visible").all()[:3]:
            s.click()
        sw = hscroll(page)
        assert sw[0] <= sw[1], (tab, width, "folds open", sw)
    go(page, "inbox")
    page.keyboard.press("?")
    assert hscroll(page)[0] <= hscroll(page)[1]


def rect(page, sel):
    return page.evaluate("(s) => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return [Math.round(r.top + scrollY), Math.round(r.height), Math.round(r.left), Math.round(r.width)]; }", sel)


@pytest.mark.parametrize("width", [390, 1440])
def test_deciding_on_build_ideas_moves_nothing(load, width):
    page = load(viewport={"width": width, "height": 900})
    before = {s: rect(page, s) for s in ["#dkRail", "#dkMain", "#dkFun"]}
    for key in ["a", "l", "x", "a", "l", "x"]:
        page.keyboard.press(key)
        page.wait_for_timeout(260)
        after = {s: rect(page, s) for s in before}
        if rect(page, "#dkEnd:not([hidden])") is not None and not page.locator("#list article.card").count():
            break
        assert after == before, (key, before, after)


@pytest.mark.parametrize("width", [390, 1440])
def test_deciding_on_worth_a_look_moves_nothing(load, width):
    page = load(viewport={"width": width, "height": 900})
    go(page, "finds")
    before = {s: rect(page, s) for s in ["#dkRail", "#dkMain", "#dkFun"]}
    for key in ["a", "l", "b"]:
        page.keyboard.press(key)
        page.wait_for_timeout(260)
        after = {s: rect(page, s) for s in before}
        assert after == before, (key, before, after)


@pytest.mark.parametrize("width", [390, 1440])
def test_deciding_in_the_inbox_moves_nothing(load, width):
    page = load(viewport={"width": width, "height": 900})
    go(page, "inbox")
    sel = ["#ibRail", "#ibRegion", "#dkFun"]
    before = {s: rect(page, s) for s in sel}
    for key in ["i", "d", "l", "i"]:
        page.keyboard.press(key)
        page.wait_for_timeout(260)
        after = {s: rect(page, s) for s in sel}
        assert after == before, (key, before, after)


def test_mouse_decision_on_a_find_keeps_the_stage_height(load):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, "finds")
    before = rect(page, "#dkMain")
    page.get_by_role("button", name="Build our own").click()
    page.wait_for_timeout(300)
    assert rect(page, "#dkMain") == before


def test_wide_screens_put_details_in_a_side_column_and_narrow_ones_stack_them(load):
    page = load(viewport={"width": 1440, "height": 900})
    m, s = rect(page, "#list article.card > .cmain"), rect(page, "#list article.card > .cside")
    assert s[2] >= m[2] + m[3] - 1 and abs(s[0] - m[0]) < 4, (m, s)
    card = rect(page, "#list article.card")
    assert card[3] > 800   # the card really uses the width: wrap is no longer 860
    page.set_viewport_size({"width": 1100, "height": 900})
    page.wait_for_timeout(300)
    m, s = rect(page, "#list article.card > .cmain"), rect(page, "#list article.card > .cside")
    assert s[0] >= m[0] + m[1] - 1, (m, s)


# ---- the funnel and the deck on every tab ------------------------------------------------------

def test_funnel_header_is_carried_across_all_four_tabs(load):
    page = load(viewport={"width": 1440, "height": 900})
    for tab, _ in TABS:
        go(page, tab)
        expect(page.locator("#dkFun")).to_be_visible()
        assert page.locator("#dkFun svg circle[fill='#EFD36D']").count() == 1
    go(page, "finds")
    expect(page.locator("#dkDone")).to_have_text("1 of 6 decided")        # F-03 skipped in the fixture
    page.keyboard.press("a")
    expect(page.locator("#dkDone")).to_have_text("2 of 6 decided")
    go(page, "inbox")
    expect(page.locator("#dkDone")).to_have_text("4 of 14 decided")       # 2 ideas + F-03 + F-01 (just tried)
    go(page, "settings")
    line = re.sub(r"\s+", " ", page.locator("#dkLine").inner_text())
    assert line == "2 newsletters · 2 websites · 2 folders", line
    expect(page.locator("#dkDone")).to_have_text("All changes saved")


def test_worth_a_look_has_a_rail_and_one_large_card(load):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, "finds")
    rows = page.locator("#dkRail .dkrow").evaluate_all("els => els.map(e => e.dataset.id)")
    assert rows == ["F-01", "F-02", "F-04", "F-05", "F-06"]
    expect(page.locator("#list article.card")).to_have_count(1)
    assert page.locator("#list article.card .id").inner_text() == "F-01"
    page.locator("#dkRail .dkrow[data-id='F-05']").click()
    assert page.locator("#list article.card .id").inner_text() == "F-05"
    assert page.locator("#dkRail .dkrow[aria-current='true']").get_attribute("data-id") == "F-05"
    l, c = rect(page, "#dkRail"), rect(page, "#list article.card")
    assert l[2] + l[3] <= c[2]


def test_keys_on_worth_a_look_decide_advance_undo_and_move(load):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, "finds")
    cur = lambda: page.locator("#list article.card .id").inner_text()
    page.keyboard.press("a")
    page.wait_for_function("window.__writes.length >= 1")
    w = writes(page, "findpicks")[-1]
    assert (w["op"], w["id"], w["data"]["choice"]) == ("set", "F-01", "try")
    assert cur() == "F-02"
    page.keyboard.press("l")
    page.wait_for_function("window.__writes.length >= 2")
    w = writes(page, "findpicks")[-1]
    assert (w["id"], w["data"]["choice"]) == ("F-02", "later")
    assert cur() == "F-04"
    page.keyboard.press("x")
    page.wait_for_function("window.__writes.length >= 3")
    w = writes(page, "findpicks")[-1]
    assert (w["id"], w["data"]["choice"]) == ("F-04", "skip")
    page.keyboard.press("b")
    page.wait_for_function("window.__writes.length >= 4")
    w = writes(page, "findpicks")[-1]
    assert (w["id"], w["data"]["choice"], w["data"]["exec"]) == ("F-05", "own", "requested")
    page.keyboard.press("z")
    page.wait_for_function("window.__writes.length >= 5")
    w = writes(page, "findpicks")[-1]
    assert (w["op"], w["id"]) == ("delete", "F-05")
    assert cur() == "F-05"
    page.keyboard.press("k")
    assert cur() == "F-05"            # F-01, F-02 and F-04 are decided and have left To decide, so F-05 is the first one and K stops there
    n = len(writes(page))
    page.keyboard.press("j"); page.keyboard.press("ArrowDown"); page.keyboard.press("ArrowUp")
    page.wait_for_timeout(150)
    assert len(writes(page)) == n


def test_a_mouse_decision_on_a_find_stays_on_the_card_to_show_the_outcome(load):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, "finds")
    page.get_by_role("button", name="Later", exact=True).click()
    page.wait_for_function("window.__writes.length >= 1")
    assert page.locator("#list article.card .id").inner_text() == "F-01"
    expect(page.locator("#list article.card")).to_contain_text("Your decision")
    assert page.locator("#dkRail .dkrow[data-id='F-01']").get_attribute("data-state") == "decided"


def test_worth_a_look_keys_are_inert_while_typing_and_in_a_read_only_view(load):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, "finds")
    page.evaluate("var i = document.createElement('input'); i.id='probe'; document.body.appendChild(i)")
    page.locator("#probe").click()
    page.keyboard.type("axlzbjk")
    page.wait_for_timeout(100)
    assert writes(page) == []
    page2 = load(viewport={"width": 1440, "height": 900}, can_write=False)
    go(page2, "finds")
    page2.keyboard.press("a")
    page2.wait_for_timeout(150)
    assert writes(page2) == []


def test_inbox_is_a_rail_and_one_card_with_the_deck_keys_as_aliases(load):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, "inbox")
    rows = page.locator("#ibRail .dkrow").evaluate_all("els => els.map(e => e.dataset.id)")
    assert len(rows) == 11 and rows[0] == "P-01" and "F-01" in rows
    cur = lambda: page.locator("#ibRegion article .id").first.inner_text()
    assert cur() == "P-01"
    page.keyboard.press("a")
    page.wait_for_function("window.__writes.length >= 1")
    w = writes(page)[-1]
    assert (w["path"], w["id"], w["data"]["choice"]) == ("picks", "P-01", "implement")
    page.keyboard.press("x")
    page.wait_for_function("window.__writes.length >= 2")
    assert writes(page)[-1]["data"]["choice"] == "dont"
    assert cur() == "P-04"
    page.keyboard.press("z")
    page.wait_for_function("window.__writes.some(w => w.op === 'delete')")
    assert cur() == "P-02"
    page.locator("#ibRail .dkrow[data-id='P-06']").click()
    assert cur() == "P-06"
    page.keyboard.press("j")
    assert cur() == "P-02"            # J is Skip for now: P-06 goes to the back; P-02 (put back by Z) is still in front
    page.keyboard.press("k")
    assert cur() == "P-06"            # K brings the one skipped last back to the front
    expect(page.locator("#ibRail .dkrow[aria-current='true']")).to_have_attribute("data-id", "P-06")


def test_settings_keeps_the_form_and_wears_the_deck_header(load):
    page = load(viewport={"width": 1440, "height": 900})
    go(page, "settings")
    h = page.locator("#settings section.scard h2").first
    ff, tt = h.evaluate("e => [getComputedStyle(e).fontFamily, getComputedStyle(e).textTransform]")
    assert "Barlow Condensed" in ff and tt == "uppercase"
    # the header strip: each panel names how many entries are switched on
    expect(page.locator("#settings section[data-sec='newsletters'] .scount")).to_have_text("2 on")
    page.locator("#settings section[data-sec='newsletters'] input.swi").first.click()
    expect(page.locator("#settings section[data-sec='newsletters'] .scount")).to_have_text("1 on")
    expect(page.locator("#dkDone")).to_have_text("Unsaved changes")
    page.get_by_role("button", name="Save settings").click()
    page.wait_for_function("window.__writes.some(w => w.path === 'settings')")
    expect(page.locator("#dkDone")).to_have_text("All changes saved")


def test_light_theme_screens_are_readable_and_use_the_light_tokens(load):
    page = load(viewport={"width": 1440, "height": 900})
    theme(page, "light")
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(244, 242, 236)"
    for tab, _ in TABS:
        go(page, tab)
        funnel = page.evaluate("""() => { const s = document.querySelector('#dkFun svg path'); return getComputedStyle(s).stroke; }""")
        assert funnel == "rgb(91, 100, 112)", (tab, funnel)
