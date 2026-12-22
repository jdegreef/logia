"""The search check: on every page of the built site that search engines may
index, the things a search result is made of must be there and must not
repeat, so that a change that breaks them shows up in CI.

    python3 scripts/build_site.py
    python3 scripts/seo_check.py

It fails (exit 1) when an indexable page has no <title>, no meta
description or no <h1>, when two indexable pages share a title or an h1,
when a Bible chapter or verse page's h1 does not name its reference
("John 3", "John 3:16"), or when a canonical link points somewhere the site
has no page. Titles longer than a search result shows (about 65 characters)
are counted and the longest listed, but do not fail: a long title is
sometimes the clearest one.
"""
import html
import os
import re
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
SITE_URL = "https://logia.faith"
LONG = 65
TITLE = re.compile(r"<title>(.*?)</title>", re.S)
DESC = re.compile(r'<meta name="description" content="([^"]*)"')
H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S)
ROBOTS = re.compile(r'<meta name="robots" content="[^"]*noindex')
CANON = re.compile(r'<link rel="canonical" href="([^"]+)"')
TAG = re.compile(r"<[^>]+>")
# /jhn/3/ and /jhn/3/16/: a Bible chapter or verse page.
BIBLE = re.compile(r"^/([1-3]?[a-z]{2,3})/(\d+)/(?:(\d+)/)?$")


def text(fragment):
    return re.sub(r"\s+", " ", html.unescape(TAG.sub("", fragment))).strip()


def pages():
    """(path, html) of every page in the built site."""
    for folder, _dirs, files in os.walk(SITE):
        if "index.html" in files:
            path = "/" + os.path.relpath(folder, SITE).replace(os.sep, "/").strip(".") + "/"
            path = re.sub(r"/+", "/", path)
            with open(os.path.join(folder, "index.html"), encoding="utf-8") as f:
                yield path, f.read()


def check():
    problems, long_titles = [], []
    titles, h1s = defaultdict(list), defaultdict(list)
    have, canonicals, n = set(), [], 0
    for path, page in pages():
        have.add(path)
        head = page.split("</head>", 1)[0]
        if ROBOTS.search(head) or path.startswith(("/review/", "/parts/")) or path == "/404/":
            continue
        n += 1
        title = TITLE.search(head)
        desc = DESC.search(head)
        h1 = H1.search(page)
        if not title or not text(title[1]):
            problems.append(f"{path}: no <title>")
        else:
            titles[text(title[1])].append(path)
            if len(text(title[1])) > LONG:
                long_titles.append((len(text(title[1])), path))
        if not desc or not desc[1].strip():
            problems.append(f"{path}: no meta description")
        if not h1 or not text(h1[1]):
            problems.append(f"{path}: no <h1>")
        else:
            h1s[text(h1[1])].append(path)
            m = BIBLE.match(path)
            ref = m and m[2] + (":" + m[3] if m[3] else "")
            if m and not re.search(rf"\b{ref}\b", text(h1[1])):
                problems.append(f"{path}: the h1 does not name {m[1]} {ref} ({text(h1[1])[:60]})")
        c = CANON.search(head)
        if c:
            canonicals.append((path, c[1]))
    for name, where in titles.items():
        if len(where) > 1:
            problems.append(f"{len(where)} pages share the title {name!r}: {', '.join(sorted(where)[:4])}")
    for name, where in h1s.items():
        if len(where) > 1:
            problems.append(f"{len(where)} pages share the h1 {name!r}: {', '.join(sorted(where)[:4])}")
    for path, url in canonicals:
        if url.startswith(SITE_URL):
            to = url[len(SITE_URL):].split("#")[0] or "/"
            if to.endswith("/") and to not in have:
                problems.append(f"{path}: canonical {to} is not a page")
    return n, problems, sorted(long_titles, reverse=True)


def main():
    global SITE
    if len(sys.argv) > 1:
        SITE = sys.argv[1]          # another build, e.g. to compare with main's
    if not os.path.isdir(SITE):
        sys.exit("No site/: run scripts/build_site.py first.")
    n, problems, long_titles = check()
    print(f"{n:,} indexable pages; {len(long_titles):,} titles over {LONG} characters.")
    for k, path in long_titles[:5]:
        print(f"  {k} characters: {path}")
    for p in problems[:60]:
        print(p)
    if problems:
        sys.exit(f"{len(problems)} problems.")


if __name__ == "__main__":
    main()
