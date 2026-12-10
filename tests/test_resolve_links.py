"""scripts/resolve_links.py against a local server: one redirect chain that resolves, one tracker that refuses."""
import http.server
import json
import pathlib
import subprocess
import sys
import threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
SEEN = []


class H(http.server.BaseHTTPRequestHandler):
    def do_HEAD(self):
        SEEN.append((self.command, self.path))
        if self.path.startswith("/t/ok"):            # tracker -> second tracker hop -> article
            self.send_response(302); self.send_header("Location", "/t/hop"); self.end_headers()
        elif self.path == "/t/hop":
            self.send_response(301); self.send_header("Location", "https://example.org/article?id=1"); self.end_headers()
        elif self.path.startswith("/t/js"):
            self.send_response(302); self.send_header("Location", "javascript:alert(1)"); self.end_headers()
        else:                                          # a bot check
            self.send_response(403); self.end_headers()

    def do_GET(self):  # must never be called
        SEEN.append(("GET", self.path)); self.send_response(500); self.end_headers()

    def log_message(self, *a):
        pass


def test_resolves_chains_reports_blocks_and_never_reads_a_page(tmp_path):
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % srv.server_address[1]
    host = "127.0.0.1:%d/t/" % srv.server_address[1]
    md = tmp_path / "news-1.md"
    md.write_text("# Issue\n\nbody\n\n## Links\n- Story :: %s/t/ok1\n- Blocked :: %s/t/no\n- Bad :: %s/t/js\n"
                  "- Plain :: https://example.org/plain\n" % (base, base, base))
    SEEN.clear()
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "resolve_links.py"), str(tmp_path), "--hosts", host],
                       capture_output=True, text=True)
    srv.shutdown()
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "tracking links: 1 resolved, 1 blocked, 1 failed"
    out = md.read_text()
    assert "- Story :: https://example.org/article?id=1\n  (via %s/t/ok1)" % base in out
    assert "- Blocked :: %s/t/no\n" % base in out          # left as it was
    assert "- Plain :: https://example.org/plain" in out
    cache = json.loads((tmp_path / "links.json").read_text())
    assert cache["%s/t/no" % base] == {"url": None, "status": "blocked 403"}
    assert all(m == "HEAD" for m, _ in SEEN), SEEN           # never a GET, so no page is read
    assert ("HEAD", "/t/ok1") in SEEN and not any(p.startswith("/article") for _, p in SEEN)


def test_the_review_runs_the_resolver_and_keeps_blocks_as_blocks():
    t = (ROOT / "skills" / "sieve-daily-review" / "SKILL.md").read_text()
    assert "scripts/resolve_links.py" in t and "blocked" in t
