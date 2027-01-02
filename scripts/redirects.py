"""The redirects in render.yaml: /john/3/16/, /JHN/3/16/ and
/1-corinthians/13/ go (301) to /jhn/3/16/ and /1co/13/; a commentator's
name (/calvin/, /matthew-henry/) to their page; and a passage's traditional
name (/prodigal-son/, /beatitudes/, library/names.json) to its page.

People and answer engines build an address from a reference ("John 3:16")
and fetch it; Render serves a page that exists before any rule, so these
only catch addresses that would otherwise be 404s. The names are the
books' English names and the long forms in scripture.NAMES, never typed
here. The rules sit between two marker lines at the end of render.yaml.

    python3 scripts/redirects.py           rewrite them
    python3 scripts/redirects.py --check   fail if render.yaml is stale
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scripture  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BEGIN = "    # BEGIN book redirects (scripts/redirects.py writes these; don't edit by hand)\n"
END = "    # END book redirects\n"
# Top-level paths of the site that a book name must never take over.
RESERVED = {"about", "ai", "api", "comm", "commentators", "creeds", "data", "differ", "downloads", "explore",
            "feeds", "fonts", "glossary", "icons", "linker", "new", "offline", "open-data", "panel", "plans",
            "quiz", "random", "read", "readings", "review", "saved", "search", "sheets", "signed-in", "topics",
            "translators", "votd", "widget", "works", "most-discussed", "who-names-whom", "colophon", "design",
            "cards", "portraits", "parts", "words", "loved", "advent", "people", "answers"}
# The feast days' pages sit at the top too (/christmas/, /annunciation/).
RESERVED |= {v["path"].strip("/").split("/")[0]
             for v in json.loads((ROOT / "i18n" / "en.json").read_text(encoding="utf-8"))["occasions"].values()
             if isinstance(v, dict) and v.get("path")}


# Pages that were indexed at an address the site no longer builds: Genesis
# 18:1–50:26 was one passage until the Open Word Bible gave Genesis 19–50
# their headings.
MOVED = {"/gen/18/1-50.26/": "/gen/18/",
         # Passages longer than a page should be (build_site.py
         # passage_too_long): their first chapter.
         "/pro/10/1-22.21/": "/pro/10/", "/pro/22/22-24.22/": "/pro/22/", "/pro/25/1-27.22/": "/pro/25/",
         "/pro/27/23-29.27/": "/pro/27/", "/psa/119/1-176/": "/psa/119/",
         # The public API was taken down (2026-12): its old addresses, and
         # every file that was under them, lead to the downloads instead.
         "/api/": "/open-data/", "/api/v1/": "/open-data/", "/api/*": "/open-data/"}


def slugs(name):
    """'1 Corinthians' -> ['1-corinthians', '1corinthians']; 'John' -> ['john']."""
    low = re.sub(r"[^a-z0-9 ]", "", name.lower()).split()
    return sorted({"-".join(low), "".join(low)})


def sources():
    """{source path segment: book code}, in the books' order."""
    out = {}
    for code, name in scripture.BOOK_NAMES.items():
        if code not in scripture._BOOKS:
            continue
        names = {name} | {w for w in scripture.NAMES.get(code, "").split() if len(w) > 4}
        for words, codes in scripture.NUMBERED.items():
            if code in codes:
                n = codes.index(code) + 1
                names |= {f"{n} {w}" for w in words.split() if len(w) > 4}
        segs = {code} | {s for nm in names for s in slugs(nm)}
        for s in sorted(segs):
            if s != code.lower() and s not in RESERVED and s not in out:
                out[s] = code
    return out


def passage_path(ref):
    """'LUK.15.11-LUK.15.32' -> '/luk/15/11-32/', as build_site.passage_url
    writes a passage's address ('/jhn/7/53-8.11/' across a chapter)."""
    a, b = ref.split("-")
    book, c, v = scripture.parse(a)
    _b, ec, ev = scripture.parse(b)
    return f"/{book.lower()}/{c}/{v}-{ev if ec == c else f'{ec}.{ev}'}/"


def author_slugs(author):
    """'Augustine of Hippo' -> ['augustine', 'augustine-of-hippo']; 'Matthew
    Henry' -> ['henry', 'matthew-henry']: the whole name, and the name a
    commentator goes by (the first word before "of" or "the", else the last)."""
    low = re.sub(r"[^a-z0-9 ]", " ", author["name"].lower().replace("é", "e")).split()
    short = low[0] if re.search(r" (?:of|the) ", author["name"]) else low[-1]
    return sorted({author["id"], "-".join(low), short})


def named():
    """{slug: page} for the commentators' names and the passages' traditional
    names, leaving out any a book or another name already takes."""
    books = sources()
    out = {}
    for p in sorted((ROOT / "library" / "authors").glob("*.json")):
        a = json.loads(p.read_text(encoding="utf-8"))
        for s in author_slugs(a):
            if s not in books and s not in RESERVED and s not in out and len(s) > 3:
                out[s] = f"/commentators/{a['id']}/"
    names = json.loads((ROOT / "library" / "names.json").read_text(encoding="utf-8"))
    for x in names["passages"] + names["places"]:
        s = x.get("slug")
        if not s:
            continue
        if s in books or s in RESERVED or s in out:
            sys.exit(f"library/names.json: the address /{s}/ is already taken")
        out[s] = x.get("path") or passage_path(x["ref"])
    return out


def block():
    rows = "".join(f"      - type: redirect\n        source: /{s}/*\n        destination: /{c.lower()}/*\n"
                   for s, c in sources().items())
    rows += "".join(f"      - type: redirect\n        source: /{s}/*\n        destination: {d}\n"
                    for s, d in named().items())
    rows += "".join(f"      - type: redirect\n        source: {a}\n        destination: {b}\n"
                    for a, b in MOVED.items())
    return BEGIN + "    routes:\n" + rows + END


def main():
    path = ROOT / "render.yaml"
    text = path.read_text(encoding="utf-8")
    if BEGIN in text:
        head, rest = text.split(BEGIN, 1)
        tail = rest.split(END, 1)[1]
    else:
        head, tail = text if text.endswith("\n") else text + "\n", ""
    new = head + block() + tail
    if "--check" in sys.argv:
        if new != text:
            sys.exit("render.yaml: the book redirects are stale; run python3 scripts/redirects.py")
        print(f"render.yaml redirects OK ({len(sources())} books, {len(named())} names)")
        return
    path.write_text(new, encoding="utf-8")
    print(f"render.yaml: {len(sources())} book redirects, {len(named())} names")


if __name__ == "__main__":
    main()
