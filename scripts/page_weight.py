"""The page-weight budget: on a sample of pages, what a first visit downloads
before it can draw (the page's HTML and the stylesheets and scripts it names
on Logia itself, each gzipped as the server sends it) must stay under a
budget, so that a change that makes a page slow shows up in CI.

    python3 scripts/build_site.py
    python3 scripts/page_weight.py

Fonts, images and what a page fetches later (a chapter's commentary, the
search index) are not counted. It exits 1 when a page is over its budget.
"""
import gzip
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
# Page: most kilobytes (gzipped) it may take, about a fifth over its weight
# when the budget was set (November 2026).
BUDGETS = {"/": 155, "/jhn/": 150, "/jhn/3/": 180, "/jhn/3/16/": 165, "/commentators/calvin/": 195, "/search/": 140}


def gz(path):
    with open(path, "rb") as f:
        return len(gzip.compress(f.read(), 6))


def weight(page):
    """(total bytes, [(file, bytes)]) for a page and what it names."""
    html = os.path.join(SITE, page.lstrip("/"), "index.html")
    text = open(html, encoding="utf-8").read()
    parts = [(page, gz(html))]
    names = re.findall(r'<link[^>]+rel="stylesheet"[^>]+href="(/[^"]+)"', text)
    names += re.findall(r'<script[^>]+src="(/[^"]+)"', text)
    for name in dict.fromkeys(n.split("?")[0] for n in names):
        path = os.path.join(SITE, name.lstrip("/"))
        if os.path.isfile(path):
            parts.append((name, gz(path)))
    return sum(n for _f, n in parts), parts


# A Sunday's page (the first the build wrote: their dates move on), a topic
# and a whole homily, with their own budgets.
MORE = {"sunday": 135, "/topics/baptism/": 130, "/works/augustine/1/": 140}


def pages():
    out = dict(BUDGETS)
    for page, budget in MORE.items():
        if page == "sunday":
            days = sorted(d for d in os.listdir(os.path.join(SITE, "readings"))
                          if re.match(r"[a-z0-9-]+-year-[abc]$", d))
            if days:
                out[f"/readings/{days[0]}/"] = budget
        else:
            out[page] = budget
    return out


def main():
    over = 0
    for page, budget in pages().items():
        total, parts = weight(page)
        ok = total <= budget * 1024
        over += not ok
        detail = ", ".join(f"{f} {n / 1024:.0f}" for f, n in sorted(parts, key=lambda p: -p[1])[:4])
        print(f"{'ok  ' if ok else 'OVER'} {page}: {total / 1024:.0f} kB of {budget} kB ({detail})")
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
