"""The English Bibles the audits read the commentators' quotations against.

Commentators quote Scripture in the wording of their own Bible: the King
James Version (Henry, Ryle, Spurgeon), the Douay-Rheims (Haydock, Lapide,
Bellarmine), the Revised Version of 1881 (the Nicene and Post-Nicene Fathers'
translators, Westcott), and the Apocrypha. scripts/audit_connections.py uses
them to leave Scripture out when it looks for one commentator quoting another,
and to find Scripture an excerpt quotes without naming it.

Each file is downloaded once, checked against its SHA-256 and kept in
~/.cache/logia; nothing from them is copied into the library. They are all in
the public domain: the KJV and its Apocrypha (1611), the American Standard
Version (1901, the American edition of the Revised Version) and Challoner's
Douay-Rheims (1749-52).
"""
import hashlib
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(os.path.expanduser("~"), ".cache", "logia")
SCROLLMAPPER = "https://raw.githubusercontent.com/scrollmapper/bible_databases/master/formats/json/"
VERSIONS = {
    # name: (url, sha256)
    "kjv": ("https://raw.githubusercontent.com/thiagobodruk/bible/master/json/en_kjv.json",
            "f627b3c24a617013a4514ab24b6dd1bb305b09af237994c018f74cb9c7e71f41"),
    "kjva": (SCROLLMAPPER + "KJVA.json", "404cc86145f221a5599864a1e20033588ec592933c90bb20fe6c4fa461db945a"),
    "asv": (SCROLLMAPPER + "ASV.json", "602445e22c280a682ac4c489117ead179271f5ee50a78ee4531b249c71e7ce99"),
    "drc": (SCROLLMAPPER + "DRC.json", "7575ae63082a69d22e6781e036dd829e3779c169e203c3c38b69e2444ac59d42"),
}
ROMAN = {"I ": "1 ", "II ": "2 ", "III ": "3 "}
ALIASES = {"Revelation of John": "Revelation", "Song of Songs": "Song of Solomon", "Psalm": "Psalms"}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def fetch(name):
    """The bytes of one version, downloaded once and checked."""
    url, sha = VERSIONS[name]
    path = os.path.join(CACHE, "en_kjv.json" if name == "kjv" else f"{name.upper()}.json")
    if not os.path.exists(path):
        os.makedirs(CACHE, exist_ok=True)
        req = urllib.request.Request(url, headers={"User-Agent": "LogiaAudit/1.0 (https://github.com/jdegreef/logia)"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        with open(path, "wb") as f:
            f.write(data)
    with open(path, "rb") as f:
        data = f.read()
    if hashlib.sha256(data).hexdigest() != sha:
        sys.exit(f"{path}: not the expected file; delete it and run again")
    return json.loads(data.decode("utf-8-sig"))


def book_codes():
    """{English name: code} for the 66 books, as the Open Word Bible names them."""
    books = load(os.path.join(ROOT, "bible", "owb", "books.json"))
    names = {v["en"]: k for k, v in list(books.items())[:66]}
    names.setdefault("Song of Solomon", "SNG")
    names.setdefault("Psalms", "PSA")
    return names


def verses(name):
    """[(ref or None, text)] for every verse of a version. ref is 'JHN.3.16' in
    the version's own numbering; None for books outside the 66 (the Apocrypha)
    and, in the Douay-Rheims, the Psalms and the books whose numbering follows
    the Vulgate, which no ref can be trusted for."""
    data = fetch(name)
    out = []
    if name == "kjv":
        codes = list(load(os.path.join(ROOT, "bible", "owb", "books.json")))[:66]
        for code, book in zip(codes, data):
            for c, vs in enumerate(book["chapters"], 1):
                for v, s in enumerate(vs, 1):
                    out.append((f"{code}.{c}.{v}", re.sub(r"\{[^}]*\}", "", s)))
        return out
    names = book_codes()
    vulgate = {"PSA", "EST", "DAN", "JER", "SNG", "1SA", "2SA", "1KI", "2KI", "1CH", "2CH", "NEH", "EZR", "MAL", "JOL"}
    for book in data["books"]:
        n = book["name"]
        for a, b in ROMAN.items():
            if n.startswith(a):
                n = b + n[len(a):]
        n = ALIASES.get(n, n)
        code = names.get(n)
        if name == "drc" and code in vulgate:
            code = None
        for ch in book["chapters"]:
            for v in ch["verses"]:
                ref = f"{code}.{ch['chapter']}.{v['verse']}" if code else None
                out.append((ref, v["text"]))
    return out


def owb():
    """[(ref, text)] for the Open Word Bible's English, by the Hebrew numbering."""
    out = []
    folder = os.path.join(ROOT, "bible", "owb", "en")
    for fn in sorted(os.listdir(folder)):
        for r in load(os.path.join(folder, fn))["records"]:
            text = "".join(p[1] for p in r.get("pieces", []) if isinstance(p[1], str))
            book = r["id"].split(".")[0]
            chapter = r["id"].split(".")[1]
            out.append((f"{book}.{chapter}.{r['verses'][0]}", text))
    return out
