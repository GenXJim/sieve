"""Turn tracking links in parsed issues into the article address they point to.

usage: python3 -I resolve_links.py PARSED_DIR [--hosts host1,host2]

Some newsletters (Beehiiv-hosted ones, for example) wrap every link in a
tracker whose address cannot be decoded locally. For each "- text :: URL" line
under "## Links" in PARSED_DIR/*.md whose host is a tracker (TRACKER_HOSTS, or
--hosts), this asks the tracker where it redirects, without reading any page:

- one HEAD request per hop, redirects NOT followed automatically, at most
  MAX_HOPS hops, http and https only, a 10 second timeout, no cookies;
- it stops at the first address that is not itself a tracker.

A resolved line becomes "- text :: <article URL>" and the tracker is kept on
the next line as "  (via <tracker URL>)". A tracker that refuses (for example
HTTP 403 from a bot check) or fails is left as it was and counted as blocked:
a block is reported, never worked around. Results go to PARSED_DIR/links.json
({tracker: {"url": final or null, "status": "resolved"|"blocked <code>"|"failed"}})
and one summary line is printed. Re-running reuses links.json.
"""
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse

TRACKER_HOSTS = ("link.mail.beehiiv.com", "link.beehiiv.com", "click.convertkit-mail.com", "substack.com/redirect")
MAX_HOPS = 5
TIMEOUT = 10
LINE = re.compile(r"^(- .*? :: )(https?://\S+)\s*$")


def is_tracker(url, hosts):
    u = urllib.parse.urlsplit(url)
    hp = (u.netloc + u.path).lower()
    return any(hp.startswith(h) or u.netloc.lower() == h for h in hosts)


def head(url):
    """(status, Location header or None) for one HEAD request; raises OSError on network failure.

    Uses curl when it is installed, because it trusts the system certificate
    store; python.org builds of Python often ship without one and fail every
    https request (measured: 595 of 595 tracking links on 10 Dec 2026).
    curl is called without -L, so it never follows the redirect itself."""
    curl = shutil.which("curl")
    if curl:
        r = subprocess.run([curl, "-sS", "-o", "/dev/null", "-I", "--max-time", str(TIMEOUT), "--proto", "=http,https",
                            "-A", "sieve-resolve-links/1 (read-only redirect check)",
                            "-w", "%{http_code} %{redirect_url}", url], capture_output=True, text=True)
        if r.returncode != 0:
            raise OSError("curl exit %d: %s" % (r.returncode, r.stderr.strip()[:120]))
        code, _, loc = r.stdout.strip().partition(" ")
        return int(code), (loc.strip() or None)
    return _head_py(url)


def _head_py(url):
    u = urllib.parse.urlsplit(url)
    conn_cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    conn = conn_cls(u.netloc, timeout=TIMEOUT)
    try:
        path = urllib.parse.urlunsplit(("", "", u.path or "/", u.query, ""))
        conn.request("HEAD", path, headers={"User-Agent": "sieve-resolve-links/1 (read-only redirect check)"})
        r = conn.getresponse()
        return r.status, r.getheader("Location")
    finally:
        conn.close()


def resolve(url, hosts, fetch=head):
    cur = url
    for _ in range(MAX_HOPS):
        try:
            status, loc = fetch(cur)
        except (OSError, http.client.HTTPException):
            return None, "failed"
        if status in (301, 302, 303, 307, 308) and loc:
            nxt = urllib.parse.urljoin(cur, loc)
            if urllib.parse.urlsplit(nxt).scheme not in ("http", "https"):
                return None, "failed"
            if not is_tracker(nxt, hosts):
                return nxt, "resolved"
            cur = nxt
            continue
        return None, "blocked %d" % status
    return None, "failed"


def main(parsed, hosts=TRACKER_HOSTS, fetch=head):
    cache_path = os.path.join(parsed, "links.json")
    try:
        cache = json.load(open(cache_path))
    except (OSError, ValueError):
        cache = {}
    counts = {"resolved": 0, "blocked": 0, "failed": 0}
    for name in sorted(os.listdir(parsed)):
        if not name.endswith(".md"):
            continue
        path = os.path.join(parsed, name)
        lines, out, changed = open(path).read().split("\n"), [], False
        for ln in lines:
            m = LINE.match(ln)
            if not m or not is_tracker(m.group(2), hosts):
                out.append(ln)
                continue
            src = m.group(2)
            if src not in cache:
                final, status = resolve(src, hosts, fetch)
                cache[src] = {"url": final, "status": status}
            hit = cache[src]
            counts[hit["status"].split()[0]] += 1
            if hit["url"]:
                out.append(m.group(1) + hit["url"])
                out.append("  (via %s)" % src)
                changed = True
            else:
                out.append(ln)
        if changed:
            with open(path, "w") as f:
                f.write("\n".join(out))
    with open(cache_path, "w") as f:
        json.dump(cache, f, indent=1)
    print("tracking links: %(resolved)d resolved, %(blocked)d blocked, %(failed)d failed" % counts)
    return counts


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        sys.exit("usage: python3 -I resolve_links.py PARSED_DIR [--hosts host1,host2]")
    h = TRACKER_HOSTS
    if "--hosts" in args:
        h = tuple(x.strip().lower() for x in args[args.index("--hosts") + 1].split(",") if x.strip())
    main(args[0], h)
