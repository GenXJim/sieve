"""scripts/page_index.py: the compact index the duplicate check reads. Known answers taken from real pairs
(ids and titles as they stand on a real page on 10 Dec 2026; URLs as listed there)."""
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"

PAGE = [
    {"id": "F-13", "title": "Doop (design canvas with MCP server)", "source": {"url": "https://github.com/kgoedecke/doop"}, "batch": "5 Nov 2026"},
    {"id": "F-73", "title": "merge-risk skill (Warp, open source)", "source": {"url": "https://www.warp.dev/merge-risk"}, "batch": "11 Nov 2026"},
    {"id": "F-131", "title": "PreSkillShellCommand hook event (Claude Code v2.1.332)",
     "source": {"url": "https://github.com/anthropics/claude-code/releases.atom"}, "batch": "25 Nov 2026"},
    {"id": "P-102", "title": "Known-answer cases also run disguised as real jobs", "sources": [{"url": "https://example.org/eval"}], "batch": "20 Nov 2026"},
]


def run(tmp, *args):
    cfg = tmp / "c.json"
    cfg.write_text(json.dumps({"data_dir": str(tmp)}))
    return subprocess.run([sys.executable, "-I", str(SCRIPTS / "page_index.py"), *map(str, args)],
                          capture_output=True, text=True, env={"SIEVE_CONFIG": str(cfg), "PATH": "/usr/bin:/bin"})


def test_add_from_documents_and_ops_then_next_ids(tmp_path):
    (tmp_path / "page.json").write_text(json.dumps(PAGE))
    assert run(tmp_path, "add", tmp_path / "page.json").stdout.strip() == "indexed 4; index holds 4 rows"
    ops = [{"op": "set", "path": "proposals/P-127", "data": {"title": "Strict known-failure list", "sources": [{"url": "https://shopify.engineering/rust"}], "batch": "10 Dec 2026"}}]
    (tmp_path / "ops.json").write_text(json.dumps(ops))
    assert "index holds 5 rows" in run(tmp_path, "add", tmp_path / "ops.json").stdout
    assert run(tmp_path, "next").stdout.split() == ["P-128", "F-132"]
    rows = (tmp_path / "page-index.tsv").read_text().splitlines()
    assert rows[0].startswith("F-13\t") and rows[-1] == "P-127\tStrict known-failure list\thttps://shopify.engineering/rust\t10 Dec 2026"


def test_check_flags_real_duplicates_and_passes_real_new_items(tmp_path):
    (tmp_path / "page.json").write_text(json.dumps(PAGE))
    run(tmp_path, "add", tmp_path / "page.json")
    cands = [
        {"title": "Doop (open-source multiplayer design canvas with MCP)", "source": {"url": "https://doop.design/"}},   # dup by name
        {"title": "Warp merge-risk skill", "source": {"url": "https://www.warp.dev/blog/agent-risk-assessment-code-review"}},  # dup by title
        {"title": "Some other thing", "sources": [{"url": "http://warp.dev/merge-risk/?ref=x"}]},                       # dup by URL
        {"title": "/code-review follows REVIEW.md files", "source": {"url": "https://github.com/anthropics/claude-code/releases.atom"}},  # shared feed: new
        {"title": "Strict known-failure list for the eval and test suites", "sources": [{"url": "https://shopify.engineering/rust"}]},  # new
        {"title": "Warp merge risk skill again", "source": {"url": "https://www.warp.dev/blog/agent-risk-assessment-code-review"}},  # same as candidate 2
    ]
    (tmp_path / "c1.json").write_text(json.dumps(cands))
    out = run(tmp_path, "check", tmp_path / "c1.json").stdout
    assert "candidate 1 (Doop" in out and "F-13" in out
    assert "candidate 2 (Warp merge-risk skill): possible duplicate of F-73" in out
    assert "candidate 3 (Some other thing): possible duplicate of F-73" in out and "same URL" in out
    assert "candidate 4" not in out and "candidate 5" not in out
    assert "candidate 6 (Warp merge risk skill again): possible duplicate of candidate 2" in out
    assert out.strip().endswith("6 candidates, 5 possible duplicates")


def test_the_review_uses_the_index():
    t = (ROOT / "skills" / "sieve-daily-review" / "SKILL.md").read_text()
    assert "scripts/page_index.py\" check" in t and "scripts/page_index.py\" add" in t
