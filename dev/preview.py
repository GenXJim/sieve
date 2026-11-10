"""Local preview: serves the page with the fake claude.ai and sample data so you can look at it and restyle it.
Run: python3 dev/preview.py   then open http://127.0.0.1:18791
The page file is re-read on every reload, so edits to page/siphon.html show immediately."""
import http.server, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
def j(n): return json.loads((FIX / n).read_text())

def build():
    seed = {"proposals": {p["id"]: p for p in j("proposals.json")}, "picks": j("picks.json"),
            "finds": {f["id"]: f for f in j("finds.json")}, "findpicks": j("findpicks.json"), "threads": j("threads.json"), "settings": {"main": j("settings.json")}}
    head = ('<!doctype html><html><head><meta charset=utf8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover">'
            '<script>window.__seed=%s;</script><script>%s</script></head><body>\n' % (json.dumps(seed), (ROOT / "tests" / "mock_claude.js").read_text()))
    return (head + (ROOT / "page" / "siphon.html").read_text() + "\n</body></html>\n").encode()

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = (ROOT / "dev" / "settings-sketch.html").read_bytes() if self.path.startswith("/sketch") else build()
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass

if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", 18791), H).serve_forever()
