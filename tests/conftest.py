"""Harness: wraps the page in a skeleton, loads it in system Chrome with a fake
claude.ai capability object, and blocks every non-file request."""
import json
import os
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
MOCK = ROOT / "tests" / "mock_claude.js"
SKELETON_HEAD = ('<!doctype html><html><head><meta charset=utf8><meta name=viewport '
                 'content="width=device-width,initial-scale=1,viewport-fit=cover"></head><body>\n')
SKELETON_TAIL = "\n</body></html>\n"


def page_source() -> pathlib.Path:
    """SIPHON_PAGE overrides which page file is under test."""
    return pathlib.Path(os.environ.get("SIPHON_PAGE") or ROOT / "page" / "siphon.html")


def load_seed() -> dict:
    def j(n):
        return json.loads((FIX / n).read_text())
    return {
        "proposals": {p["id"]: p for p in j("proposals.json")},
        "picks": j("picks.json"),
        "finds": {f["id"]: f for f in j("finds.json")},
        "findpicks": j("findpicks.json"),
        "threads": j("threads.json"),
        "settings": {"main": j("settings.json")},
    }


@pytest.fixture(scope="session")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api", reason="playwright is not installed")
    pw = sync_api.sync_playwright().start()
    try:
        b = pw.chromium.launch(channel="chrome")
    except Exception as e:  # system Chrome missing or not launchable
        pw.stop()
        pytest.skip("system Chrome (channel=chrome) is unavailable: %s" % str(e).splitlines()[0])
    yield b
    b.close()
    pw.stop()


@pytest.fixture(scope="session")
def page_file(tmp_path_factory):
    src = page_source().read_text()
    out = tmp_path_factory.mktemp("page") / "index.html"
    out.write_text(SKELETON_HEAD + src + SKELETON_TAIL)
    return out


@pytest.fixture
def load(browser, page_file):
    """load(viewport=None, scheme='light', mutate=None, wait=True, can_write=True) -> Page."""
    contexts = []

    def _load(viewport=None, scheme="light", mutate=None, wait=True, can_write=True):
        seed = load_seed()
        if mutate:
            mutate(seed)
        ctx = browser.new_context(viewport=viewport or {"width": 1100, "height": 900}, color_scheme=scheme,
                                  reduced_motion="no-preference")
        contexts.append(ctx)
        blocked = []

        def gate(route):
            if route.request.url.startswith("file://"):
                route.continue_()
            else:
                blocked.append(route.request.url)
                route.abort()

        ctx.route("**/*", gate)
        ctx.add_init_script("window.__seed = %s; window.__canWrite = %s;" % (json.dumps(seed), "true" if can_write else "false"))
        ctx.add_init_script(path=str(MOCK))
        page = ctx.new_page()
        page.errors = []
        page.blocked = blocked
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.goto(page_file.as_uri())
        if wait:
            page.wait_for_selector("#list article.card, #dkEnd:not([hidden]), #empty:not([hidden])")
        return page

    yield _load
    for c in contexts:
        c.close()


def writes(page, path=None):
    ws = page.evaluate("window.__writes")
    return [w for w in ws if path is None or w["path"] == path]
