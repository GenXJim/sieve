"""A compact local index of what is already on the page, for duplicate checks.

usage:
  python3 -I page_index.py add FILE.json      add or update rows from documents you wrote or listed
  python3 -I page_index.py check FILE.json    flag candidates that look like something already listed
  python3 -I page_index.py next               print the next free P-NN and F-NN ids
  python3 -I page_index.py show               print the index

The index is <data_dir>/page-index.tsv: id, title, primary URL, batch, one row
per proposal (P-NN) and find (F-NN). Reading every proposal and find in full
just to compare titles costs hundreds of documents per run; this file holds the
three fields a duplicate check needs.

FILE.json may be a list of documents ({id, title, sources|source, batch}), a
list of write ops ({op, path, data}) as sent to the artifact database, or
{"documents": [...]}. Candidates for `check` are the same shapes without ids.

`check` prints one line per candidate that matches an indexed row:
  same primary URL (after dropping scheme, www, trailing slash and query), or
  the same leading name (the title before any "(" or ":"), or
  title words that overlap by at least half (Jaccard, words of 3+ letters).
Candidates are also compared with the candidates before them in the same file.
It always exits 0: a match is a lead for the reviewer to read, not a verdict.
Touches no network.
"""
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fp_config  # noqa: E402

FIELDS = ("id", "title", "url", "batch")
STOP = {"the", "and", "for", "with", "from", "that", "this", "your", "into", "our", "own", "new", "tool", "open", "source"}


def index_path():
    return os.path.join(fp_config.data_dir(), "page-index.tsv")


def load():
    rows = {}
    try:
        for ln in open(index_path(), encoding="utf-8"):
            parts = ln.rstrip("\n").split("\t")
            if parts and parts[0]:
                rows[parts[0]] = dict(zip(FIELDS, parts + [""] * (len(FIELDS) - len(parts))))
    except OSError:
        pass
    return rows


def save(rows):
    path = index_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    key = lambda i: (i[0], int(re.sub(r"\D", "", i) or 0))  # noqa: E731
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        for i in sorted(rows, key=key):
            f.write("\t".join(" ".join(str(rows[i].get(k, "")).split()) for k in FIELDS) + "\n")
    os.replace(path + ".tmp", path)


def docs_from(obj):
    if isinstance(obj, dict):
        obj = obj.get("documents") or obj.get("ops") or [obj]
    out = []
    for d in obj or []:
        if isinstance(d, dict) and "data" in d and isinstance(d["data"], dict):
            data = dict(d["data"])
            data.setdefault("id", str(d.get("path", "")).split("/")[-1] or d.get("id", ""))
            d = data
        if isinstance(d, dict):
            out.append(d)
    return out


def primary_url(d):
    if isinstance(d.get("sources"), list) and d["sources"] and isinstance(d["sources"][0], dict):
        return str(d["sources"][0].get("url") or "")
    if isinstance(d.get("source"), dict):
        return str(d["source"].get("url") or "")
    return str(d.get("url") or "")


def norm_url(u):
    u = (u or "").strip()
    if not u.lower().startswith(("http://", "https://")):
        return ""
    s = urllib.parse.urlsplit(u)
    host = s.netloc.lower()
    host = host[4:] if host.startswith("www.") else host
    return host + s.path.rstrip("/").lower()


def words(t):
    return {w for w in re.findall(r"[a-z0-9]+", (t or "").lower()) if len(w) >= 3 and w not in STOP}


def lead(t):
    return re.split(r"[(:]", t or "", 1)[0].strip().lower()


# Feed and changelog pages that every release find shares; a shared URL there is not a duplicate.
SHARED_URLS = ("releases.atom", "/changelog", "release-notes", "/news/rss")


def matches(cand, rows):
    out = []
    cu, cw, cl = norm_url(primary_url(cand)), words(cand.get("title")), lead(cand.get("title"))
    for r in rows.values():
        why = []
        ru = norm_url(r["url"])
        if cu and cu == ru and not any(s in cu for s in SHARED_URLS):
            why.append("same URL")
        if cl and len(cl) >= 4 and cl == lead(r["title"]):
            why.append("same name")
        rw = words(r["title"])
        if cw and rw and len(cw & rw) / len(cw | rw) >= 0.5:
            why.append("similar title")
        if why:
            out.append((r["id"], r["title"], ", ".join(why)))
    return out


def next_ids(rows):
    def top(prefix):
        nums = [int(i[2:]) for i in rows if i.startswith(prefix + "-") and i[2:].isdigit()]
        return "%s-%d" % (prefix, (max(nums) if nums else 0) + 1)
    return top("P"), top("F")


def main(argv):
    if not argv or argv[0] not in ("add", "check", "next", "show"):
        sys.exit(__doc__)
    rows = load()
    if argv[0] == "next":
        print(" ".join(next_ids(rows)))
        return
    if argv[0] == "show":
        for r in rows.values():
            print("\t".join(r[k] for k in FIELDS))
        return
    docs = docs_from(json.load(open(argv[1], encoding="utf-8")))
    if argv[0] == "add":
        n = 0
        for d in docs:
            i = str(d.get("id") or "")
            if re.match(r"^[PF]-\d+$", i):
                rows[i] = {"id": i, "title": str(d.get("title") or ""), "url": primary_url(d), "batch": str(d.get("batch") or "")}
                n += 1
        save(rows)
        print("indexed %d; index holds %d rows" % (n, len(rows)))
        return
    hits = 0
    for k, d in enumerate(docs, 1):
        for i, title, why in matches(d, rows):
            hits += 1
            print("candidate %d (%s): possible duplicate of %s %s [%s]" % (k, d.get("title", "")[:60], i, title[:60], why))
        # two readers can bring back the same item from different issues
        earlier = {"c%d" % j: {"id": "candidate %d" % j, "title": str(e.get("title") or ""), "url": primary_url(e), "batch": ""}
                   for j, e in enumerate(docs[:k - 1], 1)}
        for i, title, why in matches(d, earlier):
            hits += 1
            print("candidate %d (%s): possible duplicate of %s %s [%s]" % (k, d.get("title", "")[:60], i, title[:60], why))
    print("%d candidates, %d possible duplicates" % (len(docs), hits))


if __name__ == "__main__":
    main(sys.argv[1:])
