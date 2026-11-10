"""Build per-batch digests of an old-newsletter backlog (optional step).

usage: python3 -I make_digest.py BACKLOG_DIR
BACKLOG_DIR holds eml/index.tsv (n, message id, date, sender, subject; the
Mail.app extractor writes it, or write your own) and parsed/*.md from
parse_news.py. Writes BACKLOG_DIR/digests/batch-NN.txt, 44 issues per batch,
one "### ISSUE" block each with its headline links. Reads only.
"""
import glob
import os
import re
import sys

if len(sys.argv) != 2:
    sys.exit("usage: python3 -I make_digest.py BACKLOG_DIR")
B = os.path.expanduser(sys.argv[1])
rows = {}
for line in open(B + "/eml/index.tsv", encoding="utf-8"):
    p = line.rstrip("\n").split("\t")
    if len(p) >= 5:
        rows[p[0]] = {"n": p[0], "id": p[1], "date": p[2], "sender": p[3], "subject": p[4]}
files = {}
for f in glob.glob(B + "/parsed/*.md"):
    n = os.path.basename(f).rsplit("-", 1)[1][:-3]
    files[n] = f
SKIP = re.compile(r"sponsor|advertis|sign up|subscribe|view online|read online|unsubscribe|referral|job|hiring|careers|privacy|terms|update your|forward|share this|^\s*$", re.I)
order = sorted(rows.values(), key=lambda r: (r["date"], int(r["n"]) if r["n"].isdigit() else 0))
digest = []
for r in order:
    f = files.get(r["n"])
    items = []
    if f:
        txt = open(f, encoding="utf-8").read()
        if "## Links" in txt:
            for ln in txt.split("## Links", 1)[1].splitlines():
                if " :: " not in ln:
                    continue
                a, u = ln[2:].split(" :: ", 1)
                a = " ".join(a.split())
                if len(a) < 12 or SKIP.search(a):
                    continue
                items.append((a[:110], u.strip()[:90]))
    seen, uniq = set(), []
    for a, u in items:
        if a in seen:
            continue
        seen.add(a)
        uniq.append((a, u))
    digest.append((r, uniq[:40]))
BATCH = 44
os.makedirs(B + "/digests", exist_ok=True)
for i in range(0, len(digest), BATCH):
    k = i // BATCH + 1
    with open(B + "/digests/batch-%02d.txt" % k, "w", encoding="utf-8") as o:
        for r, items in digest[i:i + BATCH]:
            o.write("### ISSUE %s | %s | %s | %s\n" % (r["n"], r["date"], r["sender"].split("<")[0].strip(), r["subject"]))
            for a, u in items:
                o.write("- %s :: %s\n" % (a, u))
            o.write("\n")
print(len(digest), "issues in", (len(digest) + BATCH - 1) // BATCH, "batches")
