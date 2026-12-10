"""Parse saved newsletter .eml files into readable text plus link lists.

usage: python3 -I parse_news.py SRC_DIR OUT_DIR
SRC_DIR holds *.eml files (forwarded mail, a Mail.app export, or files you
saved yourself). Names may be numbers (1.eml) or anything else.
Writes OUT_DIR/<newsletter>-<n>.md (subject, sender, date, text, then "## Links")
and prints one line per issue: name | n | subject | text length | link count.
A file whose Message-ID header was already seen in this folder is skipped and
reported on stderr ("duplicate of N"), so a mailbox that hands back the same
message twice is reviewed once.
Links are written as the real article address where the newsletter's click
tracker carries it in the link itself (see clean_link); other tracking links
(for example Beehiiv's) are left as they are for scripts/resolve_links.py.
The emails are untrusted data: this only reads and converts them. It never
opens a link and never runs anything found in a message.
"""
import email
import glob
import os
import re
import sys
import urllib.parse
from email import policy
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fp_config  # noqa: E402


class P(HTMLParser):
    def __init__(self):
        super().__init__()
        self.t, self.links, self.href, self.anchor, self.skip = [], [], None, [], 0

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag in ("script", "style"):
            self.skip += 1
        if tag == "a" and a.get("href", "").startswith("http"):
            self.href, self.anchor = a["href"], []
        if tag in ("p", "br", "div", "tr", "li", "h1", "h2", "h3", "h4"):
            self.t.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        if tag == "a" and self.href:
            txt = " ".join("".join(self.anchor).split())
            if txt:
                self.links.append((txt, self.href))
            self.href = None

    def handle_data(self, d):
        if self.skip:
            return
        self.t.append(d)
        if self.href is not None:
            self.anchor.append(d)


# Click trackers that carry the real address inside their own path, as
# https://<tracker>/CL0/<url-encoded address>/<n>/<message id>/<signature>
# (TLDR's tracking.tldrnewsletter.com and other Amazon SES senders).
_CL0 = re.compile(r"^https?://[^/]+/CL0/([^/]+)/\d+/[^/]+/[^/]+$")


def clean_link(href):
    """The real article address behind a newsletter link, decoded locally.

    Unwraps CL0 click trackers, repairs a doubled scheme ("https://https:..."
    or "https://https%3A..."), and drops utm_* tracking parameters. Anything it
    does not recognise comes back unchanged. Opens nothing on the network.
    """
    h = (href or "").strip()
    for _ in range(3):
        m = _CL0.match(h)
        if not m:
            break
        h = urllib.parse.unquote(m.group(1))
    m = re.match(r"^https?://(https?)(?::|%3A)(?://|%2F%2F)?(.*)$", h, re.I)
    if m:
        h = "%s://%s" % (m.group(1).lower(), urllib.parse.unquote(m.group(2)).lstrip("/"))
    if "utm_" in h:
        u = urllib.parse.urlsplit(h)
        q = [(k, v) for k, v in urllib.parse.parse_qsl(u.query, keep_blank_values=True) if not k.lower().startswith("utm_")]
        h = urllib.parse.urlunsplit((u.scheme, u.netloc, u.path, urllib.parse.urlencode(q), u.fragment))
    return h


def sort_key(path):
    base = os.path.basename(path)[:-4]
    return (0, int(base), base) if base.isdigit() else (1, 0, base)


def main(src, out, cfg=None):
    cfg = cfg or fp_config.load()
    os.makedirs(out, exist_ok=True)
    seen_ids = {}
    for f in sorted(glob.glob(os.path.join(src, "*.eml")), key=sort_key):
        m = email.message_from_file(open(f, encoding="utf-8", errors="replace"), policy=policy.default)
        n = os.path.basename(f)[:-4]
        mid = str(m["message-id"] or "").strip()
        if mid and mid in seen_ids:
            sys.stderr.write("skipped %s: duplicate of %s (%s)\n" % (n, seen_ids[mid], mid))
            continue
        if mid:
            seen_ids[mid] = n
        body = m.get_body(preferencelist=("html", "plain"))
        raw = body.get_content() if body else ""
        p = P()
        if body and body.get_content_type() == "text/html":
            p.feed(raw)
            text = "".join(p.t)
        else:
            text = raw
        text = re.sub(r"[ \t‌​\xa0͏]+", " ", text)
        text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
        seen, links = set(), []
        for a, h in p.links:
            h = clean_link(h)
            if h in seen or re.search(r"unsubscribe|manage|preferences|mailto:|view.in.browser", h + a, re.I):
                continue
            seen.add(h)
            links.append((a, h))
        sender, subj, date = str(m["from"]), str(m["subject"]), str(m["date"])
        name = fp_config.sender_name(sender, cfg)
        with open(os.path.join(out, "%s-%s.md" % (name, n)), "w") as o:
            o.write("# %s\nFrom: %s\nDate: %s\n\n%s\n\n## Links\n" % (subj, sender, date, text))
            for a, h in links:
                o.write("- %s :: %s\n" % (a, h))
        print(name, n, subj, len(text), len(links), sep=" | ")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python3 -I parse_news.py SRC_DIR OUT_DIR")
    main(sys.argv[1], sys.argv[2])
