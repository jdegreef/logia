"""Build the Logia site into site/.

    python3 scripts/build_site.py

Reads the library (library/authors, works, comments, corrections, citations,
quotations, texts), the Bible
text (bible/owb), the interface text (i18n/en.json) and web/, and writes a
static site:

    /                        home
    /read/                   every book, by testament, with its chapters
    /<book>/                 a book: its chapters and who comments on it
    /<book>/<chapter>/       the reader: Bible text and the commentary panel
    /<book>/<chapter>/<verse>/  a verse with commentary: every voice on it in full
    /commentators/           every commentator, by era
    /commentators/<author>/  one commentator: biography, works, comments
    /works/<work>/           one commentary: edition, rights, every excerpt
    /works/<work>/<n>/       a whole homily or tractate (library/texts)
    /about/                  what Logia is and how its text is checked
    /ai/                     how Logia uses AI, and the two marks on what it drafts
    /new/, /new.xml          works as they are added, with an Atom feed
    /explore/                the library in pictures, counted from the data
    /sheets/                 study sheets kept in the reader's browser (web/sheets.js)
    /linker/, /linker.js     the script other sites embed to link Bible
                             references to Logia (web/linker.js)
    /about/rules/            the editorial rules, and every work's rights basis

The look, the header, footer and settings menu follow openwordbible.org:
web/style.css and the fonts are the Open Word Bible's own, and web/site.js
is taken from its site script. web/logia.css adds Logia's own parts.
"""
from collections import Counter
import csv
import datetime
import functools
import glob
import hashlib
import html
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unicodedata
from urllib.parse import quote

import build_extra
import build_more
import build_words
import differ
import indexnow
import scripture

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
WEB = os.path.join(ROOT, "web")
LANG = "en"
SITE_URL = "https://logia.faith"
# Accounts are Open Word Bible's: its API keeps them, and its site signs
# readers in (web/account.js). LOGIA_API_URL / LOGIA_OWB_URL point a local
# build at a local API and site.
OWB_SITE = os.environ.get("LOGIA_OWB_URL", "https://openwordbible.org").rstrip("/")
API_URL = os.environ.get("LOGIA_API_URL", "https://api.openwordbible.org").rstrip("/")
# Visit counting and search-engine ownership, all off unless set on Render
# (docs/deploy.md). GOATCOUNTER is the GoatCounter site code ("logia" for
# logia.goatcounter.com); it counts pages without cookies or personal data.
GOATCOUNTER = re.sub(r"[^a-z0-9-]", "", os.environ.get("LOGIA_GOATCOUNTER", "").lower())
GOOGLE_VERIFY = os.environ.get("LOGIA_GOOGLE_VERIFY", "").strip()
BING_VERIFY = os.environ.get("LOGIA_BING_VERIFY", "").strip()
GITHUB_URL = "https://github.com/jdegreef/logia"
# The Lent the reading plan gives dates for (/<book>/lent/).
LENT_YEAR = 2027
ERAS = ["Early church", "Middle Ages", "Reformation", "Puritans and the 1700s", "The 1800s"]
OT_BOOKS = 39

# The settings menu, as on openwordbible.org: the colour mode, then the
# display settings, then Logia's own. A choice is kept as logia-<name> and
# applied as data-<name> on <html> (web/site.js); the default removes both.
COLOUR_MODES = (("auto", "#faf6ef", "#16130f"), ("light", "#faf6ef", "#3f3d9a"), ("sepia", "#f4ecd8", "#3f3d9a"),
                ("dark", "#16130f", "#9c9af2"), ("night", "#000000", "#e0b45c"), ("contrast", "#ffffff", "#000000"))
DISPLAY_PREFS = (("size", "m", ("s", "m", "l", "xl")),
                 ("font", "serif", ("serif", "sans", "readable")),
                 ("leading", "normal", ("compact", "normal", "spacious")),
                 ("motion", "auto", ("auto", "reduce")),
                 ("level", "B", ("L", "B", "R")),
                 *(("gender", "inclusive", ("inclusive", "traditional")),
                   ("christos", "christ", ("christ", "messiah")),
                   ("divine_name", "lord", ("lord", "yahweh")),
                   ("deity_pronoun", "upper", ("lower", "upper")),
                   ("units", "modern", ("modern", "original"))),
                 ("excerpt", "preview", ("preview", "full")))
# The Open Word Bible's reader settings: wording it writes both ways in the
# text, {{gender:all people|men}}, its default first (owb/markup.py). A
# choice's place among its values is the option it shows, so the values keep
# the spans' order; pronouns for God show capitalised (the second) by default.
# web/reader.js picks the options; the page's plain text uses the defaults.
WORDING = ("gender", "christos", "divine_name", "deity_pronoun", "units")
SPAN = re.compile(r"\{\{([a-z_]+):([^{}]*)\}\}")
LINE = re.compile(r" ?\\q ?")


# A reader who chose another level or wording sees it from the first paint:
# their choice is on <html> before anything is drawn (BOOT_SCRIPT), so the
# page's plain text, written at the defaults, waits for web/reader.js. If the
# script never runs, it shows after a moment anyway.
TEXT_WAITS = ("html:is(" + ",".join(f"[data-{name}]" for name, _d, _v in DISPLAY_PREFS if name in ("level", *WORDING))
              + ") .cx-text:not(.cx-ready){visibility:hidden;animation:cx-reveal 0s 1.5s forwards}"
              "@keyframes cx-reveal{to{visibility:visible}}")


def default_wording(text):
    """Text at the default reader settings, on one line (poetry's line breaks read as spaces)."""
    defaults = {name: values.index(default) for name, default, values in DISPLAY_PREFS if name in WORDING}

    def choose(m):
        options = m[2].split("|")
        i = defaults.get(m[1], 0)
        return options[i] if i < len(options) else options[0]

    return typeset(LINE.sub(" ", SPAN.sub(choose, text or "")))


# The Open Word Bible's text is typed with typewriter marks ("Blessed..., it's,
# three full stops). On the page they are set as a printer would: curly
# quotation marks and apostrophes, and one ellipsis. Only how the marks look
# changes; the imported text is left as it is. Keep in step with typeset() in
# web/reader.js.
TYPESET = ((re.compile(r"\.(?: ?\.){2}"), "\u2026"),
           (re.compile(r'"(?=[\w\u2018\'(\[\u2014\u2013{])'), "\u201c"), (re.compile(r'"'), "\u201d"),
           (re.compile(r"(?<=\w)'"), "\u2019"), (re.compile(r"'(?=\w)"), "\u2018"), (re.compile(r"'"), "\u2019"))


def typeset(text):
    for pattern, mark in TYPESET:
        text = pattern.sub(mark, text)
    return text


# "The LORD" and "Lord GOD", for the divine name, in capitals and small
# capitals as English Bibles set them: the first letter full size, the rest
# smaller. The letters stay capitals, so copied text still reads "LORD".
DIVINE_CAPS = re.compile(r"\b(L)(ORD)\b|\b(G)(OD)\b")
SKIP_TEXT = re.compile(r"(<(script|style|title|textarea)\b.*?</\2>|<[^>]*>)", re.S)


SKIP_BLOCK = re.compile(r"<(script|style|title|textarea)\b.*?</\1>", re.S)


def divine_caps(html):
    """Every LORD and GOD in a page's text (not in its tags, scripts or title)
    in capitals and small capitals. Only the words themselves are looked at:
    one is skipped when it lies in a script, style, title or textarea, or
    inside a tag (the last "<" before it comes after the last ">"), which
    is what SKIP_TEXT marks off, without walking every tag of the page."""
    hits = list(DIVINE_CAPS.finditer(html))
    if not hits:
        return html
    blocks = [m.span() for m in SKIP_BLOCK.finditer(html)]
    out, pos, bi = [], 0, 0
    for m in hits:
        at = m.start()
        while bi < len(blocks) and blocks[bi][1] <= at:
            bi += 1
        if bi < len(blocks) and blocks[bi][0] <= at:
            continue
        if html.rfind("<", 0, at) > html.rfind(">", 0, at):
            continue
        out.append(html[pos:at])
        out.append(f'{m[1] or m[3]}<span class="lg-sc">{m[2] or m[4]}</span>')
        pos = m.end()
    out.append(html[pos:])
    return "".join(out)
LEADING_GAPS = {"compact": 5, "normal": 7, "spacious": 9}

# Applies saved settings before the first paint, so a page never flashes the
# default colours or text size. Mirrors web/site.js.
BOOT_SCRIPT = ("try{var d=document.documentElement,t=localStorage.getItem('logia-theme');"
               "if(['auto','light','sepia','dark','night','contrast'].indexOf(t)>=0)d.setAttribute('data-theme',t);"
               # No mode chosen and the device asks for more contrast: the contrast mode.
               "else if(!t&&window.matchMedia&&matchMedia('(prefers-contrast: more)').matches)d.setAttribute('data-theme','contrast');"
               "var p={" + ",".join(f"{name}:{[v for v in values if v != default]!r}"
                                   for name, default, values in DISPLAY_PREFS) + "};"
               "for(var k in p){var v=localStorage.getItem('logia-'+k);"
               "if(p[k].indexOf(v)>=0)d.setAttribute('data-'+k,v)}"
               # Signed in (web/account.js): the header's "Sign in" stays hidden.
               "if(localStorage.getItem('logia.account'))d.classList.add('signed-in')}catch(e){}")

ICONS = {
    "home": '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M10 21v-6h4v6"/>',
    "book": '<path d="M2 4h6a4 4 0 0 1 4 4v13a3 3 0 0 0-3-3H2z"/><path d="M22 4h-6a4 4 0 0 0-4 4v13a3 3 0 0 1 3-3h7z"/>',
    "more": '<circle cx="5" cy="12" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="19" cy="12" r="1.2"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.2a6.5 6.5 0 0 1 3.5 5.8"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7"/>',
    "code": '<path d="m8 8-5 4 5 4M16 8l5 4-5 4M14 4l-4 16"/>',
    "chevron": '<path d="m6 9 6 6 6-6"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "back": '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "compass": '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
    "bookmark": '<path d="M6 3h12v18l-6-4-6 4z"/>',
    "moon": '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "resume": '<path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
    "prev": '<path d="m15 6-6 6 6 6"/>',
    "next": '<path d="m9 6 6 6-6 6"/>',
    "list": '<path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01"/>',
    "copy": '<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
    "share": '<path d="M12 15V3.5M7.5 8 12 3.5 16.5 8M5 12.5v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"/>',
    "flag": '<path d="M5 21V4m0 0h11l-2 4 2 4H5"/>',
    "star": '<path d="M12 3v18M3 12h18M6 6l12 12M18 6 6 18"/>',
    "data": '<ellipse cx="12" cy="5.5" rx="8" ry="3"/><path d="M4 5.5v13c0 1.7 3.6 3 8 3s8-1.3 8-3v-13M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
}
GEAR = ('<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/>'
        '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 '
        '1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 '
        '1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 '
        '4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 '
        '1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06'
        '.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>')

# Logia's mark: the Open Word Bible's open book, on a gold tile, with three
# lines of comment written on its right-hand page: Scripture and its
# commentary. web/logia.css colours it from the mode's gold.
MARK_INNER = ('<rect width="64" height="64" rx="14" fill="#9a6a1c"/>'
              '<path d="M28 20C23 17 17 16.2 11 17v28c6-.8 12 0 17 3zM32 20c5-3 11-3.8 17-3v28c-6-.8-12 0-17 3z" fill="#faf6ef"/>'
              '<path class="lines" d="M36 25h9M36 30.5h9M36 36h6" fill="none" stroke="#9a6a1c" stroke-width="2.6" '
              'stroke-linecap="round"/>')
MARK = f'<svg class="mark" width="32" height="32" viewBox="0 0 64 64" aria-hidden="true">{MARK_INNER}</svg>'
FAVICON = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">{MARK_INNER}</svg>\n'


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


CATALOG = load(os.path.join(ROOT, "i18n", f"{LANG}.json"))
# The names people search for: a work's common name, a passage's
# traditional one (library/names.json; scripts/redirects.py reads it too).
NAMES = load(os.path.join(ROOT, "library", "names.json"))
scripture.ONE_NAMES.update({scripture.BOOK_NAMES[b]: n for b, n in CATALOG["book_one"].items()})


def t(key, **values):
    """Interface text from i18n/<lang>.json by dotted key, with {name} filled.

    When the first whole-number count among n, works and total is 1 and the catalog has the
    same key with "_one" added, that singular form is used: "1 voice", not
    "1 voices"."""
    node, parent = CATALOG, None
    for part in key.split("."):
        parent, node = node, node[part]
    count = next((values[k] for k in ("n", "works", "total") if isinstance(values.get(k), int)), None)
    if count == 1 and isinstance(parent, dict) and isinstance(parent.get(part + "_one"), str):
        node = parent[part + "_one"]
    for k, v in list(values.items()):
        # "{book} {chapter}" names one psalm: "Psalm 23", not "Psalms 23".
        if isinstance(v, str) and v in scripture.ONE_NAMES and "{%s} {" % k in node:
            node = node.replace("{%s} {" % k, "{%s__one} {" % k)
            values[k + "__one"] = scripture.ONE_NAMES[v]
    return node.format(**values) if values else node


def one(name):
    """A book's name as it is said before one chapter of it: "Psalm" for
    Psalms (i18n book_one), any other book's name as it is."""
    return scripture.ONE_NAMES.get(name, name)


def cname(lib, book):
    """The name of a book before a chapter number of it: "Psalm 23"."""
    return one(lib.books[book]["en"])


def en_dash(span):
    """A range of years or verses with an en dash between its ends: 1509–1564."""
    return re.sub(r"(?<=\d)-(?=\d|c\. )", "\u2013", span)


def e(text):
    return html.escape(str(text), quote=True)


def in_quotes(text):
    """Text in curly quotation marks, escaped for HTML. When the text itself
    opens with a quotation mark (an excerpt that starts by quoting the verse),
    it gets no second one: “In the beginning…, not ““In the beginning…."""
    text = str(text)
    if text[:1] in "“\"‘'":
        return e(text)
    return f"“{e(text)}”"


# A heading that names where it falls in the work ("Homily XXV", "Tractate
# 12") is a running head and is set in small capitals; any other heading is a
# quoted lemma and stays italic. Keep in step with RUNHEAD in web/reader.js.
RUNHEAD = re.compile(
    r"^(Homily|Tractate|Sermon|Lecture|Discourse|Exposition|Book|Chapter|Section|Part|Psalm|Hom\.|Serm\.)\b.{0,80}$"
)


def lemma_html(heading):
    if not heading:
        return ""
    cls = "lg-lemma lg-runhead" if RUNHEAD.match(heading) else "lg-lemma"
    return f'<p class="{cls}">{e(heading)}</p>'


def icon(name, size=18, cls="icon"):
    return (f'<svg class="{cls}" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


@functools.lru_cache(maxsize=None)
def ref_parts(ref):
    book, chapter, verse = ref.split(".")
    return book, int(chapter), int(verse)


def chapter_url(book, chapter):
    return f"/{book.lower()}/{chapter}/"


def short_name(author):
    """"Chrysostom", "Augustine", "Aquinas": what the panel's summary calls them."""
    special = {"augustine": "Augustine", "aquinas": "Aquinas", "chrysostom": "Chrysostom"}
    name = author["name"]
    if re.search(r" (?:of|the) ", name):        # "Basil of Caesarea", "Gregory the Great": the name, not the place
        return special.get(author["id"], name.split(" ")[0])
    return special.get(author["id"], name.split(" ")[-1])


def short_edition(edition):
    # "Vols. 43 (S. John I-VIII, ...) and 48 (...)": the volumes without
    # their notes, not "Vols. 43".
    if re.match(r"^[^;(]+\([^)]*\)\s+and\s", edition):
        edition = re.sub(r"\s*\([^)]*\)", "", edition)
    m = re.match(r"^[^;(]+", edition)
    s = en_dash((m[0] if m else edition).strip().rstrip(",."))
    return s if len(s) <= 90 else re.sub(r"\s+\S*$", "", s[:88]) + "…"


def card_edition(work, author_name):
    """A work's edition for a card under its title: where and when it was
    published ("First published London, 1860; New York: Robert Carter &
    Brothers, 1860"), not the author and title over again."""
    ed, title = work["edition"], work["title"]
    head = f"{author_name}, {title}"
    if not ed.startswith(head) and not ed.startswith(title):
        return short_edition(ed)
    rest = ed[len(head) if ed.startswith(head) else len(title):].strip(" ,.")
    parts = [p.strip(" ,.") for p in re.split(r";", re.sub(r"^\((.*?)\)", r"\1;", rest))]
    parts = [p for p in parts if p and not re.search(r"\b(text from|OCR|transcri|scan)", p, re.I)]
    if not parts:
        return short_edition(ed)
    s = "; ".join(parts[:2])
    s = en_dash(s[:1].upper() + s[1:])
    return s if len(s) <= 90 else re.sub(r"\s+\S*$", "", s[:88]) + "…"


def snippet(text, words=34):
    """The first words of an excerpt, cut at a word, for lists that link to it."""
    first = text.split("\n\n")[0].split()
    return " ".join(first[:words]) + ("…" if len(first) > words else "")


SENTENCE_END = re.compile(r"[.?!][\"”’)]*\s+(?=[A-Z“\"‘(\[])|\n\s*\n")


def cite_snippet(text, at, length):
    """The sentence a citation sits in, copied from the excerpt as it reads
    (cut at about 220 characters on either side, marked with …)."""
    lo, hi = max(0, at - 220), min(len(text), at + length + 220)
    ends = [m.end() for m in SENTENCE_END.finditer(text, lo, at)]
    s = ends[-1] if ends else lo
    if not ends and s > 0:
        s = text.find(" ", s) + 1
    m = SENTENCE_END.search(text, at + length, hi)
    e_ = m.start() + 1 if m else hi
    if not m and e_ < len(text):
        e_ = text.rfind(" ", at + length, e_)
    piece = " ".join(text[s:e_].split())
    if len(piece) < 60 and len(ends) > 1:
        # A bare reference such as "(Gen. i. 1.)" says nothing alone: take
        # the sentence before it as well.
        s = ends[-2]
        piece = " ".join(text[s:e_].split())
    return ("… " if s > 0 and not ends else "") + piece + (" …" if not m and e_ < len(text) else "")


def plural(word):
    return word[:-1] + "ies" if word.endswith("y") else word + "s"


def locus_label(work, locus):
    """'4.1' in Chrysostom -> 'Homily 4 §1': a section with the section sign,
    as scholarly editions cite it ('Tractate 12 §3')."""
    names = [n if i == 0 else n.lower() for i, n in enumerate(work["divisions"])]
    out = ""
    for name, n in zip(names, locus.split(".")):
        out += f" §{n}" if out and name == "section" else (", " if out else "") + f"{name} {n}"
    return out


# --- The library --------------------------------------------------------------

class Library:
    def __init__(self):
        self.authors = {a["id"]: a for a in (load(p) for p in glob.glob(os.path.join(ROOT, "library", "authors", "*.json")))}
        # Lifespans are kept as typed ("354-430"); the site prints them with an
        # en dash, as the printed editions do ("354–430", "c. 185–c. 253").
        for a in self.authors.values():
            a["dates"] = en_dash(a["dates"])
        for aid, mono in monograms(self).items():
            self.authors[aid]["mono"] = mono
        # Their Wikidata items and Wikipedia articles (scripts/fetch_wikidata.py).
        ids = load(os.path.join(ROOT, "library", "identifiers.json"))
        self.identifiers = ids["authors"]
        self.work_identifiers = ids.get("works", {})
        self.works = {w["id"]: w for w in (load(p) for p in glob.glob(os.path.join(ROOT, "library", "works", "*.json")))}
        self.books = load(os.path.join(ROOT, "bible", "owb", "books.json"))
        self.fixes = {}
        for p in glob.glob(os.path.join(ROOT, "library", "corrections", "*.json")):
            c = load(p)
            self.fixes[c["work"]] = [(x["from"], x["to"]) for x in c["corrections"]]
        urls = {(f["work"], os.path.basename(f["path"])): f["url"]
                for f in load(os.path.join(ROOT, "sources", "manifest.json"))["files"]}
        self.urls = urls
        # Scripture each excerpt cites, and the Catena's quotations traced to
        # the Fathers' passages (scripts/find_refs.py); rejected ones are left out.
        cites, quotes, quoted_in, names = {}, {}, {}, {}
        for p in sorted(glob.glob(os.path.join(ROOT, "library", "mentions", "*", "*.json"))):
            for m in load(p)["mentions"]:
                if m["status"] != "rejected":
                    names.setdefault(m["in"], []).append(m)
        for p in sorted(glob.glob(os.path.join(ROOT, "library", "citations", "*", "*.json"))):
            for c in load(p)["citations"]:
                if c["status"] != "rejected":
                    cites.setdefault(c["in"], []).append(c)
        for p in sorted(glob.glob(os.path.join(ROOT, "library", "quotations", "*", "*.json"))):
            for q in load(p)["quotations"]:
                if q["status"] != "rejected":
                    quotes.setdefault(q["in"], []).append(q)
                    if q["excerpt"]:
                        quoted_in.setdefault(q["excerpt"], []).append(q)
        # The printed page each scanned excerpt begins on (scripts/find_pages.py).
        printed = {}
        for p in glob.glob(os.path.join(ROOT, "library", "pages", "*.json")):
            for cid, (ident, leaf, number) in load(p)["pages"].items():
                printed[cid] = {"url": scan_page_url(ident, leaf), "page": number,
                                 "img": f"https://archive.org/download/{ident}/page/n{leaf}_w1000.jpg"}
        # A commentator's own words in the language he wrote, verse by verse
        # (scripts/extract_originals.py): {(work, book): file}.
        self.originals = {}
        for p in glob.glob(os.path.join(ROOT, "library", "originals", "*", "*.json")):
            o = load(p)
            self.originals[(o["work"], o["book"])] = o
        self.comments = []
        for p in sorted(glob.glob(os.path.join(ROOT, "library", "comments", "*", "*.json"))):
            data = load(p)
            work = data["work"]
            for entry in data["entries"]:
                text = entry["text"]
                for a, b in self.fixes.get(work, []):
                    text = text.replace(a, b)
                self.comments.append({**entry, "work": work, "text": text,
                                      "source_url": urls.get((work, entry["sources"][0]), self.works[work]["full_text_url"]),
                                      "cites": cites.get(entry["id"], []), "quotes": quotes.get(entry["id"], []),
                                      "quoted_in": quoted_in.get(entry["id"], []), "names": names.get(entry["id"], []),
                                      "scan": printed.get(entry["id"])})
        self.fold_excerpts()
        self.by_id = {c["id"]: c for c in self.comments}
        self.by_id.update({old: self.by_id[new] for old, new in self.folded_into.items() if new in self.by_id})
        # (work, book, chapter) of each page under /works/<work>/<book>/<chapter>/.
        self.work_chapter_pages = {(c["work"], *ref_parts(c["start"])[:2]) for c in self.comments}
        # Whole homilies and tractates (scripts/extract_texts.py), in order,
        # and where each excerpt begins in one.
        # Prefaces of an edition, copied from its scan (scripts/extract/catena/build_preface.py),
        # by each work they introduce.
        self.prefaces = {}
        for p in glob.glob(os.path.join(ROOT, "library", "prefaces", "*.json")):
            x = load(p)
            for wid in x["works"]:
                if wid in self.works:
                    self.prefaces[wid] = x
        self.texts = {}
        for p in glob.glob(os.path.join(ROOT, "library", "texts", "*", "*.json")):
            x = load(p)
            self.texts.setdefault(x["work"], []).append(x)
        # What lies between a work's excerpts (library/rest/, scripts/extract_rest.py):
        # {(work, "JHN.1", the excerpt it follows or None): [items]}.
        self.rest = {}
        for p in glob.glob(os.path.join(ROOT, "library", "rest", "*.json")):
            x = load(p)
            for item in x["items"]:
                self.rest.setdefault((x["work"], item["chapter"], item["after"]), []).append(item)
        self.in_full = {}
        for wid, ts in self.texts.items():
            ts.sort(key=lambda x: int(x["locus"]))
            for x in ts:
                for para in x["paragraphs"]:
                    for cid in para["excerpts"]:
                        self.in_full.setdefault(cid, f"/works/{wid}/{x['locus']}/#{para['id']}")
        # The creeds, councils and confessions (library/creeds/, scripts/extract_creeds.py),
        # oldest first, and the sections of them that cite each verse. They cite
        # in English numbering, as CCEL marks it; Logia's verses are the Hebrew.
        self.creeds = sorted((load(p) for p in glob.glob(os.path.join(ROOT, "library", "creeds", "*.json"))
                              if not os.path.basename(p).startswith("_")),
                             key=lambda d: (d["year"] is not None, d["year"] or 0, d["id"]))
        self.creed_cites = {}
        for d in self.creeds:
            for sec in d["sections"]:
                for c in sec["cites"]:
                    if not (scripture.parse(c["start"]) and scripture.parse(c["end"])):
                        continue
                    a, b = scripture.english_span(c["start"], c["end"])
                    (bk, c1, v1), (_bk, c2, v2) = scripture.parse(a), scripture.parse(b)
                    if c1 != c2 or v2 - v1 > 30:
                        continue                 # a span of chapters lists no one verse
                    for v in range(v1, v2 + 1):
                        rows = self.creed_cites.setdefault((bk, c1, v), [])
                        if not any(r[0] is d and r[1] is sec for r in rows):
                            rows.append((d, sec))
        # The chapters whose Bible text is imported, in canonical order.
        order = list(self.books)
        self.chapters = sorted(
            (tuple(os.path.basename(p)[:-5].split(".")) for p in glob.glob(os.path.join(ROOT, "bible", "owb", "en", "*.json"))),
            key=lambda bc: (order.index(bc[0]), int(bc[1])))
        self.chapters = [(b, int(c)) for b, c in self.chapters]

    def fold_excerpts(self):
        """Show the excerpts that are not commentary of their own as
        library/folds.json says (scripts/find_folds.py): a heading over the
        note that follows it, a Catena Father's name joined to his quotation,
        a pointer with the notes it points to folded under it, and Wesley's
        lists of parallel places with the cross-references. The excerpts'
        words are not changed; a folded excerpt's id still leads to the note
        it is shown with."""
        folds = load(os.path.join(ROOT, "library", "folds.json"))["folds"]
        by_id = {c["id"]: c for c in self.comments}
        self.folded_into, self.see_notes, self.parallels = {}, {}, {}
        dropped = set()
        for c in self.comments:
            f = folds.get(c["id"])
            if not f:
                continue
            if f["kind"] == "heading" and f["into"] in by_id:
                by_id[f["into"]]["heading"] = f["heading"]
            elif f["kind"] == "speaker" and f["into"] in by_id:
                into = by_id[f["into"]]
                joint = c["text"] + (" " if c["text"].endswith(":") else "\n\n")
                into["text"] = joint + into["text"]
                for key in ("cites", "quotes", "names"):
                    into[key] = [{**x, "at": x["at"] + len(joint)} for x in into[key]]
            elif f["kind"] == "see":
                c["see"] = [n for n in f["notes"] if n in by_id and n not in folds]
                continue
            elif f["kind"] == "refs":
                key = ref_parts(c["start"])
                self.parallels.setdefault(key, []).append({"work": c["work"], "refs": f["refs"], "id": c["id"]})
                dropped.add(c["id"])
                continue
            else:
                continue
            self.folded_into[c["id"]] = f["into"]
            dropped.add(c["id"])
        self.comments = [c for c in self.comments if c["id"] not in dropped]

    def see_rows(self, c):
        """The notes an excerpt sends the reader to ("See on Mt 10:2-4"),
        each with where it is and its words, to fold under the pointer."""
        out = []
        for nid in c.get("see", []):
            n = self.by_id.get(nid)
            if not n:
                continue
            b, ch, v = ref_parts(n["start"])
            out.append({"id": nid, "ref": scripture.label(n["start"], n["end"]),
                        "href": chapter_url(b, ch) + f"#v{v}-{n['work']}", "heading": n["heading"], "text": n["text"]})
        return out

    def parallels_on(self, book, chapter, verse):
        """The lists of parallel places on a verse (Wesley's, and JFB's in brackets): [{author, links}]."""
        out = []
        for p in self.parallels.get((book, chapter, verse), []):
            out.append({"author": self.author_of(p["work"])["name"],
                        "links": [{"label": scripture.label(a, b), "href": self.verse_link(a)} for a, b in p["refs"]]})
        return out

    def bible(self, book, chapter):
        return bible_file(book, chapter)

    def chapter_title(self, book, chapter):
        """The heading a chapter opens with ("Jesus and Nicodemus"), at the default wording."""
        return chapter_title(book, chapter)

    def author_of(self, work_id):
        return self.authors[self.works[work_id]["author"]]

    def excerpts_on_verse(self):
        """{(book, chapter, verse): how many excerpts in Logia start there}."""
        if not hasattr(self, "_on_verse"):
            self._on_verse = Counter(ref_parts(c["start"]) for c in self.comments)
        return self._on_verse

    def ordered_works(self, ids=None):
        ids = self.works if ids is None else ids
        return sorted(ids, key=self._work_order)

    def _work_order(self, w):
        # Worked out once a work: by era, then by the year its author died.
        order = self.__dict__.setdefault("_work_orders", {})
        if w not in order:
            order[w] = (ERAS.index(self.author_of(w)["era"]), self.author_of(w)["died"], w)
        return order[w]

    def ordered_authors(self):
        # In the order they lived: by era, then by the year they were born.
        return sorted(self.authors.values(), key=lambda a: (ERAS.index(a["era"]), born(a), a["died"]))

    def in_chapter(self, book, chapter, last_verse):
        """{work: [entries clipped to this chapter as verse numbers]}, each
        with what the reader shows beside it: the Scripture it cites, the
        Fathers it quotes or that quote it, and its place in a whole text."""
        out = {}
        for c in self.by_chapter.get((book, chapter), []):
            sb, sc, sv = ref_parts(c["start"])
            eb, ec, ev = ref_parts(c["end"])
            out.setdefault(c["work"], []).append({
                "id": c["id"], "start": sv if sc == chapter else 1, "end": ev if ec == chapter else last_verse,
                "heading": c["heading"], "excerpt": c["text"], "source_url": c["source_url"],
                "locus": c.get("locus"), "cites": self.cites_for(c), "quotes": self.quote_rows(c),
                "quotedIn": self.quoted_in_rows(c), "names": self.name_rows(c), "inFull": self.in_full.get(c["id"]),
                "words": len(c["text"].split()), "speakers": catena_speakers(c["work"], c["text"]),
                "scan": c["scan"], **({"see": self.see_rows(c)} if c.get("see") else {})})
        return out

    def original_in(self, work, book, chapter):
        """The original of a work's notes on a chapter, for the reader and
        the verse pages: its language, where it was copied from, its
        status, and {verse: [paragraphs]} (None if Logia has none)."""
        o = self.originals.get((work, book))
        if not o:
            return None
        verses = {int(k.split(".")[1]): v for k, v in o["verses"].items() if int(k.split(".")[0]) == chapter}
        if not verses:
            return None
        return {"lang": o["language"], "language": t("original.languages." + o["language"]),
                "edition": o["edition_short"], "scan": o["scan"],
                "status": o["status"], "reviewer": o.get("reviewer") or "", "verses": verses}

    # --- Links between texts (docs/references.md) ---

    def verse_link(self, ref, card=None):
        """Where to read a verse: on Logia if its chapter is here, else on the
        Open Word Bible, which has no deuterocanonical books (None)."""
        book, chapter, verse = scripture.parse(ref)
        if (book, chapter) in self.chapters:
            return chapter_url(book, chapter) + f"#v{verse}" + (f"-{card}" if card else "")
        if book in scripture.DEUTEROCANON or card:
            return None
        return OWB_SITE + chapter_url(book, chapter)

    def cites_for(self, c):
        return [{"at": x["at"], "text": x["text"], "label": scripture.label(x["start"], x["end"]),
                 "href": self.verse_link(x["start"]), "status": x["status"]} for x in c["cites"]]

    def quote_rows(self, c):
        """A catena excerpt's quotations, traced to the quoted works."""
        out = []
        for q in c["quotes"]:
            w, a = self.works[q["work"]], self.author_of(q["work"])
            held = self.by_id.get(q["excerpt"])
            url = self.urls.get((q["work"], q["source"]), w["full_text_url"]) + (f"#{q['para']}" if q["para"] else "")
            out.append({"label": q["label"], "author": a["name"], "where": locus_label(w, q["locus"]),
                        "exact": bool(q["para"]), "url": url, "status": q["status"],
                        "href": self.verse_link(held["start"], held["work"]) if held else None,
                        "ref": scripture.label(held["start"], held["end"]) if held else None})
        return out

    def quoted_in_rows(self, c):
        """The catena excerpts that quote this excerpt's passage."""
        out = []
        for q in c["quoted_in"]:
            cat = self.by_id[q["in"]]
            w, a = self.works[cat["work"]], self.author_of(cat["work"])
            out.append({"author": a["name"], "title": w["title"].split(":")[0], "status": q["status"],
                        "ref": scripture.label(cat["start"], cat["end"]),
                        "href": self.verse_link(cat["start"], cat["work"])})
        return out

    def name_rows(self, c):
        """The other commentators an excerpt names, once each, in the order
        named: their page, and their own words on the same verse if Logia
        holds any."""
        out, seen = [], set()
        for m in c["names"]:
            if m["author"] in seen or m["author"] not in self.authors:
                continue
            seen.add(m["author"])
            a = self.authors[m["author"]]
            here = next((x for x in self.on_start.get(c["start"], []) if self.works[x["work"]]["author"] == a["id"]), None)
            out.append({"author": a["name"], "url": f'/commentators/{a["id"]}/', "status": m["status"],
                        "href": self.verse_link(here["start"], here["work"]) if here else None,
                        "ref": scripture.label(here["start"], here["end"]) if here else None})
        return out

    @property
    def on_start(self):
        if not hasattr(self, "_on_start"):
            self._on_start = {}
            for x in self.comments:
                self._on_start.setdefault(x["start"], []).append(x)
        return self._on_start

    def whole_on(self, ref):
        """The whole homilies and tractates that expound a verse (the work's
        second structure, by verse): each with where the verse begins in it,
        the first paragraph marked with that verse, or the text's top when
        only its heading's range covers it."""
        out = []
        b, ch, v = scripture.parse(ref)
        for wid, x, lo, hi in self._text_spans.get(b, []):
            if not lo <= (ch, v) <= hi:
                continue
            w, a = self.works[wid], self.author_of(wid)
            # Only a paragraph the text's page shows has an id to link to:
            # the title and the short headings under it are shown as the head.
            para = next((p for p in text_body(x) if p["verse"] == ref), None)
            where = locus_label(w, para["locus"] if para and para["locus"].split(".")[-1] != "1" else x["locus"])
            out.append({"author": a["name"], "short": short_name(a), "work_id": wid, "where": where,
                        "href": f"/works/{wid}/{x['locus']}/" + (f"#{para['id']}" if para else "")})
        return out

    @functools.cached_property
    def _text_spans(self):
        """{book: [(work, text, (chapter, verse), (chapter, verse))]} for the
        whole texts, in whole_on's order, their ranges read once."""
        out = {}
        for wid in self.ordered_works(self.texts):
            for x in self.texts[wid]:
                sb, sc, sv = scripture.parse(x["verses"]["start"])
                _, ec, ev = scripture.parse(x["verses"]["end"])
                out.setdefault(sb, []).append((wid, x, (sc, sv), (ec, ev)))
        return out

    def cited_by(self, book, chapter, verses):
        """{verse: [excerpts anywhere in the library that cite it while
        commenting on another verse]}."""
        first, last = verses[0], verses[-1]
        out = {str(v): [] for v in verses}
        for c, x in self.cites_by_chapter.get((book, chapter), []):
            cb, cc, cv = ref_parts(c["start"])
            _, ec, ev = ref_parts(c["end"])
            b, ch, v = scripture.parse(x["start"])
            _, ch2, v2 = scripture.parse(x["end"])
            for verse in range(v if ch == chapter else first, (v2 if ch2 == chapter else last) + 1):
                rows = out.get(str(verse))
                if rows is None or (cb == book and (cc, cv) <= (chapter, verse) <= (ec, ev)):
                    continue                 # not in this chapter, or already on the verse
                if any(r["id"] == c["id"] for r in rows):
                    continue
                a = self.author_of(c["work"])
                rows.append({"id": c["id"], "author": a["name"], "author_dates": a["dates"],
                             "tradition": a["tradition"], "era": a["era"], "died": a["died"],
                             "ref": scripture.label(c["start"], c["end"]),
                             "href": self.verse_link(c["start"], c["work"]) or self.works[c["work"]]["full_text_url"],
                             "text": x["text"], "snippet": cite_snippet(c["text"], x["at"], len(x["text"]))})
        for rows in out.values():
            rows.sort(key=lambda r: (ERAS.index(r["era"]), r["died"]))
        return out

    @functools.cached_property
    def cites_by_chapter(self):
        """{(book, chapter): [(excerpt, citation)]} for every citation of a
        chapter, in the library's order, so cited_by need not scan them all."""
        out = {}
        for c in self.comments:
            for x in c["cites"]:
                b, ch, _v = scripture.parse(x["start"])
                _, ch2, _v2 = scripture.parse(x["end"])
                for n in range(ch, ch2 + 1):
                    out.setdefault((b, n), []).append((c, x))
        return out

    def comments_in_book(self, book):
        """The excerpts on any chapter of a book."""
        return [c for (b, _ch), cs in self.by_chapter.items() if b == book for c in cs]

    def comments_in(self, book, chapter):
        """The excerpts on a chapter of a book."""
        return self.by_chapter.get((book, chapter), [])

    @functools.cached_property
    def by_chapter(self):
        out = {}
        for c in self.comments:
            sb, sc, _ = ref_parts(c["start"])
            _, ec, _ = ref_parts(c["end"])
            for ch in range(sc, ec + 1):
                out.setdefault((sb, ch), []).append(c)
        return out

    @functools.cached_property
    def voices_on(self):
        """{(book, chapter, verse): [works commenting on it]}, in the reader's order."""
        out = {}
        for c in self.comments:
            sb, sc, sv = ref_parts(c["start"])
            _, ec, ev = ref_parts(c["end"])
            if sc != ec:
                continue
            for v in range(sv, ev + 1):
                ws = out.setdefault((sb, sc, v), [])
                if c["work"] not in ws:
                    ws.append(c["work"])
        return {k: self.ordered_works(ws) for k, ws in out.items()}

    def verse_pages(self, book, chapter):
        """The verses of a chapter that have a page of their own: those with commentary."""
        return sorted(v for b, c, v in self.voices_on if (b, c) == (book, chapter))

    def verses(self, book, chapter):
        """The verse numbers of a chapter, as the Open Word Bible has them."""
        return chapter_verses(book, chapter)

    def plain(self, book, chapter):
        """{verse: its plain Balanced text} for a chapter."""
        return chapter_plain(book, chapter)

    def related(self, book, chapter, bible):
        """{verse: [verses it cross-references that have commentary]} for the
        verses no one in the library comments on: each with its text and the
        first words of one voice on it, copied as the excerpt reads."""
        out = {}
        for v, refs in bible["crossrefs"].items():
            if (book, chapter, int(v)) in self.voices_on:
                continue
            rows = []
            for x in refs:
                p = x.split(".")
                if len(p) < 3:
                    continue
                key = (p[0], int(p[1]), int(p[2].split("-")[0]))
                works = self.voices_on.get(key)
                if not works or (key[0], key[1]) not in self.chapters:
                    continue
                ref = f"{key[0]}.{key[1]}.{key[2]}"
                c = self._first_from.get((works[-1], ref)) or next(
                    c for c in self._by_work_chapter.get((works[-1], *key[:2]), [])
                    if ref_parts(c["start"])[2] <= key[2] <= ref_parts(c["end"])[2])
                a = self.author_of(c["work"])
                rows.append({"ref": scripture.label(ref), "href": chapter_url(key[0], key[1]) + f"#v{key[2]}",
                             "n": len(works), "text": self.plain(key[0], key[1]).get(key[2], ""),
                             "author": a["name"], "era": a["era"], "snippet": snippet(c["text"], 30)})
                if len(rows) == 2:
                    break
            if rows:
                out[v] = rows
        return out

    @functools.cached_property
    def _first_from(self):
        """{(work, start): the work's first excerpt that begins there}."""
        out = {}
        for c in self.comments:
            out.setdefault((c["work"], c["start"]), c)
        return out

    @functools.cached_property
    def _by_work_chapter(self):
        """{(work, book, chapter): the work's excerpts that begin there, in the library's order}."""
        out = {}
        for c in self.comments:
            out.setdefault((c["work"], *ref_parts(c["start"])[:2]), []).append(c)
        return out

    def coverage(self):
        """{(book, chapter): (number of works, [verses with commentary])}."""
        return self._coverage

    @functools.cached_property
    def _coverage(self):
        # Every page's menus read it, so it is worked out once.
        cov = {}
        for c in self.comments:
            sb, sc, sv = ref_parts(c["start"])
            _, ec, ev = ref_parts(c["end"])
            for ch in range(sc, ec + 1):
                works, verses = cov.setdefault((sb, ch), (set(), set()))
                works.add(c["work"])
                verses.update(range(sv if ch == sc else 1, (ev if ch == ec else 999) + 1))
        return {k: (len(w), sorted(v)) for k, (w, v) in cov.items()}


@functools.lru_cache(maxsize=64)
def bible_file(book, chapter):
    """A chapter's Bible file, read once while the pages near it are built
    (the build reads each chapter's file for its reader, verse pages, search
    records and others' links to it). Read only: callers don't change it."""
    bible = load(os.path.join(ROOT, "bible", "owb", "en", f"{book}.{chapter}.json"))
    if bible.get("source") == "hbo":
        for words in bible["words"].values():
            for w in words:
                w["gloss"] = hebrew_gloss(w.get("gloss"))
    return bible


def hebrew_gloss(gloss):
    """A Hebrew word's gloss as a reader says it. MACULA joins the English of
    one Hebrew word with dots ("he.said", "[the].land"); the imported file
    keeps them, and the pages show spaces ("he said", "[the] land")."""
    return re.sub(r"(?<=\S)\.(?=\S)", " ", gloss or "")


@functools.lru_cache(maxsize=None)
def chapter_title(book, chapter):
    bible = bible_file(book, chapter)
    return default_wording(next((r["heading"] for r in bible["records"] if r["heading"]), ""))


@functools.lru_cache(maxsize=None)
def chapter_plain(book, chapter):
    return plain_verses(bible_file(book, chapter))


@functools.lru_cache(maxsize=None)
def chapter_verses(book, chapter):
    return tuple(bible_file(book, chapter)["verses"])


def span_text(verses):
    return f"{verses[0]}–{verses[-1]}" if verses else ""


# --- Page frame: header, settings menu, footer --------------------------------

def prefs_menu():
    def option(value, default, face, name):
        on = value == default
        return (f'<button type="button" role="radio" aria-checked="{"true" if on else "false"}" '
                f'tabindex="{0 if on else -1}" data-value="{value}">{face}{e(name)}'
                f'<span class="check" aria-hidden="true">&#10003;</span></button>')

    def group(pref, default, options):
        return (f'<p class="prefs-label" id="prefs-{pref}">{e(t("prefs." + pref))}</p>'
                f'<div role="radiogroup" aria-labelledby="prefs-{pref}" data-pref="{pref}" data-default="{default}">'
                + "".join(option(v, default, face, name) for v, face, name in options) + "</div>")

    def sample(pref, value):
        if pref in ("motion", "level", "excerpt", *WORDING):
            return ""
        if pref == "leading":
            gap = LEADING_GAPS[value]
            lines = "".join(f'<line x1="2" x2="{24 if i < 2 else 16}" y1="{y}" y2="{y}"/>'
                            for i, y in enumerate((13 - gap, 13, 13 + gap)))
            inner = ('<svg width="26" height="26" viewBox="0 0 26 26" fill="none" stroke="currentColor" '
                     f'stroke-width="2" stroke-linecap="round" aria-hidden="true">{lines}</svg>')
        else:
            inner = "Aa"
        return f'<span class="sample" aria-hidden="true">{inner}</span>'

    theme = group("theme", "light", [
        (v, f'<span class="swatch" style="--sw-bg:{bg};--sw-accent:{accent}" aria-hidden="true"></span>', t("theme." + v))
        for v, bg, accent in COLOUR_MODES])
    rows = [group(pref, default, [(v, sample(pref, v), t(f"{pref}.{v}")) for v in values])
            for pref, default, values in DISPLAY_PREFS]
    label = e(t("prefs.display"))
    return ('<div class="prefs"><button type="button" class="tool-btn prefs-btn" aria-expanded="false" '
            f'aria-controls="colour-menu" aria-label="{label}" title="{label}">{GEAR}</button>'
            f'<div id="colour-menu" class="prefs-menu" role="group" aria-label="{label}" hidden>'
            + theme + "".join(rows) + "</div></div>")


@functools.cache
def nav_menus(lib):
    def row(href, title, note="", ico=None, ext=False, current=False):
        lead = f'<span class="dd-ico">{icon(ico)}</span>' if ico else ""
        note = f'<span class="dd-note">{e(note)}</span>' if note else ""
        rel = ' rel="noopener"' if ext else ""
        return (f'<a class="dd-item" href="{href}"{rel}>{lead}'
                f'<span class="dd-text"><span class="dd-title">{e(title)}</span>{note}</span></a>')

    def all_link(href, label):
        return f'<a class="dd-all" href="{href}">{e(label)} {icon("arrow", 16)}</a>'

    cov = lib.coverage()
    rows = []
    for code in lib.books:
        done = sum(1 for (b, _c) in cov if b == code)
        if done:
            rows.append(f'<a class="dd-item dd-book" href="/{code.lower()}/" data-book="{code.lower()}">'
                        f'<span class="dd-title">{e(lib.books[code]["en"])}</span>'
                        f'<span class="dd-count" aria-hidden="true">{done}/{lib.books[code]["chapters"]}</span></a>')
    read = (f'<a class="dd-item lg-dd-resume" href="/" data-resume="{e(t("home.resume"))}" hidden></a>'
            f'<div class="dd-testaments lg-dd-read"><div class="dd-col" style="--cols: 1"><p class="dd-head">{e(t("nav.with_commentary"))}</p>'
            f'<div class="dd-books">{"".join(rows)}</div></div>'
            f'<div class="lg-dd-chapters" data-nav-chapters aria-live="polite" hidden></div></div>'
            f'<div class="dd-alls">{all_link("/read/", t("nav.all_books"))}</div>')
    # Eras stack in columns of at most PER_COL names, and an era longer
    # than that spreads over two or more columns, so the whole list fits
    # the panel without scrolling.
    per_col, cols, stack, rows_in = 9, [], [], 0
    for era in ERAS:
        authors = [a for a in lib.ordered_authors() if a["era"] == era]
        if not authors:
            continue
        group = (f'<p class="dd-head">{e(t("eras." + era))}</p>'
                 + "".join(row(f'/commentators/{a["id"]}/', a["name"], a["dates"]) for a in authors))
        span = -(-len(authors) // per_col)
        if span > 1:
            cols.append((f'<div class="dd-col lg-dd-split" style="--span: {span}">{group}</div>', span))
        elif stack and rows_in + len(authors) <= per_col:
            stack.append(group)
            rows_in += len(authors)
            cols[-1] = (f'<div class="dd-col">{"".join(stack)}</div>', 1)
        else:
            stack, rows_in = [group], len(authors)
            cols.append((f'<div class="dd-col">{group}</div>', 1))
        if span > 1:
            stack, rows_in = [], 0
    people = (f'<div class="dd-cols lg-dd-people" style="--cols: {sum(n for _c, n in cols)}">{"".join(c for c, _n in cols)}</div>'
              f'<div class="dd-alls">{all_link(era_url(ERAS[0]), t("era.fathers_nav"))}{all_link("/commentators/", t("nav.all_commentators"))}</div>')
    explore = (f'<div class="dd-cols" style="--cols: 3"><div class="dd-col lg-dd-split" style="--span: 2"><p class="dd-head">{e(t("nav.explore_read"))}</p>'
               + row("/explore/", t("nav.explore_page"), t("nav.explore_page_note"), "compass")
               + row("/search/", t("nav.search_words"), t("nav.search_words_note"), "list")
               + row("/readings/", t("nav.readings"), t("nav.readings_note"), "star")
               + row("/topics/", t("nav.topics"), t("nav.topics_note"), "list")
               + row("/plans/", t("nav.plans"), t("nav.plans_note"), "star")
               + row("/explore/most-cited/", t("nav.most_cited"), t("nav.most_cited_note"), "list")
               + row("/random/", t("nav.random"), t("nav.random_note"), "compass")
               + row("/quiz/", t("quiz.heading"), t("nav.quiz_note"), "star")
               + row("/in-order/", t("in_order.heading"), t("nav.in_order_note"), "star")
               + row("/tonight/", t("tonight.heading"), t("nav.tonight_note"), "book")
               + "".join(row(collection_path(c), t(f'nav.collection_{c["id"]}'), t(f'nav.collection_{c["id"]}_note'), "list")
                         for c in collections(lib) if c.get("menu", True))
               + row("/most-discussed/", t("most.all_heading"), t("nav.most_note"), "users")
               + row("/who-names-whom/", t("names.heading"), t("names.nav_note"), "users")
               + "".join(row(f"/{b.lower()}/most-discussed/", t("nav.most", book=lib.books[b]["en"]), t("nav.most_note"), "users")
                         for b in dict.fromkeys(b for b, _c, _v in lib.voices_on) if b == "JHN")
               + f'</div><div class="dd-col"><p class="dd-head">{e(t("nav.explore_guides"))}</p>'
               + "".join(row(g["path"], g["title"], "", "info") for g in guides())
               + row("/differ/", t("differ.index_title"), "", "info")
               + (row("/creeds/", t("creeds.index_title"), "", "info") if lib.creeds else "")
               + row("/open-data/", t("nav.open_data"), t("nav.open_data_note"), "data")
               + row("/sheets/", t("nav.sheets"), t("nav.sheets_note"), "list")
               + row("/new/", t("nav.new"), t("nav.new_note"), "star")
               + "</div></div>")
    about = "".join((
        row("/about/", t("nav.about_logia"), t("nav.about_logia_note"), "info"),
        row("/family/", t("family.heading"), t("nav.family_note"), "compass"),
        row("/about/#checked", t("nav.checked"), t("nav.checked_note"), "check"),
        row("/about/rules/", t("nav.rules"), t("nav.rules_note"), "check"),
        row("/ai/", t("nav.ai"), t("nav.ai_note"), "info"),
        row("/linker/", t("nav.linker"), t("nav.linker_note"), "code"),
        row("/widget/", t("nav.widget"), t("nav.widget_note"), "code"),
        row("/about/help/", t("help.heading"), t("nav.help_note"), "users"),
        row(OWB_SITE + "/", t("nav.owb"), t("nav.owb_note"), "book", ext=True),
        row(GITHUB_URL, t("nav.source"), t("nav.source_note"), "code", ext=True)))
    return (("read", t("nav.read"), "book", "/read/", read, "dd-read"),
            ("commentators", t("nav.commentators"), "users", "/commentators/", people, "dd-wide"),
            ("explore", t("nav.explore"), "compass", "/explore/", explore, "dd-wide lg-dd-explore"),
            ("about", t("nav.about"), "info", "/about/", about, "dd-about"))


def account_menu(path):
    """Signed out, "Sign in", leading to Open Word Bible's /handoff/ and back
    to this page; signed in, the reader's initial, opening their name, Saved,
    their account on Open Word Bible and signing out. web/account.js runs it."""
    href = f"{OWB_SITE}/handoff/?site=logia&to={quote(path, safe='')}"
    label = e(t("account.your_account"))
    return (
        '<div class="account-menu">'
        f'<a class="sign-in-btn" href="{e(href)}" data-login title="{e(t("account.sign_in_title"))}">{icon("user")}<span>{e(t("account.sign_in"))}</span></a>'
        f'<button type="button" class="tool-btn avatar-btn" aria-expanded="false" aria-controls="account-pop" '
        f'aria-label="{label}" title="{label}" hidden><span class="account-initial"></span></button>'
        f'<div class="account-pop" id="account-pop" role="group" aria-label="{label}" hidden>'
        '<p class="who"><strong class="who-name"></strong><span class="who-email"></span></p>'
        f'<a class="pop-item" href="/saved/">{e(t("account.saved"))}</a>'
        f'<a class="pop-item" href="{OWB_SITE}/account/" rel="noopener">{e(t("account.account_page"))}</a>'
        f'<button type="button" class="pop-item sign-out">{e(t("account.sign_out"))}</button>'
        '</div></div>')


def search_palette():
    """The header's search button and the pop-up it opens: Open Word Bible's
    search button and palette (style.css), as a modal <dialog>, so focus
    stays in it and Esc closes it. "/" and Ctrl+K open it too; its box is a
    lg-search like the others (web/logia.js)."""
    label, close = e(t("search.open")), e(t("search.close"))
    return (f'<button type="button" class="tool-btn search-btn" data-search-open aria-haspopup="dialog" aria-controls="palette" '
            f'title="{e(t("search.key_hint"))}">{SEARCH_ICON}<span class="search-label">{label}</span>'
            '<kbd class="search-kbd" aria-hidden="true">/</kbd></button>'
            f'<dialog class="palette lg-palette" id="palette" aria-label="{e(t("search.label"))}">'
            '<form class="palette-box lg-search lg-pal-search" role="search" action="/read/" autocomplete="off">'
            f'<div class="palette-form">{SEARCH_ICON}'
            f'<input type="search" name="q" id="pal-q" placeholder="{e(t("search.placeholder"))}" aria-label="{e(t("search.label"))}" '
            'role="combobox" aria-expanded="false" aria-controls="pal-q-list" aria-autocomplete="list">'
            f'<button type="button" class="lg-pal-close" data-search-close aria-label="{close}" title="{close}"><kbd>Esc</kbd></button></div>'
            f'<ul class="palette-list lg-sugg" id="pal-q-list" role="listbox" aria-label="{e(t("search.label"))}" hidden></ul>'
            f'<p class="palette-empty lg-pal-hint">{e(t("search.hint"))}</p>'
            f'<p class="palette-foot"><span><kbd>↑</kbd><kbd>↓</kbd> {e(t("search.foot_choose"))}</span>'
            f'<span><kbd>Enter</kbd> {e(t("search.foot_go"))}</span><span><kbd>Esc</kbd> {e(t("search.foot_close"))}</span></p>'
            '</form></dialog>')


def header_place(lib, path):
    """The book and chapter a page is in, from its address ("/jhn/3/16/" is
    John 3; "/jhn/" and "/jhn/most-discussed/" are John): (code, chapter or
    None), or (None, None)."""
    m = re.match(r"/([a-z0-9]{3})/(?:(\d+)/)?", path or "")
    code = m[1].upper() if m else None
    if code not in lib.books:
        return None, None
    chapter = int(m[2]) if m[2] and 1 <= int(m[2]) <= lib.books[code]["chapters"] else None
    return code, chapter


@functools.lru_cache(maxsize=None)
def nav_data(lib):
    """What the header's chapter pickers need (web/logia.js): each book's
    name, chapters and those with commentary, in Bible order."""
    cov = lib.coverage()
    books = {code: {"name": b["en"], "n": b["chapters"], "has": sorted(c for bk, c in cov if bk == code)}
             for code, b in lib.books.items()}
    return {"books": books, "ui": {"chapters": t("nav.chapters_of"), "others": t("nav.other_books"),
                                   "has": t("nav.has_commentary"),
                                   "back": t("nav.back_to", ref="{ref}")}}


def where_switcher(lib, path):
    """On a book's pages, "‹ John 3 ›": the button opens a chapter picker
    (web/logia.js builds it), the arrows go to the chapter before and after."""
    book, chapter = header_place(lib, path)
    if not book:
        return ""
    name = lib.books[book]["en"]
    label = f"{one(name)} {chapter}" if chapter else name
    turns = ["", ""]
    if chapter:
        order = lib.chapters
        i = order.index((book, chapter)) if (book, chapter) in order else -1
        for k, j, key in ((0, i - 1, "prev"), (1, i + 1, "next")):
            if i >= 0 and 0 <= j < len(order):
                b, c = order[j]
                text = t(f"nav.{key}_chapter", ref=f'{cname(lib, b)} {c}')
                turns[k] = (f'<a class="lg-turn-btn" rel="{key}" href="{chapter_url(b, c)}" aria-label="{e(text)}" '
                            f'title="{e(text)}">{icon(key, 16)}</a>')
    pick = e(t("nav.pick_chapter"))
    return (f'<div class="lg-where" data-book="{book}" data-chapter="{chapter or ""}">{turns[0]}'
            f'<button type="button" class="lg-where-btn" aria-expanded="false" aria-controls="lg-where-pop" '
            f'title="{pick}"><span class="lg-where-name">{e(label)}</span>{icon("chevron", 14, "icon caret")}</button>'
            f'{turns[1]}<div class="lg-where-pop" id="lg-where-pop" role="group" aria-label="{pick}" hidden></div></div>')


@functools.lru_cache(maxsize=None)
def menus_file(lib):
    """The header's dropdown panels (nav_menus) as JSON, {key: html}, and
    their address, which changes with them. They were most of every page's
    header; web/site.js (the Open Word Bible's, as on openwordbible.org)
    fetches them the first time a reader reaches for the menus, and marks
    the link to the page it is on."""
    text = json.dumps({key: panel for key, _l, _i, _h, panel, _c in nav_menus(lib)},
                      ensure_ascii=False, separators=(",", ":"))
    return text, digest_url(f"/menus-{LANG}.json", text)


def site_header(lib, current, path):
    home_on = current == "/"
    items = [f'<li><a class="nav-link" href="/"{" aria-current=page" if home_on else ""}>'
             f'{icon("home")}<span>{e(t("nav.home"))}</span></a></li>']
    # Each section is split in two: its name is a link to the section's
    # page (so it opens in a new tab and can be copied), and the arrow beside
    # it opens the panel. Each panel is empty in the page (menus_file); a
    # trigger's data-href is where a reader goes if it can't be fetched.
    for key, label, ico, href, _panel, cls in nav_menus(lib):
        on = current == href
        here = ' aria-current="page"' if path == href else ""
        menu = e(t("nav.open_menu", section=label))
        items.append(
            f'<li class="nav-item lg-split"><a class="nav-link lg-nav-word{" active" if on else ""}" href="{href}"{here}>'
            f'{icon(ico)}<span>{e(label)}</span></a>'
            f'<button type="button" class="nav-link nav-trigger lg-nav-caret" aria-expanded="false" aria-controls="dd-{key}" '
            f'data-href="{href}" aria-label="{menu}" title="{menu}">{icon("chevron", 15, "icon caret")}</button>'
            f'<div class="dropdown {cls}" id="dd-{key}" hidden></div></li>')
    # On a phone the menu opens with the search and the reader's place.
    items.insert(0, f'<li class="lg-nav-phone"><button type="button" class="lg-nav-search" data-search-open aria-haspopup="dialog" '
                    f'aria-controls="palette">{SEARCH_ICON}<span>{e(t("search.placeholder"))}</span></button>'
                    f'<a class="lg-nav-resume" href="/" data-resume="{e(t("home.resume"))}" hidden></a></li>')
    menu = e(t("nav.menu"))
    book, chapter = header_place(lib, path)
    # How far through the text: on a chapter in the reader, and on a whole
    # homily or tractate (/works/<work>/<n>/).
    progress = ('<div class="lg-progress" aria-hidden="true"><span></span></div>'
                if (chapter and path == chapter_url(book, chapter)) or re.fullmatch(r"/works/[^/]+/\d+/", path or "") else "")
    dark, saved = e(t("nav.dark_mode")), e(t("account.saved"))
    return f"""<header class="site"><div class="wrap bar">
<a class="brand" href="/" aria-label="Logia"{" aria-current=page" if home_on else ""}>{MARK}<span class="brand-name">Logia</span></a>
{where_switcher(lib, path)}
<nav class="primary" id="site-nav" aria-label="{e(t("nav.main"))}" data-menus="{menus_file(lib)[1]}"><ul class="nav-list">{"".join(items)}</ul></nav>
<div class="tools">
{search_palette()}
<button type="button" class="tool-btn lg-theme-btn" data-theme-toggle aria-pressed="false" aria-label="{dark}" title="{dark}" hidden>{icon("moon")}{icon("sun")}</button>
<a class="tool-btn lg-saved-btn" href="/saved/" aria-label="{saved}" title="{saved}">{icon("bookmark")}</a>
{account_menu(path)}
{prefs_menu()}
<button type="button" class="tool-btn menu-btn" aria-expanded="false" aria-controls="site-nav" aria-label="{menu}">{icon("menu", 22)}{icon("close", 22)}</button>
</div>
</div>{progress}<script type="application/json" id="nav-data">{nav_json(lib)}</script></header>"""


@functools.lru_cache(maxsize=None)
def nav_json(lib):
    return json.dumps(nav_data(lib), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


# The sources of the Bible text and its word data, credited in the footer
# with a link each (CC BY asks for attribution): (catalog key, address).
FOOT_SOURCES = (("owb", OWB_SITE + "/"), ("sblgnt", "https://sblgnt.com/"),
                ("wlc", "https://tanach.us/"), ("macula", "https://github.com/Clear-Bible"),
                ("oshb", "https://hb.openscriptures.org/"),
                ("openbible", "https://www.openbible.info/labs/cross-references/"),
                ("commentary", "/about/#checked"))

# How far ahead the footer's season line knows the lectionary's days.
FOOT_SEASON_AHEAD = 180

# The canon's parts, by their first book, for the footer's map of the books.
CANON_PARTS = (("law", "GEN"), ("history", "JOS"), ("wisdom", "JOB"), ("prophets", "ISA"),
               ("gospels", "MAT"), ("paul", "ROM"), ("letters", "HEB"), ("revelation", "REV"))

# The most-discussed verses the footer shows: none with fewer excerpts than
# this, so a book with little commentary yet doesn't look half done.
FOOT_MOST_MIN = 10


def site_footer(lib, path="/", title="Logia"):
    """The footer: a card to the next chapter on a page in a book, then the
    parts every page shares, built once, around this book's most-discussed
    verses and a link to report a problem with this page."""
    memo = lib.__dict__.setdefault("_footer", {})
    if "frame" not in memo:
        memo["frame"] = build_footer(lib)
    head, tail = memo["frame"]
    book, chapter = footer_place(lib, path)
    if book not in memo:
        memo[book] = foot_most(lib, book)
    report = (f"{GITHUB_URL}/issues/new?title={quote(t('footer.report_title', page=title))}"
              f"&body={quote(t('footer.report_body', url=SITE_URL + path))}")
    return (head.replace("<!--next-->", foot_next(lib, book, chapter)).replace("<!--most-->", memo[book])
            + tail.replace("{{report}}", e(report)))


def footer_place(lib, path):
    """(book, chapter) for a page in a book: /jhn/ is (JHN, 0), /jhn/3/ and
    /jhn/3/16/ are (JHN, 3); any other page is (None, 0)."""
    parts = [x for x in path.split("/") if x]
    book = parts[0].upper() if parts else ""
    if book not in lib.books:
        return None, 0
    if len(parts) == 1:
        return book, 0
    return (book, int(parts[1])) if parts[1].isdigit() else (book, -1)


def foot_next(lib, book, chapter):
    """The chapter after this one, or a book's first chapter on its own page."""
    if book is None or chapter < 0:
        return ""
    at = lib.__dict__.setdefault("_chapter_at", {bc: i for i, bc in enumerate(lib.chapters)})
    if chapter == 0:
        nxt, label = (book, 1), t("footer.start_book")
    else:
        i = at.get((book, chapter))
        if i is None or i + 1 >= len(lib.chapters):
            return ""
        nxt, label = lib.chapters[i + 1], t("footer.next_chapter")
    b, c = nxt
    heading = chapter_title(b, c)
    return (f'<a class="lg-foot-next" href="{chapter_url(b, c)}"><span class="lg-foot-next-label">{e(label)}</span>'
            f'<span class="lg-foot-next-ref">{e(cname(lib, b))} {c}'
            + (f' <span class="lg-foot-next-title">{e(heading)}</span>' if heading else "")
            + f'</span><span class="lg-foot-next-go" aria-hidden="true">{e(t("footer.read_on"))}</span></a>')


def foot_most(lib, book):
    """The three most-discussed verses: in this book on a page in it, else in
    the whole library; only verses with at least FOOT_MOST_MIN excerpts."""
    books = sorted({b for b, _c in lib.coverage()}, key=list(lib.books).index)

    def top(within):
        return sorted(((n, -list(lib.books).index(b), b, ch, v) for b in within
                       for (ch, v), n in verse_counts_cached(lib, b).items() if n >= FOOT_MOST_MIN),
                      key=lambda r: (-r[0], -r[1], r[3], r[4]))

    mine = book in books
    ranked = top([book])[:3] if mine else []
    if not ranked:
        # Outside a book, or in one with no verse that clears the bar yet:
        # the most-discussed verse of each of the three busiest books, so the
        # list shows the library's breadth rather than one book three times.
        mine, ranked, seen = False, [], set()
        for r in top(books):
            if r[2] not in seen:
                seen.add(r[2])
                ranked.append(r)
            if len(ranked) == 3:
                break
    if not ranked:
        return ""
    chips = "".join(f'<li><a class="book-chip" href="{verse_url(b, ch, v)}">{e(verse_ref(lib, b, ch, v))} '
                    f'<span class="lg-chip-n" title="{e(t("footer.excerpts_title", n=n))}">{n}</span></a></li>'
                    for n, _o, b, ch, v in ranked)
    head = t("footer.most_in", book=lib.books[book]["en"]) if mine else t("footer.most")
    more = (f'<p class="lg-foot-more"><a href="/{book.lower()}/most-discussed/">{e(t("footer.most_all", book=lib.books[book]["en"]))}</a></p>'
            if mine else "")
    return (f'<section class="lg-foot-most" aria-labelledby="foot-most"><h2 id="foot-most">{e(head)}'
            f' <span class="lg-foot-unit">{e(t("footer.most_unit"))}</span></h2>'
            f'<ul class="book-chips">{chips}</ul>{more}</section>')


def foot_season(lib):
    """The church year's days with a Logia page, with their dates for three
    years: web/logia.js names the next one when it is near."""
    data = {o["id"]: o for o in load(os.path.join(ROOT, "library", "occasions.json"))["occasions"]}
    year = datetime.date.today().year
    days = [{"name": t(f"occasions.{oid}.name"), "href": t(f"occasions.{oid}.path"),
             "dates": [d.isoformat() for d in occasion_dates(data[oid], (year - 1, year, year + 1))]}
            for oid, *_rest in occasions(lib)]
    # The lectionary's Sundays and holy days for the next half year, each to
    # its readings page, so that the line can name today; a day that also
    # has its own page above keeps that page.
    taken = {iso for d in days for iso in d["dates"]}
    today = datetime.date.today()
    first, last = (today - datetime.timedelta(days=1)).isoformat(), (today + datetime.timedelta(days=FOOT_SEASON_AHEAD)).isoformat()
    for d in (sundays() or {"days": []})["days"]:
        if first <= d["date"] <= last and d["date"] not in taken:
            days.append({"name": d["name"].replace(" - ", " – "), "href": f'{reading_url(d["date"])}',
                         "dates": [d["date"]], "go": t("footer.season_readings")})
    return (f'<p class="lg-foot-season" hidden data-text="{e(t("footer.season"))}" data-today="{e(t("footer.season_today"))}" '
            f'data-go="{e(t("footer.season_go"))}" '
            f'data-days="{e(json.dumps(days, ensure_ascii=False, separators=(",", ":")))}"></p>')


def book_abbr(book):
    return t("footer.abbr." + book)


def build_footer(lib):
    """The parts of the footer every page shares, as (head, tail): the page's
    own next-chapter card goes in head at <!--next-->, its most-discussed
    verses at <!--most-->, and its report link in tail at {{report}}."""
    def links(pairs):
        return "".join(f'<li><a href="{href}"{" rel=noopener" if href.startswith("http") else ""}>{e(label)}</a></li>'
                       for href, label in pairs)

    def column(key, href, pairs):
        # The heading is a link to the column's own page; on a phone a button
        # beside it folds the list away (web/logia.js).
        return (f'<nav class="lg-foot-col" aria-labelledby="foot-{key}"><h2 id="foot-{key}"><a href="{href}">{e(t("footer." + key))}</a>'
                f'<button type="button" class="lg-foot-fold" aria-expanded="true" aria-controls="foot-{key}-list" '
                f'aria-label="{e(t("footer.fold", name=t("footer." + key)))}" hidden></button></h2>'
                f'<ul id="foot-{key}-list">{links(pairs[:7])}</ul></nav>')

    covered = {b for b, _c in lib.coverage()}
    first = next(b for b in lib.books if b in covered)
    read = [("/readings/", t("footer.readings")), ("/topics/", t("nav.topics")), ("/sheets/", t("nav.sheets"))] + (
        [("/creeds/", t("creeds.index_title"))] if lib.creeds else []) + [("/differ/", t("footer.differ"))]
    explore = [(g["path"], g["title"]) for g in guides()][:5] + [("/new/", t("nav.new"))]
    people = [(era_url(era), t("era.fathers_nav") if era == ERAS[0] else t("eras." + era)) for era in ERAS if any(a["era"] == era for a in lib.authors.values())]
    data = [(f"/downloads/logia-{LANG}.{x}", t("footer.download", kind=x.upper())) for x in ("json", "csv")] + [
        (GITHUB_URL + "/releases", t("footer.releases")), (GITHUB_URL, t("nav.source"))]
    about = [("/about/#checked", t("nav.checked")), ("/about/rules/", t("nav.rules")), ("/ai/", t("nav.ai")),
             ("/linker/", t("nav.linker")), (OWB_SITE + "/", t("nav.owb")), ("/new.xml", t("footer.feed"))]

    # Every book of the Bible in canon order, lit where Logia has commentary.
    # Grouped into the canon's own parts: Law, History, ... Revelation.
    order = list(lib.books)
    starts = [order.index(first_book) for _key, first_book in CANON_PARTS if first_book in order] + [len(order)]
    parts = []
    for (key, _first), a, z in zip(CANON_PARTS, starts, starts[1:]):
        cells = "".join(f'<li><a class="lg-canon-b{" on" if b in covered else ""}" href="/{b.lower()}/">'
                        f'<abbr title="{e(lib.books[b]["en"])}">{e(book_abbr(b))}</abbr></a></li>' for b in order[a:z])
        parts.append(f'<div class="lg-foot-part"><h3 class="lg-foot-part-h">{e(t("footer.canon_parts." + key))}</h3>'
                     f'<ul class="lg-canon">{cells}</ul></div>')
    ot = [b for b in order[:order.index("MAT")] if b in covered] if "MAT" in order else []
    key = t("footer.canon_key", ot=len(ot), ot_total=order.index("MAT") if "MAT" in order else 0,
            nt=len(covered) - len(ot), nt_total=len(order) - order.index("MAT") if "MAT" in order else 0)
    canon = (f'<section class="lg-foot-canon" aria-labelledby="foot-canon"><h2 id="foot-canon">'
             f'{e(t("footer.canon", n=len(covered), total=len(lib.books)))}</h2><div class="lg-foot-parts">{"".join(parts)}</div>'
             f'<p class="lg-canon-key"><span class="lg-canon-b on" aria-hidden="true"></span> {e(key)}</p></section>')

    # The library in one sentence, each number a link.
    numbers = e(t("footer.numbers", excerpts="\x01", commentators="\x02", verses="\x03"))
    for mark, href, n in (("\x01", "/explore/", len(lib.comments)), ("\x02", "/commentators/", len(lib.authors)),
                          ("\x03", "/read/", len(lib.voices_on))):
        numbers = numbers.replace(mark, f'<a href="{href}"><b>{n:,}</b></a>')

    # The sources, grouped by the terms they come under.
    groups = (("cc0", ("owb",)), ("ccby", ("macula", "oshb", "openbible")), ("texts", ("sblgnt", "wlc")), ("pd", ("commentary",)))
    where = dict(FOOT_SOURCES)
    sources = "".join(f'<div><h3>{e(t("footer.licence." + g))}</h3><ul>'
                      + "".join(f'<li><a href="{where[k]}"{" rel=noopener" if where[k].startswith("http") else ""}>{e(t("footer.sources." + k))}</a></li>' for k in keys)
                      + "</ul></div>" for g, keys in groups)
    promise = " <span aria-hidden=\"true\">·</span> ".join(e(x) for x in t("footer.promise"))
    keys = " ".join(f'<span><kbd>{e(k)}</kbd> {e(v)}</span>' for k, v in t("footer.keys"))

    head = f"""<footer class="site"><div class="wrap">
<div class="lg-foot-top"><!--next-->
{foot_season(lib)}</div>
<div class="lg-foot-main"><div class="lg-foot-about">
<a class="brand" href="/" aria-label="Logia">{MARK}<span class="brand-name">Logia</span></a>
<p class="lg-foot-tag">{e(t("footer.tagline"))}</p>
<form class="lg-search foot-search lg-foot-search" role="search" action="/read/" autocomplete="off">
<input type="search" name="q" id="foot-q" placeholder="{e(t("search.placeholder"))}" aria-label="{e(t("footer.find"))}" role="combobox" aria-expanded="false" aria-controls="foot-q-list" aria-autocomplete="list">
<button type="submit" class="button">{e(t("search.go"))}</button>
<ul class="lg-sugg" id="foot-q-list" role="listbox" aria-label="{e(t("footer.find"))}" hidden></ul></form>
<p class="lg-foot-try">{e(t("footer.try"))} {" · ".join(f'<a href="{h}">{e(x)}</a>' for x, h in t("footer.examples"))}</p>
<p class="lg-foot-numbers">{numbers}</p>
<p class="lg-foot-actions"><a class="foot-resume" href="{chapter_url(first, 1)}" data-resume="{e(t("home.resume"))}">{e(t("footer.start", ref=f'{lib.books[first]["en"]} 1'))}</a></p>
<!--most-->
</div>
{canon}
</div>
<p class="lg-foot-promise"><a href="/about/rules/">{promise}</a></p>
"""
    tail = f"""<div class="foot-base lg-foot-base">
<p class="lg-foot-licence"><span class="pill">{e(t("site.licence_pill"))}</span> {e(t("footer.cc0_data"))}
{e(t("footer.bible_from"))} <a href="{OWB_SITE}/" rel="noopener">{e(t("nav.owb"))}</a>. <a href="#foot-sources" class="lg-foot-sources-link">{e(t("footer.sources_link"))}</a></p>
<p class="lg-foot-links"><a href="/open-data/">{e(t("footer.data"))}</a> <a href="/about/">{e(t("nav.about_logia"))}</a>
<a href="{{{{report}}}}" rel="noopener">{e(t("footer.report_page"))}</a></p>
{build_extra.footer_line()}
<p class="lg-foot-review">{e(t("footer.review"))} <a href="/about/#checked">{e(t("footer.help_review"))}</a></p>
</div>
<details class="lg-foot-sitemap" id="foot-sitemap"><summary>{e(t("footer.sitemap"))}</summary>
<div class="foot-grid lg-foot-grid">
{column("read", "/read/", read)}
{column("explore", "/explore/", explore)}
{column("commentators", "/commentators/", people)}
{column("data", "/open-data/", data)}
{column("project", "/about/", about)}
</div>
<section class="lg-foot-sources" id="foot-sources" aria-labelledby="foot-sources-h"><h2 id="foot-sources-h">{e(t("footer.sources_label"))}</h2>
<div class="lg-foot-sources-grid">{sources}</div></section>
<p class="lg-foot-keys">{keys} <a href="#" data-keys-help>{e(t("footer.keys_all"))}</a></p>
</details>
<a class="lg-top" href="#" aria-label="{e(t("footer.top"))}" title="{e(t("footer.top"))}"><span aria-hidden="true">↑</span></a>
</div></footer>"""
    return head, tail


# --- style.css, trimmed -------------------------------------------------------
# web/style.css is the Open Word Bible's whole stylesheet (171 KB), kept as it
# is so it can be refreshed from there. The site publishes only the rules
# whose classes and ids Logia uses. Every class and id Logia writes appears
# whole somewhere in this script or in web/*.js, so a rule is kept when each
# of its selector's classes and ids is a word of those files. Element,
# attribute and @-rules other than @media/@supports are kept as they are.

def css_blocks(css):
    """Top-level (prelude, body) pairs; body is None for a statement such as @import."""
    out, i, n = [], 0, len(css)
    while i < n:
        j = i
        while j < n and css[j] not in "{;":
            j += 1
        if j >= n:
            break
        if css[j] == ";":
            out.append((css[i:j].strip(), None))
            i = j + 1
            continue
        depth, k = 1, j + 1
        while depth:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        out.append((css[i:j].strip(), css[j + 1:k - 1]))
        i = k
    return out


def trim_css(css, used):
    """css without the rules whose selectors name a class or id not in used."""
    def wanted(selector):
        bare = re.sub(r"\[[^\]]*\]", "", selector)   # [href="#main"] names no id
        names = re.findall(r"\.(-?[_a-zA-Z][\w-]*)", bare) + re.findall(r"#([_a-zA-Z][\w-]*)", bare)
        return all(x in used for x in names)

    def walk(text):
        out = []
        for prelude, body in css_blocks(text):
            if body is None:
                out.append(prelude + ";")
            elif prelude.startswith(("@media", "@supports")):
                inner = walk(body)
                if inner:
                    out.append(prelude + "{" + inner + "}")
            elif prelude.startswith("@"):
                out.append(prelude + "{" + body + "}")
            else:
                selectors = [x.strip() for x in prelude.split(",") if wanted(x)]
                if selectors:
                    out.append(",".join(selectors) + "{" + body.strip() + "}")
        return "\n".join(out)

    return walk(re.sub(r"/\*.*?\*/", "", css, flags=re.S)) + "\n"


# Logia's own stylesheet and scripts are published without their comments
# (whole-line // comments in the scripts, /* */ in the stylesheet), which
# take a quarter of what every page downloads; the files in web/ keep them.
# None of these scripts uses template strings, so a line that starts with //
# is always a comment.
# Parts of web/logia.js only one kind of page uses, each in a file of its
# own that a page loads only when its body holds one of the part's marks
# (page()), so the script every page downloads stays small. A mark may match
# more pages than need the part (that only costs a download); it must never
# miss one that does.
JS_PARTS = {
    "logia-read.js": ('class="lg-read-bar"',),
    "logia-share.js": ("data-votd-image=", "data-topic-image=", "data-sunday-image="),
    "logia-side.js": ('id="sbk-data"', 'id="side-data"'),
    "logia-days.js": ('class="lg-reading" data-dates=', "lg-sunday-page"),
    "logia-creeds.js": ('class="lg-creed lg-cc"', "data-recite"),
    "logia-discussed.js": ("data-md=",),
    "logia-order.js": ('id="order-app"',),
    "logia-tonight.js": ('id="tonight-app"',),
    "logia-home.js": ("data-season", "lg-bookcard", "lg-continue", "data-votd"),
    "logia-people.js": ("lg-tabs", "lg-cmtcards", "lg-tl", "lg-ch-all"),
}
LEAN = ("logia.css", "logia.js", "logia-do.js", "fts.js", "reader.js", "study.js", "sheets.js", "plans.js", *JS_PARTS)


# Styles only one kind of page uses go to a stylesheet of their own, loaded
# by that page alone (page(styles=...)): a rule goes to a part when every one
# of its selectors names one of the part's classes, classes no other page or
# shared script draws (lg-saved-btn, in every header, is not among them).
# The rest is logia.css.
CSS_PARTS = {
    "logia-search.css": re.compile(r"\.lg-fts(?:-[\w-]+)?(?![\w-])"),
    "logia-side.css": re.compile(r"\.lg-side-(?:picks|cols|strip|v|key|x|verse|names|rows|row|head|gap)(?![\w-])"
                                 r"|\.lg-strip-(?:left|right|both|none)(?![\w-])"),
    "logia-compare.css": re.compile(r"\.lg-cc-(?:cols|pick|slot|doc|texts)(?![\w-])"),
    "logia-saved.css": re.compile(r"\.lg-saved-(?:colls|empty|export|list|sample|tools|tabs|n|eg|kept|hl)(?![\w-])"),
    # What a verse page's "More ways to read this verse" opens (web/logia-do.js, which loads it).
    "logia-do.css": re.compile(r"\.lg-do-[\w-]+"),
    # A plan's own page (web/plans.js): its ticks, start date and catching up.
    "logia-plan.css": re.compile(r"\.lg-pp-(?:tick|today|done|date|group|behind|finished|head)(?![\w-])|\.lg-plan-tools(?![\w-])"),
    # The chapter reader's who-wrote grid, era jumps, presets and focus.
    "logia-reader.css": re.compile(r"\.cx-(?:wg|wg-[\w-]+|who-grid|era-jumps|focus|focus-btn|presets)(?![\w-])"),
}
# The families of classes (a class and those named after it: lg-tl,
# lg-tl-row) that few pages draw: the home page's, the commentators' and
# works' pages', the Sundays', Differ's and the other pages of their own.
# Their styles are logia-pages.css, which a page loads when it names one of
# them or loads a script that does (page(), uses_page_css). None is drawn
# by a script every page loads or in a fragment of a page another fetches
# (tests: PageStylesTest). Chosen from a build: a family with 250 bytes of
# styles or more on 600 pages or fewer.
PAGE_FAMILIES = (
    "about", "also", "arcs", "az", "bar", "bars", "bk", "bookcard", "bookcards", "books", "bookshelf", "bp", "bstrip", "card", "catq",
    "cell", "chips", "colophon", "continue", "corrections", "covgrid", "creed", "ct", "data", "differ", "div",
    "door", "dots", "ds", "dstrip", "erastrip", "facts", "family", "findbar", "finis", "fix", "follow", "following", "gap", "guide", "hero", "hm",
    "hot", "holy", "jump", "kbd", "keyverse", "legend", "longest", "map", "mono", "most", "names", "nbrs", "new", "nf", "not", "opening", "order", "ov",
    "pair", "palimpsest", "pbars", "peek", "person", "pick", "pill", "plate", "portrait", "pq", "psheet", "rank",
    "rb", "reading", "recite", "related", "review", "room", "sbk", "seal", "season", "see", "sheet", "shelf", "sn", "start", "stat",
    "stats", "steps", "strip", "sunday", "tabs", "tile", "tiles", "titlepage", "tl", "tonight", "tp", "trad", "trust", "try",
    "vlist", "ways", "when", "wholes", "within", "wk", "xbars",
)
CSS_PARTS["logia-pages.css"] = re.compile(r"\.lg-(?:" + "|".join(PAGE_FAMILIES) + r")(?:-[\w-]+)?(?![\w-])")
PAGE_FAMILY = re.compile(r"(?<![\w-])lg-(?:" + "|".join(PAGE_FAMILIES) + r")(?![\w])")


@functools.lru_cache(maxsize=None)
def draws_page_family(script):
    """True if a web/ script names one of PAGE_FAMILIES."""
    with open(os.path.join(WEB, script), encoding="utf-8") as f:
        return bool(PAGE_FAMILY.search(f.read()))


def uses_page_css(body, scripts):
    return bool(PAGE_FAMILY.search(body)) or any(draws_page_family(x) for x in scripts)


# Where web/plans.js has something to do (see page()).
PLAN_MARKS = ('id="plan-tools"', 'data-plan="', 'id="plan-end"', 'data-read-count', 'data-study="plans"', "data-votd=")
# A page that holds one of these gets that part without asking for it.
CSS_AUTO = {"logia-plan.css": 'id="plan-tools"', "logia-reader.css": 'class="cx-layout"'}


def split_css(css):
    """{part: text} for logia.css: "logia.css" and each of CSS_PARTS."""
    parts = {name: [] for name in ["logia.css", *CSS_PARTS]}

    def owner(prelude):
        sels = [x for x in re.split(r",(?![^(]*\))", prelude) if x.strip()]
        for name, pat in CSS_PARTS.items():
            if sels and all(pat.search(x) for x in sels):
                return name
        return "logia.css"

    for prelude, body in css_blocks(css):
        if body is None:
            parts["logia.css"].append(prelude + ";")
        elif prelude.startswith(("@media", "@supports")):
            inner = {}
            for p2, b2 in css_blocks(body):
                inner.setdefault(owner(p2), []).append(f"{p2}{{{b2}}}")
            for name, rules in inner.items():
                parts[name].append(prelude + "{" + "\n".join(rules) + "}")
        elif prelude.startswith("@"):
            parts["logia.css"].append(f"{prelude}{{{body}}}")
        else:
            parts[owner(prelude)].append(f"{prelude}{{{body}}}")
    return {name: "\n".join(rules) + "\n" for name, rules in parts.items()}


def lean(name, text):
    if name.endswith(".css"):
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        text = re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t]*\n[ \t]*", "\n", text)).strip() + "\n"
        return split_css(text)["logia.css"] if name == "logia.css" else text
    return "\n".join(line for line in text.split("\n") if not line.lstrip().startswith("//")) + "\n"


@functools.lru_cache(maxsize=None)
def published(name):
    """A web/ file as the site publishes it."""
    if name in CSS_PARTS:
        return split_css(lean("logia-all.css", open(os.path.join(WEB, "logia.css"), encoding="utf-8").read()))[name]
    with open(os.path.join(WEB, name), encoding="utf-8") as f:
        text = f.read()
    if name == "logia-do.js":      # its words come with it: verse pages carry only its buttons
        return f'window.LG_DO={json.dumps(CATALOG["do"]["ui"], ensure_ascii=False)};\n' + lean(name, text)
    if name in LEAN:
        return lean(name, text)
    if name != "style.css":
        return text
    used = set()
    for path in [__file__] + glob.glob(os.path.join(WEB, "*.js")):
        with open(path, encoding="utf-8") as f:
            used.update(re.findall(r"[\w-]+", f.read()))
    return trim_css(text, used)


def asset(name):
    """A file in web/ by an address that changes when its contents do
    (/style.css?v=1a2b3c4d5e), so browsers may keep it for a year
    (render.yaml) and still see each new version at once."""
    return digest_url(f"/{name}", published(name))


def digest_url(path, text):
    return f"{path}?v={hashlib.sha256(text.encode()).hexdigest()[:10]}"


def site_owner_meta():
    """The tags Google Search Console and Bing Webmaster Tools read to confirm
    who owns logia.faith, when their codes are set."""
    tags = [("google-site-verification", GOOGLE_VERIFY), ("msvalidate.01", BING_VERIFY)]
    return "".join(f'\n<meta name="{n}" content="{e(v)}">' for n, v in tags if v)


def counter_script(noindex=False):
    """GoatCounter's page counter, when a site code is set: no cookies, no
    personal data, and nothing on pages kept out of search."""
    if not GOATCOUNTER or noindex:
        return ""
    return (f'\n<script data-goatcounter="https://{GOATCOUNTER}.goatcounter.com/count" '
            'async src="https://gc.zgo.at/count.js"></script>')


# A page's link-preview picture: its own card in web/cards/ (scripts/make_cards.py)
# when there is one, named for the page or given as card, else web/card.png.
CARD_PATHS = ((r"^/commentators/([a-z0-9-]+)/$", "commentator-{}.png"), (r"^/topics/([a-z0-9-]+)/$", "topic-{}.png"),
              (r"^/creeds/([a-z0-9-]+)/$", "creed-{}.png"), (r"^/([a-z0-9]{3})/(?:\d+/(?:\d+/)?)?$", "book-{}.png"))


def card_for(card, path):
    names = [card] if card else [pattern.format(m[1]) for rx, pattern in CARD_PATHS for m in [re.match(rx, path or "")] if m]
    for name in names:
        if name and os.path.exists(os.path.join(WEB, "cards", name)):
            return f"/cards/{name}"
    return "/card.png"


def hreflang_links(path, alternates):
    """<link rel="alternate" hreflang> for a page that exists in more than
    one language: each language at its own address, the page's own included,
    and English as x-default."""
    if not alternates:
        return ""
    every = {LANG: path, **alternates}
    links = [f'<link rel="alternate" hreflang="{e(lang)}" href="{e(SITE_URL + p)}">' for lang, p in sorted(every.items())]
    links.append(f'<link rel="alternate" hreflang="x-default" href="{e(SITE_URL + every.get("en", path))}">')
    return "\n" + "\n".join(links)


def full_title(title, head_title=None):
    """The <title>: the page's title with " · Logia" where the whole still
    fits the 60 or so letters a results page shows; past that the name is
    left off (search engines show the site's name beside the result anyway)."""
    if head_title:
        base, named = (head_title[:-len(" · Logia")], True) if head_title.endswith(" · Logia") else (head_title, False)
    else:
        base, named = title, title != "Logia"
    # Past 70 letters a results page cuts the title off: drop the closing
    # ", verse by verse" that most long ones carry.
    if len(base) > 70 and base.endswith(", verse by verse"):
        base = base[:-len(", verse by verse")]
    return f"{base} · Logia" if named and len(base) <= 60 - len(" · Logia") else base


def short_description(text, most=160):
    """A meta description a results page shows whole: up to most letters,
    cut at a word with an ellipsis."""
    text = re.sub(r"\s+", " ", str(text)).strip()
    if len(text) <= most:
        return text
    cut = text[:most - 1].rsplit(" ", 1)[0].rstrip(",;:·–— ")
    return cut + "…"


# Every page built with a noindex tag, by path: indexed() keeps them out of
# the sitemaps, so no listed address tells search engines not to index it.
NOINDEXED = set()


def page(lib, title, body, path, current="", description="", scripts=(), styles=(), noindex=False, canonical=True,
         preload=(), head_title=None, ld=(), meta=(), skip_to=None, card=None, canonical_path=None, alternates=None, label=None):
    """A whole page. head_title, when given, is the <title> and og:title in
    place of "<title> · Logia"; ld is schema.org data for search engines;
    skip_to, (#id, label), is a second skip link, past the text to the
    commentary on it. canonical_path names the page that this one repeats
    (a passage that is a whole chapter points at the chapter). alternates,
    {language: path}, names the same page in other languages (hreflang,
    docs/languages.md); English is x-default. Empty until a second language
    ships, so no page has one yet."""
    styles = tuple(styles) + tuple(x for x, mark in CSS_AUTO.items() if mark in body and x not in styles)
    # A long title (over 60 letters, such as a Differ page's question) steps down a size.
    body = re.sub(r"<h1>(.*?)</h1>", lambda m: m[0] if len(re.sub(r"<[^>]+>", "", m[1])) <= 60 else f'<h1 class="lg-long">{m[1]}</h1>',
                  body, count=1, flags=re.S)
    if noindex and canonical:   # the 404 and offline pages stand in for other addresses
        NOINDEXED.add(path)     # so the sitemaps and IndexNow leave it out (indexed())
    full = full_title(title, head_title)
    description = short_description(description or t("site.description"))
    own = e(SITE_URL + (canonical_path or path))
    # web/plans.js only where a plan's progress shows: a plan's page, the
    # plans list, home, a book, a day's reading and the saved page.
    # A plan's day is a chapter, a passage or a verse: /jhn/3/, /mrk/1/12-13/, /jhn/3/16/.
    plans = ("plans.js",) if re.match(r"/[a-z0-9]{3}/\d+/", path) or any(m in body for m in PLAN_MARKS) else ()
    parts = tuple(name for name, marks in JS_PARTS.items() if any(m in body for m in marks))
    loaded = ("site.js", "account.js", "logia.js", "study.js", *plans, *parts) + tuple(scripts)
    js = "".join(f'\n<script src="{asset(s)}" defer></script>' for s in loaded)
    if "logia-pages.css" not in styles and uses_page_css(body, loaded):
        styles += ("logia-pages.css",)
    # Citation tags (Highwire), for Zotero and other reference managers: (name, content) pairs.
    tags = "".join(f'\n<meta name="{e(k)}" content="{e(v)}">' for k, v in meta)
    account_text = json.dumps(CATALOG["account"]["ui"], ensure_ascii=False).replace("</", "<\\/")
    # The keyboard shortcuts' help (? opens it) and the offer to install the
    # site, for web/logia.js.
    keys_text = json.dumps({**CATALOG["keys"], "install": CATALOG["install"], "report": CATALOG["reader"]["report_body"]},
                           ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="{LANG}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(full)}</title>
<meta name="logia:label" content="{e(label or title)}">
<meta name="description" content="{e(description)}">
{f'<link rel="canonical" href="{own}">' if canonical else ""}{hreflang_links(path, alternates)}
<meta property="og:site_name" content="Logia">
<meta property="og:locale" content="{e(t("site.og_locale"))}">
<meta property="og:type" content="website">{f'{chr(10)}<meta property="og:url" content="{own}">' if canonical else ""}
<meta property="og:title" content="{e(full)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:image" content="{SITE_URL}{card_for(card, path)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{e(t("site.card_alt_page", title=title) if card_for(card, path) != "/card.png" else t("site.card_alt"))}">
<meta name="twitter:card" content="summary_large_image">{'<meta name="robots" content="noindex">' if noindex else ""}{tags}{json_ld(ld)}
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="alternate" type="application/atom+xml" href="/new.xml" title="{e(t("new.feed_title"))}">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="apple-touch-icon" href="/icons/apple-touch-icon.png">
<meta name="logia-api" content="{API_URL}">
<meta name="logia-owb" content="{OWB_SITE}">
<meta name="logia-build" content="{e(build_commit()[:12])}">
<meta name="theme-color" content="#f4eee3" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#2a241c" media="(prefers-color-scheme: dark)">{site_owner_meta()}
<script>{BOOT_SCRIPT}</script>
<style>{TEXT_WAITS}</style>
<link rel="preload" href="/fonts/hanken-grotesk-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/gentium-book-plus-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>
{"".join(f'<link rel="preload" href="{u}" as="fetch" crossorigin>{chr(10)}' for u in preload)}<link rel="stylesheet" href="{asset("style.css")}">
<link rel="stylesheet" href="{asset("logia.css")}">{"".join(f'<link rel="stylesheet" href="{asset(x)}">' for x in styles)}{js}{counter_script(noindex)}
<link rel="search" type="application/opensearchdescription+xml" title="Logia" href="/opensearch.xml">
</head>
<body>
<a class="skip" href="#main">{e(t("site.skip"))}</a>{f'<a class="skip" href="{skip_to[0]}" data-skip-to>{e(skip_to[1])}</a>' if skip_to else ""}
{site_header(lib, current, path)}
<main class="wrap" id="main" tabindex="-1">
{body}
</main>
{site_footer(lib, path, full)}
<script type="application/json" id="account-text">{account_text}</script>
<script type="application/json" id="keys-text">{keys_text}</script>
<script type="application/json" id="study-text">{STUDY_TEXT}</script>
</body>
</html>
"""


# The words web/study.js shows (notes, quotes, recently read), on every page.
STUDY_TEXT = json.dumps(CATALOG["study"]["ui"], ensure_ascii=False).replace("</", "<\\/")


# Logia itself, as the publisher of its pages.
ORG_ID = SITE_URL + "/#logia"


def organization_ld():
    return {"@context": "https://schema.org", "@type": "Organization", "@id": ORG_ID, "name": "Logia",
            "url": SITE_URL + "/", "logo": SITE_URL + "/icons/icon-512.png",
            "sameAs": ["https://github.com/jdegreef/logia"]}


# The kinds of page that name Logia as their publisher.
PUBLISHED = ("WebPage", "WebSite", "Dataset", "CollectionPage", "AboutPage")


def json_ld(items):
    """schema.org data, one <script type="application/ld+json"> for the page.
    A WebPage, WebSite or Dataset names Logia as its publisher, and the
    Organization it points to is added to the page's graph."""
    if not items:
        return ""
    items = list(items)
    if any(x.get("@type") in PUBLISHED for x in items):
        items = [{**x, "publisher": {"@id": ORG_ID}} if x.get("@type") in PUBLISHED else x
                 for x in items] + [organization_ld()]
    data = items[0] if len(items) == 1 else {"@context": "https://schema.org", "@graph": [
        {k: v for k, v in x.items() if k != "@context"} for x in items]}
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f'\n<script type="application/ld+json">{text}</script>'


def trail(*crumbs):
    """A page's visible trail back up the library, Home first, as
    (name, path) pairs; the last is where the reader is now. It sits where the
    eyebrow line was, in the same small capitals."""
    links = [f'<a href="/">{e(t("nav.home"))}</a>'] + [f'<a href="{path}">{e(name)}</a>' for name, path in crumbs]
    return (f'<nav class="eyebrow lg-trail" aria-label="{e(t("nav.breadcrumb"))}">'
            + '<span aria-hidden="true">›</span>'.join(links) + "</nav>")


def collection_ld(name, path, items):
    """schema.org CollectionPage for a hub page, with an ItemList of the
    pages it gathers, from (name, path) pairs."""
    return {"@context": "https://schema.org", "@type": "CollectionPage", "name": name, "url": SITE_URL + path,
            "inLanguage": LANG, "mainEntity": {"@type": "ItemList", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": n, "url": SITE_URL + p} for i, (n, p) in enumerate(items)]}}


def breadcrumbs(*crumbs):
    """schema.org BreadcrumbList from (name, path) pairs, Home first."""
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name, "item": SITE_URL + path}
        for i, (name, path) in enumerate((("Logia", "/"), *crumbs))]}


# --- The passage search (web/logia.js) --------------------------------------

# Short forms readers type that the commentaries' printed abbreviations
# (scripture.NAMES) don't cover.
TYPED = {"jn": "JHN", "mt": "MAT", "mk": "MRK", "lk": "LUK", "ps": "PSA", "pss": "PSA", "gn": "GEN", "ex": "EXO",
         "rm": "ROM", "sg": "SNG", "song": "SNG", "song of solomon": "SNG", "qoh": "ECC", "jas": "JAS", "phil": "PHP",
         "php": "PHP", "1jn": "1JN", "2jn": "2JN", "3jn": "3JN"}


def number_runs(ns):
    """[1, 2, 3, 7] -> "1-3,7"."""
    out, start = [], None
    for i, n in enumerate(ns):
        if start is None:
            start = n
        if i + 1 == len(ns) or ns[i + 1] != n + 1:
            out.append(f"{start}-{n}" if n != start else str(n))
            start = None
    return ",".join(out)


@functools.lru_cache(maxsize=None)
def english_shifts():
    """{"PSA.46": [[1, 46, 1]]}: for each chapter that English Bibles number
    otherwise, runs of [first English verse, our chapter, how much to add], so
    the search box can take "Psalm 46:10" to 46:11."""
    english = scripture._load("versification.json")["english"]
    held = {}
    for ours, theirs in english.items():
        _b, c, v = ref_parts(ours)
        for ref in theirs:
            b, ec, ev = ref_parts(ref)
            held.setdefault(f"{b}.{ec}", {}).setdefault(ev, (c, v - ev))
    out = {}
    for key, verses in held.items():
        runs = []
        for ev in sorted(verses):
            c, add = verses[ev]
            if not runs or runs[-1][1:] != [c, add]:
                # A gap before this verse is numbered alike in both.
                if runs and ev - 1 not in verses:
                    last = max(x for x in verses if x < ev)
                    runs.append([last + 1, int(key.split(".")[1]), 0])
                runs.append([ev, c, add])
        last = max(verses)
        runs.append([last + 1, int(key.split(".")[1]), 0])
        out[key] = runs
    return out


def search_json(lib):
    """What the search box needs: every book's names and abbreviations, its
    chapters, and the commentators."""
    aliases = {}
    for code, b in lib.books.items():
        aliases[code.lower()] = code
        aliases[b["en"].lower()] = code
        aliases[b["en"].lower().replace(" ", "")] = code
    for code, names in scripture.NAMES.items():
        for n in names.split():
            aliases.setdefault(n.lower(), code)
    for names, codes in scripture.NUMBERED.items():
        for i, code in enumerate(codes, 1):
            for n in names.split():
                aliases.setdefault(f"{i} {n.lower()}", code)
                aliases.setdefault(f"{i}{n.lower()}", code)
    aliases.update({k: v for k, v in TYPED.items() if k not in aliases})
    data = {"aliases": aliases, "names": {k: v["en"] for k, v in lib.books.items()},
            "chapters": {k: v["chapters"] for k, v in lib.books.items()},
            # The chapters with commentary, as ranges ("1-21"), so a reference
            # to one without can say so.
            "has": {k: number_runs(sorted(c for b, c in lib.coverage() if b == k)) for k in lib.books if any(b == k for b, _c in lib.coverage())},
            # Each commentator: name, page, dates, and their work on each book
            # ("Calvin John 3:16" goes to that work's comment in the reader).
            "people": [[a["name"], f'/commentators/{a["id"]}/', a["dates"],
                        {c["start"].split(".")[0]: c["work"] for c in reversed(lib.comments) if lib.works[c["work"]]["author"] == a["id"]}]
                       for a in lib.ordered_authors()],
            # The passages with a page of their own ("John 1:1-18"), by range.
            "passages": {f"{b}.{st[0]}.{st[1]}-{en[0]}.{en[1]}": passage_url(b, st, en)
                         for b in dict.fromkeys(bk for bk, _c in lib.chapters) for _h, st, en, _v in passages_with_commentary(lib, b)},
            # ... and the readings of the church year ("John 1:1-14", Christmas).
            "readings": {f"{b}.{st[0]}.{st[1]}-{en[0]}.{en[1]}": t(f"occasions.{oid}.path") for oid, b, st, en, _v in occasions(lib)},
            # The topics, each with the everyday words that mean it ("worry").
            "topics": [[t(f'topics.{x["id"]}.heading'), f'/topics/{x["id"]}/', t(f'topics.{x["id"]}.words')] for x in topics(lib)],
            # Where most English Bibles number the verses otherwise.
            "english": english_shifts(),
            "ui": CATALOG["search"]["ui"]}
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def search_box(lib, sid, cls="hero-search", key_hint=False, inline=True):
    """A search box that goes to a verse, a book or a commentator (key_hint:
    show that "/" focuses it). inline puts the names it searches in the page;
    without it they come from /search.json when the box is first used, as
    the footer's box does (the home page: a third of its download)."""
    return (f'<form class="lg-search {cls}" role="search" action="/read/" autocomplete="off">'
            f'<span class="hero-search-ico" aria-hidden="true">{SEARCH_ICON}</span>'
            f'<input type="search" name="q" id="{sid}" placeholder="{e(t("search.placeholder"))}" aria-label="{e(t("search.label"))}" '
            f'role="combobox" aria-expanded="false" aria-controls="{sid}-list" aria-autocomplete="list">'
            + (f'<kbd class="lg-kbd" title="{e(t("search.key_hint"))}">/</kbd>' if key_hint else "")
            + f'<button type="submit" class="button">{e(t("search.go"))}</button>'
            f'<ul class="lg-sugg" id="{sid}-list" role="listbox" aria-label="{e(t("search.label"))}" hidden></ul></form>'
            + (f'<script type="application/json" id="search-data">{search_json(lib)}</script>' if inline else ""))


SEARCH_ICON = ('<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>')


# --- Pages --------------------------------------------------------------------

# The verses the home page's card offers, one tab each (a book without
# commentary yet is left out), and the eras of the three voices shown on
# each: the earliest, the Reformation and the latest, then any other era
# where a verse has fewer.
HOME_ERAS = ("Early church", "Reformation", "The 1800s")
# Well-known passages the home page offers as a way in, by chapter.
HOME_PASSAGES = (("JHN", 1), ("JHN", 3), ("JHN", 6), ("JHN", 10), ("JHN", 11), ("JHN", 14), ("JHN", 17), ("JHN", 20))
# The hero's "Try" row: a verse, a word (i18n home.try_word) and a commentator.
HOME_TRY = ("JHN.1.1",)
HOME_TRY_AUTHOR = "chrysostom"
# The motto's verse: Romans 3:2, where Paul's word for "oracles" is logia.
HOME_MOTTO = "ROM.3.2"


def home_voices(lib, ref):
    """Up to three works on a verse, by HOME_ERAS first, then the other eras
    in order, and each one's first excerpt on that verse alone."""
    on = [c for c in lib.comments if c["start"] == c["end"] == ref]
    works = lib.ordered_works({c["work"] for c in on})
    picked = []
    for era in HOME_ERAS + tuple(x for x in ERAS if x not in HOME_ERAS):
        for wid in works:
            if len(picked) < 3 and wid not in picked and lib.author_of(wid)["era"] == era:
                picked.append(wid)
                break
    picked.sort(key=lambda w: (ERAS.index(lib.author_of(w)["era"]), works.index(w)))
    return on, works, [(w, min((c for c in on if c["work"] == w), key=lambda c: c["id"])) for w in picked]


def home_verse_panel(lib, ref, pid):
    """One verse on the home card: its text, three voices whose first words
    open in place to their whole first paragraph, and the initials of every
    voice on it."""
    book, chapter, verse = ref_parts(ref)
    text = plain_verses(lib.bible(book, chapter)).get(verse, "")
    on, works, shown = home_voices(lib, ref)
    voices = []
    for wid, c in shown:
        a = lib.author_of(wid)
        paras = [p for p in c["text"].split("\n\n") if p.strip()]
        lead = paras[1] if len(paras) > 1 and len(paras[0].split()) < 30 else paras[0]
        short = snippet(lead, 26)
        # Opened, a voice shows up to 120 words of its paragraph, then links to the rest.
        body = (f'<details class="lg-vv-more"><summary><span class="lg-vv-text">{e(short)}</span> '
                f'<span class="lg-vv-open">{e(t("home.keep_reading"))}</span></summary>'
                f'<p class="lg-vv-text lg-vv-full">{e(snippet(lead, 120))}</p>'
                f'<p class="lg-vv-src"><a href="{excerpt_href(lib, c)}">{e(t("home.read_whole", name=short_name(a)))} {icon("arrow", 13)}</a></p></details>'
                if short != lead else f'<p class="lg-vv-text">{e(lead)}</p>')
        voices.append(f'<li class="lg-era-{ERAS.index(a["era"])}"><p class="lg-vv-who"><a href="/commentators/{a["id"]}/"><b>{e(a["name"])}</b></a> '
                      f'<span>{e(t("eras." + a["era"]))} · {e(a["dates"])}</span></p>{body}</li>')
    href = chapter_url(book, chapter) + f"#v{verse}"
    label = f'{cname(lib, book)} {chapter}:{verse}'
    shown_ids = {w for w, _c in shown}
    authors = list(dict.fromkeys(lib.author_of(w)["id"] for w in works))
    faces = "".join(
        f'<a class="lg-face lg-era-{ERAS.index(a["era"])}{"" if any(lib.author_of(w)["id"] == a["id"] for w in shown_ids) else " lg-face-more"}" '
        f'href="/commentators/{a["id"]}/" title="{e(a["name"])}" tabindex="-1">{e(name_initials(a))}</a>'
        for a in (lib.authors[x] for x in authors))
    return (f'<div class="lg-votd-panel" id="{pid}">'
            f'<blockquote{speech_attrs()}><p class="votd-text">{e(text)}</p></blockquote>'
            f'<footer><a class="votd-ref" href="{href}">{e(label)}</a></footer>'
            f'<ul class="lg-vv">{"".join(voices)}</ul>'
            f'<p class="lg-vv-all"><span class="lg-faces" aria-hidden="true">{faces}</span>'
            f'<a class="votd-why" href="{href}">{e(t("home.all_voices", n=len(authors), ref=label))} {icon("arrow", 15)}</a></p>'
            f'<p class="lg-votd-tools"><button type="button" class="lg-linkish" data-votd-image="{e(t("home.share_done"))}">'
            f'{e(t("home.share_image"))}</button></p></div>')


# The verse the saved page's example comes from.
SAVED_EXAMPLE = "JHN.3.16"
# The verse of the day: a list of verses that voices from several eras speak
# on, one for each day, counted from VOTD_EPOCH. Each day's card is its own
# small file (/votd/<n>.html), so the home page fetches only today's.
VOTD_EPOCH = datetime.date(2026, 1, 1)
VOTD_DAYS = 366
VOTD_STEP = 37


def votd_refs(lib):
    """The verses of the day, in order: the well-loved verses (the "loved"
    list in library/names.json) and the single verses the topics and
    collections are made of, each with excerpts on it alone from at least
    three eras. They are dealt out VOTD_STEP apart, so that Proverbs 3:5 and
    3:6, or one book's verses, do not fall on days next to each other."""
    eras = {}
    for c in lib.comments:
        if c["start"] == c["end"]:
            eras.setdefault(c["start"], set()).add(lib.author_of(c["work"])["era"])
    chosen = list(NAMES["loved"])
    for x in load(os.path.join(ROOT, "library", "topics.json"))["topics"] + collections(lib):
        chosen += [i["start"] for i in x["items"] if i["start"] == i["end"]]
    chosen = [r for r in dict.fromkeys(chosen) if len(eras.get(r, ())) >= 3][:VOTD_DAYS]
    n = len(chosen)
    step = next((k for k in range(VOTD_STEP, VOTD_STEP + n) if math.gcd(k, n) == 1), 1) if n else 1
    return [chosen[i * step % n] for i in range(n)]


def votd_index(refs, day=None):
    """Which of the verses of the day falls on a date (today by default)."""
    day = day or datetime.date.today()
    return (day - VOTD_EPOCH).days % len(refs)


def home_verse(lib):
    """The home page's verse of the day: the verse, three voices on it from
    different eras, copied from their excerpts as they read, and everyone
    else on it. The page is built with the day it is built on; web/logia.js
    fetches the reader's own day from /votd/ when that differs."""
    refs = votd_refs(lib)
    if not refs:
        return ""
    i = votd_index(refs)
    return (f'<section class="votd lg-votd" aria-labelledby="h-votd" data-votd="{i}" data-votd-n="{len(refs)}" '
            f'data-votd-epoch="{VOTD_EPOCH.isoformat()}"><p class="eyebrow" id="h-votd">{e(t("home.votd"))} '
            f'<span class="lg-votd-date" hidden></span></p>{home_verse_panel(lib, refs[i], "hv")}</section>')


def home_continue(lib):
    """Continue reading, for a reader who has been here before: the last verse
    read, then the other chapters read most lately. web/logia.js fills it from
    what web/reader.js keeps on the device, and it stays hidden without it."""
    names = json.dumps({b.lower(): lib.books[b]["en"] for b in lib.books}, ensure_ascii=False, separators=(",", ":"))
    return (f'<section class="lg-continue" aria-labelledby="h-cont" data-books="{e(names)}" '
            f'data-chapter="{e(t("home.continue_chapter"))}" data-with="{e(t("home.continue_with"))}" hidden>'
            f'<p class="eyebrow" id="h-cont">{e(t("home.continue"))}</p>'
            f'<a class="lg-continue-main" href="/"><b></b><span>{e(t("home.continue_go"))} {icon("arrow", 15)}</span></a>'
            f'<div class="lg-continue-recent" hidden><span class="lg-quiet">{e(t("home.continue_recent"))}</span><ul></ul></div>'
            f'{home_since(lib)}</section>')


def home_since(lib):
    """What's new since the last visit (review item 58): the day each work
    was added, for web/logia-home.js to count against the day of the reader's
    last visit (logia-visit, kept on the device). Hidden when nothing is new."""
    added = Counter(day for day, _w in new_works(lib))
    data = json.dumps([[d, added[d]] for d in sorted(added, reverse=True)[:60]], separators=(",", ":"))
    return (f'<p class="lg-since" data-added="{e(data)}" data-one="{e(t("home.since_one"))}" data-many="{e(t("home.since_many"))}" hidden>'
            f'{icon("star", 15)} <a href="/new/"></a></p>')


def this_day(iso):
    """"This Sunday", or "This Friday" for a holy day in the week: the
    lectionary has every Sunday, so the next day in it is never over six days off."""
    return t("home.this_day", day=t("home.weekdays")[datetime.date.fromisoformat(iso).weekday()])


def home_sunday(lib):
    """For whoever preaches: the coming Sunday or holy day, its Gospel and how
    much the commentators say on it, linked to its page. The page carries the
    next few, web/logia.js showing the first on or after the reader's day."""
    data = sundays()
    if not data:
        return ""
    today = datetime.date.today().isoformat()
    cards = []
    for d in [x for x in data["days"] if x["date"] >= today][:6]:
        gospel = d["readings"]["gospel"][0] if d["readings"]["gospel"] else ""
        got = parse_reading(gospel) if gospel else None
        voices = in_passage(lib, *got) if got and (got[0], got[1][0]) in lib.coverage() else []
        n = sum(len(cs) for _w, cs in voices)
        count = t("sundays.n" if len(voices) != 1 else "sundays.n_one", n=f"{n:,}", k=len(voices)) if n else t("sundays.none_yet")
        # Who speaks on the Gospel, as monograms in their era colours (the
        # card is one link, so these are not links; the count says it in words).
        who = list(dict.fromkeys(lib.author_of(w)["id"] for w, _cs in voices))
        faces = "".join(f'<span class="lg-face lg-era-{ERAS.index(lib.authors[x]["era"])}" title="{e(lib.authors[x]["name"])}">'
                        f'{e(name_initials(lib.authors[x]))}</span>' for x in who[:8])
        if len(who) > 8:
            faces += f'<span class="lg-face lg-face-count">+{len(who) - 8}</span>'
        faces = f'<span class="lg-faces lg-thisday-faces" aria-hidden="true">{faces}</span>' if faces else ""
        cards.append(f'<a class="lg-thisday" href="{reading_url(d["date"])}" data-date="{d["date"]}" data-keep-urls="{e(json.dumps(sunday_keep_urls(lib, d)))}" hidden>'
                     f'<span class="label"><span class="lg-thisday-this">{e(this_day(d["date"]))} · </span>{e(day_label(d["date"]))}</span>'
                     f'<b>{e(d["name"])}</b><span>{e(t("sundays.gospel"))} {e(gospel)}</span>'
                     f'<span class="lg-thisday-count">{faces}<span class="lg-quiet">{e(count)}</span></span><span class="lg-thisday-go">{e(t("home.this_sunday_go"))} {icon("arrow", 14)}</span></a>')
    keep = (f'<p class="lg-thisday-keep" data-keep-day data-saving="{e(t("commentators.keep_saving"))}" data-done="{e(t("home.keep_sunday_done"))}"'
            f' data-failed="{e(t("commentators.keep_failed"))}" hidden><button type="button" class="lg-linkish">{e(t("home.keep_sunday"))}</button>'
            f' <span class="lg-quiet" role="status"></span></p>')
    return f'<div class="lg-thisday-wrap">{"".join(cards)}</div>{keep}' if cards else ""


def sunday_keep_urls(lib, d):
    """What "Keep this Sunday for offline" keeps: the day's page, then each
    reading's own page (where reading_link sends it) and the chapters it is in."""
    urls = [f'{reading_url(d["date"])}']
    for x in day_readings(d):
        m = re.search(r'href="([^"#]+)', reading_link(lib, x)[0])
        if m:
            urls.append(html.unescape(m[1]))
        for book, start, end in parse_reading_parts(x):
            urls += [chapter_url(book, ch) for ch in range(start[0], end[0] + 1)]
    return list(dict.fromkeys(urls))


def home_doors(lib):
    """Four ways in by purpose, each to a page that already exists."""
    doors = (("preach", "/readings/"), ("study", "/jhn/study/"), ("devotion", "/jhn/lent/"), ("tonight", "/tonight/"))
    items = "".join(f'<li><a class="lg-door" href="{href}"><b>{e(t(f"home.doors.{k}"))}</b>'
                    f'<span>{e(t(f"home.doors.{k}_text"))}</span>'
                    f'<span class="lg-door-go">{e(t(f"home.doors.{k}_go"))} {icon("arrow", 14)}</span></a></li>'
                    for k, href in doors)
    return (f'<section class="lg-block lg-doors" aria-labelledby="h-doors"><h2 id="h-doors">{e(t("home.doors.heading"))}</h2>'
            f'{home_sunday(lib)}<ul>{items}</ul></section>')


def ribbon_scale(lib):
    """The home ribbon's scale: each era a band whose width is shared between
    its years and its voices, so the crowded centuries get room enough for a
    dot each, and a year placed by its era's band. Returns the bands as
    [(era, start, end, left, width)] and pos(year)."""
    people = Counter(a["era"] for a in lib.authors.values())
    first = min(born(a) for a in lib.authors.values())
    spans = [(era, min(a, first // 100 * 100) if i == 0 else a, b) for i, (era, a, b) in enumerate(ERA_SPANS) if people.get(era)]
    years = sum(b - a for _e, a, b in spans)
    voices = sum(people[e] for e, _a, _b in spans)
    weights = [.4 * (b - a) / years + .6 * people[e] / voices for e, a, b in spans]
    bands, left = [], 0.0
    for (era, a, b), w in zip(spans, weights):
        bands.append((era, a, b, left, w * 100))
        left += w * 100

    def pos(y):
        for _era, a, b, x, w in bands:
            if y < b or (_era == bands[-1][0]):
                return x + max(0.0, min(1.0, (y - a) / (b - a))) * w
        return 100.0
    return bands, pos


def home_ribbon(lib):
    """The eras as one ribbon from the first commentator to 1900: each era a
    band in its colour, linked to its page, and each voice a dot at the
    middle of their life, linked to theirs. A band's width is shared between
    its years and its voices (ribbon_scale), so a crowded century has room;
    dots too close to share a line stack in up to three. Four well-known
    voices are named under the line. Wide screens only; phones keep the era
    row."""
    bands_, pos = ribbon_scale(lib)
    bands = []
    for era, _a, _b, x, w in bands_:
        people = [p for p in lib.ordered_authors() if p["era"] == era]
        bands.append(f'<a class="lg-rb-band lg-era-{ERAS.index(era)}" href="{era_url(era)}" style="left:{x:.2f}%;width:{w:.2f}%" '
                     f'title="{e(", ".join(p["name"] for p in people))}"><b><span class="lg-rb-long">{e(t("eras_short." + era))}</span>'
                     f'<span class="lg-rb-short" aria-hidden="true">{e(t("eras_tiny." + era))}</span></b>'
                     f'<span>{e(t("home.era_voices", n=len(people)))}</span></a>')
    dots, lanes = [], [-9.0] * 3
    named = []
    for a in sorted(lib.authors.values(), key=born):
        x = pos((born(a) + a["died"]) / 2)
        lane = next((i for i, end in enumerate(lanes) if x - end > 1.0), min(range(3), key=lambda i: lanes[i]))
        lanes[lane] = x
        dots.append(f'<a class="lg-rb-dot lg-era-{ERAS.index(a["era"])}" href="/commentators/{a["id"]}/" style="left:{x:.2f}%;--lane:{lane}" '
                    f'title="{e(t("home.ribbon_voice", name=a["name"], dates=a["dates"]))}" aria-label="{e(t("home.ribbon_voice", name=a["name"], dates=a["dates"]))}"></a>')
        if a["id"] in HOME_RIBBON_NAMES:
            named.append(f'<a class="lg-rb-name" href="/commentators/{a["id"]}/" style="left:{x:.2f}%" tabindex="-1">{e(short_name(a))}</a>')
    years = "".join(f'<span style="left:{x:.2f}%">{a}</span>' for _era, a, _b, x, _w in bands_)
    years += f'<span style="left:100%">{bands_[-1][2] if bands_[-1][2] < 1950 else 1900}</span>'
    return (f'<div class="lg-ribbon" role="group" aria-label="{e(t("home.era_row"))}"><div class="lg-rb-dots">{"".join(dots)}</div>'
            f'<div class="lg-rb-bands">{"".join(bands)}</div><div class="lg-rb-names" aria-hidden="true">{"".join(named)}</div>'
            f'<div class="lg-rb-years" aria-hidden="true">{years}</div></div>')


# The voices named under the home ribbon, one an era where there is room.
HOME_RIBBON_NAMES = ("augustine", "aquinas", "calvin", "spurgeon")


def motto_greek(lib):
    """The motto's verse in the Greek, as the Open Word Bible's source text has
    it ("τὰ λόγια τοῦ θεοῦ", the oracles of God, the site's name), set large
    and faint behind the home page's headline, like the under-writing of a
    palimpsest. Decoration: hidden from screen readers."""
    b, c, v = ref_parts(HOME_MOTTO)
    try:
        recs = lib.bible(b, c)["records"]
    except (OSError, KeyError):
        return ""
    # A verse of two sentences is in two records; the motto is its last.
    greek = next((r["source"] for r in reversed(recs) if v in r["verses"] and r.get("source")), "")
    return f'<p class="lg-palimpsest" lang="grc" aria-hidden="true">{e(greek)}</p>' if greek else ""


def home_hero(lib, cov, example=""):
    """The first screen: the motto, the headline, Continue for a returning
    reader, an example (the verse of the day with its voices), the search,
    ways to try it, the eras, the books to start in, and what Logia promises."""
    mb, mc, mv = ref_parts(HOME_MOTTO)
    motto = e(t("home.verse"))
    if (mb, mc) in cov:
        motto = f'<a href="{chapter_url(mb, mc)}#v{mv}" title="{e(t("home.motto_title"))}">{motto}</a>'
    # The voices by era, in one row: each era's count and first few names,
    # linked to its page (every name is on /commentators/).
    eras = []
    for era in ERAS:
        people = [a for a in lib.ordered_authors() if a["era"] == era]
        if not people:
            continue
        few = ", ".join(short_name(a) for a in people[:3]) + ("…" if len(people) > 3 else "")
        eras.append(f'<li class="lg-era-{ERAS.index(era)}"><a href="{era_url(era)}" title="{e(", ".join(a["name"] for a in people))}">'
                    f'<b>{e(t("eras." + era))}</b><span>{e(t("home.era_voices", n=len(people)))}</span><i>{e(few)}</i></a></li>')
    names = "".join(eras)
    ribbon = home_ribbon(lib)
    # Try: one line of three (a verse, a word, a commentator). The church
    # year has a banner of its own: each occasion Logia has a Gospel page for,
    # shown from a week before its day to the day (Christmas from Advent),
    # its dates for three years on the page, web/logia.js showing the one
    # coming soonest.
    data = {o["id"]: o for o in load(os.path.join(ROOT, "library", "occasions.json"))["occasions"]}
    year, banners = datetime.date.today().year, []
    for oid, book, st, en, _v in occasions(lib):
        if oid == "christmas-eve":
            continue
        lead = 28 if oid == "christmas" else 7
        days = occasion_dates(data[oid], (year, year + 1, year + 2))
        spans = ",".join(f"{(d - datetime.timedelta(days=lead)).isoformat()}:{d.isoformat()}" for d in days)
        banners.append(f'<p class="lg-season-banner" data-season="{spans}" hidden><a href="{e(t(f"occasions.{oid}.path"))}">'
                       + (f'<span class="lg-advent" data-advent="{e(t("home.advent_week"))}" hidden></span>' if oid == "christmas" else "")
                       + f'<span aria-hidden="true">✦</span> {e(t("home.season", name=t(f"occasions.{oid}.name"), ref=passage_ref(lib, book, st, en)))}</a></p>')
    # In Advent and Lent, the coming Sunday leads (from the Monday before it):
    # its Gospel, linked to its page, ahead of the feast the season is for.
    for d in lectionary_days():
        day = datetime.date.fromisoformat(d["date"])
        if church_season(day) not in ("advent", "lent") or day.weekday() != 6 or not d["readings"]["gospel"]:
            continue
        xmas = datetime.date(day.year, 12, 25)
        wreath = (f'<span class="lg-advent" data-advent="{e(t("home.advent_week"))}" data-xmas="{xmas.isoformat()}" hidden></span>'
                  if church_season(day) == "advent" else "")
        banners.append(f'<p class="lg-season-banner" data-season="{(day - datetime.timedelta(days=6)).isoformat()}:{day.isoformat()}" hidden>'
                       f'<a href="{reading_url(day.isoformat())}">{wreath}<span aria-hidden="true">✦</span> '
                       f'{e(t("home.season", name=sunday_name(d), ref=d["readings"]["gospel"][0]))}</a></p>')
    season = "".join(banners)
    chips = []
    b, c, v = ref_parts(HOME_TRY[0])
    if (b, c) in cov:
        chips.append(f'<a href="{chapter_url(b, c)}#v{v}">{e(cname(lib, b))} {c}:{v} <i>{e(t("home.kind_verse"))}</i></a>')
    chips.append(f'<a href="/search/?q={quote(t("home.try_word"))}">{e(t("home.try_word"))} <i>{e(t("home.kind_word"))}</i></a>')
    if HOME_TRY_AUTHOR in lib.authors:
        a = lib.authors[HOME_TRY_AUTHOR]
        chips.append(f'<a href="/commentators/{a["id"]}/">{e(short_name(a))} <i>{e(t("home.kind_commentator"))}</i></a>')
    trust = "".join(f'<li><a href="{h}">{e(t("home.trust." + k))}</a></li>'
                    for k, h in (("free", "/about/"), ("public", "/about/"), ("copied", "/about/"), ("data", "/open-data/")))
    # On a wide screen the lead (motto, headline, search, Try, season) and the
    # verse of the day sit side by side, so the search is on the first screen;
    # the eras run under both.
    return f"""
<section class="hero lg-hero">
{motto_greek(lib)}<div class="lg-hero-lead">
<p class="eyebrow lg-motto">{motto}</p>
<h1>{e(t("home.title"))}</h1>
<p class="hero-sub">{e(t("home.lead"))}</p>
{home_continue(lib)}
{search_box(lib, "home-q", key_hint=True, inline=False)}
<p class="hero-try lg-try"><span>{e(t("search.try"))}</span> {" ".join(chips)}</p>
{season}
</div>
{example}
<div class="lg-hero-foot">
{ribbon}<ul class="lg-era-row" aria-label="{e(t("home.era_row"))}">{names}</ul>
<p><a class="lg-more" href="{era_url(ERAS[0])}">{e(t("era.fathers_heading"))} {icon("arrow", 15)}</a></p>
<p class="lg-books"><a class="lg-books-all" href="/read/">{e(t("home.browse"))} {icon("arrow", 14)}</a></p>
<ul class="lg-trust">{trust}</ul>
</div>
</section>"""


def chapter_excerpts(lib, book):
    """{chapter: excerpts that begin in it}, as the most-discussed page counts them."""
    n = {}
    for c in lib.comments:
        b, ch, _v = ref_parts(c["start"])
        if b == book:
            n[ch] = n.get(ch, 0) + 1
    return n


def heat_pills(lib, book, cov):
    """A book's chapter pills for the home page, each chapter with commentary
    shaded in five steps by how many excerpts begin in it, darkest the most."""
    counts = chapter_excerpts(lib, book)
    peak = max(counts.values(), default=0)
    have = {c for b, c in lib.chapters if b == book}
    out = []
    for n in range(1, lib.books[book]["chapters"] + 1):
        label = f'{cname(lib, book)} {n}'
        if n in have and (book, n) in cov and peak:
            k = counts.get(n, 0)
            step = min(4, int(k / peak * 5)) if k else 0
            out.append(f'<a class="chap lg-has lg-heat-{step}" href="{chapter_url(book, n)}" '
                       f'title="{e(t("home.heat_title", ref=label, n=f"{k:,}"))}">{n}</a>')
        elif n in have:
            out.append(f'<a class="chap part" href="{chapter_url(book, n)}" title="{e(t("read.no_commentary_title", ref=label))}">{n}</a>')
        else:
            out.append(f'<span class="chap none" title="{e(label)}">{n}</span>')
    return "".join(out)


def home_page(lib):
    cov = lib.coverage()
    # Start reading: each book with commentary as a strip of its chapters,
    # then a few well-known passages by their titles.
    # One card a book: its voices, a line of its chapters shaded by how much is
    # said on each, where to start and its most-discussed verse. The full
    # chapter grid is on each book's page.
    cards_ = {}
    books_ = list(dict.fromkeys(b for b, _c in sorted(cov, key=lambda bc: lib.chapters.index(bc))))
    # The cards stand on five shelves, four to a row on wide screens. On each,
    # the books with well-known passages, then those with the most voices,
    # take two columns, as many as it takes to fill the shelf's last row.
    voices_in = {b: len({lib.works[c["work"]]["author"] for c in lib.comments_in_book(b)}) for b in books_}
    shelves = [(key, [b for b in books_ if canon_section(lib, b) in parts]) for key, parts in HOME_SHELVES]
    wide = set()
    for _key, on in shelves:
        ranked = sorted(on, key=lambda b: (not any(x == b for x, _c in HOME_PASSAGES), -voices_in[b], books_.index(b)))
        wide |= set(ranked[:-len(on) % 4])
    for book in books_:
        mine = lib.comments_in_book(book)
        voices = len({lib.works[c["work"]]["author"] for c in mine})
        per = Counter(ref_parts(c["start"])[1] for c in mine)
        most = max(per.values()) or 1
        # Each cell carries its count; its name ("John 3: 473 excerpts") is
        # written on hover (web/logia.js), from the card's data-heat-label.
        # A chapter with nothing on it yet is hatched, not the palest gold.
        heat = "".join(f'<i style="opacity:{.15 + .85 * per.get(ch, 0) / most:.2f}" data-n="{per.get(ch, 0)}"></i>' if per.get(ch, 0)
                       else '<i class="lg-none" data-n="0"></i>'
                       for ch in range(1, lib.books[book]["chapters"] + 1))
        top, n = Counter(c["start"] for c in mine).most_common(1)[0]
        tb, tc, tv = ref_parts(top)
        first = min(ch for b, ch in cov if b == book)
        # "Most discussed: Genesis 3:1" is two links: the words to the book's
        # most-discussed page, the verse to the verse (that page had a line
        # of links of its own under the cards).
        most_head, most_tail = t("home.most_at", ref="\0").split("\0")
        most_label, most_sep = re.match(r"(.*?)(\W*)$", most_head, re.S).groups()
        # The book's well-known passages, by their titles, inside its card
        # (they were a separate list after the cards).
        known = [(c, lib.chapter_title(b, c)) for b, c in HOME_PASSAGES if b == book and (b, c) in cov]
        known_html = (f'<span class="lg-bookcard-known"><span>{e(t("home.known_in"))}</span> '
                      + " · ".join(f'<a href="{chapter_url(book, c)}" title="{e(cname(lib, book))} {c}">{e(title)}</a>' for c, title in known)
                      + "</span>") if known else ""
        cards_[book] = (f'<li class="lg-bookcard{" lg-bookcard-wide" if book in wide else ""}" data-book="/{book.lower()}/" data-name="{e(lib.books[book]["en"])}" '
                      f'data-heat-label="{e(t("book.heat_chapter", ref=cname(lib, book) + " {ch}", n="{n}"))}"><a class="lg-bookcard-name" href="/{book.lower()}/">{build_extra.seal_img(book)}<b>{e(lib.books[book]["en"])}</b>'
                      f'<span>{e(t("home.n_voices", n=voices))} · {e(t("home.n_chapters", n=lib.books[book]["chapters"]))}</span></a>'
                      f'<span class="lg-bookcard-heat{" lg-dense" if lib.books[book]["chapters"] > 60 else ""}" aria-hidden="true">{heat}</span>'
                      f'<span class="lg-bookcard-go"><a href="{chapter_url(book, first)}">{e(t("home.start_at", ref=f"{cname(lib, book)} {first}"))}</a>'
                      f'<span><a class="lg-bookcard-top" href="/{book.lower()}/most-discussed/" title="{e(t("nav.most", book=lib.books[book]["en"]))}">{e(most_label)}</a>'
                      f'{e(most_sep)}<a href="{verse_url(tb, tc, tv)}">{e(scripture.label(top, top))}</a>{e(most_tail)}</span></span>{known_html}</li>')
    # One list of the books: each card carries its most-discussed verse, a
    # link to the rest of its most-discussed verses and its well-known
    # passages (these were three lists of the same books, then a line of
    # links under the cards).
    cards = "".join(f'<section class="lg-bookshelf" aria-labelledby="shelf-{key}"><h3 id="shelf-{key}">{e(t("home.shelves." + key))}</h3>'
                    f'<ul class="lg-bookcards">{"".join(cards_[b] for b in on)}</ul></section>' for key, on in shelves if on)
    cards = f'<div data-continue-in="{e(t("home.continue_in"))}">{cards}</div>'
    voices = ""
    for era in ERAS:
        # By birth, as the dates read ("1812-1900" first among those dying later).
        people = sorted((a for a in lib.ordered_authors() if a["era"] == era), key=born)
        if people:
            voices += (f'<section class="lg-era-{ERAS.index(era)}"><h3 class="label">{e(t("eras." + era))}</h3><ul class="lg-people lg-people-flow">'
                       + "".join(f'<li><a href="/commentators/{a["id"]}/"><b>{e(a["name"])}</b> '
                                 f'<span>{e(a["dates"])}</span></a></li>' for a in people) + "</ul></section>")
    # The first screen shows the idea: today's verse with three voices from
    # different eras beside it, the search under it.
    body = f"""{home_hero(lib, cov, home_verse(lib))}
{build_extra.home_follow()}{home_doors(lib)}
<section class="lg-block" aria-labelledby="h-read"><h2 id="h-read">{e(t("home.read_heading"))}</h2>
<p class="lg-quiet lg-heat-key">{e(t("home.heat_note"))} <span class="lg-heat-ramp" aria-hidden="true">{e(t("home.heat_little"))} <i style="opacity:.15"></i><i style="opacity:.36"></i><i style="opacity:.58"></i><i style="opacity:.79"></i><i></i> {e(t("home.heat_much"))}</span></p>{cards}</section>
<section class="lg-block" aria-labelledby="h-voices"><h2 id="h-voices">{e(t("home.voices_heading"))}</h2>
<div class="lg-era-rows">{voices}</div>
<p><a class="lg-more" href="/commentators/">{e(t("home.all_commentators"))} {icon("arrow", 15)}</a></p></section>
<section class="lg-block" aria-labelledby="h-how"><h2 id="h-how">{e(t("home.how_heading"))}</h2>
<div class="lg-cols">
<div><h3>{e(t("home.how_copied"))}</h3><p>{e(t("home.how_copied_text"))}</p></div>
<div><h3>{e(t("home.how_owb"))}</h3><p>{e(t("home.how_owb_text"))}</p></div>
<div><h3>{e(t("home.how_langs"))}</h3><p>{e(t("home.how_langs_text"))}</p></div>
</div></section>"""
    website = {"@context": "https://schema.org", "@type": "WebSite", "name": "Logia", "url": SITE_URL + "/",
               "description": t("site.description"), "inLanguage": LANG,
               "potentialAction": {"@type": "SearchAction", "query-input": "required name=search_term_string",
                                   "target": {"@type": "EntryPoint", "urlTemplate": SITE_URL + "/search/?q={search_term_string}"}}}
    return page(lib, "Logia", body, "/", current="/", head_title=t("site.home_title"), ld=(website,))


def chapter_pills(lib, book, cov, current=None):
    have = {c for b, c in lib.chapters if b == book}
    out = []
    for n in range(1, lib.books[book]["chapters"] + 1):
        label = f'{cname(lib, book)} {n}'
        if n in have:
            commented = (book, n) in cov
            note = t("read.has_commentary") if commented else t("read.text_only_chapter")
            out.append(f'<a class="chap{" lg-has" if commented else " part"}" href="{chapter_url(book, n)}"'
                       f'{" aria-current=page" if n == current else ""} title="{e(label + ": " + note)}">{n}</a>')
        else:
            out.append(f'<span class="chap none" title="{e(label)}">{n}</span>')
    return "".join(out)


# The parts of the canon the Read page groups the books in: (key, first book, last book).
CANON_SECTIONS = (("pentateuch", "GEN", "DEU"), ("history", "JOS", "EST"), ("wisdom", "JOB", "SNG"),
                  ("major_prophets", "ISA", "DAN"), ("minor_prophets", "HOS", "MAL"), ("gospels", "MAT", "ACT"),
                  ("paul", "ROM", "PHM"), ("letters", "HEB", "REV"))


# The home page's shelves, each made of parts of the canon.
HOME_SHELVES = (("story", ("pentateuch", "history")), ("poetry", ("wisdom",)), ("prophets", ("major_prophets", "minor_prophets")),
                ("gospels", ("gospels",)), ("letters", ("paul", "letters")))


def canon_section(lib, code):
    """The CANON_SECTIONS key a book is in."""
    codes = list(lib.books)
    i = codes.index(code)
    return next(k for k, a, b in CANON_SECTIONS if codes.index(a) <= i <= codes.index(b))


# The books whose commentary is being prepared next: the Read page marks
# them "In preparation" until they have some. Take a book off once it does.
NEXT_BOOKS = ("1JN",)
# The Psalter's own five books, where the Read page breaks the Psalms' bar.
PSALM_BOOKS = (41, 72, 89, 106, 150)
# How long the latest works added count as new on the Read page.
NEW_DAYS = 14


def ranges_text(nums):
    """[1, 2, 3, 7, 9, 10] -> "1–3, 7, 9–10"."""
    out, nums = [], sorted(nums)
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(str(nums[i]) if i == j else f"{nums[i]}–{nums[j]}")
        i = j + 1
    return ", ".join(out)


def bar_lines(book, total):
    """The chapters of a book's bar, one list per line: the Psalms at the
    Psalter's five books, any other book over 60 chapters in even halves."""
    if book == "PSA" and total == 150:
        ends, lines, a = PSALM_BOOKS, [], 1
        for z in ends:
            lines.append(list(range(a, z + 1)))
            a = z + 1
        return lines
    k = math.ceil(total / 60) if total > 60 else 1
    size = math.ceil(total / k)
    return [list(range(a, min(total, a + size - 1) + 1)) for a in range(1, total + 1, size)]


def heat_steps(counts):
    """{chapter: excerpts} -> {chapter: 1, 2 or 3}, by where each chapter's
    count falls among every chapter with commentary (thirds)."""
    vals = sorted(counts.values())
    if not vals:
        return {}
    lo, hi = vals[len(vals) // 3], vals[2 * len(vals) // 3]
    return {k: (1 if n <= lo else 2 if n <= hi else 3) for k, n in counts.items()}


def sunday_chapters(lib, today=None, weeks=26):
    """[[date, ["mat/25", ...]], ...]: the chapters of each coming Sunday's
    readings (library/lectionary/rcl.json), for the Read page's dots."""
    data = sundays()
    if not data:
        return []
    today = today or datetime.date.today().isoformat()
    out = []
    for d in data["days"]:
        if d["date"] < today:
            continue
        chs = []
        for text in [x for v in d["readings"].values() for x in v]:
            got = parse_reading(text)
            if got:
                book, (sc, _sv), (ec, _ev) = got
                chs += [f"{book.lower()}/{c}" for c in range(sc, ec + 1)]
        out.append([d["date"], list(dict.fromkeys(chs))])
        if len(out) >= weeks:
            break
    return out


def rose_svg(lib):
    """The whole Bible as a rose window (/rose.svg, shown on /read/): the outer
    ring one pane for each of the 1,189 chapters, gold by how many works
    comment on it; the inner ring the 66 books, Old Testament in blue glass
    and New in red, fuller where more of the book is covered."""
    cov = lib.coverage()
    books = list(lib.books)
    total = sum(lib.books[b]["chapters"] for b in books)
    nt = books.index("MAT")
    cx = cy = 180
    r0, r1, r2 = 74, 118, 166
    step = 2 * math.pi / total

    def pt(r, a):
        return f"{cx + r * math.cos(a):.1f},{cy + r * math.sin(a):.1f}"
    panes, books_g, a = [], [], -math.pi / 2
    for i, b in enumerate(books):
        start, n = a, lib.books[b]["chapters"]
        have = 0
        for ch in range(1, n + 1):
            k = cov.get((b, ch), (0, []))[0]
            have += bool(k)
            fill = "#e7dcc6" if not k else f"color-mix(in srgb,#b07d22 {min(100, 22 + 9 * k)}%,#fbf3df)"
            panes.append(f'<path d="M{pt(r1, a)}L{pt(r2, a)}L{pt(r2, a + step)}L{pt(r1, a + step)}Z" fill="{fill}"/>')
            a += step
        big = 1 if a - start > math.pi else 0
        glass = "#2f4f9e" if i < nt else "#9c3524"
        books_g.append(f'<path d="M{pt(r0, start)}L{pt(r1, start)}A{r1},{r1} 0 {big} 1 {pt(r1, a)}L{pt(r0, a)}A{r0},{r0} 0 {big} 0 {pt(r0, start)}Z" '
                       f'fill="{glass}" fill-opacity="{.25 + .75 * have / n:.2f}"><title>{e(lib.books[b]["en"])}</title></path>'
                       f'<line x1="{pt(r0, start).split(",")[0]}" y1="{pt(r0, start).split(",")[1]}" x2="{pt(r2, start).split(",")[0]}" y2="{pt(r2, start).split(",")[1]}"/>')
    petals = "".join(f'<ellipse cx="{cx}" cy="{cy - 40}" rx="12" ry="32" transform="rotate({k * 30} {cx} {cy})"/>' for k in range(12))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 360" role="img"><title>{e(t("beauty.rose_title"))}</title>'
            f'<g stroke="none">{"".join(panes)}</g><g stroke="#2a241c" stroke-width=".8">{"".join(books_g)}</g>'
            f'<g fill="none" stroke="#2a241c"><circle cx="{cx}" cy="{cy}" r="{r2 + 3}" stroke-width="4"/><circle cx="{cx}" cy="{cy}" r="{r1}" stroke-width="2"/></g>'
            f'<circle cx="{cx}" cy="{cy}" r="{r0}" fill="#fbf3df" stroke="#2a241c" stroke-width="2"/>'
            f'<g fill="none" stroke="#b07d22" stroke-width="1.3">{petals}</g><circle cx="{cx}" cy="{cy}" r="10" fill="#b07d22"/></svg>\n')


def read_page(lib, today=None):
    """Every book, by testament and part of the canon: one row per book, its
    name and a bar of its chapters, each chapter a thin cell linked to the
    reader (gold where there is commentary, darker where there is more), and
    how many commentators it has. Above them the whole Bible in one strip, a
    shelf of the books with commentary and a bar to jump, filter and sort;
    web/logia.js adds Continue reading, what has been read, this Sunday's
    readings, the phone's chapter grid and type-to-jump."""
    today = today or datetime.date.today()
    cov = lib.coverage()
    have = {b for b, _c in lib.chapters}
    codes = list(lib.books)
    commented = [c for c in codes if any(b == c for b, _c in cov)]
    per_ch = Counter((ref_parts(c["start"])[0], ref_parts(c["start"])[1]) for c in lib.comments)
    heat = heat_steps({k: n for k, n in per_ch.items() if k in cov})
    added = works_added()
    # New: the works of the latest day anything was added, while that day is
    # recent (Logia's first works all came within a few days of each other).
    days = [d for w, d in added.items() if w in lib.works]
    newest = max(days) if days else None
    fresh = ({w for w, d in added.items() if d == newest and w in lib.works}
             if newest and (today - datetime.date.fromisoformat(newest)).days <= NEW_DAYS else set())
    book_works, book_new = {}, {}
    for c in lib.comments:
        b = ref_parts(c["start"])[0]
        book_works.setdefault(b, set()).add(c["work"])
    for b, ws in book_works.items():
        book_new[b] = [w for w in lib.ordered_works(ws) if w in fresh]

    def authors_of(b):
        return list({lib.works[w]["author"]: lib.authors[lib.works[w]["author"]]
                     for w in lib.ordered_works(book_works.get(b, ()))}.values())

    def top_verse(b):
        counts = verse_counts(lib, b)
        if not counts:
            return None
        (ch, v), _n = min(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        return ch, v

    def dots(b):
        people = authors_of(b)
        label = t("read.dots", n=len(people), names=name_list(short_name(a) for a in people))
        return (f'<span class="lg-cov-dots" role="img" aria-label="{e(label)}" title="{e(label)}">'
                + "".join(f'<i class="lg-era-{ERAS.index(a["era"])}"></i>' for a in people) + "</span>")

    def new_badge(b):
        ws = book_new.get(b)
        if not ws:
            return ""
        what = name_list(f'{lib.author_of(w)["name"]}, {lib.works[w]["title"]}' for w in ws)
        return f' <span class="lg-new-badge" title="{e(t("read.new_title", what=what))}">{e(t("read.new"))}</span>'

    def cell(b, n, name, tick):
        heading = chapter_title(b, n)
        k = cov.get((b, n), (0, []))[0]
        label = " · ".join(x for x in (f"{one(name)} {n}", t("read.tip_works", n=k) if k else t("read.text_only_chapter"), heading) if x)
        cls = "chap" + (f" lg-has lg-h{heat.get((b, n), 1)}" if (b, n) in cov else " part") + (" lg-t10" if tick else "")
        return f'<a class="{cls}" href="{chapter_url(b, n)}" aria-label="{e(label)}">{n}</a>'

    total_chapters = sum(lib.books[c]["chapters"] for c in codes)
    covered = len(cov)
    # The whole Bible in one strip (each book as wide as its chapters).
    strip = "".join(
        f'<a class="lg-bs{" lg-has" if c in commented else ""}" href="#{c.lower()}" style="flex-grow:{lib.books[c]["chapters"]}" '
        f'title="{e(lib.books[c]["en"])}" aria-label="{e(lib.books[c]["en"])}"></a>' for c in codes if c in have)

    def row(code, i):
        name, total = lib.books[code]["en"], lib.books[code]["chapters"]
        done = sorted(c for (bk, c) in cov if bk == code)
        people = authors_of(code)
        if done and len(done) < total:
            count = t("read.part", n=len(done), total=total)
        elif done:
            count = t("read.voices", n=len(people))
        elif code in NEXT_BOOKS:
            count = t("read.next")
        else:
            count = t("read.ch", n=total)
        lines = bar_lines(code, total)
        cols = max(len(x) for x in lines)
        long_bar = len(lines) == 1 and total >= 20
        bar = "".join(
            f'<div class="lg-cov-line"{f" data-span={ln[0]}–{ln[-1]}" if len(lines) > 1 else ""}>'
            f'{"".join(cell(code, n, name, long_bar and n % 10 == 0 and n < total) for n in ln)}</div>'
            for ln in lines)
        ticks = ""
        if long_bar:
            ticks = ('<div class="lg-cov-ticks" aria-hidden="true">'
                     + "".join(f'<span style="grid-column:{n}">{n}</span>' for n in range(10, total + 1, 10)) + "</div>")
        who = f'<a class="lg-cov-name" href="/{code.lower()}/">{e(name)}</a>{new_badge(code)}'
        extra, gap, peek = "", "", ""
        top = top_verse(code) if done else None
        if done:
            top_link = (f'<a class="lg-cov-top" href="{verse_url(code, *top)}" title="{e(t("read.top_title", book=name))}">'
                        f'{e(verse_ref(lib, code, *top))}</a>') if top else ""
            extra = f'<span class="lg-cov-sub">{dots(code)}{top_link}</span>'
            peek = (f'<div class="lg-peek" hidden><b class="lg-peek-name">{e(name)}</b>'
                    f'<span class="lg-quiet">{e(t("read.peek_meta", n=len(people), done=len(done), total=total))}</span>'
                    f'<span class="lg-peek-who">{" · ".join(e(short_name(a)) for a in people)}</span>'
                    + (f'<span>{e(t("read.top"))} <a href="{verse_url(code, *top)}">{e(verse_ref(lib, code, *top))}</a></span>' if top else "")
                    + f'<a class="button" href="/{code.lower()}/">{e(t("read.open", book=name))}</a></div>')
        if done and len(done) < total:
            missing = [n for n in range(1, total + 1) if n not in set(done)]
            works = name_list(f'{lib.author_of(w)["name"]}, {lib.works[w]["title"]}' for w in lib.ordered_works(book_works.get(code, ())))
            gap = f'<p class="lg-cov-gap">{e(t("read.gap", n=len(missing), missing=ranges_text(missing), works=works))}</p>'
        x = sum(n for (bk, _c), n in per_ch.items() if bk == code)
        return (f'<li class="lg-cov-row{" lg-cov-has" if done else ""}{" lg-cov-next" if code in NEXT_BOOKS and not done else ""}" id="{code.lower()}" '
                f'data-name="{e(name)}" data-i="{i}" data-x="{x}" data-total="{total}">'
                f'<div class="lg-cov-who">{who}{extra}</div>'
                f'<div class="lg-cov-bar" style="--cols:{cols}" aria-label="{e(t("read.chapters_of", book=name))}">{bar}{ticks}</div>'
                f'<span class="lg-cov-n">{e(count)}</span>'
                f'<button type="button" class="lg-cov-open" aria-expanded="false" aria-label="{e(t("read.show_chapters", book=name))}">'
                f'{icon("chevron", 16)}</button>{gap}{peek}</li>')

    parts, part_links, i = [], [], 0
    for key, part in (("old", codes[:OT_BOOKS]), ("new", codes[OT_BOOKS:])):
        sections = []
        for sec, a, b in CANON_SECTIONS:
            books = [c for c in codes[codes.index(a):codes.index(b) + 1] if c in part and c in have]
            if not books:
                continue
            rows = []
            for code in books:
                rows.append(row(code, i))
                i += 1
            k = sum(1 for c in books if c in commented)
            note = (f'<span class="lg-part-n">{e(t("read.part_books", n=len(books)))} · '
                    + (f'<b>{e(t("read.part_with", n=k))}</b>' if k else e(t("read.part_text"))) + "</span>")
            names = "" if k else f'<span class="lg-part-names">{e(name_list(lib.books[c]["en"] for c in books))}</span>'
            sections.append(f'<details class="lg-canon-part{"" if k else " lg-part-text"}" id="part-{sec}" open>'
                            f'<summary><h3 class="label" id="sec-{sec}">{e(t("canon." + sec))}</h3>{note}{names}</summary>'
                            f'<ul class="lg-cov-list">{"".join(rows)}</ul></details>')
            part_links.append(f'<a href="#part-{sec}">{e(t("canon." + sec))}</a>')
        ways = ""
        if key == "new":
            cards = "".join(f'<li><a href="{href}"><b>{e(t("nav." + k))}</b><span>{e(t("nav." + k + "_note"))}</span></a></li>'
                            for href, k in (("/readings/", "readings"), ("/topics/", "topics"), ("/explore/", "explore_page"), ("/sheets/", "sheets")))
            ways = (f'<section class="lg-ways" aria-labelledby="h-ways"><h3 class="label" id="h-ways">{e(t("read.ways"))}</h3>'
                    f'<ul>{cards}</ul></section>')
        n_books = len([c for c in part if c in have])
        parts.append(f'<section class="lg-block lg-testament" id="{"ot" if key == "old" else "nt"}" aria-labelledby="h-{key}">'
                     f'<h2 id="h-{key}">{e(t("testaments." + key))} <span class="lg-quiet">{n_books}</span></h2>{"".join(sections)}{ways}</section>')
    coming = ""
    for key, part in (("old", codes[:OT_BOOKS]), ("new", codes[OT_BOOKS:])):
        names = [f'<li><span class="book-chip none">{e(lib.books[c]["en"])}</span></li>' for c in part if c not in have]
        if names:
            coming += (f'<section class="testament"><div class="testament-head"><h3>{e(t("testaments." + key))}</h3>'
                       f'<span>{len(names)}</span></div><ul class="book-chips">{"".join(names)}</ul></section>')
    if coming:
        coming = (f'<section class="lg-block lg-coming" aria-labelledby="h-coming"><h2 id="h-coming">{e(t("read.coming"))}</h2>'
                  f'<p class="lg-quiet">{e(t("read.coming_note"))}</p><div class="testaments">{coming}</div></section>')
    # On a wide screen the shelf stands as spines, each as tall as the
    # commentary on its book (by the square root, so Psalms doesn't dwarf the rest).
    per_book = Counter(ref_parts(c["start"])[0] for c in lib.comments)
    most = max(per_book.values(), default=1)
    shelf = "".join(
        f'<li><a class="lg-shelf-card {"lg-ot" if c in codes[:OT_BOOKS] else "lg-nt"}" href="/{c.lower()}/" style="--h:{(per_book[c] / most) ** .5:.2f}">'
        f'<b>{e(lib.books[c]["en"])}{new_badge(c)}</b><span class="lg-spine-n">{e(t("work.excerpts", n=f"{per_book[c]:,}"))}</span>'
        f'<span>{e(t("read.voices", n=len(authors_of(c))))}'
        + '</span>'
        + (f'<span>{e(t("read.part", n=sum(1 for (bk, _c) in cov if bk == c), total=lib.books[c]["chapters"]))}</span>'
           if sum(1 for (bk, _c) in cov if bk == c) < lib.books[c]["chapters"] else "")
        + f'{dots(c)}</a></li>' for c in commented)
    ot = len([c for c in codes[:OT_BOOKS] if c in have])
    nt = len([c for c in codes[OT_BOOKS:] if c in have])
    names = json.dumps({c.lower(): lib.books[c]["en"] for c in codes}, ensure_ascii=False, separators=(",", ":"))
    totals = json.dumps({c.lower(): lib.books[c]["chapters"] for c in codes}, separators=(",", ":"))
    ui = json.dumps({k: t("read.js." + k) for k in CATALOG["read"]["js"]}, ensure_ascii=False, separators=(",", ":"))
    suns = json.dumps(sunday_chapters(lib, today.isoformat()), separators=(",", ":"))
    swatch = '<span class="chap lg-has lg-h{}" aria-hidden="true"></span>'
    body = f"""
<header class="page-head lg-read-head"><p class="eyebrow">{e(t("read.title"))}</p>
<h1>{e(t("read.heading"))}</h1><p class="dek">{e(t("read.dek", n=len(commented)))}</p>
<nav class="lg-bible-strip" aria-label="{e(t("read.whole_label"))}">{strip}</nav>
<p class="lg-strip-note"><span>{e(lib.books[codes[0]]["en"])}</span><span>{e(t("read.whole_note", n=f"{covered:,}", total=f"{total_chapters:,}"))}</span><span>{e(lib.books[codes[-1]]["en"])}</span></p></header>
<section class="lg-read-cont" aria-labelledby="h-rc" data-books="{e(names)}" data-totals="{e(totals)}" hidden>
<div><p class="eyebrow" id="h-rc">{e(t("read.continue"))}</p><b class="lg-read-cont-ref"></b><span class="lg-read-cont-meta lg-quiet"></span></div>
<a class="button lg-read-cont-go" href="/"></a><a class="button ghost lg-read-cont-next" href="/" hidden></a></section>
<section class="lg-shelf" aria-labelledby="h-shelf"><h2 class="label" id="h-shelf">{e(t("read.shelf"))}</h2><ul>{shelf}</ul></section>
{search_box(lib, "read-q", "hero-search lg-read-search")}
<div class="lg-read-bar" data-ui="{e(ui)}">
<nav class="lg-jump" aria-label="{e(t("read.jump"))}"><a href="#ot">{e(t("testaments.old"))} <span>{ot}</span></a><a href="#nt">{e(t("testaments.new"))} <span>{nt}</span></a></nav>
<button type="button" class="lg-read-only" aria-pressed="false">{e(t("read.only", n=len(commented)))}</button>
<label class="lg-read-sort">{e(t("read.sort"))} <select><option value="bible">{e(t("read.sort_bible"))}</option><option value="az">{e(t("read.sort_az"))}</option><option value="most">{e(t("read.sort_most"))}</option></select></label>
<nav class="lg-read-parts" aria-label="{e(t("read.parts"))}">{"".join(part_links)}</nav>
</div>
<p class="lg-read-keys lg-quiet">{e(t("read.keys"))}</p>
<ul class="lg-legend lg-cov-legend" aria-label="{e(t("read.legend"))}"><li>{swatch.format(1)}{swatch.format(2)}{swatch.format(3)}{e(t("read.has_commentary_key"))}</li>
<li><span class="chap part" aria-hidden="true"></span>{e(t("read.text_only_key"))}</li>
<li><span class="chap part lg-read" aria-hidden="true"></span>{e(t("read.read_key"))}</li>
<li class="lg-sun-key" hidden><span class="chap part lg-sun" aria-hidden="true"></span><span></span></li></ul>
<p class="lg-read-none lg-quiet" hidden></p>
<div class="book-index lg-cov-index" data-sundays="{e(suns)}">{"".join(parts)}</div>
<ol class="lg-cov-list lg-cov-flat" hidden aria-label="{e(t("read.sorted"))}"></ol>
<div class="lg-cell-tip" role="presentation" hidden></div>
<figure class="lg-rose"><img src="/rose.svg" width="360" height="360" loading="lazy" alt="{e(t("beauty.rose_alt", n=f"{covered:,}", total=f"{total_chapters:,}"))}">
<figcaption>{e(t("beauty.rose_caption"))}</figcaption></figure>
{coming}"""
    covered = [b for b in lib.books if any(x == b for x, _c in lib.coverage())]
    items = [{"@type": "ListItem", "position": i + 1, "name": lib.books[b]["en"], "url": SITE_URL + f"/{b.lower()}/"}
             for i, b in enumerate(covered)]
    return page(lib, t("read.title"), body, "/read/", current="/read/",
                head_title=t("read.head_title", n=len(covered)),
                description=t("read.description", n=len(covered), books=name_list([lib.books[b]["en"] for b in covered])),
                ld=(breadcrumbs((t("read.title"), "/read/")),
                    {"@context": "https://schema.org", "@type": "ItemList", "name": t("read.heading"), "itemListElement": items}))


def book_hours(words):
    """Hours of reading at reading_minutes' 200 words a minute, to a sensible precision."""
    h = words / WORDS_PER_MINUTE / 60
    return f"{h:.1f}" if h < 10 else f"{h:.0f}"


def book_voices(lib, book, works):
    """The book's commentators as cards (era, dates, tradition, how much is
    here and a link to read the book with each), their lives on one line,
    and a grid of how much each wrote on each chapter."""
    name = lib.books[book]["en"]
    mine = {w: [c for c in lib.comments if c["work"] == w and c["start"].startswith(book + ".")] for w in works}
    cards = []
    for w in works:
        a = lib.author_of(w)
        words = sum(len(c["text"].split()) for c in mine[w])
        cards.append(
            f'<li><div class="lg-person lg-era-{ERAS.index(a["era"])}">'
            f'<span class="lg-mono" aria-hidden="true">{e(name_initials(a))}</span>'
            f'<span><span class="lg-era-name">{e(t("eras." + a["era"]))}</span>'
            f'<a href="/commentators/{a["id"]}/"><b>{e(a["name"])}</b></a>'
            f'<span class="lg-dates">{e(a["dates"])} · {e(a["tradition"])}</span>'
            f'<span class="lg-meta">{e(lib.works[w]["title"])}</span>'
            f'<span class="lg-meta">{e(t("book.voice_size", n=f"{len(mine[w]):,}", h=book_hours(words)))}</span>'
            f'<a class="lg-more" href="/works/{w}/">{e(t("book.read_with", book=name, name=short_name(a)))} {icon("arrow", 15)}</a>'
            f'</span></div></li>')
    chapters = [c for b, c in lib.chapters if b == book]
    counts = {}
    for w in works:
        for c in mine[w]:
            ch = ref_parts(c["start"])[1]
            counts[(w, ch)] = counts.get((w, ch), 0) + 1
    top = max(counts.values())
    head = "".join(f'<th scope="col">{ch}</th>' for ch in chapters)
    rows = ""
    for w in works:
        a = lib.author_of(w)
        cells = ""
        for ch in chapters:
            n = counts.get((w, ch), 0)
            label = t("book.map_cell", name=short_name(a), ref=f"{one(name)} {ch}", n=n)
            cells += (f'<td><a href="{work_chapter_url(w, book, ch)}" title="{e(label)}" aria-label="{e(label)}" '
                      f'style="--n:{12 + 88 * n / top:.0f}%"></a></td>' if n else f'<td class="lg-map-none" title="{e(label)}"></td>')
        rows += f'<tr><th scope="row">{e(short_name(a))}</th>{cells}</tr>'
    grid = (f'<figure class="lg-map"><div class="lg-map-scroll" tabindex="0"><table><thead><tr><td></td>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
            f'<figcaption class="lg-quiet">{e(t("book.map_note"))}</figcaption></figure>')
    authors = list(dict.fromkeys(lib.works[w]["author"] for w in works))
    return (f'<section class="lg-block" id="commentators"><h2>{e(t("book.commentators", book=name))}</h2>'
            f'<ul class="lg-grid lg-people-grid lg-book-voices">{"".join(cards)}</ul>'
            f'{timeline(lib, authors)}'
            f'<h3 class="label lg-map-h">{e(t("book.map_title"))}</h3>{grid}</section>')


def book_heat(lib, book):
    """The whole book, verse by verse: a bar for each verse, taller the more
    excerpts are on it, the chapters a little apart, each chapter a link to
    it in the reader. Empty when the book has no commentary."""
    counts = verse_counts_cached(lib, book)
    if not counts:
        return ""
    peak = max(counts.values())
    name = lib.books[book]["en"]
    x, groups, ticks = 0, [], []
    chapters = [c for b, c in lib.chapters if b == book]
    for ch in chapters:
        verses = sorted(chapter_plain(book, ch)) or [1]
        start, total = x, 0
        bars = []
        for v in verses:
            n = counts.get((ch, v), 0)
            total += n
            h = 2 + 38 * n / peak if n else 1
            bars.append(f'<rect x="{x}" y="{40 - h:.1f}" width="0.86" height="{h:.1f}"/>')
            x += 1
        label = t("book.heat_chapter", ref=f"{one(name)} {ch}", n=f"{total:,}")
        groups.append(f'<a href="{chapter_url(book, ch)}" aria-label="{e(label)}"><title>{e(label)}</title>'
                      f'<rect class="lg-heat-hit" x="{start}" y="0" width="{x - start}" height="40"/>{"".join(bars)}</a>')
        if len(chapters) <= 30 or ch % 10 == 0 or ch == 1:
            ticks.append(f'<span style="left:{start}">{ch}</span>')
        x += 1.5
    width = x - 1.5
    ticks = "".join(t_.replace('style="left:', 'style="left:calc(100% * ').replace('">', f' / {width:.1f})">', 1) for t_ in ticks)
    return (f'<figure class="lg-heat"><svg viewBox="0 0 {width:.1f} 40" preserveAspectRatio="none" role="group" '
            f'aria-label="{e(t("book.heat_label", book=name))}">{"".join(groups)}</svg>'
            f'<div class="lg-heat-ticks" aria-hidden="true">{ticks}</div>'
            f'<figcaption class="lg-quiet">{e(t("book.heat_note", book=name))}</figcaption></figure>')


def book_page(lib, book):
    """A book's contents: how to begin, each chapter by its title with how much
    commentary it has and its passages folded under it, where the
    commentators wrote most, and who they are."""
    cov = lib.coverage()
    name = lib.books[book]["en"]
    total = lib.books[book]["chapters"]
    have = [c for b, c in lib.chapters if b == book]
    done = sum(1 for (b, _c) in cov if b == book)
    here = [c for c in lib.comments if c["start"].startswith(book + ".")]
    works = lib.ordered_works({c["work"] for c in here})
    starts, words = {}, {}
    for c in here:
        ch = ref_parts(c["start"])[1]
        starts[ch] = starts.get(ch, 0) + 1
        words[ch] = words.get(ch, 0) + len(c["text"].split())
    peak = max(starts.values()) if starts else 1
    passages = passages_with_commentary(lib, book)
    under = {}
    for heading, start, end, voices in passages:
        under.setdefault(start[0], []).append((heading, start, end, voices))

    rows = []
    for c in have:
        verses = len(lib.plain(book, c))
        n = cov[(book, c)][0] if (book, c) in cov else 0
        title = lib.chapter_title(book, c) or f"{one(name)} {c}"
        facts = [t("book.verses", n=verses)]
        depth = ""
        if starts.get(c):
            facts.append(t("book.chapter_excerpts", n=f"{starts[c]:,}", h=book_hours(words[c])))
            depth = f'<span class="lg-depth" aria-hidden="true"><span style="width:{100 * starts[c] / peak:.0f}%"></span></span>'
        badge = (f'<span class="lg-badge" title="{e(t("book.chapter_card_one" if n == 1 else "book.chapter_card", n=n, span=span_text(cov[(book, c)][1])))}">'
                 f'{e(t("book.commentaries_one" if n == 1 else "book.commentaries", n=n))}</span>' if n and n < len(works) else
                 f'<span class="lg-badge lg-badge-all" title="{e(t("book.chapter_card", n=n, span=span_text(cov[(book, c)][1])))}">'
                 f'{e(t("book.commentaries_all", n=n))}</span>' if n and len(works) > 1 else "")
        inner = ""
        if under.get(c):
            items = "".join(
                f'<li><a href="{passage_url(book, start, end)}">{e(heading)}</a>'
                f'<span class="lg-quiet">{e(passage_ref(lib, book, start, end))} · '
                f'{e(t("passage.n_excerpts", n=sum(len(cs) for _w, cs in voices)))}</span></li>'
                for heading, start, end, voices in under[c])
            inner = (f'<details class="lg-toc-more"><summary>{e(t("book.passages_n", n=len(under[c])) if len(under[c]) != 1 else t("book.passages_one"))}</summary>'
                     f'<ul>{items}</ul></details>')
        rows.append(f'<li id="ch-{c}"><a href="{chapter_url(book, c)}"><span class="lg-toc-n">{c}</span>'
                    f'<span class="lg-toc-body"><span class="lg-toc-title">{e(title)}</span>'
                    f'<span class="lg-toc-facts">{e(" · ".join(facts))}</span></span>{badge}{depth}</a>{inner}</li>')

    # Ways in: the book's study pages, its most-discussed verses, the passages
    # with the most excerpts, and every commentator on one verse.
    ways, top_verses, longest, taste = "", "", "", ""
    if here:
        b = book.lower()
        # Each way in says what kind of thing it is: a list, a plan, an
        # index, a collection, a guide, or where the commentators differ.
        cards = [("list", f"/{b}/most-discussed/", t("most.heading", book=name), t("book.ways_most")),
                 ("plan", f"/{b}/lent/", t("plan.heading", book=name, n=40), t("book.ways_lent")),
                 ("index", f"/{b}/scripture-cited/", t("cited.heading", book=name), t("book.ways_cited"))]
        cards += [("collection", collection_path(col), t("collections." + col["id"] + ".heading"), t("book.ways_collection"))
                  for col in collections(lib) if col["book"] == book]
        cards += [("guide", g["path"], g["title"], t("book.ways_guide")) for g in guides() if g.get("book") in (book, None)]
        cards += [("differ", pg["path"], pg["title"], t("differ.book_way")) for pg, _on, _p in differ_pages(lib)
                  if pg["start"].startswith(book + ".") and not pg.get("guide")]
        if len(works) > 1:
            cards.append(("compare", f"/{b}/side-by-side/", t("side.book_heading", book=name), t("side.book_way")))
        ways = (f'<section class="lg-block" aria-labelledby="h-ways"><h2 id="h-ways">{e(t("book.ways", book=name))}</h2><ul class="lg-cards lg-ways">'
                + "".join(f'<li><a class="lg-card lg-way-{kind}" href="{href}"><span class="lg-way-kind">{e(t("book.way_kinds." + kind))}</span>'
                          f'<b>{e(title)}</b><span>{e(note)}</span></a></li>' for kind, href, title, note in cards)
                + "</ul></section>")
        counts = verse_counts(lib, book)
        ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:4]
        top_verses = (f'<section class="lg-block" aria-labelledby="h-most"><h2 id="h-most">{e(t("book.most_title"))}</h2><ul class="lg-cards lg-famous">'
                      + "".join(f'<li><a class="lg-card" href="{verse_url(book, ch, v)}"><span class="lg-card-ref">'
                                f'{e(verse_ref(lib, book, ch, v))} · {e(t("passage.n_excerpts", n=n))}</span>'
                                f'<b>{e(snippet(chapter_plain(book, ch).get(v, ""), 30) or t("most.left_out"))}</b></a></li>'
                                for (ch, v), n in ranked)
                      + f'</ul><p><a class="lg-more" href="/{b}/most-discussed/">{e(t("book.most_all"))} {icon("arrow", 15)}</a></p></section>')
        big = sorted(passages, key=lambda p: (-sum(len(cs) for _w, cs in p[3]), p[1]))[:6]
        if big:
            bars = [(f'<a href="{passage_url(book, s, en)}">{e(h)}</a> <span class="lg-quiet">{e(passage_ref(lib, book, s, en))}</span>',
                     sum(len(cs) for _w, cs in vs)) for h, s, en, vs in big]
            longest = (f'<section class="lg-block" aria-labelledby="h-longest"><h2 id="h-longest">{e(t("book.longest_title"))}</h2>'
                       f'<p class="lg-quiet">{e(t("book.longest_note"))}</p><ul class="lg-pbars lg-book-bars">{count_bars(bars, bars[0][1])}</ul></section>')
        everyone = [kv for kv in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
                    if len(lib.voices_on.get((book, *kv[0]), [])) == len(works)]
        if everyone and len(works) > 1:
            ch, v = everyone[0][0]
            ref = f"{book}.{ch}.{v}"
            taste = (f'<section class="lg-block" aria-labelledby="h-taste"><h2 id="h-taste">{e(t("book.taste_title", ref=verse_ref(lib, book, ch, v)))}</h2>'
                     f'<p class="lg-verse-quote">{e(chapter_plain(book, ch).get(v, ""))}</p>'
                     f'<p class="lg-quiet">{e(t("book.taste_note", n=len(works)))}</p>{voices_list(lib, ref)}</section>')

    codes = list(lib.books)
    testament = "old" if codes.index(book) < OT_BOOKS else "new"
    first_ch = have[0] if have else None
    resume = (f'<a class="button" href="/{book.lower()}/" data-resume-book="/{book.lower()}/" '
              f'data-resume="{e(t("book.resume"))}" hidden></a>' if have else "")
    start = (f'<p class="actions">{resume}<a class="button" href="{chapter_url(book, first_ch)}">{e(t("book.start", book=name, chapter=first_ch))}</a></p>'
             if have else "")
    hint = "5:3" if book != "JHN" else "3:16"
    go = (f'<form class="lg-verse-go" action="/{book.lower()}/" data-book="/{book.lower()}/" data-verses="{e(json.dumps({c: len(lib.plain(book, c)) for c in have}))}" data-none="{e(t("book.go_none", book=name))}">'
          f'<label for="go-{book.lower()}">{e(t("book.go_label"))}</label>'
          f'<input id="go-{book.lower()}" type="text" inputmode="decimal" autocomplete="off" placeholder="{hint}" aria-describedby="go-{book.lower()}-hint">'
          f'<button type="submit" class="button ghost">{e(t("commentators.jump_go"))}</button>'
          f'<span class="lg-quiet" id="go-{book.lower()}-hint" role="status">{e(t("book.go_hint", example=hint))}</span></form>' if have else "")
    if here and done == total:
        dek = t("book.dek_full" if len(works) != 1 else "book.dek_full_one", n=total, excerpts=f"{len(here):,}", works=len(works),
                h=book_hours(sum(words.values())))
    elif done:
        dek = t("book.dek", n=total, done=done)
    else:
        dek = t("book.dek_none", n=total)
    keep = (f'<p class="lg-keep" data-keep="{e(json.dumps([chapter_url(book, c) for c in range(1, total + 1)]))}" '
            f'data-saving="{e(t("book.keep_saving"))}" data-done="{e(t("book.keep_done", book=name))}" '
            f'data-failed="{e(t("book.keep_failed"))}" hidden><button type="button" class="button ghost">'
            f'{e(t("book.keep", book=name))}</button> <span class="lg-quiet" role="status">{e(t("book.keep_note"))}</span></p>')
    read = (f'<p class="lg-quiet lg-read-count" data-read-count="{e(t("book.read_count", total=len(have)))}" '
            f'data-prefix="/{book.lower()}/" data-total="{len(have)}" hidden></p>' if have else "")
    # The chapter bar, shaded like the home page (darker gold, more written).
    # A book of 23 to 30 chapters splits into two even rows on wide screens,
    # so no chapter sits alone; longer books, and every book on phones,
    # scroll sideways with a fade at the end that has more.
    wrap = f' lg-book-bar-wrap" style="--per-row:{-(-total // 2)}' if 22 < total <= 30 else ""
    pills = heat_pills(lib, book, cov) if any(b == book for b, _c in cov) else chapter_pills(lib, book, cov)
    bar = (f'<nav class="lg-book-bar{wrap}" aria-label="{e(t("book.bar", book=name))}"><span class="lg-book-bar-name">{e(name)}</span>'
           f'<div class="chap-pills">{pills}</div></nav>'
           f'<p class="lg-book-key" aria-hidden="true"><i class="chap lg-has lg-heat-1"></i> {e(t("book.key_less"))} '
           f'<i class="chap lg-has lg-heat-4"></i> {e(t("book.key_more"))} <i class="chap part"></i> {e(t("book.key_none"))}</p>' if len(have) > 12 else "")
    body = f"""
<header class="page-head"><p class="eyebrow"><a href="/read/">{e(t("read.title"))}</a> · <a href="/read/#{"ot" if testament == "old" else "nt"}">{e(t("testaments." + testament))}</a> · {e(t("canon." + canon_section(lib, book)))}</p>
<h1>{e(name)} <span class="lg-h1-sub">{e(t("book.h1_sub"))}</span></h1><p class="dek">{e(dek)}</p>{start}{go}{read}{keep}</header>
{build_extra.book_opening(lib, book)}{bar}
{ways}
<section class="lg-block" id="passages" aria-labelledby="h-chapters"><h2 id="h-chapters">{e(t("book.chapters"))}</h2>
{book_heat(lib, book)}
{f'<p class="lg-quiet">{e(t("book.chapters_note"))}</p>' if passages else ""}<ol class="lg-toc lg-toc-book" style="--rows: {-(-len(rows) // 2)}">{"".join(rows)}</ol></section>
{top_verses}{longest}{taste}
{book_voices(lib, book, works) if works else ""}
{book_topics_creeds(lib, book)}"""
    description = (t("book.description", book=name, names=name_list([short_name(lib.author_of(w)) for w in works]), n=f"{len(here):,}")
                   if here else t("book.description_text", book=name))
    chapters_ld = {"@context": "https://schema.org", "@type": "ItemList", "name": t("book.chapters_ld", book=name),
                   "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": f"{one(name)} {c}: {lib.chapter_title(book, c) or ''}".rstrip(": "),
                                        "url": SITE_URL + chapter_url(book, c)} for i, c in enumerate(have)]}
    voices = [short_name(lib.author_of(w)) for w in works]
    head_title = (t("book.head_title", book=name, names=", ".join(voices) if len(voices) <= 3
                    else t("chapter.head_more", names=", ".join(voices[:3]), n=len(voices) - 3)) if here else None)
    return page(lib, name, body, f"/{book.lower()}/", current="/read/", noindex=not indexed(lib, f"/{book.lower()}/"),
                description=description, head_title=head_title,
                ld=(breadcrumbs((t("read.title"), "/read/"), (name, f"/{book.lower()}/")), chapters_ld))


def book_topics_creeds(lib, book):
    """The topics with a passage in the book, and the creeds and confessions
    that cite its verses (as library/creeds marks them), most cited first."""
    tops = [(tp, sum(1 for x in tp["items"] if topic_span(x)[0] == book)) for tp in topics(lib)]
    tops = [(tp, n) for tp, n in tops if n]
    tops = "".join(f'<li><a href="/topics/{tp["id"]}/"><b>{e(t("topics." + tp["id"] + ".heading"))}</b></a> '
                   f'<span class="lg-quiet">{e(t("book.topic_n" if n != 1 else "book.topic_one", n=n))}</span></li>' for tp, n in tops)
    cited = {}
    for (bk, ch, v), rows in lib.creed_cites.items():
        if bk == book:
            for d, _sec in rows:
                cited.setdefault(d["id"], [d, set()])[1].add((ch, v))
    order = sorted(cited.values(), key=lambda dv: (-len(dv[1]), dv[0]["year"] or 0))
    creeds = "".join(f'<li><a href="{creed_url(d)}"><b>{e(d["title"])}</b></a> <span class="lg-quiet">{e(creed_when(d))} · '
                     f'{e(t("book.creed_n" if len(vs) != 1 else "book.creed_one", n=len(vs)))}</span></li>' for d, vs in order)
    name = lib.books[book]["en"]
    out = ""
    if tops:
        out += (f'<section class="lg-block" id="topics"><h2>{e(t("book.topics", book=name))}</h2>'
                f'<ul class="lg-people lg-wide">{tops}</ul></section>')
    if creeds:
        out += (f'<section class="lg-block" id="creeds"><h2>{e(t("book.creeds", book=name))}</h2>'
                f'<p class="lg-quiet">{e(t("book.creeds_note"))}</p><ul class="lg-people lg-wide">{creeds}</ul></section>')
    return out


# What the panel's Greek/Hebrew words and translation notes tabs show is most
# of a chapter's data (Psalm 119: 550 KB of 690 KB), and most readers never
# open them, so it is a file of its own, /panel/<BOOK>.<chapter>.json,
# fetched by web/reader.js when one is opened. The page keeps the counts
# the tabs show.
PANEL_FIELDS = ("source", "gloss", "decisions")


def panel_file(bible):
    """The words and notes of a chapter, and the page's slimmer records."""
    panel = {"words": bible["words"],
             "records": {r["id"]: {k: r[k] for k in PANEL_FIELDS} for r in bible["records"]}}
    records = [{**{k: v for k, v in r.items() if k not in PANEL_FIELDS and k != "status"}, "notes": len(r["decisions"])}
               for r in bible["records"]]
    return json.dumps(panel, ensure_ascii=False, separators=(",", ":")), records


# The commentary's text is most of a chapter page that has any (John 1:
# 815 KB of 860 KB), so it is a file of its own too, /comm/<BOOK>.<chapter>.json,
# preloaded from the page's head so it downloads beside the page while the
# Bible text is shown. The page keeps an index of who comments on which
# verses and how many words: enough for the timeline, the summary, the gold
# line beside the text and the brackets for passages.
INDEX_FIELDS = ("work_id", "author", "short_name", "era", "kind", "died")


def comm_file(commentaries, cited_by):
    """The commentary file's text (None when there is nothing in it), and the page's index."""
    index = [{**{k: w[k] for k in INDEX_FIELDS},
              "entries": [{"start": x["start"], "end": x["end"], "words": x["words"]} for x in w["entries"]]}
             for w in commentaries]
    if not commentaries and not any(cited_by.values()):
        return None, index
    return json.dumps({"commentaries": commentaries, "citedBy": cited_by},
                      ensure_ascii=False, separators=(",", ":")), index


# A chapter whose commentary file is bigger than this also has it in parts of
# PART_VERSES verses (/comm/<BOOK>.<chapter>.<n>.json): each part holds every
# excerpt that touches its verses, with its work's fields. web/reader.js reads
# the part with the verse being opened first, so its commentary shows before
# the whole file (John 3: 239 KB compressed) has arrived.
PART_FROM, PART_VERSES = 60_000, 6


def comm_parts(comm, verses):
    """{n: part text} for a big commentary file, else {}."""
    if not comm or len(comm) < PART_FROM:
        return {}
    data = json.loads(comm)
    parts = {}
    for n in range(0, (max(verses) - 1) // PART_VERSES + 1):
        lo, hi = n * PART_VERSES + 1, (n + 1) * PART_VERSES
        works = [{**{k: v for k, v in w.items() if k != "entries"},
                  "entries": [x for x in w["entries"] if int(x["start"]) <= hi and int(x["end"]) >= lo]}
                 for w in data["commentaries"]]
        works = [w for w in works if w["entries"]]
        parts[n] = json.dumps({"lo": lo, "hi": hi, "commentaries": works}, ensure_ascii=False, separators=(",", ":"))
    return parts


def plain_verses(bible):
    """{verse: its Balanced text at the default wording}, as the reader shows it."""
    verses = {}
    for r in bible["records"]:
        # A verse of two sentences is in two records: keep a space between them.
        for v in dict.fromkeys(p[0] for p in r["pieces"]):
            if v in verses:
                verses[v] += " "
        for p in r["pieces"]:
            verses[p[0]] = verses.get(p[0], "") + p[1]
    # Set as one text, not piece by piece: a quotation mark is often a piece
    # of its own, and only the word after it says which way it faces.
    return {v: " ".join(default_wording(x).split()) for v, x in verses.items()}


def verse_gaps(lib, book, chapter, verses, commentaries):
    """{verse after a gap: a note}, for the verses the Open Word Bible leaves
    out because its Greek text does (John 5:4, 7:53-8:11, Acts 8:37...),
    naming the commentators who comment on them, linked to where they do."""
    have = set(verses)
    runs, run = [], []
    for v in range(1, verses[-1] + 1):
        if v in have:
            if run:
                runs.append((run[0], run[-1], v))
            run = []
        else:
            run.append(v)
    out = {}
    for a, b, after in runs:
        text = t("chapter.gap_one", v=a) if a == b else t("chapter.gap_range", a=a, b=b)
        links = []
        for c in commentaries:
            hit = next((x for x in c["entries"] if x["start"] <= b and x["end"] >= a), None)
            if hit:
                orig = lib.by_id[hit["id"]]
                ob, oc, _v = ref_parts(orig["start"])
                links.append(f'<a href="{work_chapter_url(c["work_id"], ob, oc)}#{e(hit["id"])}">{e(c["short_name"] or c["author"])}</a>')
        ref = f"{chapter}:{a}" + (f"–{b}" if b != a else "")
        more = (f' {e(t("chapter.gap_comm", verses=ref))} ' + " · ".join(links)) if links else ""
        out[str(after)] = f'<p class="lg-gap" id="gap-{a}" data-a="{a}" data-b="{b}"><b>{e(ref)}</b> {e(text)}{more}</p>'
    return out


# The traditions the reader's voices can be filtered by: the kinds of family
# in library/families.json, the early church (shared by all) first.
KINDS = ("shared", "catholic", "orthodox", "protestant")


def tradition_kind(author):
    """Which of KINDS a commentator's tradition belongs to."""
    return _kind_of(author["tradition"])


@functools.lru_cache(maxsize=None)
def _kind_of(tradition):
    fam = differ.families()
    fid = differ.family(tradition, fam)
    return next((f["kind"] for f in fam["families"] if f["id"] == fid), "protestant")


def reading_time(words, per_minute):
    """"4 min", or "6 h" from an hour on (rounded to the half hour under ten)."""
    mins = max(1, round(words / per_minute))
    if mins < 60:
        return t("chapter.time_min", n=mins)
    hours = mins / 60
    return t("chapter.time_h", n=f"{round(hours * 2) / 2:g}" if hours < 10 else round(hours))


def chapter_time(lib, book, chapter, bible):
    """" · text 4 min · commentary about 6 h" after a chapter's eyebrow."""
    text = sum(len(p[1].split()) for r in bible["records"] for p in r.get("pieces") or [])
    comm = sum(len(c["text"].split()) for c in lib.comments_in(book, chapter))
    if not text:
        return ""
    out = t("chapter.time_text", time=reading_time(text, 230))
    if comm:
        out += " · " + t("chapter.time_comm", time=reading_time(comm, 200))
    return f' · <span class="cx-time-read">{e(out)}</span>'


def chapter_hot(lib, book, chapter, n=4):
    """The chapter's most-discussed verses, as quick links to them in the
    reader (in verse order), with how many excerpts are on each."""
    counts = {v: k for (ch, v), k in verse_counts_cached(lib, book).items() if ch == chapter}
    if len(counts) < 3:
        return ""
    top = sorted(sorted(counts, key=lambda v: (-counts[v], v))[:n])
    links = " ".join(f'<a href="#v{v}" title="{e(t("verse.nearby_title", ref=verse_ref(lib, book, chapter, v), n=counts[v]))}">'
                     f'{chapter}:{v} <span>{counts[v]}</span></a>' for v in top)
    return f'<p class="lg-hot"><span class="lg-quiet">{e(t("chapter.hot"))}</span> {links}</p>'


@functools.lru_cache(maxsize=1)
def name_pairs(lib):
    """{(namer, named): [excerpts, oldest first]}: the earlier commentators
    each one names (the excerpts' detected names)."""
    pairs = {}
    for c in sorted(lib.comments, key=order_key):
        for n in c["names"]:
            pairs.setdefault((lib.works[c["work"]]["author"], n["author"]), []).append(c)
    return pairs


def names_line(lib, aid):
    """A commentator page's line: whom they name most, and who names them
    most, each linked to /who-names-whom/."""
    pairs = name_pairs(lib)
    names = sorted(((len(cs), b) for (a, b), cs in pairs.items() if a == aid), reverse=True)[:3]
    named = sorted(((len(cs), a) for (a, b), cs in pairs.items() if b == aid), reverse=True)[:3]
    if not names and not named:
        return ""

    def people(rows):
        return name_list([f'<a href="/commentators/{x}/">{e(short_name(lib.authors[x]))}</a> ({n:,})' for n, x in rows])
    parts = ([f'{e(t("names.line_names"))} {people(names)}'] if names else []) + ([f'{e(t("names.line_named"))} {people(named)}'] if named else [])
    return (f'<p class="lg-names-line">{". ".join(parts)}. <a href="/who-names-whom/#{f"n-{aid}" if names else "most"}">{e(t("names.line_link"))}</a></p>')


def who_names_page(lib):
    """Who names whom: the earlier commentators each one names in their
    excerpts (the names find_refs.py finds, unchecked), and those the Catena
    quotes, matched to their sources. Counted; three excerpts linked a pair."""
    pairs, quoted = name_pairs(lib), {}
    for c in sorted(lib.comments, key=order_key):
        a = lib.works[c["work"]]["author"]
        for q in c["quotes"]:
            if q.get("work") in lib.works:
                quoted.setdefault((a, lib.works[q["work"]]["author"]), []).append(c)
    named = Counter()
    for (_a, b), cs in pairs.items():
        named[b] += len(cs)
    top = max(named.values()) if named else 1

    def who(aid):
        x = lib.authors[aid]
        return f'<a href="/commentators/{aid}/">{e(x["name"])}</a>'

    def examples(cs):
        cs = list({c["id"]: c for c in cs}.values())[:3]
        return " ".join(f'<a href="{excerpt_href(lib, c)}">{e(scripture.label(c["start"], c["end"]))}</a>' for c in cs)
    most = "".join(f'<li><span>{who(b)}</span><span class="lg-hbar"><span style="width:{100 * n / top:.1f}%"></span></span>'
                   f'<span class="lg-quiet">{n:,}</span></li>' for b, n in named.most_common())
    blocks = ""
    for a in lib.ordered_authors():
        mine = sorted(((b, cs) for (x, b), cs in pairs.items() if x == a["id"]), key=lambda r: -len(r[1]))
        if not mine:
            continue
        rows = "".join(f'<li><b>{who(b)}</b> <span class="lg-quiet">{e(t("names.times", n=len(cs)) if len(cs) != 1 else t("names.once"))}</span>'
                       f'<span class="lg-names-eg">{e(t("names.for_example"))} {examples(cs)}</span></li>' for b, cs in mine)
        blocks += (f'<section class="lg-names-one" id="n-{a["id"]}"><h3>{who(a["id"])} <span class="lg-quiet">{e(a["dates"])}</span></h3>'
                   f'<p class="lg-quiet">{e(t("names.names_n", n=len(mine)) if len(mine) != 1 else t("names.names_one"))}</p><ul>{rows}</ul></section>')
    catena = "".join(f'<li><b>{who(b)}</b> <span class="lg-quiet">{e(t("names.times", n=len(cs)))}</span>'
                     f'<span class="lg-names-eg">{e(t("names.for_example"))} {examples(cs)}</span></li>'
                     for (_a, b), cs in sorted(quoted.items(), key=lambda r: -len(r[1])))
    body = f"""
<article class="lg-whonames">
<header class="page-head"><p class="eyebrow"><a href="/commentators/">{e(t("commentators.title"))}</a></p>
<h1>{e(t("names.heading"))}</h1><p class="dek">{e(t("names.dek"))}</p></header>
{build_extra.name_arcs(lib, pairs)}
<section class="lg-block" id="most"><h2>{e(t("names.most"))}</h2><ul class="lg-pbars lg-bars-gold">{most}</ul></section>
<section class="lg-block" id="each"><h2>{e(t("names.each"))}</h2><div class="lg-names-grid">{blocks}</div></section>
{f'<section class="lg-block" id="catena"><h2>{e(t("names.catena"))}</h2><p class="lg-quiet">{e(t("names.catena_note"))}</p><ul class="lg-names-cat">{catena}</ul></section>' if catena else ""}
<section class="lg-block"><h2>{e(t("names.how_title"))}</h2><p>{e(t("names.how"))}</p></section>
</article>"""
    return page(lib, t("names.heading"), body, "/who-names-whom/", current="/commentators/", description=t("names.dek"),
                ld=(breadcrumbs((t("commentators.title"), "/commentators/"), (t("names.heading"), "/who-names-whom/")),))


@functools.lru_cache(maxsize=1)
def side_chapters(lib):
    """The chapters with two or more commentaries: those with a side-by-side page."""
    return [(b, ch) for b, ch in lib.chapters if len({c["work"] for c in lib.comments_in(b, ch)}) > 1]


def side_turns(lib, book, chapter):
    """The chapters before and after with a side-by-side page; web/logia.js
    carries the chosen pair along (?a=&b=)."""
    have = side_chapters(lib)
    i = have.index((book, chapter)) if (book, chapter) in have else -1
    if i < 0:
        return ""
    prev = (f'<a rel="prev" data-side-turn href="{chapter_url(*have[i - 1])}side-by-side/">&larr; {e(cname(lib, have[i - 1][0]))} {have[i - 1][1]}</a>'
            if i else "<span></span>")
    nxt = (f'<a rel="next" data-side-turn href="{chapter_url(*have[i + 1])}side-by-side/">{e(cname(lib, have[i + 1][0]))} {have[i + 1][1]} &rarr;</a>'
           if i + 1 < len(have) else "<span></span>")
    return f'<nav class="lg-turns" aria-label="{e(t("side.turns"))}">{prev}{nxt}</nav>'


def side_form(book, chapter, commentaries):
    """On a chapter page: any two of its commentators, chosen here, opened
    side by side across the chapter (its side-by-side page, ?a=&b=)."""
    def options(chosen):
        return "".join(f'<option value="{c["work_id"]}"{" selected" if i == chosen else ""}>{e(c["short_name"] or c["author"])}</option>'
                       for i, c in enumerate(commentaries))
    return (f'<form class="lg-side-form" action="{chapter_url(book, chapter)}side-by-side/" method="get">'
            f'<span class="lg-side-form-t">{e(t("side.link"))}</span>'
            f'<label><span class="sr-only">{e(t("side.left"))}</span><select name="a">{options(0)}</select></label>'
            f'<label><span class="sr-only">{e(t("side.right"))}</span><select name="b">{options(len(commentaries) - 1)}</select></label>'
            f'<button type="submit" class="button ghost">{e(t("side.open"))}</button></form>')


def book_side_page(lib, book):
    """/<book>/side-by-side/: two commentators across a whole book, chapter by
    chapter: the verses only one comments on, the verses both do, and a link
    to read the two side by side in each chapter. Each work's verses are on
    the page as one string a chapter (1 a verse it comments on), so choosing
    two needs nothing fetched (web/logia.js)."""
    name = lib.books[book]["en"]
    mine = lib.comments_in_book(book)
    works = lib.ordered_works({c["work"] for c in mine})
    chapters = [ch for b, ch in lib.chapters if b == book and any(ref_parts(c["start"])[1] == ch for c in mine)]
    covered = {w: set() for w in works}
    for c in mine:
        _b, sc, sv = ref_parts(c["start"])
        _b, ec, ev = ref_parts(c["end"])
        for ch in range(sc, ec + 1):
            for v in lib.verses(book, ch):
                if (ch, v) >= (sc, sv) and (ch, v) <= (ec, ev):
                    covered[c["work"]].add((ch, v))
    data = {"chapters": chapters, "side": {ch: chapter_url(book, ch) + "side-by-side/" for ch in chapters},
            "works": {w: {ch: "".join("1" if (ch, v) in covered[w] else "0" for v in lib.verses(book, ch)) for ch in chapters} for w in works},
            "ui": {k: t("side." + k) for k in ("book_only", "book_both", "book_none_here", "book_sum", "open")},
            "names": {w: short_name(lib.author_of(w)) for w in works}}

    # The two that comment on most of the book are chosen first.
    widest = sorted(works, key=lambda w: -len(covered[w]))[:2]

    def options(chosen):
        return "".join(f'<option value="{w}"{" selected" if w == chosen else ""}>{e(lib.author_of(w)["name"])}: {e(lib.works[w]["title"])}</option>'
                       for w in works)
    head = (f'<tr><th scope="col">{e(t("side.col_chapter"))}</th><th scope="col" class="lg-sbk-a"></th><th scope="col">{e(t("side.key_both"))}</th>'
            f'<th scope="col" class="lg-sbk-b"></th><th scope="col"><span class="sr-only">{e(t("side.open"))}</span></th></tr>')
    body = f"""
<article class="lg-sbk">
<header class="page-head"><p class="eyebrow"><a href="/{book.lower()}/">{e(name)}</a></p>
<h1>{e(t("side.book_heading", book=name))}</h1><p class="dek">{e(t("side.book_dek"))}</p></header>
<div class="lg-sbk-picks"><label><span class="label">{e(t("side.left"))}</span><select id="sbk-a">{options(widest[0])}</select></label>
<label><span class="label">{e(t("side.right"))}</span><select id="sbk-b">{options(widest[-1])}</select></label></div>
<p class="lg-sbk-sum" aria-live="polite"></p>
<div class="lg-table-wrap" tabindex="0"><table class="lg-sbk-table"><thead>{head}</thead><tbody></tbody></table></div>
<noscript><p>{e(t("side.noscript"))}</p></noscript>
<script type="application/json" id="sbk-data">{json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")}</script>
</article>"""
    return page(lib, t("side.book_heading", book=name), body, f"/{book.lower()}/side-by-side/", current="/read/",
                description=t("side.book_description", book=name),
                ld=(breadcrumbs((t("read.title"), "/read/"), (name, f"/{book.lower()}/"),
                                (t("side.book_heading", book=name), f"/{book.lower()}/side-by-side/")),))


def side_by_side_page(lib, book, chapter, comm):
    """Two commentators across a whole chapter, verse by verse in two columns
    (web/logia.js draws them from the chapter's /comm/ file, the reader's own).
    Without script, each commentary's own page for the chapter."""
    name = lib.books[book]["en"]
    works = [{k: c[k] for k in ("work_id", "author", "short_name", "author_dates", "title")} for c in json.loads(comm)["commentaries"]]
    verses = lib.plain(book, chapter)
    data = {"comm": digest_url(f"/comm/{book}.{chapter}.json", comm), "verses": verses,
            "ref": f"{one(name)} {chapter}", "reader": chapter_url(book, chapter),
            "ui": {k: t("side." + k) for k in ("verse", "verses", "none", "both_none", "gap_verse", "strip_label", "strip_left", "strip_right", "show_label",
                                                 "strip_both", "strip_none", "key_only", "key_both")}}

    def options(chosen):
        return "".join(f'<option value="{w["work_id"]}"{" selected" if i == chosen else ""}>{e(w["author"])}: {e(w["title"])}</option>'
                       for i, w in enumerate(works))
    plain = " · ".join(f'<a href="{work_chapter_url(w["work_id"], book, chapter)}">{e(w["short_name"] or w["author"])}</a>'
                       for w in works if (w["work_id"], book, chapter) in lib.work_chapter_pages)
    body = f"""
<article class="lg-side">
<header class="page-head">{trail((name, f"/{book.lower()}/"), (t("chapter.eyebrow", chapter=chapter), chapter_url(book, chapter)))}
<h1>{e(t("side.heading", ref=f"{one(name)} {chapter}"))}</h1><p class="dek">{e(t("side.dek"))}</p>
{f'<p><a href="/{book.lower()}/side-by-side/">{e(t("side.book_link", book=name))}</a></p>' if len(works) > 1 else ""}</header>
<div class="lg-side-picks"><label><span class="label">{e(t("side.left"))}</span><select id="side-a">{options(0)}</select></label>
<label><span class="label">{e(t("side.right"))}</span><select id="side-b">{options(1)}</select></label></div>
<div class="lg-side-rows" aria-live="polite"><p class="lg-quiet">{e(t("side.loading"))}</p></div>
<noscript><p>{e(t("side.noscript"))} {plain}</p></noscript>
{side_turns(lib, book, chapter)}
<script type="application/json" id="side-data">{json.dumps(data, ensure_ascii=False).replace("</", "<\\/")}</script>
</article>"""
    return page(lib, t("side.heading", ref=f"{one(name)} {chapter}"), body, chapter_url(book, chapter) + "side-by-side/",
                current="/read/", noindex=True, description=t("side.dek"), styles=("logia-side.css",))


def short_title(w):
    """A work's title short enough for one line under a voice's name: the
    part before its first colon when the whole is long and that part is a
    title of its own ("Catena Aurea, Matthew", not "Catena Aurea:
    Commentary on the Four Gospels, Collected out of the Works of the
    Fathers. Vol. I: St. Matthew"), with the book a volume is on. Its page
    keeps the whole title."""
    title = w["title"]
    head = title.split(":")[0].strip()
    if len(title) <= 48 or head == title or len(head) > 48 or len(head.split()) < 2 or "," in head:
        return title
    vol = re.search(r"Vol\. [IVX]+\W+(?:Part [IVX0-9]+\W+)?(?:St\. )?([A-Z][a-z]+)", title)
    return f"{head}, {vol[1]}" if vol else head


def work_label(w):
    """A work's title as people search for it, for page titles: the part
    before the colon, without its volume or "by" line ("Commentary on the
    Whole Bible", not "Commentary on the Whole Bible, Volume VI (Acts to
    Revelation): Romans, by John Evans"). Its page keeps the whole title."""
    if w["id"] in NAMES["works"]:
        return NAMES["works"][w["id"]]
    title = re.sub(r",? by [A-Z][\w. ]+$", "", w["title"])
    head = re.sub(r",? (?:Volume|Vol\.) [IVX0-9]+.*$", "", title.split(":")[0])
    return head.rstrip(". ").strip()


def work_book_names(lib, comments):
    """The names of the books of the Bible a work's excerpts are on, in Bible order."""
    canon = list(lib.books)
    return [lib.books[b]["en"] for b in sorted({ref_parts(c["start"])[0] for c in comments}, key=canon.index)]


def work_head_title(lib, wid, comments):
    """A work page's <title>: who, on which books, then the work
    ("John Evans on Romans: Commentary on the Whole Bible"), the words
    people search with; a long title loses all after the label's first comma."""
    a, w = lib.author_of(wid), lib.works[wid]
    label, books = work_label(w), name_list(work_book_names(lib, comments))
    title = t("work.head_title", name=a["name"], books=books, title=label)
    if len(title) > 70 + len(" · Logia") and ", " in label:
        title = t("work.head_title", name=a["name"], books=books, title=label.split(", ")[0])
    return title


def first_voice_html(c, peek, loading):
    """The panel's first voice while the commentary loads: who, and the
    opening words of what they say (the same markup web/reader.js draws)."""
    return (f'<section class="cx-card cx-first"><div class="cx-who"><span class="cx-disc lg-era-{ERAS.index(c["era"])}" aria-hidden="true">'
            f'{e((c["short_name"] or c["author"])[:2])}</span><b>{e(c["author"])}</b></div><p class="cx-peek">{e(peek)}…</p></section>'
            f'<p class="cx-empty" role="status">{e(loading)}</p>')


def chapter_page(lib, book, chapter, all_chapters):
    """The reader page, and the texts of its panel and commentary files."""
    bible = lib.bible(book, chapter)
    name = lib.books[book]["en"]
    last = bible["verses"][-1]
    by_work = lib.in_chapter(book, chapter, last)
    commentaries = []
    for wid in lib.ordered_works(by_work):
        w, a = lib.works[wid], lib.author_of(wid)
        commentaries.append({
            "work_id": wid, "author": a["name"], "short_name": short_name(a), "author_dates": a["dates"],
            "tradition": a["tradition"], "era": a["era"], "kind": tradition_kind(a), "died": a["died"], "title": w["title"], "short": short_title(w),
            "edition_short": short_edition(w["edition"]), "author_url": f'/commentators/{a["id"]}/',
            "divisions": w["divisions"],
            "work_url": f"/works/{wid}/", "entries": sorted(by_work[wid], key=lambda x: (x["start"], x["end"])),
            **({"original": orig} if (orig := lib.original_in(wid, book, chapter)) else {})})
    ui = dict(CATALOG["reader"])
    ui["original"] = CATALOG["original"]
    ui["ai_draft"], ui["ai_draft_title"] = t("ai.mark_draft"), t("ai.mark_draft_title")
    ui["eras"] = CATALOG["eras"]
    ui["kinds"] = CATALOG["kinds"]
    ui["fathers"] = CATALOG["catena"]["names"]
    ui["levels"] = CATALOG["level"]
    hebrew = bible["source"] == "hbo"
    if hebrew:
        # Old Testament chapters read from the Hebrew: a string with an _hbo
        # variant uses it there ("Tap a Hebrew word...").
        ui.update({k[:-4]: v for k, v in CATALOG["reader"].items() if k.endswith("_hbo")})
    panel, records = panel_file(bible)
    comm, index = comm_file(commentaries, lib.cited_by(book, chapter, bible["verses"]))
    comm_url = digest_url(f"/comm/{book}.{chapter}.json", comm) if comm else None
    parts = comm_parts(comm, bible["verses"])
    for n, text in parts.items():
        write(f"/comm/{book}.{chapter}.{n}.json", text)
    text_data = {k: v for k, v in bible.items() if k not in ("records", "words")}
    data = {**text_data, "records": records, "wordCounts": {v: len(ws) for v, ws in bible["words"].items()},
            "panel": digest_url(f"/panel/{book}.{chapter}.json", panel),
            "creeds": {str(v): [[d["title"] + (f' · {sec["label"]}' if sec["label"] else ""), creed_url(d, sec), creed_when(d)]
                              for d, sec in lib.creed_cites.get((book, chapter, v), [])]
                       for v in bible["verses"] if lib.creed_cites.get((book, chapter, v))},
            "comm": comm_url, "commParts": ({"size": PART_VERSES, "url": comm_url.replace(".json?", ".{n}.json?")} if parts else None),
            "sideBySide": chapter_url(book, chapter) + "side-by-side/", "bookName": name, "refName": one(name), "commentaries": index, "ui": ui, "eras": ERAS, "kinds": KINDS, "issues": GITHUB_URL + "/issues/new",
            "wording": {name: list(values) for name, _d, values in DISPLAY_PREFS if name in WORDING},
            "wholeTexts": {str(v): lib.whole_on(f"{book}.{chapter}.{v}") for v in bible["verses"]},
            "related": lib.related(book, chapter, bible),
            "parallels": {str(v): lib.parallels_on(book, chapter, v) for v in bible["verses"] if lib.parallels.get((book, chapter, v))},
            "books": {k: v["en"] for k, v in lib.books.items()}}
    gaps = verse_gaps(lib, book, chapter, bible["verses"], commentaries)
    data["gaps"] = gaps
    # The first voice on the first verse anyone comments on, in the page
    # itself: the panel shows it while the commentary file downloads, in
    # place of "Loading…" (web/reader.js, firstVoice).
    first = next(((v, c, x) for v in bible["verses"] for c in commentaries for x in c["entries"]
                  if x["start"] <= v <= x["end"]), None)
    first_html = ""
    if first:
        v0, c0, x0 = first
        peek = " ".join(re.split(r"\n\s*\n", x0["excerpt"].strip())[0].split()[:48])
        data["first"] = {"v": v0, "work_id": c0["work_id"], "peek": peek}
        first_html = first_voice_html(c0, peek, ui["loading"])
    heading = lib.chapter_title(book, chapter) or f"{one(name)} {chapter}"
    # The text as plain Balanced verses, for search engines and readers
    # without JavaScript; web/reader.js replaces it.
    verses = plain_verses(bible)
    plain = " ".join(gaps.get(str(v), "") + f'<span class="cx-verse"><span class="cx-vn">{v}</span>{e(verses[v])}</span>'
                     for v in sorted(verses))
    i = all_chapters.index((book, chapter))
    turns = []
    if i > 0:
        pb, pc = all_chapters[i - 1]
        turns.append(f'<a rel="prev" href="{chapter_url(pb, pc)}"><span class="cx-turn-k">&larr; {e(t("chapter.turn_prev"))}</span>'
                     f'<b>{e(cname(lib, pb))} {pc}</b><span class="cx-turn-t">{e(lib.chapter_title(pb, pc))}</span></a>')
    else:
        turns.append("<span></span>")
    if i + 1 < len(all_chapters):
        nb, nc = all_chapters[i + 1]
        turns.append(f'<a rel="next" href="{chapter_url(nb, nc)}"><span class="cx-turn-k">{e(t("chapter.turn_next"))} &rarr;</span>'
                     f'<b>{e(cname(lib, nb))} {nc}</b><span class="cx-turn-t">{e(lib.chapter_title(nb, nc))}</span></a>')
    levels = "".join(
        f'<button type="button" id="lv-{lv}" data-level="{lv}" aria-pressed="{"true" if lv == "B" else "false"}">'
        f'{e(t("level." + lv))}</button>' for lv in ("L", "B", "R"))
    works_credit = "; ".join(
        f'{e(c["author"])}, <a href="{e(lib.works[c["work_id"]]["full_text_url"])}" rel="noopener"><i>{e(c["title"])}</i></a>'
        for c in commentaries)
    credits = f'<p class="cx-credits">{t("chapter.credits", works=works_credit)}</p>' if commentaries else ""
    # Each commentary's own page for this chapter: its excerpts as text in the
    # page, read straight through, for readers and search engines alike.
    in_order = [(c, work_chapter_url(c["work_id"], book, chapter)) for c in commentaries
                if (c["work_id"], book, chapter) in lib.work_chapter_pages]
    in_order = (f'<nav class="lg-in-order" aria-label="{e(t("chapter.in_order", chapter=f"{one(name)} {chapter}"))}">'
                f'<p>{e(t("chapter.in_order", chapter=f"{one(name)} {chapter}"))} '
                + " · ".join(f'<a href="{href}">{e(c["short_name"] or c["author"])}</a>' for c, href in in_order)
                + "</p>" + (side_form(book, chapter, commentaries) if len(commentaries) > 1 else "")
                + "</nav>") if in_order else ""
    owb_link = f'<a href="{OWB_SITE}{chapter_url(book, chapter)}" rel="noopener">Open Word Bible</a>'
    first_ref = f"{one(name)} {chapter}:{bible['verses'][0]}"
    # Short tab names, so all four fit the panel; the full name is the tooltip.
    def tab_name(k, short=""):
        return t("chapter.tab_" + k + short + ("_hbo" if hebrew and k == "words" else ""))
    tabs = "".join(
        f'<button role="tab" id="tab-{k}" data-tab="{k}" aria-selected="{"true" if k == "comm" else "false"}" title="{e(tab_name(k))}">'
        f'{e(tab_name(k, "_short"))}<span class="cx-n" id="n-{k}"></span></button>'
        for k in ("comm", "words", "notes", "xref"))
    picks = "".join(
        f'<li><a href="{chapter_url(book, n)}"{" aria-current=page" if n == chapter else ""}><b>{n}</b>'
        f'<span>{e(lib.chapter_title(book, n))}</span></a></li>'
        for b, n in all_chapters if b == book)
    bar_prev = (f'<a rel="prev" href="{chapter_url(*all_chapters[i - 1])}" aria-label="{e(t("chapter.previous"))}">&lsaquo; '
                f'<span>{e(cname(lib, all_chapters[i - 1][0]))} {all_chapters[i - 1][1]}</span></a>' if i > 0 else "<span></span>")
    bar_next = (f'<a rel="next" href="{chapter_url(*all_chapters[i + 1])}" aria-label="{e(t("chapter.next"))}">'
                f'<span>{e(cname(lib, all_chapters[i + 1][0]))} {all_chapters[i + 1][1]}</span> &rsaquo;</a>'
                if i + 1 < len(all_chapters) else "<span></span>")
    body = f"""
<div class="cx-bar" id="cx-bar" hidden><div class="wrap cx-bar-in">{bar_prev}
<details class="cx-pick"><summary><b>{e(one(name))} {chapter}</b> <span>{e(heading)}</span>{icon("chevron", 15, "icon lg-caret")}</summary>
<ol class="cx-pick-list">{picks}</ol></details>{bar_next}</div><span class="cx-progress" id="cx-progress"></span></div>
<div class="cx-layout">
<article class="cx-passage">
<p class="cx-eyebrow"><a href="/{book.lower()}/">{e(name)}</a> · {e(t("chapter.eyebrow", chapter=chapter))}{chapter_time(lib, book, chapter, bible)}</p>
<h1>{chapter_h1(f"{one(name)} {chapter}", heading)}</h1>
<p class="cx-sub" data-tip="reader" data-tip-open="{e(t("beauty.tip_open"))}">{e(t("chapter.pick" + ("" if commentaries else "_none") + ("_hbo" if hebrew else "")))}
<button type="button" class="cx-tip-x" data-tip-close aria-label="{e(t("chapter.tip_close"))}" hidden>×</button></p>
<div class="cx-tools">{chapter_hot(lib, book, chapter)}
<button type="button" class="cx-focus-btn" id="focus" aria-pressed="false" title="{e(t("chapter.focus_title"))}" hidden>{e(t("chapter.focus"))}</button>
<div class="cx-levels" role="group" aria-label="{e(t("chapter.level_label"))}">{levels}</div></div>
{f'<details class="cx-who-grid" id="who-grid"><summary>{e(t("chapter.who_grid", n=len(commentaries)))}</summary><div class="cx-wg" id="who-grid-body"></div></details>' if len(commentaries) > 1 else ""}
<div class="cx-text" id="text">{plain}</div>
<p class="cx-hint">{t("chapter.owb_hint", link=owb_link)}</p>
{in_order}
{opening_html(lib, book, chapter)}
<div class="lg-plan-end" id="plan-end" data-book="{e(name)}" data-prefix="/{book.lower()}/" data-chapters="{lib.books[book]["chapters"]}" hidden></div>
<nav class="cx-turns" aria-label="{e(t("chapter.previous"))} / {e(t("chapter.next"))}">{"".join(turns)}</nav>
</article>
<p class="sr-only" id="announce" aria-live="polite" aria-atomic="true"></p>
<aside class="cx-panel" id="panel" tabindex="-1" aria-label="{e(t("chapter.panel_label"))}">
<button type="button" class="cx-grab" id="grab" aria-label="{e(t("chapter.toggle_panel"))}"></button>
<div class="cx-ph">
<div class="cx-ph-ref"><h2 class="cx-ref" id="ref">{e(first_ref)}</h2>
<div class="cx-nav"><button type="button" class="cx-listen" id="listen" aria-pressed="false" title="{e(t("reader.listen_title"))}" hidden><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/></svg><span>{e(t("reader.listen"))}</span></button><button type="button" id="prev" aria-label="{e(t("chapter.prev_verse"))}">&#8249;</button><span class="cx-pos" id="vpos"></span>
<button type="button" id="next" aria-label="{e(t("chapter.next_verse"))}">&#8250;</button></div></div>
<div class="cx-ph-text" id="ph-text"></div>
<div class="cx-summary" id="summary" aria-live="polite"></div><span class="cx-faces" id="faces" aria-hidden="true"></span>
<a class="cx-vpage" id="vpage" hidden></a>
<div class="cx-rail" id="rail" role="group" aria-label="{e(t("chapter.rail_label"))}"></div>
<div class="cx-tabs" role="tablist">{tabs}</div>
</div>
<div class="cx-pb" id="pb">{first_html}</div>
</aside>
</div>
<dialog class="cx-compare" id="compare" aria-labelledby="compare-ref">
<div class="cx-compare-head"><h2 id="compare-ref"></h2>
<button type="button" class="cx-compare-close" data-close aria-label="{e(t("reader.close"))}">{icon("close", 20)}</button></div>
<p class="cx-compare-text" id="compare-text"></p>
<div class="cx-picks" id="compare-picks"></div>
<div class="cx-cols" id="compare-cols"></div>
</dialog>
{credits}
{chapter_verse_nav(lib, book, chapter, lib.verse_pages(book, chapter))}{chapter_passages(lib, book, chapter)}
<script type="application/json" id="chapter-data">{json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")}</script>"""
    n = len(commentaries)
    # Who comments, and the verses they say most on: the words a search for
    # one of those verses or commentators would match.
    counts = {v: k for (ch, v), k in verse_counts_cached(lib, book).items() if ch == chapter}
    hot = sorted(sorted(counts, key=lambda v: (-counts[v], v))[:4])
    who = name_list([c["short_name"] or c["author"] for c in commentaries][:4] + ([t("chapter.more_names", n=n - 4)] if n > 4 else [])) if n else ""
    description = ((t("chapter.description", book=name, chapter=chapter, names=who, hot=name_list([f"{chapter}:{v}" for v in hot]))
                    if len(hot) >= 2 else t("chapter.description_plain", book=name, chapter=chapter, names=who)) if n
                   else t("chapter.description_none", book=name, chapter=chapter))
    crumbs = breadcrumbs((t("read.title"), "/read/"), (name, f"/{book.lower()}/"), (f"{one(name)} {chapter}", chapter_url(book, chapter)))
    names = [c["short_name"] or c["author"] for c in commentaries]
    names = ", ".join(names[:3]) if len(names) <= 3 else t("chapter.head_more", names=", ".join(names[:3]), n=len(names) - 3)
    head_title = None
    if commentaries:
        # A psalm is looked up whole ("Psalm 23 meaning"); elsewhere, where two
        # or more of the voices are Fathers, the title says "church fathers".
        fathers = len(fathers_in(lib, {c["work"] for c in lib.by_chapter.get((book, chapter), [])}))
        last = commentaries[-1]["short_name"] or commentaries[-1]["author"]
        head_title = (t("chapter.head_title_psalm", book=name, chapter=chapter, names=names) if book == "PSA"
                      else t("chapter.head_title_fathers", book=name, chapter=chapter, last=last, n=n) if fathers > 1
                      else t("chapter.head_title", book=name, chapter=chapter, names=names))
    # The chapter as a collection of its verse pages (those where an excerpt
    # begins, the ones search engines are given), and what it is about.
    starts = sorted({ref_parts(c["start"])[2] for c in lib.by_chapter.get((book, chapter), [])
                     if ref_parts(c["start"])[:2] == (book, chapter)})
    ld = (crumbs,)
    if starts:
        here = f"{one(name)} {chapter}"
        collection = collection_ld(here, chapter_url(book, chapter),
                                   [(verse_ref(lib, book, chapter, v), verse_url(book, chapter, v)) for v in starts])
        collection["about"] = {"@type": "CreativeWork", "name": here, "isPartOf": {"@type": "Book", "name": name}}
        ld = (collection, crumbs)
    # A chapter with no commentary is only the Bible text, which
    # openwordbible.org publishes: it stays readable, out of search (indexed()).
    return page(lib, f"{one(name)} {chapter}", body, chapter_url(book, chapter), current="/read/", ld=ld, head_title=head_title,
                description=description, noindex=not indexed(lib, chapter_url(book, chapter)), scripts=("sheets.js", "reader.js"), preload=(comm_url,) if comm_url and not parts else (),
                skip_to=("#panel", t("site.skip_commentary"))), panel, comm


# --- Verse pages --------------------------------------------------------------
#
# /<book>/<chapter>/<verse>/: one verse and everything Logia holds on it,
# written into the page so it reads without JavaScript and search engines
# and answer engines can read it whole. An excerpt on a range of verses is
# printed in full on the page of the verse it begins at; the other verses of
# the range show its first words and link there, so each excerpt's text has
# one page.

def verse_url(book, chapter, verse):
    return f"/{book.lower()}/{chapter}/{verse}/"


def name_list(names):
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + t("verse.and") + names[-1]


def verse_href(lib, ref):
    """Where a verse reference leads from a verse page: its own page when it
    has one, else its verse in the chapter reader (or the Open Word Bible)."""
    b, ch, v = scripture.parse(ref)
    if (b, ch, v) in lib.voices_on:
        return verse_url(b, ch, v)
    return lib.verse_link(ref)


def verse_html(lib, text, cites, speakers=(), lead=False):
    """An excerpt's paragraphs, with the Scripture it cites linked. In a Catena
    excerpt, each Father's name that opens a quotation (speakers, from
    catena_speakers) is set in small capitals, with the full name on hover and
    a link where Logia has that Father's page; the place quoted after it is
    set quieter. The words are the edition's, unchanged."""
    marks = [dict(x, kind="who") for x in speakers]
    marks += [dict(c, kind="cite") for c in cites
              if not any(x["at"] <= c["at"] < x["at"] + x["len"] for x in speakers)]
    h, pos = [], 0
    for c in sorted(marks, key=lambda c: c["at"]):
        if c["at"] < pos:
            continue
        h.append(e(text[pos:c["at"]]))
        if c["kind"] == "who":
            span = text[c["at"]:c["at"] + c["len"]]
            m = re.match(r"[A-Z][A-Za-z\-]+\.?(?: [A-Z][A-Za-z]+\.?)?", span)
            cut = m.end() if m and (m[0] in CATENA_NAMES or m[0] in CATENA_LABELS) else len(span)
            name = CATALOG["catena"]["names"].get(c["who"], "")
            who = e(span[:cut])
            tag = (f'<a class="lg-speaker" href="/commentators/{c["who"]}/" title="{e(name)}">{who}</a>' if c["who"] in lib.authors
                   else f'<span class="lg-speaker" title="{e(name)}">{who}</span>')
            h.append(tag + (f'<span class="lg-speaker-where">{e(span[cut:])}</span>' if span[cut:] else ""))
            pos = c["at"] + c["len"]
            continue
        href = verse_href(lib, c["start"])
        words = e(text[c["at"]:c["at"] + len(c["text"])])
        label = e(scripture.label(c["start"], c["end"]))
        h.append(f'<a class="lg-cite" href="{e(href)}" title="{label}">{words}</a>' if href
                 else f'<span class="lg-cite" title="{label}">{words}</span>')
        pos = c["at"] + len(c["text"])
    h.append(e(text[pos:]))
    paras = [p.strip() for p in re.split(r"\n\s*\n", "".join(h)) if p.strip()]
    return lang_spans("".join(dressed_p(p, lead=lead and i == 0) for i, p in enumerate(paras)))


# Book touches on a paragraph, its words untouched (design review, round
# seven): the edition's own section number ("2. ") set apart as a number, an
# opening quotation mark hung outside the line, the first words of a voice in
# small capitals, and a drop cap where a whole text begins.
PARA_NUM = re.compile(r"(\d{1,3})\.\s+")
LEAD_WORDS = re.compile(r"((?:[^\s<&]+\s+){2,3}[^\s<&]+)(?=\s)")


def dress_para(html_text, lead=False, drop=False):
    """(html, classes) for one paragraph's HTML. Nothing is added or taken
    away: the number keeps its full stop, the letters stay in order."""
    cls, head = [], ""
    m = PARA_NUM.match(html_text)
    if m:
        head = f'<span class="lg-pn">{m[1]}.</span> '
        html_text = html_text[m.end():]
        cls.append("lg-numbered")
    elif html_text.startswith(("“", "‘", "&quot;")):
        cls.append("lg-hang")
    if drop and html_text[:1].isalpha():
        html_text = f'<span class="lg-dc">{html_text[0]}</span>' + html_text[1:]
        cls.append("lg-dropped")
    elif lead:
        w = LEAD_WORDS.match(html_text)
        if w and len(w[1]) < 40:
            html_text = f'<span class="lg-lead">{w[1]}</span>' + html_text[w.end():]
    return head + html_text, cls


def dressed_p(html_text, lead=False, drop=False, attrs=""):
    """A <p> with dress_para's touches."""
    h, cls = dress_para(html_text, lead, drop)
    return f'<p{attrs}' + (f' class="{" ".join(cls)}"' if cls else "") + f">{h}</p>"


# Greek and Hebrew inside an excerpt, as the source prints them: each run of
# words in their own letters marked with its language, so a screen reader
# and the fonts treat them as such. The words themselves are not touched.
GREEK_RUN = re.compile("[\u0370-\u03ff\u1f00-\u1fff](?:[\u0370-\u03ff\u1f00-\u1fff\u0300-\u036f\u00b7\u0387',.;: ]*[\u0370-\u03ff\u1f00-\u1fff])?")
HEBREW_RUN = re.compile("[\u0590-\u05ff\ufb1d-\ufb4f](?:[\u0590-\u05ff\ufb1d-\ufb4f ,.]*[\u0590-\u05ff\ufb1d-\ufb4f])?")


def lang_spans(html_text):
    """html_text with its Greek and Hebrew runs in <span lang>; tags left as they are."""
    if not GREEK_OR_HEBREW.search(html_text):
        return html_text
    parts = re.split(r"(<[^>]+>)", html_text)
    for i in range(0, len(parts), 2):
        x = GREEK_RUN.sub(lambda m: f'<span lang="grc">{m[0]}</span>', parts[i])
        parts[i] = HEBREW_RUN.sub(lambda m: f'<span lang="hbo" dir="rtl">{m[0]}</span>', x)
    return "".join(parts)


def verse_ref(lib, book, chapter, v, ev=None):
    return f'{cname(lib, book)} {chapter}:{v}' + (f"–{ev}" if ev and ev != v else "")


def verse_voices(lib, book, chapter, verse):
    """[(work, [excerpts on the verse])], in the reader's order of works."""
    by_work = {}
    for c in lib.comments_in(book, chapter):
        _, _, sv = ref_parts(c["start"])
        _, _, ev = ref_parts(c["end"])
        if sv <= verse <= ev:
            by_work.setdefault(c["work"], []).append(c)
    return [(w, sorted(by_work[w], key=order_key)) for w in lib.ordered_works(by_work)]


FOLD_WORDS = 160  # excerpts longer than this fold on verse pages


def scan_page_url(ident, leaf):
    """The archive.org scan opened at a leaf (counted from 0)."""
    return f"https://archive.org/details/{ident}/page/n{leaf}/mode/1up"


def scan_link(scan):
    label = t("verse.printed_page", page=scan["page"]) if scan["page"] else t("verse.printed_leaf")
    return f'<a href="{e(scan["url"])}" rel="noopener" title="{e(t("verse.printed_title"))}">{e(label)} ↗</a>'


def excerpt_actions(lib, c, path, extra=(), lean=False, page_src=""):
    """Copy with citation, then More: Share, Report a mistake and any extra
    links (Read in the reader), under an excerpt printed whole on a page (path,
    with the excerpt's id as its anchor). web/study.js adds Note beside Copy
    and Share as image to the menu. Copy and Share need web/logia.js, so they
    start hidden; the report is a link to a new GitHub issue and always works.
    Five actions under every excerpt read as noise on a page of twenty; two
    and a menu do not.

    lean: a work's chapter page, where every excerpt shares a work and a page,
    prints only what is the excerpt's own (its reference, its report link and
    a source that differs from the page's); web/logia.js fills in the rest
    from the page's one xact_template(). Psalm 119 has 300 excerpts, and the
    full block under each was most of a 1.6 MB page."""
    w, a = lib.works[c["work"]], lib.author_of(c["work"])
    ref = scripture.label(c["start"], c["end"])
    report = f"{GITHUB_URL}/issues/new?title={quote(t('reader.report_title', name=a['name'], ref=ref), safe='')}"
    if lean:
        src = c.get("source_url", "")
        return (f'<div class="lg-xact" data-ref="{e(ref)}"' + (f' data-report-src="{e(src)}"' if src != page_src else "")
                + f'><a href="{e(report)}" target="_blank" rel="noopener">{e(t("reader.report"))}</a></div>')
    return xact_html(a, w, ref, f'{SITE_URL}{path}#{c["id"]}', c["id"], report, c.get("source_url", ""), extra)


def xact_template(lib, wid, path, src):
    """The actions under every excerpt of a work's chapter page, once, with
    {ref} and {id} for web/logia.js to fill in (excerpt_actions, lean)."""
    a = lib.author_of(wid)
    return f'<template id="lg-xact-t">{xact_html(a, lib.works[wid], "{ref}", f"{SITE_URL}{path}#{{id}}", "{id}", "", src)}</template>'


def xact_html(a, w, ref, url, key, report, src, extra=()):
    cite = t("reader.citation", name=a["name"], title=w["title"], edition=short_edition(w["edition"]), ref=ref, url=url)
    # The issue's title only: web/logia.js adds its body (reader.report_body,
    # from the excerpt's data-cite-parts) when the link is pressed, which
    # keeps a long, unique address out of every excerpt on the page.
    parts = json.dumps({"author": a["name"], "title": w["title"], "edition": w["edition"], "year": w.get("published", ""),
                        "ref": ref, "url": url, "key": key}, ensure_ascii=False, separators=(",", ":"))
    formats = "".join(f'<button type="button" data-cite-as="{k}">{e(t("cite." + k))}</button>' for k in ("chicago", "sbl", "mla", "bibtex"))
    return (f'<div class="lg-xact" data-url="{e(url)}" data-cite="{e(cite)}" data-cite-parts="{e(parts)}" data-cite-done="{e(t("cite.copied"))}" data-title="{e(t("reader.share_title", name=a["name"], ref=ref))}" '
            f'data-done="{e(t("reader.copied_cite"))}" data-linked="{e(t("reader.copied"))}" data-by-hand="{e(t("reader.copy_this"))}">'
            f'<button type="button" data-xact="cite" hidden>{icon("copy", 16)}{e(t("reader.copy_cite"))}</button>'
            f'<details class="lg-xact-more"><summary>{icon("more", 16)}{e(t("verse.more_actions"))}</summary><div class="lg-xact-menu">'
            f'<button type="button" data-xact="share" hidden>{icon("share", 16)}{e(t("reader.share"))}</button>'
            + "".join(extra)
            + f'<p class="lg-xact-cite" hidden><span>{e(t("cite.heading"))}</span>{formats}</p>'
            + f'<a href="{e(report)}" data-report-src="{e(src)}" target="_blank" rel="noopener">{icon("flag", 16)}{e(t("reader.report"))}</a></div></details>'
            f'<p class="lg-xact-note" role="status" hidden></p></div>')


def original_html(lib, author, orig, sv, ev):
    """The commentator's own words on verses sv-ev, folded under the
    English: copied from the scan of the original edition, with where it
    came from and the mark that the pairing is a draft."""
    if not orig:
        return ""
    paras = [p for v in range(sv, ev + 1) for p in orig["verses"].get(v, [])]
    if not paras:
        return ""
    body = "".join(f"<p>{e(p)}</p>" for p in paras)
    return (f'<details class="lg-orig"><summary>{e(t("original.summary", name=author["name"], language=orig["language"]))}</summary>'
            f'<div class="lg-orig-text" lang="{e(orig["lang"])}">{body}</div>'
            f'<p class="lg-orig-note">{e(t("original.note", edition=orig["edition"]))} '
            f'<a href="{e(orig["scan"])}" rel="noopener">{e(t("original.scan"))} ↗</a> {ai_mark(orig["status"], orig["reviewer"])}</p>'
            f'</details>')


def voice_original(lib, wid, author, cs, book, chapter):
    """One fold with the original of a voice's excerpts on a verse page."""
    spans = [(ref_parts(c["start"]), ref_parts(c["end"])) for c in cs]
    lo = min(s[2] if s[1] == chapter else 1 for s, _e in spans)
    hi = max(x[2] if x[1] == chapter else 999 for _s, x in spans)
    return original_html(lib, author, lib.original_in(wid, book, chapter), lo, hi)


def verse_excerpt(lib, c, book, chapter, verse, first=False, prev_heading=None):
    """One excerpt of a voice on a verse page. prev_heading is the heading of
    the excerpt above it in the same voice: a running head that repeats it
    ("Homily XXVII. John iii. 12, 13" twice) is shown once."""
    w = lib.works[c["work"]]
    _, _, sv = ref_parts(c["start"])
    _, _, ev = ref_parts(c["end"])
    on = f'<p class="lg-ref">{e(t("verse.on_range", ref=verse_ref(lib, book, chapter, sv, ev)))}</p>' if ev != sv else ""
    heading = lemma_html(c["heading"]) if c["heading"] != prev_heading else ""
    if sv != verse:
        # Printed in full where it begins.
        start = verse_ref(lib, book, chapter, sv)
        return (f'<article class="lg-excerpt lg-vx">{on}<p class="lg-quiet">{e(t("verse.continues", ref=start))}</p>'
                f'<div class="lg-text"><p>{e(snippet(from_verse_mark(c, verse) or c["text"], 40))}</p></div>'
                f'<p class="lg-vx-links"><a href="{verse_url(book, chapter, sv)}#{e(c["id"])}">'
                f'{e(t("verse.read_full", ref=start))}</a></p></article>')
    links = [f'<a href="{e(c["source_url"])}" rel="noopener">{e(t("verse.source"))}</a>']
    if c["scan"]:
        links.append(scan_link(c["scan"]))
    if lib.in_full.get(c["id"]):
        links.append(f'<a href="{lib.in_full[c["id"]]}">{e(t("verse.in_whole", division=w["divisions"][0].lower()))}</a>')
    reader = f'<a href="{chapter_url(book, chapter)}#v{sv}-{c["work"]}">{icon("book", 16)}{e(t("verse.in_reader"))}</a>'
    more = []
    for q in lib.quote_rows(c):
        label = e(t("verse.quotes", author=q["author"], where=q["where"]))
        more.append(f'<li><a href="{e(q["href"])}">{label}</a></li>' if q["href"]
                    else f'<li><a href="{e(q["url"])}" rel="noopener">{label}</a></li>')
    for q in lib.quoted_in_rows(c):
        label = e(t("verse.quoted_by", name=q["author"], title=q["title"], ref=q["ref"]))
        more.append(f'<li><a href="{e(q["href"])}">{label}</a></li>' if q["href"] else f"<li>{label}</li>")
    for n in lib.name_rows(c):
        more.append(f'<li><a href="{e(n["url"])}">{e(t("verse.names", name=n["author"]))}</a>'
                    + (f' · <a href="{e(n["href"])}">{e(t("verse.names_here", name=n["author"], ref=n["ref"]))}</a>' if n["href"] else "")
                    + "</li>")
    more += build_more.also_rows(lib, c)
    fixed = build_more.fixed_link(lib, c)
    if fixed:
        links.append(fixed)
    # One short line: where in the work, the edition, then the links.
    where = ([e(locus_label(w, c["locus"]))] if c.get("locus") else []) + [e(short_edition(w["edition"]))]
    # A long excerpt folds to its first lines on screen (web/logia.js), so one
    # long homily doesn't push every other voice down; the whole text stays
    # in the page for search engines, screen readers and print.
    words = len(c["text"].split())
    fold = (f'<button type="button" class="lg-unfold" hidden>{e(t("verse.read_all", n=f"{words:,}"))}</button>'
            if words > FOLD_WORDS else "")
    see = "".join(f'<details class="lg-see"><summary>{e(t("verse.see_note", ref=n["ref"]))}</summary>'
                  + (f'<p class="lg-lemma">{e(n["heading"])}</p>' if n["heading"] else "")
                  + "".join(f"<p>{e(para)}</p>" for para in n["text"].split("\n\n"))
                  + f'<p class="lg-quiet"><a href="{e(n["href"])}">{e(t("verse.see_open", ref=n["ref"]))}</a></p></details>'
                  for n in lib.see_rows(c))
    return (f'<article class="lg-excerpt lg-vx" id="{e(c["id"])}">{on}{heading}'
            f'<div class="lg-text{" lg-foldable" if fold else ""}">{verse_html(lib, c["text"], c["cites"], catena_speakers(c["work"], c["text"]), lead=first)}</div>{fold}{see}'
            + (f'<ul class="lg-vx-more">{"".join(more)}</ul>' if more else "")
            + f'<p class="lg-vx-links lg-quiet">{" · ".join(where + links)} {build_more.scan_button(c)}</p>'
            f'{excerpt_actions(lib, c, verse_url(book, chapter, verse), extra=(reader,))}</article>')


def verse_original(bible, verse):
    """The verse in the Greek or Hebrew the Open Word Bible translates, as one
    line, joined from its word data as the reader joins it. Copied from the
    data, never typed."""
    words = bible["words"].get(str(verse), [])
    if not words:
        return ""
    lang = "hbo" if bible["source"] == "hbo" else "grc"

    # An empty "after" joins the next part on (a Hebrew prefix: בְּ+רֵאשִׁית);
    # punctuation is followed by a space, except a maqaf, which joins.
    def gap(w):
        after = w.get("after")
        if after is None:
            return " "
        return after if after == "" or after.endswith((" ", "\u05be")) else after + " "
    # Each printed word is a span naming the rows of the word table it
    # covers (a Hebrew prefix and its word share one), so web/logia.js can
    # open them in place.
    out, rows = [], []
    for i, w in enumerate(words):
        rows.append(str(i))
        tail = gap(w)
        if tail == "":
            continue
        text = "".join(words[int(r)]["text"] for r in rows)
        out.append(f'<span class="lg-vword" data-rows="{",".join(rows)}">{e(text)}</span>{e(tail)}')
        rows = []
    if rows:
        out.append(f'<span class="lg-vword" data-rows="{",".join(rows)}">{e("".join(words[int(r)]["text"] for r in rows))}</span>')
    text = "".join(out).strip()
    return (f'<p class="lg-vorig" lang="{lang}"{" dir=rtl" if lang == "hbo" else ""}>{text} '
            f'<a class="lg-vorig-more" href="#words" lang="{LANG}" dir="ltr">{e(t("verse.orig_words"))}</a></p>')


def verse_words(bible, verse):
    words = bible["words"].get(str(verse), [])
    if not words:
        return ""
    lang = "hbo" if bible["source"] == "hbo" else "grc"
    rows = "".join(
        f'<tr><td class="cx-gk" lang="{"arc" if w.get("lang") == "A" else lang}"{" dir=rtl" if lang == "hbo" else ""}>{e(w["text"])}'
        + (f'<br><i class="lg-quiet">{e(w["transliteration"])}</i>' if w.get("transliteration") else "")
        + f'</td><td class="cx-gk" lang="{lang}"{" dir=rtl" if lang == "hbo" else ""}>{word_link(bible, w)}</td>'
        f'<td>{e(w["gloss"])}</td><td class="lg-quiet">{e(w.get("parse", ""))}</td></tr>'
        for w in words)
    head = "".join(f"<th>{e(t('verse.col_' + k))}</th>" for k in ("word", "lemma", "gloss", "grammar"))
    return (f'<section class="lg-block" id="words"><h2>{e(t("verse.words_hbo" if lang == "hbo" else "verse.words"))}</h2>'
            f'<div class="lg-table-wrap" tabindex="0"><table class="lg-words" data-uses="{e(t("verse.word_uses"))}" '
            f'data-source="{e(t("search.source_bible"))}"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
            f'<p class="lg-quiet">{e(t("verse.words_note"))}</p></section>')


def word_link(bible, w):
    """A word's dictionary form, linked to its page where it has one (/words/)."""
    href = build_words.word_url(build_words.key_of(bible, w)) if LIB else None
    return f'<a href="{href}">{e(w["lemma"])}</a>' if href else e(w["lemma"])


LIB = None


def verse_notes(bible, verse, ref):
    """The Open Word Bible's decisions on the sentences the verse is in: its
    meaning decisions, and its wording at the Balanced level."""
    out = []
    for r in bible["records"]:
        if verse not in r["verses"]:
            continue
        decs = [d for d in r["decisions"] if d["layer"] == "meaning" or "B" in (d["levels"] or [])]
        notes = "".join(
            f'<div class="cx-note"><h3>{e(default_wording(d["choice"]))} <span class="cx-tag">'
            f'{e(CATALOG["reader"]["categories"].get(d["category"], d["category"]))}</span>'
            + (f'<span class="cx-tag">{e(t("verse.uncertain"))}</span>' if d["uncertain"] else "") + "</h3>"
            + (f'<p class="cx-alt">{e(t("verse.not_"))} {" · ".join(e(default_wording(a)) for a in d["alternatives"])}</p>'
               if d["alternatives"] else "")
            + f'<p>{e(default_wording(d["reason"]))}</p></div>' for d in decs)
        out.append(f'<p class="lg-quiet">{e(t("verse.word_for_word"))} {e(r["gloss"])}</p>{notes}')
    if not out:
        return ""
    return f'<section class="lg-block" id="notes"><h2>{e(t("verse.notes", ref=ref))}</h2>{"".join(out)}</section>'


def verse_xrefs(lib, bible, verse, book=None, chapter=None):
    rows = []
    # Wesley's notes that only list the parallel places, shown here as his.
    for p in lib.parallels_on(book, chapter, verse) if book else []:
        links = ", ".join(f'<a href="{e(x["href"])}">{e(x["label"])}</a>' if x["href"] else e(x["label"]) for x in p["links"])
        rows.append(f'<li><b>{e(t("verse.parallels", author=p["author"]))}</b> {links}</li>')
    for x in bible["crossrefs"].get(str(verse), []):
        p = x.split(".")
        if len(p) < 3 or p[0] not in lib.books:
            continue
        ch, a = int(p[1]), int(p[2].split("-")[0])
        label = f'{cname(lib, p[0])} {p[1]}:{p[2]}'
        text = chapter_plain(p[0], ch).get(a, "") if (p[0], ch) in lib.chapters else ""
        href = verse_url(p[0], ch, a) if (p[0], ch, a) in lib.voices_on else chapter_url(p[0], ch) + f"#v{a}"
        # How many voices wait there, so a reader sees which links lead somewhere rich.
        n = len(lib.voices_on.get((p[0], ch, a), []))
        count = f' <span class="lg-xref-n">{e(t("verse.xref_voices", n=n))}</span>' if n else ""
        rows.append(f'<li><a href="{href}"><b>{e(label)}</b></a>{count} <span>{e(text)}</span></li>')
    if not rows:
        return ""
    return (f'<section class="lg-block" id="xrefs"><h2>{e(t("verse.xrefs"))}</h2><ul class="lg-xrefs">{"".join(rows)}</ul>'
            f'<p class="lg-quiet">{e(t("verse.xref_credit"))}</p></section>')


def breadcrumbs_ld(items):
    return json.dumps({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name, "item": SITE_URL + path}
        for i, (name, path) in enumerate(items)]}, ensure_ascii=False).replace("</", "<\\/")


def person_ld(author, ids=None):
    """schema.org Person for a commentator: their page and dates, and their
    Wikidata item and Wikipedia article where library/identifiers.json has them."""
    out = {"@context": "https://schema.org", "@type": "Person", "@id": person_id(author), "name": author["name"],
           "url": SITE_URL + f'/commentators/{author["id"]}/', "deathDate": f'{author["died"]:04d}'}
    if not author["dates"].lstrip().startswith("c."):      # "c. 347-407": the birth year is a guess
        out["birthDate"] = f"{born(author):04d}"
    same = same_as(ids)
    if same:
        out["sameAs"] = same
    # The other names Wikidata gives them (scripts/fetch_aliases.py):
    # "Saint Augustine", "John of Antioch".
    if ids and ids.get("aliases"):
        out["alternateName"] = ids["aliases"]
    if portraits().get(author["id"]) and os.path.exists(os.path.join(WEB, "portraits", f'{author["id"]}.jpg')):
        out["image"] = SITE_URL + f'/portraits/{author["id"]}.jpg'
    return out


def also_known_as(ids, n=4):
    """"Also known as Saint Augustine, Aurelius Augustinus": the shortest of
    the other names Wikidata gives a commentator, one of each spelling."""
    seen, names = set(), []
    own = (ids or {}).get("name", "")
    for x in sorted((ids or {}).get("aliases", []), key=lambda x: (len(x), x)):
        k = re.sub(r"[^a-z]", "", x.lower().replace("saint", "st"))
        # A title of honour or another form of their name ("Saint Augustine",
        # "Johannes Calvinus"), not a nickname or a misspelling of the name.
        words = set(re.findall(r"\w+", x.lower()))
        kin = words & set(re.findall(r"\w+", own.lower())) or words & {"saint", "st", "pope"} or \
            any(len(w) > 4 and w[:5] in own.lower() for w in words)
        mine = set(re.findall(r"\w+", own.lower()))
        part = words <= mine                                    # "Augustine": part of the name itself
        slip = any(w not in mine and any(near(w, m, 1) for m in mine if len(m) > 3) for w in words)   # "Mathew"
        if k not in seen and len(x) > 3 and x[0].isupper() and kin and not part and not slip and not near(x, own):
            seen.add(k)
            names.append(x)
    return f'<p class="lg-quiet lg-aka">{e(t("commentators.aka", names=name_list(names[:n])))}</p>' if names else ""


def near(a, b, most=2):
    """Whether two names differ by a letter or two ("Mathew Henry")."""
    a, b = a.lower(), b.lower()
    if abs(len(a) - len(b)) > most:
        return False
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1] <= most


def person_id(author):
    """The @id of a commentator's Person: one node however many pages name them."""
    return SITE_URL + f'/commentators/{author["id"]}/#person'


def book_id(wid):
    """The @id of a work's Book."""
    return SITE_URL + f"/works/{wid}/#book"


def same_as(ids):
    """The addresses of a commentator's Wikidata item and Wikipedia article."""
    ids = ids or {}
    return ([f"https://www.wikidata.org/wiki/{ids['wikidata']}"] if ids.get("wikidata") else []) + \
           ([f"https://en.wikipedia.org/wiki/{quote(ids['wikipedia'])}"] if ids.get("wikipedia") else [])


def work_ld(lib, wid):
    """schema.org Book for a commentary: the edition Logia copies from."""
    w = lib.works[wid]
    ids = lib.work_identifiers.get(wid, {})
    same = [w["full_text_url"]] + ([f"https://www.wikidata.org/wiki/{ids['wikidata']}"] if ids.get("wikidata") else [])
    a = lib.author_of(wid)
    return {"@type": "Book", "@id": book_id(wid), "name": w["title"], "url": SITE_URL + f"/works/{wid}/", "bookEdition": w["edition"],
            "datePublished": str(w["published"]), "inLanguage": LANG, "sameAs": same if len(same) > 1 else same[0],
            "author": {"@type": "Person", "@id": person_id(a), "name": a["name"]}, "isAccessibleForFree": True}


def verse_ld(lib, ref, path, voices, verse, book_name=None, chapter_name=None):
    """schema.org data for a verse page: each excerpt printed on it in full
    as a Quotation, by its commentator, from its edition. Each Person and
    Book is given once and the Quotations point to it by @id, so a verse
    with ten excerpts from one work doesn't repeat the work ten times."""
    parts, nodes = [], {}
    for wid, cs in voices:
        a = lib.author_of(wid)
        for c in cs:
            if ref_parts(c["start"])[2] != verse:
                continue                    # printed in full on the verse it begins at
            nodes.setdefault(person_id(a), {k: v for k, v in person_ld(a, lib.identifiers.get(a["id"])).items() if k != "@context"})
            nodes.setdefault(book_id(wid), work_ld(lib, wid))
            parts.append({"@type": "Quotation", "url": SITE_URL + path + "#" + c["id"],
                          "text": opening_words(c, 60), "creator": {"@id": person_id(a)}, "isPartOf": {"@id": book_id(wid)},
                          "isBasedOn": c["source_url"], "about": ref})
    out = {"@context": "https://schema.org", "@type": "WebPage", "name": ref, "url": SITE_URL + path,
           "inLanguage": LANG, "isAccessibleForFree": True, "hasPart": parts}
    if book_name:
        # What the page is about: the verse, as a part of its book of the
        # Bible; and the chapter page it belongs to.
        out["about"] = {"@type": "CreativeWork", "name": ref, "isPartOf": {"@type": "Book", "name": book_name}}
        out["isPartOf"] = {"@type": "WebPage", "name": chapter_name, "url": SITE_URL + path.rsplit("/", 2)[0] + "/"}
    return [out, *nodes.values()]


def voice_head(author, ref):
    """A voice's heading on a verse or passage page: the question it answers
    ("What does Chrysostom say about John 3:16?"), as a small line, then the
    commentator's name. Both are in the heading, so that a search engine or
    answer engine that splits the page at headings finds the question with
    the commentator's own words under it."""
    return (f'<h3 class="lg-vh"><span class="lg-vq">{e(t("verse.question", name=short_name(author), ref=ref))}</span> '
            f'<a href="/commentators/{author["id"]}/">{e(author["name"])}</a></h3>')


def verse_counts_cached(lib, book):
    """verse_counts for a book, worked out once per build."""
    memo = lib.__dict__.setdefault("_verse_counts", {})
    if book not in memo:
        memo[book] = verse_counts(lib, book)
    return memo[book]


def nearby_verses(lib, book, chapter, verse, pages_here):
    """A strip of every verse in the chapter, each shaded by how many excerpts
    are on it (the chapter heat scale) and linked to its own page, or to the
    reader where it has no commentary yet; this verse is ringed, and the strip
    scrolls to it (web/logia.js). Before and after it, the verses either side."""
    plain = chapter_plain(book, chapter)
    last = max(plain, default=verse)
    counts = verse_counts_cached(lib, book)
    peak = max((counts.get((chapter, v), 0) for v in range(1, last + 1)), default=0)

    def href(v):
        return verse_url(book, chapter, v) if v in pages_here and counts.get((chapter, v), 0) else f"{chapter_url(book, chapter)}#v{v}"
    cells = []
    for v in range(1, last + 1):
        ref = verse_ref(lib, book, chapter, v)
        k = counts.get((chapter, v), 0)
        current = ' aria-current="page"' if v == verse else ""
        if v in pages_here and k and peak:
            step = min(4, int(k / peak * 5))
            title = t("verse.nearby_title_one", ref=ref) if k == 1 else t("verse.nearby_title", ref=ref, n=f"{k:,}")
            cells.append(f'<a class="chap lg-has lg-heat-{step}" href="{href(v)}" title="{e(title)}"{current}>{v}</a>')
        else:
            cells.append(f'<a class="chap part" href="{href(v)}" title="{e(t("verse.nearby_none", ref=ref))}"{current}>{v}</a>')
    prev = (f'<a class="lg-vs-turn" rel="prev" href="{href(verse - 1)}" aria-label="{e(verse_ref(lib, book, chapter, verse - 1))}">'
            f'{icon("prev", 16)}<span>{chapter}:{verse - 1}</span></a>' if verse > 1 else '<span class="lg-vs-turn"></span>')
    nxt = (f'<a class="lg-vs-turn" rel="next" href="{href(verse + 1)}" aria-label="{e(verse_ref(lib, book, chapter, verse + 1))}">'
           f'<span>{chapter}:{verse + 1}</span>{icon("next", 16)}</a>' if verse < last else '<span class="lg-vs-turn"></span>')
    # On a phone the strip folds into one control, "Verse 1 of 51", that opens it (web/logia.js).
    pick = (f'<button type="button" class="lg-vs-pick" aria-expanded="false" hidden>'
            f'{e(t("beauty.verse_of", v=verse, n=last))} <span aria-hidden="true">▾</span></button>')
    return (f'<nav class="lg-vstrip" aria-label="{e(t("verse.nearby"))}">{prev}{pick}'
            f'<div class="chap-pills lg-near">{"".join(cells)}</div>{nxt}'
            f'<button type="button" class="lg-vs-all" aria-pressed="false" data-all="{e(t("verse.all_verses", n=last))}" '
            f'data-fewer="{e(t("verse.fewer_verses"))}" hidden>{e(t("verse.all_verses", n=last))}</button></nav>')


def compare_dialog(ref, side=None):
    """Compare two voices: a button (shown by web/logia.js) that opens two of
    the voices on the page side by side, picked from a row of their names; the
    earliest and the latest to begin with. The texts are those on the page.
    side, the chapter's side-by-side page, adds a link to the two chosen there."""
    side_attrs = f' data-side="{side}" data-side-label="{e(t("reader.compare_side"))}"' if side else ""
    return (f'<p class="lg-cmp-row"><button type="button" class="button ghost lg-cmp-open" hidden>{icon("list", 16)} {e(t("verse.compare"))}</button>'
            f' <button type="button" class="button ghost lg-gloss-open" hidden><span aria-hidden="true">❦</span> {e(t("beauty.gloss"))}</button></p>'
            f'<dialog class="lg-cmp" aria-labelledby="cmp-h"{side_attrs}><div class="lg-cmp-head"><h2 id="cmp-h">{e(t("verse.compare_title", ref=ref))}</h2>'
            f'<button type="button" class="lg-cmp-close" aria-label="{e(t("reader.close"))}">{icon("close", 20)}</button></div>'
            f'<div class="lg-cmp-picks" role="group" aria-label="{e(t("verse.compare_pick"))}"><span class="lg-quiet">{e(t("verse.compare_pick"))}</span></div>'
            f'<div class="lg-cmp-cols"></div></dialog>' + gloss_dialog(ref))


def gloss_dialog(ref):
    """A verse as a glossed page (web/logia.js): the verse in the middle with
    its Greek or Hebrew, a voice on either side, as medieval Bibles set the
    Glossa Ordinaria; arrows turn either side to another voice on the page."""
    side = (f'<div class="lg-gloss-side"><p class="lg-gloss-nav"><button type="button" data-d="-1" aria-label="{e(t("beauty.gloss_prev"))}">‹</button>'
            f'<b class="lg-gloss-name"></b><button type="button" data-d="1" aria-label="{e(t("beauty.gloss_next"))}">›</button></p>'
            f'<div class="lg-gloss-body"></div><a class="lg-gloss-full" href="#"></a></div>')
    return (f'<dialog class="lg-gloss" aria-labelledby="gloss-h" data-full="{e(t("beauty.gloss_full"))}"><div class="lg-cmp-head"><h2 id="gloss-h">{e(t("beauty.gloss_title", ref=ref))}</h2>'
            f'<button type="button" class="lg-cmp-close" aria-label="{e(t("reader.close"))}">{icon("close", 20)}</button></div>'
            f'<div class="lg-gloss-page">{side}<div class="lg-gloss-core"><p class="lg-gloss-ref">{e(ref)}</p><blockquote class="lg-gloss-verse"></blockquote>'
            f'<p class="lg-gloss-orig"></p><span class="lg-fleuron" aria-hidden="true">❦</span></div>{side}</div></dialog>')


def listen_button():
    """Read aloud (web/logia.js): the verse and its voices, or a homily, a
    paragraph at a time; shown only where the browser can speak."""
    return (f'<span class="lg-listen" hidden><button type="button" class="button ghost" data-listen data-say-pause="{e(t("listen.pause"))}" '
            f'data-say-resume="{e(t("listen.resume"))}" data-say-start="{e(t("listen.start"))}">{e(t("listen.start"))}</button>'
            f'<button type="button" class="button ghost" data-listen-next hidden>{e(t("listen.next"))}</button>'
            f'<button type="button" class="button ghost" data-listen-stop hidden>{e(t("listen.stop"))}</button></span>')


def verse_levels(bible, verse):
    """{"L": text, "R": text}: the verse at the Open Word Bible's Literal and
    Readable levels (the records' own L and R), at the default wording."""
    out = {}
    for lv in ("L", "R"):
        parts = [r[lv][str(verse)] for r in bible["records"] if str(verse) in (r.get(lv) or {})]
        if parts:
            out[lv] = " ".join(" ".join(default_wording(x).split()) for x in parts)
    return out


def speech_attrs():
    """Attributes for a verse shown on its own: web/logia.js reads them to add a
    muted "…" where a speech runs on past the verse or began before it, so an
    opening quotation mark never hangs unanswered. The text itself is not
    changed."""
    return f' data-runs-on="{e(t("verse.runs_on"))}" data-ran-on="{e(t("verse.ran_on"))}"'


def old_wording(lib, voices, ref, text):
    """(heading, work) where a commentary prints the whole verse over its
    comment in the older English wording (the Catena's "For God so loved the
    world, that he gave his only begotten Son ..."), copied as it stands, or
    None. Only a heading with nearly every word of the verse counts, so a
    phrase or a title is never taken for the verse."""
    mine = WORD.findall(text.lower())
    if len(mine) < 4:
        return None
    for wid, cs in voices:
        for c in cs:
            h = (c.get("heading") or "").strip()
            if c["start"] != ref or c["end"] != ref or not h or len(h) > 500 or re.search(r"\d|\.\.\.|&c|/", h) \
                    or re.match(r"(?i)(?:homily|sermon|chapter|tractate|lecture|book)\b", h):
                continue
            theirs = WORD.findall(h.lower())
            if len(theirs) >= .8 * len(mine) and len(theirs) <= 1.4 * len(mine) and is_lemma(set(mine), h, .6) \
                    and h[-1] in ".?!:;,’”'\"" and h[0].isupper():
                return h, wid
    return None


def numbering_line(lib, book, chapter, verse):
    """Where the Hebrew numbering the page follows and that of most English
    Bibles part (a psalm's title counts as its first verse): what English
    Bibles call this verse, and where the verse they give this number is.
    Someone looking for "Psalm 46:10" finds it at 46:11."""
    english = scripture._load("versification.json")["english"].get(f"{book}.{chapter}.{verse}")
    theirs = [x for x in scripture.from_english(book, chapter, verse) if x != (chapter, verse)]
    if (chapter, verse) in scripture.from_english(book, chapter, verse):
        theirs = []
    parts = []
    ref = verse_ref(lib, book, chapter, verse)
    if english:
        parts.append(e(t("verse.numbered", ref=ref, english=scripture.label(english[0]))))
    elif english == []:
        parts.append(e(t("verse.numbered_title", ref=ref)))
    if theirs:
        c, v = theirs[0]
        href = verse_url(book, c, v) if verse_counts_cached(lib, book).get((c, v)) else f"{chapter_url(book, c)}#v{v}"
        words = snippet(chapter_plain(book, c).get(v, "").lstrip("“‘"), 8)
        parts.append(t("verse.numbered_theirs", ref=e(ref), link=f'<a href="{href}">{e(verse_ref(lib, book, c, v))}</a>', words=in_quotes(words)))
    return f'<p class="lg-numbering lg-quiet">{" ".join(parts)}</p>' if parts else ""


def from_verse_mark(c, verse):
    """An excerpt on several verses, from where it marks this one ("Ver. 6."),
    or None where it has no such mark. The commentators count the verses as
    English Bibles do."""
    book, chapter, _v = ref_parts(c["start"])
    english = scripture._load("versification.json")["english"].get(f"{book}.{chapter}.{verse}")
    n = ref_parts(english[0])[2] if english else verse
    m = re.search(rf"(?<!\w)(?:Verse|Vers?\.)\s+{n}(?!\d)[.,]?\s", c["text"], re.I)
    return c["text"][m.start():].replace("\n\n", " ") if m else None


GLANCE_VOICES = 3
GLANCE_WORDS = 36


# What an opening leaves off its front besides (lead_of): the edition's
# outline numbers ("V.", "(1.)", "13").
OUTLINE = re.compile(r"^(?:\(?(?:[IVX]+|\d+)\.?\)?[.,]?\s+)+(?=[A-Z“\"])")
# A full stop that doesn't end a sentence: after "St.", "ver.", "Matt.", an
# initial or a number.
NOT_AN_END = re.compile(r"(?:^|[\s(\[])(?:St|Sts|Mr|Dr|SS|Rev|viz|vers?|vv?|cf|chap|ch|comp|Gr|Heb|Lat|Matt|Rom|Cor|Gal|Eph|Phil|Ps|Psa|Isa|Gen|Exod?|Deut|i\. ?e|e\. ?g|[A-Z]|[ivxlc]+|[IVXLC]+|\d+)\.[)\]]?\s*$")


def opening_sentences(text, words=GLANCE_WORDS):
    """(the first whole sentences of a text that fit in so many words, True),
    or (its first words, cut, False) when the first is longer."""
    text, end = OUTLINE.sub("", text.split("\n\n")[0].strip(), count=1), 0
    for m in SENTENCE_END.finditer(text + " A"):
        if len(text[:m.end()].split()) > words:
            break
        if not NOT_AN_END.search(text[:m.end()]):
            end = m.end()
    if len(text[:end].split()) >= 6:
        return text[:end].strip(), True
    return snippet(text, words), False


def verse_glance(lib, voices, verse):
    """The first words of three voices straight under the verse, so the page
    opens with an answer: each the commentator's own opening sentence on this
    verse (lead_of), copied as printed, linked to the whole. They are chosen
    from as many traditions and eras as the page has, a comment on this verse
    alone before one on a longer passage, a whole sentence before one cut
    short or a gloss on a single phrase, and shown in the order they lived."""
    def reads(c, text):
        """An excerpt's opening for a reader who starts here, and its worth."""
        lead = lead_of(lib, {**c, "text": text})
        if not lead:
            return None
        words, whole = opening_sentences(lead[0])
        gloss = words[:1].islower() or re.match(r"[^.]{1,60}—|(?!St\.|Mr\.|Dr\.)[A-Z][a-z]{1,6}\. [A-Z]|[\"“][^\"”]*[\"”]$", words)
        return words, lead[1], whole - 2 * bool(gloss)
    def openings(neighbour):
        """Each voice's best opening; with neighbour, a comment that began on
        the verse before counts too (Proverbs 3:5-6, read as one)."""
        out = []
        for n, (wid, cs) in enumerate(voices):
            best = None
            for c in cs:
                here = ref_parts(c["start"])[2] == verse
                text = c["text"] if here else from_verse_mark(c, verse)
                if not text and neighbour and ref_parts(c["start"])[2] == verse - 1:
                    text = c["text"]
                got = reads(c, text) if text else None
                if got:
                    # A voice's first comment, unless it is a gloss: a later
                    # one starts in the middle of what he is saying.
                    fit = got[2] + (2 if c["end"] == c["start"] else 1 if here else 0) - 1.6 * bool(best)
                    if not best or fit > best[0]:
                        best = (fit, got[0], got[1], c["id"] if here else wid)
            if best:
                out.append((n, wid, *best))
        return out
    found = openings(False)
    if len(found) < 2:
        found = openings(True)
    if len(found) < 2:
        return ""
    chosen, kinds, eras = [], set(), set()
    while found and len(chosen) < GLANCE_VOICES:
        def worth(x):
            a = lib.author_of(x[1])
            return 2 * (tradition_kind(a) not in kinds) + (a["era"] not in eras) + x[2], -x[0]
        pick = max(found, key=worth)
        found.remove(pick)
        chosen.append(pick)
        kinds.add(tradition_kind(lib.author_of(pick[1])))
        eras.add(lib.author_of(pick[1])["era"])
    rows = []
    for _n, wid, _fit, text, who, anchor in sorted(chosen, key=lambda x: x[0]):
        a = lib.author_of(wid)
        name = t("verse.glance_quoting", name=short_name(a), who=who) if who else short_name(a)
        rows.append(f'<li class="lg-era-{ERAS.index(a["era"])}"><p><a href="#{e(anchor)}"><b>{e(name)}</b> <span>{e(a["dates"])}</span></a></p>'
                    f'<p class="lg-glance-q">{e(text)}</p></li>')
    more = t("verse.glance_all", n=len(voices))
    return (f'<section class="lg-glance" aria-labelledby="glance-h"><h2 id="glance-h">{e(t("verse.glance"))}</h2>'
            f'<ul>{"".join(rows)}</ul><p class="lg-glance-all"><a href="#voices">{e(more)}</a></p></section>')


def verse_page(lib, book, chapter, verse, bible, pages_here, cited_by):
    """A verse's page. cited_by is lib.cited_by for its whole chapter."""
    name = lib.books[book]["en"]
    ref = verse_ref(lib, book, chapter, verse)
    plain = chapter_plain(book, chapter)
    text = plain.get(verse, "")
    note = ""
    if text:
        levels = verse_levels(bible, verse)
        attrs = "".join(f' data-{lv.lower()}="{e(x)}"' for lv, x in levels.items())
        switch = ('<p class="lg-vlevels" role="group" aria-label="' + e(t("chapter.level_label")) + '" hidden>'
                  + "".join(f'<button type="button" data-level="{lv}" aria-pressed="{"true" if lv == "B" else "false"}">{e(t("level." + lv))}</button>'
                            for lv in ("L", "B", "R")) + "</p>") if len(levels) == 2 else ""
        verse_html = f'<blockquote class="lg-vtext" data-b="{e(text)}"{attrs}{speech_attrs()}><p>{e(text)}</p></blockquote>{switch}{listen_button()}'
    else:
        # A verse the Open Word Bible's Greek text leaves out (John 5:4, 8:1-11):
        # say so, as the chapter page does, over the whole run it belongs to.
        a = b = verse
        while a > 1 and not plain.get(a - 1):
            a -= 1
        while b + 1 <= max(plain, default=0) and not plain.get(b + 1):
            b += 1
        note = t("chapter.gap_one", v=a) if a == b else t("chapter.gap_range", a=a, b=b)
        verse_html = f'<p class="lg-gap">{e(note)}</p>'
    # Each voice's comments that begin on this verse first, then those that
    # began earlier and run on to it.
    voices = [(w, sorted(cs, key=lambda c: ref_parts(c["start"])[2] != verse)) for w, cs in verse_voices(lib, book, chapter, verse)]
    verse_html += numbering_line(lib, book, chapter, verse) + verse_glance(lib, voices, verse)
    older = old_wording(lib, voices, f"{book}.{chapter}.{verse}", text) if text else None
    if older:
        verse_html += (f'<p class="lg-old-wording"><span class="lg-quiet">{e(t("verse.old_wording", name=short_name(lib.author_of(older[1])), work=short_title(lib.works[older[1]])))}</span> '
                       f'<q>{e(older[0])}</q></p>')
    authors = [lib.author_of(w) for w, _cs in voices]
    names = [short_name(a) for a in authors]
    if len(authors) == 1:
        lead = t("verse.lead_one", name=authors[0]["name"], dates=authors[0]["dates"], ref=ref)
    else:
        lead = t("verse.lead", n=len(authors), ref=ref, first=authors[0]["name"], first_dates=authors[0]["dates"],
                 last=authors[-1]["name"], last_dates=authors[-1]["dates"], names=name_list(names))
    sections, toc, rail, rail_era, rail_words = [], [], [], [], []
    for (wid, cs), a in zip(voices, authors):
        w = lib.works[wid]
        meta = (f'<p class="lg-vmeta">{e(a["dates"])} · '
                f'{e(a["tradition"])} · <i title="{e(w["title"])}">{e(short_title(w))}</i> · '
                f'<a class="lg-in-order" href="{work_chapter_url(wid, book, chapter)}">{e(t("verse.in_order_link", name=short_name(a), chapter=f"{one(name)} {chapter}"))}</a></p>')
        words = sum(len(c["text"].split()) for c in cs)
        # Several long excerpts from one voice read as one block with one
        # "Read all" (web/logia.js), not a fade and a button each.
        whole = [c for c in cs if ref_parts(c["start"])[2] == verse]
        group = (f' data-all="{e(t("verse.read_voice", name=short_name(a), k=len(whole), n=f"{words:,}"))}"'
                 if len(whole) > 1 and words > FOLD_WORDS else "")
        sections.append(f'<section class="lg-voice" id="{wid}" data-era="{ERAS.index(a["era"])}" data-kind="{tradition_kind(a)}"{group}>{voice_head(a, ref)}'
                        f'{meta}{"".join(verse_excerpt(lib, c, book, chapter, verse, first=not k, prev_heading=cs[k - 1]["heading"] if k else None) for k, c in enumerate(cs))}'
                        f'{voice_original(lib, wid, a, cs, book, chapter)}</section>')
        toc.append(f'<a class="lg-era-{ERAS.index(a["era"])}" href="#{wid}">{e(short_name(a))}</a>')
        # The rail groups the voices by era (they come in date order), each with a bar for how much it says.
        if not rail or rail_era[-1] != a["era"]:
            rail.append(f'<li class="lg-vrail-era lg-era-{ERAS.index(a["era"])}" aria-hidden="true">{e(t("eras." + a["era"]))}</li>')
        rail_era.append(a["era"])
        rail_words.append(words)
        # Set like a book's contents: the name, a dotted leader (the bar, on a
        # wide screen), the words; how many excerpts shows on hover.
        many = f' title="{e(t("verse.rail_excerpts", k=len(cs), n=words))}"' if len(cs) > 1 else ""
        rail.append(f'<li class="lg-era-{ERAS.index(a["era"])}"><a href="#{wid}"{many}><b>{e(short_name(a))}</b>'
                    f'<i class="lg-vrail-bar-w" style="--w:{{W{len(rail_words) - 1}}}"></i>'
                    f'<span>{e(t("verse.rail_words", n=words))}</span></a></li>')
    cited = cited_by.get(str(verse), [])
    cited_html = ""
    if cited:
        rows = "".join(f'<li><p class="lg-ex-ref"><a href="{e(r["href"])}"><b>{e(r["author"])}</b> · {e(r["ref"])}</a></p>'
                       f'<div><p>{e(r["snippet"])}</p></div></li>' for r in cited)
        cited_html = (f'<section class="lg-block" id="cited"><h2>{e(t("verse.cited_by"))}</h2>'
                      f'<p class="lg-quiet">{e(t("verse.cited_by_note", ref=ref))}</p><ul class="lg-excerpts">{rows}</ul></section>')
    whole = lib.whole_on(f"{book}.{chapter}.{verse}")
    whole_html = ""
    if whole:
        rows = "".join(f'<li><a href="{e(x["href"])}"><b>{e(x["author"])}</b> <span>{e(x["where"])}</span></a></li>' for x in whole)
        whole_html = (f'<section class="lg-block" id="whole"><h2>{e(t("verse.whole_texts", ref=ref))}</h2>'
                      f'<ul class="lg-people lg-wide">{rows}</ul></section>')
    i = pages_here.index(verse)
    turns = [f'<a rel="prev" href="{verse_url(book, chapter, pages_here[i - 1])}">&larr; {e(verse_ref(lib, book, chapter, pages_here[i - 1]))}</a>'
             if i else "<span></span>",
             f'<a rel="next" href="{verse_url(book, chapter, pages_here[i + 1])}">{e(verse_ref(lib, book, chapter, pages_here[i + 1]))} &rarr;</a>'
             if i + 1 < len(pages_here) else "<span></span>"]
    owb_link = f'<a href="{OWB_SITE}{chapter_url(book, chapter)}" rel="noopener">Open Word Bible</a>'
    chapter_name = f"{one(name)} {chapter}"
    # On wide screens, the voices in date order beside the page, sticky, the
    # one being read marked (web/logia.js): the whole conversation at a glance.
    most = max(rail_words, default=1) or 1
    rail = [re.sub(r"\{W(\d+)\}", lambda m: f"{100 * rail_words[int(m[1])] / most:.0f}%", x) for x in rail]
    voices_n = len(rail_words)
    rail_html = (f'<aside class="lg-vrail" aria-labelledby="vrail-h"><p class="label" id="vrail-h">'
                 f'{e(t("verse.rail_title", n=voices_n))}</p><ol>{"".join(rail)}</ol></aside>' if voices_n > 1 else "")
    # The passage the verse is in, where it has a page: a step between the
    # chapter and the verse, so every verse links up to its passage.
    within = min(((h, s_, e_) for h, s_, e_, _v in passages_with_commentary(lib, book)
                  if s_ <= (chapter, verse) <= e_ and not whole_chapter(book, s_, e_)),
                 key=lambda x: len(passage_keys(book, x[1], x[2])), default=None)
    steps = [(name, f"/{book.lower()}/"), (chapter_name, chapter_url(book, chapter))]
    if within:
        steps.append((passage_name(book, within[1], within[2]) or within[0], passage_url(book, within[1], within[2])))
    crumbs = breadcrumbs(*steps, (ref, verse_url(book, chapter, verse)))
    # Where else the verse is: its topics, its book in each era, its feasts and
    # its rank. Linked, but after the voices, so the first voice is near the top.
    about = (verse_topics(lib, book, chapter, verse) + verse_hubs(lib, book, chapter, verse, authors)
             + sundays_line([(book, chapter, verse)]) + verse_rank_line(lib, book, chapter, verse))
    about_html = f'<section class="lg-block lg-vabout"><h2>{e(t("verse.about"))}</h2>{about}</section>' if about else ""
    # Ten screens down, the verse is still in sight on a wide screen: a slim
    # bar under the header once the title has gone (web/logia.js).
    sticky = (f'<div class="lg-vsticky" hidden><div class="wrap"><a href="#main"><b>{e(ref)}</b></a>'
              f'<span>{e(snippet(text, 22))}</span></div></div>') if text else ""
    body = f"""{sticky}
<article class="lg-verse{" lg-verse-railed" if voices_n > 1 else ""}"><div class="lg-verse-main">
<header class="page-head">{trail(*steps)}
<h1>{e(ref)}</h1>
{verse_html}
{verse_original(bible, verse)}
<p class="lg-quiet">{t("verse.bible_credit", link=owb_link)}</p>
{verse_parallels(lib, book, chapter, verse)}
{nearby_verses(lib, book, chapter, verse, pages_here)}
<div class="lg-vbar"><nav class="lg-chbar" aria-label="{e(t("verse.contents"))}">{"".join(toc)}</nav>
<div class="lg-vtools">{compare_dialog(ref, chapter_url(book, chapter) + "side-by-side/") if voices_n > 1 else ""}
<button type="button" class="button ghost lg-vsheet" data-verse-sheet="{e(ref)}" hidden>{icon("list", 16)} {e(t("verse.to_sheet"))}</button>
<button type="button" class="button ghost" data-print hidden>{e(t("verse.print"))}</button></div>{build_extra.do_bar(ref, book, voices_n)}</div></header>
<section class="lg-block" id="voices" tabindex="-1"{voice_filters(authors)}><h2>{e(t("verse.voices", ref=ref))}</h2><p class="dek lg-vlead">{e(lead)}</p>{build_more.verse_grid(lib, voices, book, chapter, verse)}{"".join(sections)}{glossary_line(" ".join(c["text"] for _w, cs in voices for c in cs))}</section>
{'<hr class="ornament">' if about_html else ""}{about_html}{cited_html}{whole_html}{verse_creeds(lib, book, chapter, verse, ref)}{verse_words(bible, verse)}{verse_notes(bible, verse, ref)}{verse_xrefs(lib, bible, verse, book, chapter)}
{build_extra.carry_on(lib, book, chapter, verse, ref)}
<p class="lg-block"><a class="lg-more" href="{chapter_url(book, chapter)}#v{verse}">{e(t("verse.open_chapter", chapter=chapter_name))} {icon("arrow", 15)}</a></p>
<nav class="lg-turns" aria-label="{e(t("verse.previous"))} / {e(t("verse.next"))}">{"".join(turns)}</nav>
{last_line()}
</div>{rail_html}
</article>"""
    # "Romans 8:28 meaning", the words people search, then who comments on it.
    # Where two or more of the voices are Fathers, the words people search
    # with: "church fathers".
    fathers = sum(1 for a in authors if a["era"] == ERAS[0])
    title = (t("verse.title_single", ref=ref, name=names[0]) if len(names) == 1
             else t("verse.title_fathers", ref=ref, n=len(names), last=names[-1]) if fathers >= 2 and authors[-1]["era"] != ERAS[0]
             else t("verse.title", ref=ref, n=len(names), first=names[0], last=names[-1]))
    # Who comments first, then the verse: a results page cuts a description
    # near 160 letters, and the names are what a searcher clicks for.
    who = name_list(names if len(names) <= 5 else names[:4] + [t("chapter.more_names", n=len(names) - 4)])
    description = (t("verse.description", ref=ref, text=snippet(text, 16), names=who) if text
                   else t("verse.description_gap", ref=ref, names=who))
    # A verse where every excerpt began on an earlier verse (printed in full
    # there) repeats that verse's page: readers keep it, search engines don't.
    begins = any(int(ref_parts(c["start"])[1]) == chapter and int(ref_parts(c["start"])[2]) == verse
                 for _w, cs in voices for c in cs)
    # One voice with a line or two (often a pointer to another verse): kept
    # for readers, left out of search engines until there is more.
    thin = len(names) == 1 and sum(len(c["text"].split()) for _w, cs in voices for c in cs) < THIN_WORDS
    return page(lib, title, body, verse_url(book, chapter, verse), label=ref,
                noindex=not begins or thin, current="/read/", description=description, skip_to=("#voices", t("site.skip_commentary")) if voices else None,
                ld=(*verse_ld(lib, ref, verse_url(book, chapter, verse), voices, verse, name, chapter_name), crumbs))


# Fewer words than this, from one commentator, and a verse page is left out
# of search engines (verse_page).
THIN_WORDS = 80


def voice_filters(authors):
    """The traditions a verse page's voices come from, for the chips that
    show one tradition at a time (web/logia.js): only where there are four
    voices or more, from two traditions or more."""
    kinds = list(dict.fromkeys(tradition_kind(a) for a in authors))
    if len(authors) < 4 or len(kinds) < 2:
        return ""
    data = {"all": t("verse.filter_all", n=len(authors)), "label": t("reader.filter_kind"),
            "kinds": {k: t("kinds." + k) for k in KINDS if k in kinds}}
    return f' data-filters="{e(json.dumps(data, ensure_ascii=False))}"'


def verse_parallels(lib, book, chapter, verse):
    """"Also told in Mark 10:13–16 (5 voices) · Luke 18:15–17 (5 voices)",
    from the Harmony's parallels, under a verse of the first three Gospels."""
    if book not in ("MAT", "MRK", "LUK"):
        return ""
    got = parallels_of(lib, book, (chapter, verse), (chapter, verse))
    if not got:
        return ""
    links = " · ".join(f'<a href="{e(p["href"])}">{e(p["ref"])}</a> <span class="lg-quiet">{e(t("verse.parallel_voices", n=p["voices"]) if p["voices"] > 1 else t("verse.parallel_voices_one"))}</span>'
                       for p in sorted(got, key=lambda p: (list(lib.books).index(p["book"]), p["start"]))[:4])
    return f'<p class="lg-parallels"><span class="lg-quiet">{e(t("verse.gospel_parallels"))}</span> {links}</p>'


def chapter_verse_nav(lib, book, chapter, verses):
    """The links from a chapter page to its verse pages: there for search
    engines and readers without JavaScript, and a contents for everyone."""
    if not verses:
        return ""
    # Each verse page with how many voices it has and the first words of the
    # first excerpt that begins there: the chapter's commentary in its HTML
    # (the reader loads the rest), and a contents that says what each holds.
    rows = []
    for v in verses:
        voices = verse_voices(lib, book, chapter, v)
        # The first voice that says something of its own here, past any
        # restating of the verse (lead_of): the commentator's words, as printed.
        lead = next(((w, x) for w, cs in voices for c in cs if ref_parts(c["start"])[2] == v
                     for x in [lead_of(lib, c)] if x), None)
        count = t("chapter.by_verse_voices", n=len(voices)) if len(voices) != 1 else t("chapter.by_verse_voices_one")
        first = (f' <span class="lg-vlist-lead"><b>{e(short_name(lib.author_of(lead[0])))}</b>: '
                 f'{in_quotes(snippet(lead[1][0], 16))}</span>') if lead else ""
        rows.append(f'<li><a href="{verse_url(book, chapter, v)}"><b>{chapter}:{v}</b> <span>{e(count)}</span></a>{first}</li>')
    return (f'<nav class="lg-block lg-vnav" aria-labelledby="by-verse"><h2 id="by-verse">{e(t("chapter.by_verse"))}</h2>'
            f'<p class="lg-quiet">{e(t("chapter.by_verse_note"))}</p><ol class="lg-vlist">{"".join(rows)}</ol></nav>')


# --- Passage pages (/<book>/<chapter>/<a>-<b>/) -------------------------------
#
# A passage is a section of the Open Word Bible under one of its headings
# ("The wedding at Cana", John 2:1-12): what people search for by name. Its
# page is a contents of every excerpt on it, each opening with its first
# words and linking to the verse page where it is printed in full, so each
# excerpt's text still lives on one page.

@functools.lru_cache(maxsize=None)
def book_sections(book, chapters):
    """[(heading, (chapter, verse), (chapter, verse))] for a book, from its
    headings: each runs to the verse before the next heading, or to the next
    heading's verse when that heading falls inside a verse (John 12:36b)."""
    heads = []
    for c in range(1, chapters + 1):
        path = os.path.join(ROOT, "bible", "owb", "en", f"{book}.{c}.json")
        if not os.path.exists(path):
            continue
        for r in load(path)["records"]:
            if r["heading"]:
                _b, rc, rv, part = r["id"].split(".")
                key = (int(rc), int(rv), part)
                if key not in [h[0] for h in heads]:
                    heads.append((key, default_wording(r["heading"])))
    heads.sort()
    out = []
    for i, ((c, v, _p), heading) in enumerate(heads):
        if i + 1 < len(heads):
            nc, nv, npart = heads[i + 1][0]
            if npart != "s1":
                end = (nc, nv)
            elif nv > 1:
                end = (nc, nv - 1)
            else:
                end = (nc - 1, max(chapter_verses(book, nc - 1)))
        else:
            end = (chapters, max(chapter_verses(book, chapters)))
        out.append((heading, (c, v), end))
    return tuple(out)


def passage_url(book, start, end):
    (c, v), (ec, ev) = start, end
    tail = f"{ev}" if ec == c else f"{ec}.{ev}"
    return f"/{book.lower()}/{c}/{v}-{tail}/"


def passage_ref(lib, book, start, end):
    (c, v), (ec, ev) = start, end
    name = lib.books[book]["en"]
    return f"{one(name)} {c}:{v}–{ev}" if ec == c else f"{name} {c}:{v}–{ec}:{ev}"


def in_passage(lib, book, start, end):
    """[(work, [excerpts])] on a passage, in the reader's order of works and
    each work's own order: every excerpt that begins in it, and one that
    began before it and runs into it."""
    lo, hi = start, end
    by_work, seen = {}, set()
    for ch in range(start[0], end[0] + 1):
        for c in lib.comments_in(book, ch):
            _, sc, sv = ref_parts(c["start"])
            _, ec, ev = ref_parts(c["end"])
            if (sc, sv) <= hi and (ec, ev) >= lo and c["id"] not in seen:
                seen.add(c["id"])
                by_work.setdefault(c["work"], []).append(c)
    return [(w, sorted(by_work[w], key=order_key)) for w in lib.ordered_works(by_work)]


@functools.lru_cache(maxsize=1)
def parallel_sets():
    """Calvin's Harmony's sets of Gospel parallels (library/parallels.json,
    scripts/find_parallels.py)."""
    path = os.path.join(ROOT, "library", "parallels.json")
    return load(path)["sets"] if os.path.exists(path) else []


def parallels_of(lib, book, start, end):
    """The same words in the other Gospels, as the Harmony sets them side by
    side: [{book, start, end, ref, href, voices, excerpts}] for each Gospel
    that has commentary there, the passages of one Gospel joined into one."""
    lo, hi = start, end
    found = {}
    for st in parallel_sets():
        if not any(p[0] == book and (p[1], p[2]) <= hi and (p[3], p[4]) >= lo for p in st["passages"]):
            continue
        for b, c1, v1, c2, v2 in st["passages"]:
            if b == book:
                continue
            for got in found.setdefault(b, []):
                # Join a range that touches one already found (Matthew 24:29-31 and 24:32-36).
                if (c1, v1) <= (got[1][0], got[1][1] + 1) and (c2, v2) >= (got[0][0], got[0][1] - 1):
                    got[0], got[1] = min(got[0], (c1, v1)), max(got[1], (c2, v2))
                    break
            else:
                found[b].append([(c1, v1), (c2, v2)])
    out = []
    for b in found:
        if b not in lib.books:
            continue
        for s_, e_ in found[b]:
            voices = in_passage(lib, b, s_, e_)
            if not voices:
                continue
            href = build_more.passage_href(lib, b, s_, e_)
            out.append({"book": b, "start": s_, "end": e_, "voices": len(voices), "excerpts": sum(len(cs) for _w, cs in voices),
                        "ref": passage_ref(lib, b, s_, e_) if s_ != e_ else verse_ref(lib, b, *s_), "href": href})
    return sorted(out, key=lambda x: -x["voices"])


# A passage page longer than this is not built (review item 23): a section
# heading followed by none for chapters on end (Proverbs 10-22) or Psalm
# 119's 176 verses made pages of half a megabyte. Its verses are still read
# in the chapter reader and on their verse pages.
PASSAGE_MAX_CHAPTERS = 2
PASSAGE_MAX_VERSES = 100


@functools.lru_cache(maxsize=None)
def passage_too_long(book, start, end):
    if end[0] - start[0] + 1 > PASSAGE_MAX_CHAPTERS:
        return True
    n = sum(1 for ch in range(start[0], end[0] + 1) for v in chapter_verses(book, ch) if start <= (ch, v) <= end)
    return n > PASSAGE_MAX_VERSES


def passages_with_commentary(lib, book):
    """The sections of a book that have commentary, with their excerpts:
    worked out once a book, since every link to a passage asks."""
    done = lib.__dict__.setdefault("_passages", {})
    if book not in done:
        done[book] = _passages_with_commentary(lib, book)
    return done[book]


def _passages_with_commentary(lib, book):
    out = []
    sections = book_sections(book, lib.books[book]["chapters"])
    spans = {(start, end) for _h, start, end in sections}
    # A traditional name that spans several sections (the Prodigal Son,
    # Luke 15:11-32, is two headings) gets a page of its own, named so.
    extra = [(name, start, end) for name, _slug, start, end in named_passages(book) if (start, end) not in spans]
    for heading, start, end in sorted(sections + tuple(extra), key=lambda x: (x[1], x[2])):
        if passage_too_long(book, start, end):
            continue
        voices = in_passage(lib, book, start, end)
        if voices:
            out.append((heading, start, end, voices))
    return out


def section_heading(lib, ref):
    """The heading of the Open Word Bible section a verse falls in."""
    book, chapter, verse = scripture.parse(ref)
    if book not in lib.books:
        return None
    return next((h for h, start, end in book_sections(book, lib.books[book]["chapters"]) if start <= (chapter, verse) <= end), None)


def named_passages(book):
    """[(name, slug or None, (chapter, verse), (chapter, verse))]: the
    traditional names of a book's passages (library/names.json)."""
    out = []
    for x in NAMES["passages"]:
        a, b = x["ref"].split("-")
        ba, ca, va = scripture.parse(a)
        _bb, cb, vb = scripture.parse(b)
        if ba == book:
            out.append((x["name"], x.get("slug"), (ca, va), (cb, vb)))
    return out


def passage_name(book, start, end):
    """A passage's traditional name, where it has one ("The Prodigal Son")."""
    return next((name for name, _slug, s, e_ in named_passages(book) if (s, e_) == (start, end)), None)


def excerpt_href(lib, c):
    """Where an excerpt is printed in full: its verse page, or its place on
    its work's chapter page when it has none (one that crosses a chapter)."""
    b, ch, v = ref_parts(c["start"])
    if (b, ch, v) in lib.voices_on and c["work"] in lib.voices_on[(b, ch, v)] and ref_parts(c["end"])[1] == ch:
        return f'{verse_url(b, ch, v)}#{c["id"]}'
    return f'{work_chapter_url(c["work"], b, ch)}#{c["id"]}'


def occasion_text(occasion, field, **values):
    """An occasion's own wording for field, or the shared one, which names it."""
    own = CATALOG
    for part in (occasion + "." + field).split("."):
        own = own.get(part) if isinstance(own, dict) else None
    return own.format(**values) if own else t("occasions." + field, name=t(occasion + ".name"), **values)


def occasions(lib):
    """[(id, book, start, end, voices)] for each reading in library/occasions.json, in the church year's order."""
    out = []
    for o in load(os.path.join(ROOT, "library", "occasions.json"))["occasions"]:
        book, sc, sv = ref_parts(o["start"])
        _b, ec, ev = ref_parts(o["end"])
        out.append((o["id"], book, (sc, sv), (ec, ev), in_passage(lib, book, (sc, sv), (ec, ev))))
    return out


# The calendars a reading can be given by (library/occasions.json "readings").
CALENDARS = ("rcl", "roman", "bcp", "orthodox")


def occasion_dates(o, years):
    """The dates an occasion falls on in the given years (Western reckoning)."""
    out = []
    for y in years:
        if "fixed" in o["when"]:
            m, d = o["when"]["fixed"].split("-")
            day = datetime.date(y, int(m), int(d))
            easter = easter_day(y)
            # A feast that falls from Palm Sunday to the Second Sunday of
            # Easter is kept on the Monday after that Sunday (the Annunciation).
            if o["when"].get("holy_week") and easter - datetime.timedelta(days=7) <= day <= easter + datetime.timedelta(days=7):
                day = easter + datetime.timedelta(days=8)
            out.append(day)
        else:
            out.append(easter_day(y) + datetime.timedelta(days=o["when"]["easter"]))
    return out


def readings_page(lib):
    """/readings/: the days of the church year Logia has a Gospel page for,
    in the year's order, each with the reading each calendar gives. The days
    carry their dates for three years, so web/logia.js can put the next one
    first; a row of calendars shows one calendar's readings."""
    data = {o["id"]: o for o in load(os.path.join(ROOT, "library", "occasions.json"))["occasions"]}
    year = datetime.date.today().year
    rows = []
    for oid, book, start, end, voices in occasions(lib):
        o = data[oid]
        key = f"occasions.{oid}"
        n = sum(len(cs) for _w, cs in voices)
        dates = " ".join(d.isoformat() for d in occasion_dates(o, (year - 1, year, year + 1)))
        cals = " ".join(o.get("readings", {}))
        by = "".join(f'<li data-cal="{c}"><b>{e(t("occasions.cal_" + c))}</b> {e(r)}</li>' for c, r in o.get("readings", {}).items())
        rows.append(f'<li class="lg-reading" data-dates="{dates}" data-cals="{cals}"><a href="{e(t(key + ".path"))}"><b>{e(t(key + ".name"))}</b> '
                    f'<span>{e(passage_ref(lib, book, start, end))} · {e(t(key + ".season"))} · {e(t("passage.n_excerpts", n=n))}</span></a>'
                    f'<span class="lg-reading-date" hidden></span><ul class="lg-reading-cals">{by}</ul></li>')
    chips = (f'<button type="button" class="cx-chip" data-cal="" aria-pressed="true">{e(t("occasions.cal_all"))}</button>'
             + "".join(f'<button type="button" class="cx-chip" data-cal="{c}" aria-pressed="false">{e(t("occasions.cal_" + c))}</button>'
                       for c in CALENDARS if any(c in o.get("readings", {}) for o in data.values())))
    body = f"""
<header class="page-head"><p class="eyebrow">{e(t("occasions.eyebrow"))}</p>
<h1>{e(t("occasions.index_heading"))}</h1><p class="dek">{e(t("occasions.index_dek"))}</p></header>
{sundays_block(lib)}
<section class="lg-block" id="great-days"><h2>{e(t("occasions.john_heading"))}</h2>
<p class="lg-reading-next" hidden data-next="{e(t("occasions.next"))}"></p>
<p class="lg-ics"><a class="button ghost" href="/readings.ics" download>{icon("list", 16)} {e(t("occasions.ics_link"))}</a>
<span class="lg-quiet">{e(t("occasions.ics_note", url=SITE_URL.replace("https://", "webcal://") + "/readings.ics"))}</span>
<a href="/readings.xml">{e(t("occasions.feed_link"))}</a></p>
<div class="lg-cal-pick" role="group" aria-label="{e(t("occasions.cal_label"))}"><span class="lg-quiet">{e(t("occasions.cal_label"))}</span>{chips}</div>
<ul class="lg-people lg-wide lg-readings">{"".join(rows)}</ul>
<p class="lg-quiet">{e(t("occasions.index_note"))}</p>
<p><a class="lg-more" href="/holy-week/">{e(t("holy_week.heading"))} {icon("arrow", 15)}</a></p>
<p><a class="lg-more" href="/jhn/lent/">{e(t("plan.heading", book=lib.books["JHN"]["en"], n=40))} {icon("arrow", 15)}</a></p>
<p><a class="lg-more" href="/plans/">{e(t("nav.plans"))}: {e(t("nav.plans_note"))} {icon("arrow", 15)}</a></p></section>"""
    return page(lib, t("occasions.index_heading"), body, "/readings/", current="/read/", head_title=t("occasions.index_head_title"),
                description=t("occasions.index_description"),
                ld=(breadcrumbs((t("occasions.eyebrow"), "/readings/")),))


def passage_page(lib, book, heading, start, end, voices, occasion=None):
    """A passage's page: its Bible text, then each commentator's excerpts on
    it, opening with their first words. occasion, when given, is the key in
    i18n/en.json of a reading the page is built for ("occasions.christmas")."""
    name = lib.books[book]["en"]
    ref = passage_ref(lib, book, start, end)
    authors = [lib.author_of(w) for w, _cs in voices]
    names = [short_name(a) for a in authors]
    n = sum(len(cs) for _w, cs in voices)
    lines = []
    for ch in range(start[0], end[0] + 1):
        plain = chapter_plain(book, ch)
        lo = start[1] if ch == start[0] else 1
        hi = end[1] if ch == end[0] else max(chapter_verses(book, ch))
        for v in range(lo, hi + 1):
            if plain.get(v):
                num = (f'<a href="{verse_url(book, ch, v)}">{v if ch == start[0] else f"{ch}:{v}"}</a>'
                       if (book, ch, v) in lib.voices_on else str(v))
                lines.append(f'<sup>{num}</sup> {e(plain[v])}')
    text_html = (f'<blockquote class="lg-vtext lg-ptext"><p>{" ".join(lines)}</p></blockquote>' if lines
                 else f'<p class="lg-gap">{e(t("passage.not_in_text", ref=ref))}</p>')
    sections, toc = [], []
    for (wid, cs), a in zip(voices, authors):
        w = lib.works[wid]
        rows = []
        for c in cs:
            b, sc, sv = ref_parts(c["start"])
            _, ec, ev = ref_parts(c["end"])
            on = verse_ref(lib, b, sc, sv) if (sc, sv) == (ec, ev) else scripture.label(c["start"], c["end"])
            head = f' <span class="lg-quiet">{e(c["heading"])}</span>' if c["heading"] else ""
            rows.append(f'<li><p class="lg-ex-ref"><a href="{excerpt_href(lib, c)}"><b>{e(on)}</b></a>{head}</p>'
                        f'<div><p>{e(snippet(c["text"], 40))}</p></div></li>')
        meta = (f'<p class="lg-vmeta">{e(a["dates"])} · '
                f'{e(a["tradition"])} · <i>{e(w["title"])}</i> · {e(t("passage.n_excerpts", n=len(cs)) if len(cs) != 1 else t("passage.one_excerpt"))}</p>')
        sections.append(f'<section class="lg-voice" id="{wid}">{voice_head(a, ref)}'
                        f'{meta}<ul class="lg-excerpts">{"".join(rows)}</ul></section>')
        toc.append(f'<a href="#{wid}">{e(short_name(a))}</a>')
    lead = t("passage.lead", n=n, ref=ref, k=len(authors), first=authors[0]["name"], first_dates=authors[0]["dates"],
             last=authors[-1]["name"], last_dates=authors[-1]["dates"]) if len(authors) > 1 else \
        t("passage.lead_one", n=n, ref=ref, name=authors[0]["name"], dates=authors[0]["dates"])
    known = passage_name(book, start, end) if not occasion else None
    shown_as = heading if not known or known == heading else t("passage.known_as", name=known, heading=heading)
    title = f"{shown_as} ({ref})"
    path = passage_url(book, start, end)
    eyebrow = (f'<a href="/{book.lower()}/">{e(name)}</a> · <a href="{chapter_url(book, start[0])}">'
               f'{e(t("chapter.eyebrow", chapter=start[0]))}</a> · <a href="/{book.lower()}/#passages">{e(t("passage.eyebrow"))}</a>')
    intro = ""
    if occasion:
        path = t(occasion + ".path")
        title = occasion_text(occasion, "heading", ref=ref)
        eyebrow = (f'<a href="/readings/">{e(t("occasions.eyebrow"))}</a> · {e(t(occasion + ".season"))}')
        intro = f'<p class="dek">{e(t(occasion + ".intro", ref=ref))}</p>'
    crumbs = ([("Logia", "/"), (t("occasions.eyebrow"), "/readings/"), (title, path)] if occasion
              else [("Logia", "/"), (name, f"/{book.lower()}/"), (heading, path)])
    shown = names[:3]
    title_names = name_list(shown) if len(names) <= 3 else t("verse.title_more", names=", ".join(shown), n=len(names) - 3)
    head_title = (occasion_text(occasion, "title", ref=ref, names=title_names) if occasion
                  else t("passage.title", heading=known or heading, ref=ref)) + " · Logia"
    description = (occasion_text(occasion, "description", ref=ref, n=n, names=name_list(names)) if occasion
                   else t("passage.description", heading=known or heading, ref=ref, n=n, names=name_list(names)))
    body = f"""
<article class="lg-verse lg-passage">
<header class="page-head"><p class="eyebrow">{eyebrow}</p>
<h1>{e(title)}</h1>{intro}
{text_html}
<p class="lg-quiet">{t("verse.bible_credit", link=f'<a href="{OWB_SITE}{chapter_url(book, start[0])}" rel="noopener">Open Word Bible</a>')}</p>
<p class="dek lg-vlead">{e(lead)}</p>{sundays_line(passage_keys(book, start, end)) if not occasion else ""}<p class="lg-print-row"><button type="button" class="lg-linkish" data-print hidden>{e(t("topic.print_handout"))}</button></p>
<nav class="lg-chbar" aria-label="{e(t("verse.contents"))}">{"".join(toc)}</nav>
{compare_dialog(title) if len(toc) > 1 else ""}</header>
<section class="lg-block" id="voices"><h2>{e(t("verse.voices", ref=ref))}</h2>
<p class="lg-quiet">{e(t("passage.how"))}</p>{"".join(sections)}</section>
<p class="lg-block"><a class="lg-more" href="{chapter_url(book, start[0])}#v{start[1]}">{e(t("verse.open_chapter", chapter=f"{one(name)} {start[0]}"))} {icon("arrow", 15)}</a></p>
</article>
<script type="application/ld+json">{breadcrumbs_ld(crumbs)}</script>"""
    whole = whole_chapter(book, start, end) and not occasion
    # What the page is about: the passage, as a part of its book of the Bible.
    about = {"@context": "https://schema.org", "@type": "WebPage", "name": title, "url": SITE_URL + path, "inLanguage": LANG,
             "isAccessibleForFree": True, "about": {"@type": "CreativeWork", "name": ref, "isPartOf": {"@type": "Book", "name": name}}}
    return page(lib, title, body, path, current="/read/", description=description, head_title=head_title,
                canonical_path=chapter_url(book, start[0]) if whole else None, ld=() if whole else (about,))


def passage_keys(book, start, end):
    """Every verse of a passage: [(book, chapter, verse)]."""
    return [(book, ch, v) for ch in range(start[0], end[0] + 1) for v in chapter_verses(book, ch) if start <= (ch, v) <= end]


def whole_chapter(book, start, end):
    """Whether a passage is one whole chapter (most psalms), so that its page
    repeats the chapter's."""
    if start[0] != end[0]:
        return False
    vs = chapter_verses(book, start[0])
    return start[1] <= min(vs) and end[1] >= max(vs)


def passage_list(lib, book, chapter=None):
    """The passages of a book (or one chapter) with commentary, as links."""
    rows = []
    for heading, start, end, voices in passages_with_commentary(lib, book):
        if chapter is not None and not (start[0] <= chapter <= end[0]):
            continue
        n = sum(len(cs) for _w, cs in voices)
        known = passage_name(book, start, end)
        rows.append(f'<li><a href="{passage_url(book, start, end)}"><b>{e(known if known and known != heading else heading)}</b> '
                    f'<span>{e(passage_ref(lib, book, start, end))} · {e(t("passage.n_voices", n=len(voices)) if len(voices) != 1 else t("passage.one_voice"))} · '
                    f'{e(t("passage.n_excerpts", n=n))}</span></a></li>')
    return "".join(rows)


def chapter_passages(lib, book, chapter):
    rows = passage_list(lib, book, chapter)
    return (f'<nav class="lg-block lg-vnav" aria-labelledby="passages"><h2 id="passages">{e(t("passage.in_chapter"))}</h2>'
            f'<ul class="lg-people lg-wide">{rows}</ul></nav>' if rows else "")


# The timeline's span (AD), and the eras drawn behind it: (era, from, to).
TIMELINE = (300, 1950)
ERA_SPANS = (("Early church", 300, 600), ("Middle Ages", 600, 1500), ("Reformation", 1500, 1650),
             ("Puritans and the 1700s", 1650, 1800), ("The 1800s", 1800, 1950))


def born(author):
    """The year an author was born, from their dates ("c. 347-407" -> 347)."""
    m = re.search(r"(\d{3,4})\s*[-–]", author["dates"])
    return int(m[1]) if m else author["died"] - 60


def timeline_fold(lib, authors=None):
    """The longest run of centuries with nobody in it, as (from, to), to be
    folded out of the timeline; None when no gap is over 400 years. The fold
    starts a century after one life ends and stops 75 years before the next
    begins, rounded to whole centuries, so it shrinks as commentators come."""
    lives = sorted((born(a), a["died"]) for a in lib.authors.values() if authors is None or a["id"] in authors)
    best, end = None, None
    for b, d in lives:
        if end is not None and b - end > 400:
            a, z = -(-(end + 100) // 100) * 100, (b - 75) // 100 * 100
            if z > a and (best is None or z - a > best[1] - best[0]):
                best = (a, z)
        end = d if end is None else max(end, d)
    return best


# How much of the timeline's width the folded centuries keep, in percent.
FOLD_WIDTH = 3.0


def timeline_scale(lib, authors=None):
    """The timeline's ends and fold, and pos(year): where a year falls on it,
    in percent of its width."""
    first = min(born(a) for a in lib.authors.values() if authors is None or a["id"] in authors)
    lo, hi = min(TIMELINE[0], first // 100 * 100), TIMELINE[1]
    fold = timeline_fold(lib, authors)
    if fold:
        fa, fb = fold
        per = (100 - FOLD_WIDTH) / ((hi - lo) - (fb - fa))

        def pos(y):
            if y <= fa:
                return (y - lo) * per
            if y < fb:
                return (fa - lo) * per + (y - fa) / (fb - fa) * FOLD_WIDTH
            return (fa - lo) * per + FOLD_WIDTH + (y - fb) * per
    else:
        pos = lambda y: (y - lo) / (hi - lo) * 100  # noqa: E731
    return lo, hi, fold, pos


def writing_span(lib, a, b, d, pos):
    """The years an author's works in Logia were first published, within
    their life, as the lifeline's thicker stroke (";--al:..;--aw:..")."""
    years = [w["published"] for w in lib.works.values() if w["author"] == a["id"]
             and isinstance(w.get("published"), int) and b <= w["published"] <= d]
    if not years:
        return ""
    lo, hi = min(years), max(years)
    return f";--al:{pos(lo):.2f};--aw:{max(pos(hi) - pos(lo), .5):.2f}"


def timeline(lib, authors=None, landmarks=False, strip=False):
    """Each commentator's lifetime (or only those of authors, by id) as a bar
    on one line of centuries, over the eras, each linking to their page, with
    every name in one column at the left. Empty centuries are folded into a
    narrow hatched strip, and on a phone the chart runs down the page. Each
    era's name over its band links to its page (web/logia.js makes it a
    filter where the page has one); landmarks adds a few dates every
    tradition knows, as thin lines; strip folds the chart away on a phone
    behind a button (the page shows its era strip instead)."""
    lo, hi, fold, pos = timeline_scale(lib, authors)
    if fold:
        fa, fb = fold
    spans = [(era, min(a, lo) if i == 0 else a, b) for i, (era, a, b) in enumerate(ERA_SPANS)]
    if fold:  # an era starting in the fold is drawn from its far side, so its name shows
        spans = [(era, fb if fa <= a < fb else a, fa if fa < b <= fb else b) for era, a, b in spans]
    bands = "".join(f'<span class="lg-tl-band" style="left:{pos(a):.2f}%;width:{pos(b) - pos(a):.2f}%">'
                    f'<a class="lg-tl-era lg-era-{ERAS.index(era)}" href="{era_url(era)}" data-era="{ERAS.index(era)}" title="{e(t("eras." + era))}">{e(t("eras_short." + era))}</a></span>'
                    for era, a, b in spans if b > a)
    if fold:
        bands += f'<span class="lg-tl-fold" style="left:{pos(fa):.2f}%;width:{FOLD_WIDTH:.2f}%" aria-hidden="true"></span>'
    marks = ""
    if landmarks:
        dates = sorted((int(y), name) for y, name in CATALOG["commentators"]["landmarks"].items())
        dates = [(y, n) for y, n in dates if lo < y < hi and not (fold and fa <= y < fb)]
        marks = "".join(f'<span class="lg-tl-mark" style="left:{pos(y):.2f}%;--lane:{i % 3}"><span>{y} {e(n)}</span></span>'
                        for i, (y, n) in enumerate(dates))
        marks = f'<div class="lg-tl-marks" aria-hidden="true">{marks}</div>' if marks else ""
    years = [y for y in range((lo // 200 + 1) * 200, hi, 200) if not (fold and fa - 100 < y < fb + 100)]
    ticks = "".join(f'<span class="lg-tl-tick" style="left:{pos(y):.2f}%">{y}</span>' for y in years)
    if fold:
        ticks += f'<span class="lg-tl-tick lg-tl-brk" style="left:{pos(fa) + FOLD_WIDTH / 2:.2f}%">≈</span>'
    rows, folded = [], False
    for a in lib.ordered_authors():
        if authors is not None and a["id"] not in authors:
            continue
        b, d = born(a), a["died"]
        if fold and not folded and b >= fb:
            folded = True
            row = "commentators.timeline_fold_row" if authors is None else "commentators.timeline_fold_row_some"
            rows.append(f'<li class="lg-tl-foldrow">{e(t(row, a=fa, b=fb))}</li>')
        rows.append(f'<li class="lg-tl-row" data-author="{a["id"]}" data-born="{b}" data-died="{d}">'
                    f'<a class="lg-tl-life lg-era-{ERAS.index(a["era"])}" href="/commentators/{a["id"]}/" '
                    f'style="--l:{pos(b):.2f};--w:{max(pos(d) - pos(b), .6):.2f}{writing_span(lib, a, b, d, pos)}">'
                    f'<span class="lg-tl-name"><b>{e(a["name"])}</b> {e(a["dates"])}</span></a></li>')
    note = (f'<span class="lg-tl-wide">{e(t("commentators.timeline_note", a=lo, b=hi))}</span>'
            f'<span class="lg-tl-narrow">{e(t("commentators.timeline_note_phone"))}</span>')
    if marks:
        note += f' <span class="lg-tl-wide">{e(t("commentators.landmarks_note"))}</span>'
    # The key to the colours, for a phone, where the bands are not drawn.
    shown = {a["era"] for a in lib.authors.values() if authors is None or a["id"] in authors}
    legend = "".join(f'<li class="lg-era-{ERAS.index(era)}"><a href="{era_url(era)}">{e(t("eras." + era))}</a></li>'
                     for era in ERAS if era in shown)
    legend = f'<ul class="lg-tl-key" aria-label="{e(t("commentators.timeline_key"))}">{legend}</ul>'
    if fold:
        key = "commentators.timeline_fold" if authors is None else "commentators.timeline_fold_some"
        note += f' <span class="lg-tl-foldnote">{e(t(key, a=fa, b=fb))}</span>'
    # Who else was alive, filled in by web/logia.js as a reader points at a life.
    alive = (f' data-alive="{e(t("commentators.alive"))}" data-alive-none="{e(t("commentators.alive_none"))}"'
             + (f' data-hide="{e(t("commentators.hide_timeline"))}"' if strip else ""))
    toggle = (f'<button type="button" class="lg-tl-toggle" aria-expanded="false" hidden>{e(t("commentators.show_timeline"))}</button>'
              if strip else "")
    return (f'<figure class="lg-tl{" lg-tl-strip" if strip else ""}{" lg-tl-marked" if marks else ""}" aria-labelledby="tl-cap"{alive}>'
            f'{legend}{toggle}<div class="lg-tl-scroll"><div class="lg-tl-in">'
            f'<div class="lg-tl-bands">{bands}</div>{marks}<span class="lg-tl-span" aria-hidden="true" hidden></span>'
            f'<ol class="lg-tl-rows">{"".join(rows)}</ol>'
            f'<div class="lg-tl-axis" aria-hidden="true">{ticks}</div></div></div>'
            f'<figcaption class="lg-quiet" id="tl-cap">{note}</figcaption>'
            f'<p class="lg-tl-alive lg-quiet" aria-live="polite"></p></figure>')


# What a card's quotation leaves off the front of a paragraph: the
# paragraph's number or verses as the edition prints them ("11.", "(1)",
# "Vv. 1, 2."), and in a
# catena the label naming whose words follow ("CHRYS.", "Jerome, ...:").
LEAD_NUMBER = re.compile(r"^(?:\(\d+\)|\d+\.|Vv?\. \d+(?:[,–-] ?\d+)*\.)\s+")
LEAD_LABEL = re.compile(r"^([A-Z]{3,})\s?[.;]\s+")
LEAD_NAME = re.compile(r"^([A-Z][A-Za-z.\- ]{1,20}?)(?:,[^:\n]{0,80})?:\s+")


def card_lead(text):
    """A paragraph as a card quotes it, and whose words it is when the
    paragraph opens with a catena's label (None when it is the author's)."""
    text = LEAD_NUMBER.sub("", text, count=1)
    m = LEAD_LABEL.match(text)
    who = CATENA_LABELS.get(m[1] + ".") if m else None
    if not who:
        m = LEAD_NAME.match(text)
        who = CATENA_NAMES.get(m[1]) if m else None
    if who and who in CATALOG["catena"]["names"]:
        return text[m.end():], t("catena.names." + who)
    return text, None


# What else a card's quotation leaves off the front: a paragraph number as
# the scan misreads it ("3&. ..."), in brackets ("[1.]"), or as "Ver. 3.",
# and a "... " where the edition skips words.
LEAD_SCAN = re.compile(r"^(?:\[\d+\.?\]|\d+\S?\.(?=\s)|Vers?\. \d+(?:[-–]\d+)?\.)\s+(?:\.\.\.\s*)?|^\.\.\.\s*")
# A paragraph the scan breaks into mid-sentence: a closing bracket early on,
# before any opening one ("Mai. ii. 6) is used").
LEAD_BROKEN = re.compile(r"^[^(\[]{0,60}[)\]]")
# A quotation at the head of a paragraph, and a short first sentence.
LEAD_QUOTE = re.compile(r'^[“"](.{2,400}?)[”"][,.;:]?\s+')
LEAD_SENTENCE = re.compile(r"^([^.?!]{1,200}[.?!])\s+")
WORD = re.compile(r"[a-z]+")


def lemma_words(lib, c):
    """The words of the verses an excerpt comments on, and of its heading."""
    b, ch, v = ref_parts(c["start"])
    _, ech, ev = ref_parts(c["end"])
    plain = lib.plain(b, ch)
    last = ev if ech == ch else max(plain, default=v)
    text = " ".join(plain.get(x, "") for x in range(v, last + 1)) + " " + (c.get("heading") or "")
    return set(WORD.findall(text.lower()))


def is_lemma(words, text, share=.7):
    """Whether a stretch of an excerpt only gives the verse: most of its
    words are the verse's own."""
    w = WORD.findall(text.lower())
    return bool(w) and sum(x in words for x in w) >= share * len(w)


def lead_of(lib, c):
    """(text, whose) a card quotes from an excerpt, or None when nothing in
    it reads as the commentator speaking. Paragraphs that only give the verse
    or a heading are passed over, a verse quoted or named at the head of a
    paragraph is left off, and a paragraph the scan breaks into mid-sentence
    is not used. Every word is the source's: only where it starts changes."""
    words = lemma_words(lib, c)
    paras = [p.strip() for p in c["text"].split("\n\n") if p.strip()]
    for i, p in enumerate(paras):
        if i == 0 and len(paras) > 1 and len(p.split()) < 30:
            continue                                   # the verse or a heading over the comment
        text, who = card_lead(p)
        text = LEAD_SCAN.sub("", text, count=1)
        whole = LEAD_QUOTE.match(text + " ")
        if whole and whole.end() >= len(text):
            continue                                   # the paragraph is one quotation: the verse
        m = LEAD_QUOTE.match(text)
        if m and is_lemma(words, m[1]):
            rest = text[m.end():].lstrip("—–- ")
            if rest[:1].isupper() or rest[:1] in "“\"":
                text = rest
        m = LEAD_SENTENCE.match(text)
        if m and len(m[1].split()) <= 30 and is_lemma(words, m[1], .8):
            rest = text[m.end():].lstrip("—–- ")
            if rest[:1].isupper() or rest[:1] in "“\"":
                text = rest
        if len(text.split()) < 8 or LEAD_BROKEN.match(text):
            continue
        return text, who
    return None


def first_lead(lib, comments, tries=40):
    """The first excerpt of comments with a lead (see lead_of), as
    (excerpt, text, whose); the first excerpt as it stands if none has."""
    for c in comments[:tries]:
        lead = lead_of(lib, c)
        if lead:
            return (c, *lead)
    if not comments:
        return None
    c = comments[0]
    paras = [p for p in c["text"].split("\n\n") if p.strip()]
    return (c, *card_lead(paras[1] if len(paras) > 1 and len(paras[0].split()) < 30 else paras[0]))


def card_snippet(text, words=22):
    """A lead's first words, the cut made clean: no comma or dash before the
    ellipsis ("earth,…" reads "earth…")."""
    out = snippet(text, words)
    return out[:-1].rstrip(",;:—–- ") + "…" if out.endswith("…") else out


def name_initials(a):
    """The two letters on a commentator's round mark: their monogram (see
    monograms), or "JC" for John Chrysostom, the first and last capitals of
    the name, for anyone without one."""
    if a.get("mono"):
        return a["mono"]
    caps = "".join(w[0] for w in a["name"].replace(".", " ").split() if w[0].isupper())
    return caps[0] + caps[-1] if len(caps) > 1 else caps


def monograms(lib):
    """{author: two letters}, from the name each is known by ("Ba" for Basil,
    "Ca" for Calvin), no two alike: in the order they lived, a later one whose
    first two letters are taken pairs the first with the next free letter
    ("Bl" for Bellarmine after Bernard's "Be")."""
    out, taken = {}, set()
    for a in lib.ordered_authors():
        name = short_name(a)
        mono = next((name[0] + x.lower() for x in name[1:] if x.isalpha() and name[0] + x.lower() not in taken), None)
        if mono:
            out[a["id"]] = mono
            taken.add(mono)
    return out


# The verse the commentators page hears every voice on first: the opening
# of John, where most of them begin. The page offers others (voice_verses).
VOICES_VERSE = "JHN.1.1"


def one_verse(lib, ref=VOICES_VERSE, hid="ov-h"):
    """Every commentator on one verse, in the order they lived: the first
    words of the excerpt that comments most closely on it, linked to the
    whole excerpt, and a link to read them side by side in the reader."""
    rows = heard_on(lib, ref)
    if len(rows) < 2:
        return ""
    book, chapter, verse = ref_parts(ref)
    label = f'{cname(lib, book)} {chapter}:{verse}'
    text = plain_verses(lib.bible(book, chapter)).get(verse, "")
    href = chapter_url(book, chapter) + f"#v{verse}"
    return (f'<h2 id="{hid}">{e(t("commentators.one_verse", n=len(rows), ref=label))}</h2>'
            f'<p class="lg-quiet">{e(t("commentators.one_verse_note"))}</p>'
            f'<blockquote class="lg-ov-verse"><p>{e(text)}</p></blockquote><ol class="lg-ov-list">{"".join(rows.values())}</ol>'
            f'<p><a class="lg-more" href="{href}">{e(t("commentators.one_verse_all", ref=label))} {icon("arrow", 15)}</a></p>')


def heard_on(lib, ref):
    """{author: their row} for one_verse: each commentator on ref."""
    book, chapter, verse = ref_parts(ref)
    if (book, chapter) not in lib.chapters:
        return {}
    rows = {}
    for a in lib.ordered_authors():
        works = {w for w, x in lib.works.items() if x["author"] == a["id"]}
        c = first_on(lib, works, ref)
        if not c:
            continue
        lead = lead_of(lib, c)
        if not lead:
            paras = [p for p in c["text"].split("\n\n") if p.strip()]
            lead = card_lead(paras[1] if len(paras) > 1 and len(paras[0].split()) < 30 else paras[0])
        lead, quoted = lead
        who = f' <span class="lg-ov-quoted">{e(t("commentators.quoted", name=quoted, author=short_name(a)))}</span>' if quoted else ""
        rows[a["id"]] = (f'<li class="lg-era-{ERAS.index(a["era"])}"><p class="lg-ov-who"><a href="/commentators/{a["id"]}/">'
                         f'<b>{e(a["name"])}</b></a> <span>{e(a["dates"])}</span></p>'
                         f'<p class="lg-ov-text"><a href="{excerpt_href(lib, c)}">{in_quotes(card_snippet(lead, 30))}</a>{who}</p></li>')
    return rows


def voice_verses(lib, most=6):
    """The verses the commentators page offers to hear every voice on: John
    1:1 first, then, from the first verse of each book in the library, the
    one that brings in the most commentators not yet heard, until each is
    heard once or there are most of them; in Bible order."""
    canon = list(lib.books)
    firsts = [f"{b}.1.1" for b in canon if (b, 1) in lib.chapters]
    heard, picked = {}, []
    for ref in [VOICES_VERSE] + firsts:
        if ref not in heard:
            heard[ref] = set(heard_on(lib, ref))
    picked.append(VOICES_VERSE)
    have = set(heard[VOICES_VERSE])
    while len(picked) < most:
        ref = max((r for r in firsts if r not in picked and len(heard[r]) >= 2),
                  key=lambda r: (len(heard[r] - have), len(heard[r])), default=None)
        if not ref or not heard[ref] - have:
            break
        picked.append(ref)
        have |= heard[ref]
    return sorted(picked, key=lambda r: (canon.index(ref_parts(r)[0]), ref_parts(r)[1], ref_parts(r)[2]))


def voices_section(lib):
    """one_verse for each of voice_verses, as tabs (one after another without
    script), John 1:1 open first."""
    refs = [r for r in voice_verses(lib) if heard_on(lib, r)]
    if not refs:
        return ""
    if len(refs) == 1:
        return f'<section class="lg-block lg-ov" aria-labelledby="ov-h">{one_verse(lib, refs[0])}</section>'
    tabs, panels = "", ""
    for ref in refs:
        b, ch, v = ref_parts(ref)
        key = ref.lower().replace(".", "-")
        on = ref == VOICES_VERSE
        tabs += (f'<button type="button" role="tab" id="tab-{key}" aria-controls="ov-{key}" aria-selected="{"true" if on else "false"}">'
                 f'{e(cname(lib, b))} {ch}:{v}</button>')
        panels += f'<div id="ov-{key}" role="tabpanel" aria-labelledby="tab-{key}">{one_verse(lib, ref, "ovh-" + key)}</div>'
    return (f'<section class="lg-block lg-ov" aria-label="{e(t("commentators.voices_label"))}">'
            f'<div class="lg-tabs lg-ov-tabs" role="tablist" aria-label="{e(t("commentators.voices_label"))}" hidden>{tabs}</div>{panels}</section>')


def bio_line(author, most=16):
    """The first clause of a commentator's biography, for a card: up to the
    first full stop or semicolon, and if that is long, to the last comma
    within most words ("Bishop of Caesarea in Cappadocia from 370")."""
    text = (author.get("bio") or "").split("\n\n")[0]
    text = re.split(r";\s|(?<![A-Z])(?<!\bSt)(?<!\bc)\.\s+(?=[A-Z])", text + " ", maxsplit=1)[0].strip().rstrip(".")
    words = text.split()
    if len(words) > most:
        head = " ".join(words[:most])
        cut = head.rfind(",")
        text = head[:cut] if cut > 20 else head.rstrip(",;:") + "…"
    return text


def tradition_tag(tradition):
    """A tradition as a tag, the part in brackets lighter:
    "Roman Catholic (Jesuit)" -> Roman Catholic <span>Jesuit</span>."""
    m = re.match(r"^(.*?) \((.*)\)$", tradition)
    inner = f'{e(m[1])} <span>{e(m[2])}</span>' if m else e(tradition)
    return f'<span class="lg-trad" title="{e(tradition)}">{inner}</span>'


# The commentators the page suggests to a newcomer, one from the early
# church, one Catholic and one Protestant: an editor's choice, to change here.
FIRST_VOICES = (("chrysostom", "early"), ("haydock", "catholic"), ("henry", "protestant"))


def book_list(lib, books):
    """"John, Matthew, Romans and Hebrews": books in Bible order, in words."""
    names = [lib.books[b]["en"] for b in sorted(books, key=list(lib.books).index)]
    return names[0] if len(names) == 1 else t("commentators.and_list", first=", ".join(names[:-1]), last=names[-1])


def card_size(words, n):
    """How much of a commentator there is: excerpts and words, then the hours
    it takes to read them all at 200 words a minute and, when that is long,
    the minutes a day that would read them in a year."""
    hours = words / WORDS_PER_MINUTE / 60
    size = t("commentators.size", n=f"{n:,}", words=f"{round(words, -3):,}")
    if hours < .75:
        time = t("commentators.hours_less")
    else:
        time = t("commentators.hours", n=round(hours))
        if hours >= 50:                     # ten minutes a day or more
            time += " · " + t("commentators.pace", n=round(hours * 60 / 365))
    return (f'<span class="lg-size">{e(size)}</span>'
            f'<span class="lg-size">{e(time)}</span>')


def commentators_page(lib):
    # Each commentator as a card in one grid: their initials in their era's
    # colour, dates and tradition, who they were, where they sit in history,
    # the first words of their first excerpt, the language they wrote in,
    # how much of them there is and how much of each book they cover.
    verses = {}
    for c in lib.comments:
        b, ch, v = ref_parts(c["start"])
        _, ech, ev = ref_parts(c["end"])
        for x in lib.verses(b, ch):
            if v <= x and (ech != ch or x <= ev):
                verses.setdefault(lib.works[c["work"]]["author"], {}).setdefault(b, set()).add((ch, x))
    book_verses = {b: sum(len(lib.verses(b, ch)) for bb, ch in lib.chapters if bb == b) for b, _c in lib.coverage()}
    canon = list(lib.books)
    lo, hi, _fold, _pos = timeline_scale(lib)
    cards, seen_era, leads = [], set(), {}
    for a in lib.ordered_authors():
        era = ERAS.index(a["era"])
        mine = sorted((c for c in lib.comments if lib.works[c["work"]]["author"] == a["id"]), key=order_key)
        works = lib.ordered_works({c["work"] for c in mine})
        mybooks = sorted(verses.get(a["id"], {}), key=canon.index)

        # The quotation: from the first excerpt that reads as them speaking,
        # and for each book, from that book (shown when a reader picks it).
        def quote(comments, book="", a=a):
            got = first_lead(lib, comments)
            if not got:
                return "", None
            c, lead, quoted = got
            on = t("commentators.on", ref=scripture.label(c["start"], c["end"]))
            who = (f'<span class="lg-pq-who">{e(t("commentators.quoted", name=quoted, author=short_name(a)))}</span>'
                   if quoted else "")
            return (f'<figure class="lg-pq" data-book="{book}"{" hidden" if book else ""}>'
                    f'<blockquote><p>{e(card_snippet(lead))}</p></blockquote>'
                    f'<figcaption>{who}<span>{e(on)}</span></figcaption></figure>'), c
        main, first = quote(mine)
        leads[a["id"]] = first
        alt = "".join(quote([c for c in mine if c["start"].startswith(b + ".")], b)[0]
                      for b in mybooks if len(mybooks) > 1)
        # Coverage of each book: the three it covers most, in Bible order,
        # then the rest behind "+n more books". Each names the book, links to
        # its map on their page, and to read them on it from the start.
        first_in = {}
        for c in mine:
            first_in.setdefault(ref_parts(c["start"])[0], c)
        rows = {}
        for b in mybooks:
            n, total = len(verses[a["id"]][b]), book_verses[b]
            text = (t("commentators.coverage_all", book="{book}") if n == total
                    else t("commentators.coverage", book="{book}", n=f"{n:,}", total=f"{total:,}"))
            text = e(text).replace("{book}", f'<a href="/commentators/{a["id"]}/#map-{b.lower()}">{e(lib.books[b]["en"])}</a>')
            fc = first_in[b]
            read = work_chapter_url(fc["work"], b, ref_parts(fc["start"])[1])
            rows[b] = (f'<li class="lg-cov{" lg-cov-all" if n == total else ""}" data-book="{b}">'
                       f'<span class="lg-meter"><span style="width:{100 * n / total:.0f}%"></span></span>'
                       f'<span class="lg-cov-line"><span>{text}</span>'
                       f'<a class="lg-cov-read" href="{read}" aria-label="{e(t("commentators.read_book", name=short_name(a), book=lib.books[b]["en"]))}">'
                       f'{e(t("commentators.read_short"))}</a></span></li>')
        top = sorted(sorted(mybooks, key=lambda b: -len(verses[a["id"]][b]) / book_verses[b])[:3], key=canon.index)
        rest = [b for b in mybooks if b not in top]
        cov = f'<ul class="lg-covs">{"".join(rows[b] for b in top)}</ul>' if top else ""
        if rest:
            cov += (f'<details class="lg-cov-more"><summary>{e(t("commentators.more_books", n=len(rest)))}'
                    f'<span> · {e(book_list(lib, rest))}</span></summary><ul class="lg-covs">{"".join(rows[b] for b in rest)}</ul></details>')
        words = sum(len(c["text"].split()) for c in mine)
        size = card_size(words, len(mine)) if mine else ""
        langs = " · ".join(dict.fromkeys(lib.works[w]["original_language"] for w in works))
        b0, d0 = born(a), a["died"]
        when = (f'<span class="lg-when" aria-hidden="true" style="--l:{(b0 - lo) / (hi - lo) * 100:.2f};'
                f'--w:{max((d0 - b0) / (hi - lo) * 100, 1):.2f}"></span>')
        bio = bio_line(a)
        star = (f' <a class="lg-ai-dot" href="/ai/" title="{e(t("ai.mark_draft_title"))}" aria-label="{e(t("ai.mark_draft"))}">{AI_DRAFT}</a>'
                if a.get("bio_status") == "ai_draft" else "")
        bio = f'<p class="lg-card-bio">{e(bio)}{star}</p>' if bio else ""
        go = ""
        if first:
            ref = scripture.label(first["start"], first["end"])
            go = (f'<a class="lg-card-go" href="{excerpt_href(lib, first)}">'
                  f'{e(t("commentators.read_on", name=short_name(a), ref=ref))} {icon("arrow", 15)}</a>')
        books_short = (lib.books[mybooks[0]]["en"] if len(mybooks) == 1
                       else t("commentators.n_books", n=len(mybooks)))
        anchor = f' id="era-{ERA_SLUGS[a["era"]]}"' if a["era"] not in seen_era else ""
        seen_era.add(a["era"])
        names = " ".join(dict.fromkeys([a["name"], short_name(a), a["id"]] + a.get("aliases", [])))
        cards.append(
            f'<li{anchor} class="lg-cmt" data-author="{a["id"]}" data-era="{era}" data-books="{" ".join(mybooks)}" data-names="{e(names)}">'
            f'<article class="lg-person lg-era-{era}">'
            f'<span class="lg-mono" aria-hidden="true">{e(name_initials(a))}</span>'
            f'<div class="lg-card-body"><span class="lg-era-name">{e(t("eras." + a["era"]))}</span>'
            f'<h3 class="lg-card-name"><a href="/commentators/{a["id"]}/">{e(a["name"])}</a></h3>'
            f'<span class="lg-dates">{e(a["dates"])}<span class="lg-card-books"> · {e(books_short)}</span></span>{when}'
            f'{tradition_tag(a["tradition"])}'
            f'<button type="button" class="lg-card-more" aria-expanded="false" hidden>'
            f'<span class="sr-only">{e(t("commentators.card_more", name=a["name"]))}</span>{icon("chevron", 18)}</button>'
            f'<div class="lg-card-detail">{bio}{main}{alt}'
            f'<span class="lg-meta">{e(t("commentators.wrote_in", lang=langs))}</span>{size}{cov}{go}</div>'
            f'</div></article></li>')

    # The era strip a phone shows in place of the chart: each era's share of
    # the commentators, linked to the first of its cards.
    counts = {era: sum(a["era"] == era for a in lib.authors.values()) for era in ERAS}
    strip = "".join(f'<span class="lg-era-{i}" style="flex:{counts[era]}"></span>' for i, era in enumerate(ERAS) if counts[era])
    strip_links = "".join(f'<li class="lg-era-{i}"><a href="#era-{ERA_SLUGS[era]}">{e(t("eras." + era))} <b>{counts[era]}</b></a></li>'
                          for i, era in enumerate(ERAS) if counts[era])
    erastrip = (f'<nav class="lg-erastrip" aria-label="{e(t("commentators.eras_label"))}">'
                f'<div class="lg-erastrip-bar" aria-hidden="true">{strip}</div><ul>{strip_links}</ul></nav>')

    # Finding a voice: book chips (Old and New Testament), set over the
    # timeline so a reader sees the lives they dim, and a bar that
    # stays at the top over the cards with the eras, a name box, the book and
    # how many are shown (web/logia.js; every card is in the HTML).
    has = {a: set(bs) for a, bs in verses.items()}
    books = [b for b in lib.books if any(b in bs for bs in has.values())]

    def chip(b):
        return (f'<button type="button" aria-pressed="false" data-book="{b}">{e(lib.books[b]["en"])} '
                f'<span class="lg-chip-n">{sum(b in bs for bs in has.values())}</span></button>')
    groups = ""
    for name, part in (("old", [b for b in books if canon.index(b) < OT_BOOKS]), ("new", [b for b in books if canon.index(b) >= OT_BOOKS])):
        if part:
            groups += (f'<div class="lg-pick-group" role="group" aria-label="{e(t("testaments." + name))}">'
                       f'<span class="lg-pick-label">{e(t("testaments." + name))}</span><div class="lg-pick-row">{"".join(chip(b) for b in part)}</div></div>')
    pick = (f'<div class="lg-pick" role="group" aria-label="{e(t("commentators.filter_label"))}" hidden>'
            f'<div class="lg-pick-head"><span class="lg-pick-label">{e(t("commentators.filter_label"))}</span>'
            f'<button type="button" aria-pressed="true" data-book="">{e(t("commentators.filter_all"))} '
            f'<span class="lg-chip-n">{len(lib.authors)}</span></button></div>{groups}</div>' if len(books) > 1 else "")
    eras = "".join(f'<button type="button" class="lg-era-{i}" aria-pressed="false" data-era="{i}">{e(t("eras_short." + era))}</button>'
                   for i, era in enumerate(ERAS) if counts[era])
    options = "".join(f'<option value="{b}">{e(lib.books[b]["en"])}</option>' for b in books)
    bar = (f'<div class="lg-findbar" hidden><div class="lg-findbar-eras" role="group" aria-label="{e(t("commentators.eras_label"))}">{eras}</div>'
           f'<label class="lg-findbar-name"><span class="sr-only">{e(t("commentators.find_label"))}</span>'
           f'<input type="search" placeholder="{e(t("commentators.find_label"))}" autocomplete="off"></label>'
           f'<label class="lg-findbar-book"><span class="sr-only">{e(t("commentators.filter_label"))}</span>'
           f'<select><option value="">{e(t("commentators.filter_all"))}</option>{options}</select></label>'
           f'<span class="lg-findbar-count" aria-live="polite" data-of="{e(t("commentators.showing"))}"></span>'
           f'<button type="button" class="lg-findbar-reset" hidden>{e(t("commentators.show_all"))}</button></div>')
    none = f'<p class="lg-findnone lg-quiet" hidden>{e(t("commentators.find_none"))}</p>'
    sections = (f'<section class="lg-block lg-cmtcards" id="cards" aria-label="{e(t("commentators.cards_label"))}">{bar}'
                f'<ul class="lg-grid lg-people-grid">{"".join(cards)}</ul>{none}</section>')

    # Three places to start, for a newcomer.
    starts = ""
    for aid, kind in FIRST_VOICES:
        a, c = lib.authors.get(aid), leads.get(aid)
        if not a or not c:
            continue
        mybooks = verses.get(aid, {})
        starts += (f'<li class="lg-era-{ERAS.index(a["era"])}"><span class="lg-era-name">{e(t("commentators.new_kind." + kind))}</span>'
                   f'<a class="lg-new-name" href="/commentators/{aid}/">{e(a["name"])}</a>'
                   f'<span class="lg-new-why">{e(t("commentators.new_why." + aid))}</span>'
                   f'<span class="lg-quiet">{e(t("commentators.on", ref=book_list(lib, mybooks)))}</span>'
                   f'<a class="lg-more" href="{excerpt_href(lib, c)}">{e(t("commentators.read_on", name=short_name(a), ref=scripture.label(c["start"], c["end"])))} {icon("arrow", 15)}</a></li>')
    new_here = (f'<section class="lg-block lg-new" aria-labelledby="new-h"><h2 id="new-h">{e(t("commentators.new_title"))}</h2>'
                f'<p class="lg-quiet">{e(t("commentators.new_note"))}</p><ul class="lg-new-list">{starts}</ul></section>' if starts else "")

    body = f"""
<header class="page-head"><p class="eyebrow">{e(t("commentators.title"))}</p>
<h1>{e(t("commentators.heading"))}</h1><p class="dek">{e(t("commentators.dek"))}</p></header>
{erastrip}
{pick}
{timeline(lib, landmarks=True, strip=True)}
{coverage_grid(lib, verses, book_verses)}
{new_here}
{sections}
{voices_section(lib)}"""
    people = lib.ordered_authors()
    items = [{"@type": "ListItem", "position": i + 1, "item": {k: v for k, v in person_ld(a, lib.identifiers.get(a["id"])).items() if k != "@context"}}
             for i, a in enumerate(people)]
    return page(lib, t("commentators.title"), body, "/commentators/", current="/commentators/",
                head_title=t("commentators.index_title"),
                description=t("commentators.index_description", n=len(people), first=people[0]["name"], last=people[-1]["name"],
                              names=name_list([short_name(a) for a in people[:6]] + [t("chapter.more_names", n=len(people) - 6)])),
                ld=(breadcrumbs((t("commentators.title"), "/commentators/")),
                    {"@context": "https://schema.org", "@type": "ItemList", "name": t("commentators.heading"), "itemListElement": items}))


def coverage_grid(lib, verses, book_verses):
    """Who covers what: a row for each commentator and a column for each
    book, each square shaded by the share of the book's verses they comment
    on and linked to the map of it on their page."""
    canon = list(lib.books)
    books = sorted({b for bs in verses.values() for b in bs}, key=canon.index)
    if len(books) < 2:
        return ""
    short = CATALOG["commentators"]["book_short"]
    head = "".join(f'<th scope="col" title="{e(lib.books[b]["en"])}"><abbr title="{e(lib.books[b]["en"])}">{e(short.get(b, lib.books[b]["en"][:4]))}</abbr></th>'
                   for b in books)
    rows = ""
    for a in lib.ordered_authors():
        mine = verses.get(a["id"], {})
        if not mine:
            continue
        cells = ""
        for b in books:
            n, total = len(mine.get(b, ())), book_verses[b]
            label = t("commentators.grid_cell", name=short_name(a), book=lib.books[b]["en"], n=f"{n:,}", total=f"{total:,}")
            cells += (f'<td><a href="/commentators/{a["id"]}/#map-{b.lower()}" title="{e(label)}" aria-label="{e(label)}" '
                      f'style="--n:{20 + 80 * n / total:.0f}%"></a></td>' if n
                      else f'<td><span title="{e(t("commentators.grid_none", name=short_name(a), book=lib.books[b]["en"]))}"></span></td>')
        rows += f'<tr class="lg-era-{ERAS.index(a["era"])}"><th scope="row"><a href="/commentators/{a["id"]}/">{e(short_name(a))}</a></th>{cells}</tr>'
    return (f'<section class="lg-block" aria-labelledby="grid-h"><h2 id="grid-h">{e(t("commentators.grid_title"))}</h2>'
            f'<p class="lg-quiet">{e(t("commentators.grid_note"))}</p>'
            f'<figure class="lg-map lg-covgrid"><div class="lg-map-scroll" tabindex="0"><table><thead><tr><td></td>{head}</tr></thead>'
            f'<tbody>{rows}</tbody></table></div></figure></section>')


def reading_minutes(text):
    """Minutes to read an excerpt aloud or slowly, at about 200 words a minute."""
    return max(1, round(len(text.split()) / WORDS_PER_MINUTE))


# A commentator's verse-by-verse list longer than this keeps only its first
# chapter in the page; each other chapter's rows are a file of their own
# (<lazy>/<book>-<chapter>.html), fetched by web/logia.js when it is opened.
# Calvin's page was 5.5 MB of HTML with every chapter in it.
LAZY_LIST = 400
WORDS_PER_MINUTE = 200   # one reading speed for every time the site gives
VV_SHOWN = 4      # a book's chapters shown before "Show all", on a commentator's page


def excerpt_list(lib, comments, show_work=False, tools="", lazy=None, lazy_page=""):
    """Excerpts grouped by book and chapter, each chapter closed but the
    first. Above them, a toolbar (the go-to-verse box and a switch that opens
    or closes every chapter) and a map of the chapters, a row of numbers for
    each book, each shaded by how much is said on it. Each chapter: its
    passages and reading time, then one row per verse or range (the verse as
    the Open Word Bible has it, the excerpt's first words, where it sits in
    its work, a link to read it, and any more passages on the same verses
    folded away), and links to the chapters before and after it. lazy, a
    path, puts a long list's closed chapters in files of their own there."""
    lazy = lazy if lazy and len(comments) > LAZY_LIST else None
    out, rows = [], {}
    for c in comments:
        b, ch, v = ref_parts(c["start"])
        _, ech, ev = ref_parts(c["end"])
        rows.setdefault((b, ch), {}).setdefault((v, ech, ev), []).append(c)
    words = {k: sum(len(c["text"].split()) for cs in g.values() for c in cs) for k, g in rows.items()}
    most = max(words.values(), default=1)
    books = list(dict.fromkeys(b for b, _ch in rows))
    several = len(books) > 1
    keys = list(rows)

    def chname(b, ch):
        return f'{cname(lib, b)} {ch}'

    # The map of chapters: per book, its name and a grid of chapter numbers.
    nav = []
    for b in books:
        cells = "".join(f'<a href="#ch-{b.lower()}-{ch}" style="--depth:{8 + 32 * words[(b, ch)] / most:.0f}%" '
                        f'title="{e(t("commentators.chapter_words", chapter=chname(b, ch), n=f"{words[(b, ch)]:,}"))}" '
                        f'aria-label="{e(chname(b, ch))}">{ch}</a>' for bb, ch in keys if bb == b)
        n_ch = sum(1 for bb, _ch in keys if bb == b)
        nav.append(f'<div class="lg-chnav-book" data-book="{b}"><p class="lg-chnav-name"><b>{e(lib.books[b]["en"])}</b>'
                   f'<span class="lg-quiet">{e(t("commentators.n_chapters" if n_ch != 1 else "commentators.one_chapter", n=n_ch))}</span></p>'
                   f'<div class="lg-chnav-cells">{cells}</div></div>')
    toggle = (f'<button type="button" class="button ghost lg-ch-all" hidden data-open="{e(t("commentators.open_all"))}" '
              f'data-close="{e(t("commentators.close_all"))}">{e(t("commentators.open_all"))}</button>')
    out.append(f'<div class="lg-vv-tools">{tools}{toggle}</div>'
               f'<nav class="lg-chnav" aria-label="{e(t("commentators.chapters"))}" data-failed="{e(t("commentators.load_failed"))}">{"".join(nav)}</nav>')

    for i, ((b, ch), group) in enumerate(rows.items()):
        if several and (i == 0 or keys[i - 1][0] != b):
            if i:
                out.append("</section>")
            bworks = list(dict.fromkeys(c["work"] for (bb, _c), g in rows.items() if bb == b for cs in g.values() for c in cs))
            titles = " · ".join(f'<a href="/works/{w}/"><i>{e(lib.works[w]["title"])}</i></a>' for w in bworks)
            out.append(f'<section class="lg-vv-book" data-book="{b}"><h3 class="lg-vv-bookh">{e(lib.books[b]["en"])}'
                       f'<span class="lg-quiet">{titles}</span></h3>')
        name = chname(b, ch)
        passages = sum(len(cs) for cs in group.values())
        minutes = sum(reading_minutes(c["text"]) for cs in group.values() for c in cs)
        works = list(dict.fromkeys(c["work"] for cs in group.values() for c in cs))
        whole = (f'<p class="lg-chlink"><a href="{work_chapter_url(works[0], b, ch)}">'
                 f'{e(t("commentators.in_order", chapter=name))} {icon("arrow", 15)}</a></p>' if len(works) == 1 else "")
        count = t("commentators.passages" if passages != 1 else "commentators.one_passage", n=passages)
        # A book's first chapters show; the rest wait behind a button
        # (web/logia.js), so a long list does not run on for pages.
        n_book = sum(1 for bb, _c in keys if bb == b)
        j = sum(1 for bb, _c in keys[:i] if bb == b)
        fold = ' data-fold' if n_book > VV_SHOWN + 2 and j >= VV_SHOWN else ""
        out.append(f'<details class="lg-ch" id="ch-{b.lower()}-{ch}" data-book="{b}"{fold}{" open" if i == 0 else ""}><summary>'
                   f'<span class="lg-ch-name"><b>{e(name)}</b><span class="lg-quiet">{e(count)} · {e(t("commentators.minutes", n=minutes))}</span></span>'
                   f'<span class="lg-ch-depth" aria-hidden="true"><span style="width:{max(4, 100 * words[(b, ch)] / most):.0f}%"></span></span>'
                   f'{icon("chevron", 16, "icon lg-caret")}</summary>'
                   )
        # A chapter kept in a file of its own holds there everything in its
        # body (the link to read it in order, its rows and the steps to the
        # chapters either side); the page keeps only its summary.
        part_path = f"{lazy}{b.lower()}-{ch}.html" if lazy and i else None
        out.append(f'<div class="lg-ch-body" data-src="{part_path}"></div>' if part_path else '<div class="lg-ch-body">')
        start_rows = len(out)
        out.append(f'{whole}<ul class="lg-excerpts">')
        plain = lib.plain(b, ch)
        for (v, ech, ev), cs in group.items():
            ref = f"{ch}:{v}" + (f"–{ev}" if (ech, ev) != (ch, v) else "") if ech == ch else f"{ch}:{v}–{ech}:{ev}"
            c = cs[0]
            # The work's title only where a chapter draws on more than one.
            title = f'<p class="lg-ex-work">{e(lib.works[c["work"]]["title"])}</p>' if show_work and len(works) > 1 else ""
            h = c["heading"]
            lead = re.sub(r"^\s*\d+\.\s*", "", c["text"]).lower()
            lemma = f'<i>{e(h)}</i> ' if h and not lead.startswith(h.lower().strip(" .")) else ""
            verse = snippet(plain.get(v, ""), 24)
            verse = (f'<p class="lg-ex-verse">{e(verse)}{" …" if (ech, ev) != (ch, v) and not verse.endswith("…") else ""}</p>'
                     if verse else "")
            w = lib.works[c["work"]]
            meta = [e(locus_label(w, c["locus"]))] if c.get("locus") else []
            meta.append(e(t("commentators.minutes", n=reading_minutes(c["text"]))))
            if lib.in_full.get(c["id"]):
                go = f'<a class="lg-ex-go" href="{lib.in_full[c["id"]]}">{e(t("commentators.from_here", division=w["divisions"][0].lower()))} {icon("arrow", 14)}</a>'
            else:
                go = f'<a class="lg-ex-go" href="{excerpt_href(lib, c)}">{e(t("commentators.read_it"))} {icon("arrow", 14)}</a>'
            more = ""
            if len(cs) > 1:
                items = "".join(
                    f'<li><a href="{excerpt_href(lib, o)}">{e(snippet(o["text"], 18))}</a>'
                    f' <span class="lg-quiet">{e(t("commentators.minutes", n=reading_minutes(o["text"])))}</span></li>' for o in cs[1:])
                more = (f'<details class="lg-ex-more"><summary>{e(t("commentators.more_on", n=len(cs) - 1, ref=ref))}</summary>'
                        f'<ul>{items}</ul></details>')
            last = ev if ech == ch else max(lib.verses(b, ch))
            out.append(f'<li data-from="{v}" data-to="{last}"><p class="lg-ex-ref"><a href="{chapter_url(b, ch)}#v{v}" '
                       f'title="{e(cname(lib, b))} {e(ref)}">{e(ref)}</a></p>'
                       f'<div>{title}{verse}<p class="lg-ex-text">{lemma}{e(snippet(c["text"]))}</p>'
                       f'<p class="lg-ex-meta">{" · ".join(meta)}{go}</p>{more}</div></li>')
        # In a chapter's own file the steps name the page they are read in
        # (lazy_page), so the links hold wherever the file is.
        here = lazy_page if part_path else ""
        prev = (f'<a class="lg-ch-prev" href="{here}#ch-{keys[i - 1][0].lower()}-{keys[i - 1][1]}">{icon("back", 15)} '
                f'{e(chname(*keys[i - 1]))}</a>' if i else "<span></span>")
        nxt = (f'<a class="lg-ch-next" href="{here}#ch-{keys[i + 1][0].lower()}-{keys[i + 1][1]}">{e(chname(*keys[i + 1]))} '
               f'{icon("arrow", 15)}</a>' if i + 1 < len(keys) else "<span></span>")
        out.append(f'</ul><nav class="lg-ch-steps" aria-label="{e(t("commentators.chapter_steps"))}">{prev}{nxt}</nav>')
        if part_path:
            write(part_path, "".join(out[start_rows:]))
            del out[start_rows:]
            out.append("</details>")
        else:
            out.append("</div></details>")
        if fold and (i + 1 == len(keys) or keys[i + 1][0] != b):
            out.append(f'<p class="lg-vv-more" hidden><button type="button" class="button ghost" data-book="{b}">'
                       f'{e(t("commentators.show_chapters", n=n_book, book=lib.books[b]["en"]))}</button></p>')
    if several and keys:
        out.append("</section>")
    return "".join(out)



BOOK_ORDER = {b: i for i, b in enumerate(scripture.BOOK_NAMES)}


def order_key(c):
    """Bible order: Proverbs before Ecclesiastes, not by book code."""
    b, ch, v = ref_parts(c["start"])
    return (BOOK_ORDER.get(b, len(BOOK_ORDER)), b, ch, v, c["id"])


def missing_verses(lib, author, book, covered):
    """The verses of a book a commentator has no comment on, as linked runs
    ("1:5, 2:3–4"), folded away under their count."""
    missing = [(ch, v) for bb, ch in sorted(lib.chapters) if bb == book for v in lib.verses(bb, ch) if (ch, v) not in covered]
    if not missing:
        return ""
    runs = []
    for ch, v in missing:
        if runs and runs[-1][0] == ch and runs[-1][2] + 1 == v:
            runs[-1][2] = v
        else:
            runs.append([ch, v, v])
    # The runs themselves ("1:5, 2:3–4", each a link) are written from the
    # map's rows when the list is opened (web/logia.js).
    return (f'<details class="lg-missing" data-missing><summary>{e(t("commentators.missing", name=short_name(author), n=len(missing)))}</summary>'
            f'<p>{e(lib.books[book]["en"])} <span></span></p></details>')


def author_covered(lib, comments):
    """{book: {(chapter, verse)}} that the excerpts comment on."""
    covered = {}
    for c in comments:
        b, ch, v = ref_parts(c["start"])
        _, ech, ev = ref_parts(c["end"])
        covered.setdefault(b, set()).update((ch, x) for x in lib.verses(b, ch) if v <= x and (ech != ch or x <= ev))
    return covered


def coverage_map(lib, author, book, covered, works=None, link=None):
    """A book as rows of chapters and squares of verses, the verses with no
    comment left open, and the list of them beneath. works narrows it to
    some of the author's works; link(chapter) is where a chapter's number
    goes (on the commentator's page, to its section below)."""
    works = works or {w for w, x in lib.works.items() if x["author"] == author["id"]}
    link = link or (lambda ch: f"#ch-{book.lower()}-{ch}")
    starts = {ref_parts(c["start"])[1] for c in lib.comments_in_book(book) if c["work"] in works and ref_parts(c["start"])[0] == book}
    rows = []
    for bb, ch in lib.chapters:
        if bb != book:
            continue
        # A row is a string, a character a verse from 1: 1 commented on, 0
        # not, - a verse the Bible text does not have. web/logia.js draws the
        # squares from it (an open square names its verse on hover).
        have = set(lib.verses(book, ch))
        bits = "".join("-" if v not in have else "1" if (ch, v) in covered else "0" for v in range(1, max(have, default=0) + 1))
        # The chapters with a section below (where an excerpt starts) link to it.
        num = f'<a href="{link(ch)}">{ch}</a>' if ch in starts else f"<b>{ch}</b>"
        rows.append(f'<li>{num}<span data-c="{bits}"></span></li>')
    return (f'<div class="lg-cov-map" data-book="{book}" data-name="{e(cname(lib, book))}" id="map-{book.lower()}"><h3 class="label">{e(t("commentators.map", book=lib.books[book]["en"]))}</h3>'
            f'<ol>{"".join(rows)}</ol>{missing_verses(lib, author, book, covered)}</div>')


def start_here(lib, comments, n=3):
    """The author's excerpts on the verses the most works in Logia comment
    on, one a chapter, the Catena's quotations and length breaking ties."""
    seen, out = set(), []
    for c in sorted(comments, key=lambda c: (-len(lib.voices_on.get(ref_parts(c["start"]), [])),
                                             -len(c["quoted_in"]), -len(c["text"].split()), order_key(c))):
        b, ch, _v = ref_parts(c["start"])
        if (b, ch) in seen:
            continue
        seen.add((b, ch))
        out.append(c)
        if len(out) == n:
            break
    return sorted(out, key=order_key)


def count_bars(rows, top):
    """Rows of (label html, n) as bars against top."""
    return "".join(f'<li><span>{label}</span><span class="lg-hbar"><span style="width:{100 * n / top:.1f}%"></span></span>'
                   f'<span class="lg-quiet">{n:,}</span></li>' for label, n in rows)


GREEK_OR_HEBREW = re.compile("[Ͱ-Ͽἀ-῿֐-׿]")


def quote_of(c, lo=12, hi=48):
    """A sentence of an excerpt that stands alone as a quotation, copied as
    it reads: not the verse it begins with, nor one with Greek or Hebrew,
    numbers or brackets. None when it has no such sentence."""
    text = c["text"].split("\n\n")[0]
    s, out = 0, []
    for m in list(SENTENCE_END.finditer(text)) + [None]:
        piece = " ".join(text[s:(m.start() + 1 if m else len(text))].split())
        s = m.end() if m else len(text)
        out.append(piece)
    lemma = (c["heading"] or "").lower().strip(" .")
    for x in out:
        n = len(x.split())
        if (lo <= n <= hi and x[-1:] in ".?!" and not re.search(r"[\d()\[\];:]", x) and not GREEK_OR_HEBREW.search(x)
                and not (lemma and x.lower().startswith(lemma)) and not x.lower().startswith(("but ", "and ", "for ", "this ", "these ", "he ", "next", "note", "here ", "then ", "again", "now "))):
            return x
    return None


# Words left out of "words he uses more than the others": scan misreadings
# and abbreviations that a count would otherwise pick up, and the ends of
# words a scan split at a line break ("judg- ment", "holi- ness").
NOT_WORDS = {"thai", "chap", "ver", "vers", "comp", "viz", "ibid",
             "ment", "ments", "ness", "nesses", "tion", "tions", "sion", "sions", "ance", "ence", "ings", "ible"}


def spelling_key(w):
    """One key for a British and an American spelling (honour, honor;
    offence, offense), so a translator's spelling isn't taken for his voice."""
    for a, b in (("our", "or"), ("ence", "ense"), ("ise", "ize"), ("tre", "ter")):
        if w.endswith(a) and len(w) > 5:
            return w[:-len(a)] + b
    return w


@functools.lru_cache(maxsize=1)
def word_counts(lib):
    """{author: (lower-case counts, capitalised counts, {key: Counter of the
    spellings used})} over every excerpt, by spelling key."""
    low, cap, forms = {}, {}, {}
    for c in lib.comments:
        a = lib.works[c["work"]]["author"]
        lo_, ca_, fo_ = low.setdefault(a, Counter()), cap.setdefault(a, Counter()), forms.setdefault(a, {})
        for m in re.finditer(r"[A-Za-z]+", c["text"]):
            w = m[0]
            k = spelling_key(w.lower())
            if w[0].isupper():
                ca_[k] += 1
            else:
                lo_[k] += 1
                fo_.setdefault(k, Counter())[w] += 1
    return low, cap, forms


@functools.lru_cache(maxsize=1)
def word_totals(lib):
    """(every commentator's counts added up, {key: how many commentators use it})."""
    low, cap, _forms = word_counts(lib)
    every, users = Counter(), Counter()
    for b in low:
        theirs = low[b] + cap[b]
        every.update(theirs)
        users.update(theirs.keys())
    return every, users


def distinctive_words(lib, author, n=12):
    """The words much commoner in an author's excerpts than in everyone
    else's: used often, mostly in lower case (not names), and by at least
    four other commentators too (not a Latin tag or a misreading)."""
    low, cap, forms = word_counts(lib)
    a = author["id"]
    if a not in low:
        return []
    mine = low[a] + cap[a]
    total = sum(mine.values())
    every, users_all = word_totals(lib)
    others = every - mine
    users = Counter({k: n - (k in mine) for k, n in users_all.items()})
    rest = sum(others.values()) or 1
    score = {k: (x / total) / ((others[k] + 5) / rest) for k, x in low[a].items()
             if x >= max(20, total / 25000) and len(k) > 3 and k not in NOT_WORDS and cap[a][k] < x * .3 and users[k] >= 4}
    top = sorted(score, key=lambda k: (-score[k], k))[:n]
    return [(forms[a][k].most_common(1)[0][0], low[a][k]) for k in top]


@functools.lru_cache(maxsize=1)
def word_likeness(lib):
    """How alike each two commentators' English reads: the cosine of their
    word frequencies, each word weighted by how few commentators use it
    (tf-idf; words of four letters or more, used by three commentators or
    more, not NOT_WORDS), over everything Logia has of them. Counted, not
    chosen; it follows the translators' English as much as the authors'."""
    low, cap, _forms = word_counts(lib)
    words = {a: low[a] + cap[a] for a in low}
    users = Counter(k for ws in words.values() for k in ws)
    n = len(words)
    vecs = {}
    for a, ws in words.items():
        if sum(ws.values()) < 2000:
            continue
        v = {k: x * math.log(n / users[k]) for k, x in ws.most_common(4000)
             if len(k) > 3 and k not in NOT_WORDS and 3 <= users[k] < n}
        norm = math.sqrt(sum(x * x for x in v.values()))
        if norm:
            vecs[a] = {k: x / norm for k, x in v.items()}
    out = {}
    for a, va in vecs.items():
        out[a] = sorted(((sum(x * vb.get(k, 0) for k, x in va.items()), b) for b, vb in vecs.items() if b != a), reverse=True)
    return out


@functools.lru_cache(maxsize=1)
def comments_by_start(lib):
    out = {}
    for c in lib.comments:
        out.setdefault((c["work"], c["start"]), []).append(c)
    return out


def pair_side(who, quote, href):
    """One side of "two readings": who, their sentence, a link to the whole."""
    return (f'<div class="lg-pair-one"><p class="lg-pair-who"><a href="/commentators/{who["id"]}/">{e(who["name"])}</a>'
            f' <span class="lg-quiet">{e(who["dates"])}</span></p>'
            f'<blockquote><p>{in_quotes(quote)}</p></blockquote><p class="lg-quiet"><a href="{href}">{e(t("commentators.read_it"))}</a></p></div>')


def neighbour_link(a, cls, key):
    """The commentator before or after one in time, as a link."""
    return (f'<a class="{cls}" href="/commentators/{a["id"]}/"><span class="lg-quiet">{e(t(key))}</span>'
            f'<b>{e(a["name"])}</b><span class="lg-quiet">{e(a["dates"])}</span></a>')


@functools.lru_cache(maxsize=1)
def portraits():
    """{author id: portrait record} from library/portraits.json (scripts/fetch_portraits.py), if any."""
    path = os.path.join(ROOT, "library", "portraits.json")
    return load(path)["portraits"] if os.path.exists(path) else {}


def portrait_html(author):
    """A commentator's portrait, where scripts/fetch_portraits.py found a public-domain one."""
    pic = portraits().get(author["id"])
    if not pic or not os.path.exists(os.path.join(WEB, "portraits", f'{author["id"]}.jpg')):
        return ""
    return (f'<img class="lg-portrait lg-duo" src="/portraits/{author["id"]}.jpg" width="{pic.get("width") or 320}" '
            f'height="{pic.get("height") or 400}" alt="{e(t("commentators.portrait_alt", name=author["name"]))}" loading="lazy">')


def book_works_by_reach(lib, book):
    """The works on a book, those covering most of its verses first."""
    if not hasattr(lib, "_book_reach"):
        lib._book_reach = {}
    if book not in lib._book_reach:
        reach = Counter()
        for c in lib.comments_in_book(book):
            _b, sc, sv = ref_parts(c["start"])
            _b, ec, ev = ref_parts(c["end"])
            reach[c["work"]] += sum(1 for ch in range(sc, ec + 1) for v in lib.verses(book, ch) if (sc, sv) <= (ch, v) <= (ec, ev))
        lib._book_reach[book] = [w for w, _n in sorted(reach.items(), key=lambda p: (-p[1], p[0]))]
    return lib._book_reach[book]


def compare_with(lib, work, book):
    """'Compare with…' on a commentator's work card: another commentator on
    the same book, and a button that opens the whole-book comparison
    (/<book>/side-by-side/, book_side_page) with the two chosen. A plain
    form, so it works without script."""
    others = [w for w in book_works_by_reach(lib, book) if w != work]
    if not others:
        return ""
    author = lib.works[work]["author"]

    def label(w):
        a = lib.author_of(w)
        twice = sum(1 for x in others if lib.works[x]["author"] == a["id"]) > 1 or a["id"] == author
        return short_name(a) + (f': {lib.works[w]["title"]}' if twice else "")
    opts = "".join(f'<option value="{w}">{e(label(w))}</option>' for w in others)
    pid = f"cw-{work}-{book.lower()}"
    return (f'<form class="lg-cw" action="/{book.lower()}/side-by-side/" method="get"><input type="hidden" name="a" value="{work}">'
            f'<label for="{pid}" class="lg-quiet">{e(t("commentators.compare_with", book=lib.books[book]["en"]))}</label>'
            f'<select id="{pid}" name="b">{opts}</select><button type="submit" class="button ghost">{e(t("commentators.compare_go"))}</button></form>')


def most_shared_first(lib, comments):
    """Excerpts on the verses most commentators speak on, then those most quoted, first."""
    return sorted(comments, key=lambda c: (-len(lib.voices_on.get(ref_parts(c["start"]), [])), -len(c["quoted_in"]),
                                           -len(c["text"].split()), order_key(c)))


@functools.lru_cache(maxsize=None)
def _own_words(lib, aid):
    pool, seen = [], set()
    for c in most_shared_first(lib, [c for c in lib.comments if lib.works[c["work"]]["author"] == aid]):
        k = ref_parts(c["start"])[:2]
        q = None if k in seen else quote_of(c)
        if q:
            seen.add(k)
            pool.append({"q": q, "ref": scripture.label(c["start"], c["end"]), "href": excerpt_href(lib, c),
                         "work": lib.works[c["work"]]["title"]})
        if len(pool) == 30:
            break
    return pool


def own_words(lib, author):
    """Up to thirty sentences in a commentator's own words, one a chapter,
    from the passages most discussed: for their page, and for the readers
    who follow them (/follow/<id>.json)."""
    return _own_words(lib, author["id"])


def author_page(lib, author):
    works = lib.ordered_works([w for w, x in lib.works.items() if x["author"] == author["id"]])
    comments = sorted((c for c in lib.comments if c["work"] in works), key=order_key)
    # Their works in Bible order of the first verse each comments on.
    first_at = {}
    for i, c in enumerate(comments):
        first_at.setdefault(c["work"], i)
    works = sorted(works, key=lambda w: first_at.get(w, len(comments)))
    name, short = author["name"], short_name(author)
    aid = author["id"]
    bio = "".join(f"<p>{e(p)}</p>" for p in author["bio"].split("\n\n"))
    mark = ai_mark(author["bio_status"], author.get("bio_reviewer") or "")
    draft = f'<p class="lg-bio-mark">{mark}</p>' if mark else ""
    langs = " · ".join(dict.fromkeys(lib.works[w]["original_language"] for w in works))
    covered = author_covered(lib, comments)
    totals = {b: sum(len(lib.verses(b, ch)) for bb, ch in lib.chapters if bb == b) for b in covered}
    books_here = list(covered)
    several = len(books_here) > 1
    n_verses = sum(len(vs) for vs in covered.values())
    n_words = sum(len(c["text"].split()) for c in comments)
    first_ch = {b: min(ch for ch, _v in vs) for b, vs in covered.items()}
    book_links = name_list(f'<a href="#ch-{b.lower()}-{first_ch[b]}">{e(lib.books[b]["en"])}</a>' for b in books_here)

    # The line under the name: what Logia has of them.
    dek = (e(t("commentators.dek_books", books="{books}", n=f"{len(comments):,}")).replace("{books}", book_links)
           if comments else e(author["dates"]))
    # The facts beside the biography, kept short so the card can stay in view.
    works_word = t("commentators.n_works" if len(works) != 1 else "commentators.one_work", n=len(works))
    facts = [(t("commentators.lived"), e(author["dates"])), (t("commentators.tradition"), e(author["tradition"])),
             (t("work.original"), e(langs)),
             (t("commentators.work"), e(t("commentators.in_logia_total", works=works_word, n=f"{n_verses:,}")) if comments else e(works_word))]
    pic = portraits().get(aid)
    if pic and os.path.exists(os.path.join(WEB, "portraits", f"{aid}.jpg")):
        credit = name_list([x for x in (pic.get("artist"), pic.get("date")) if x]) if (pic.get("artist") or pic.get("date")) else ""
        facts.append((t("commentators.portrait"), f'{e(credit + ". " if credit else "")}{e(pic["licence"])}, '
                                                  f'<a href="{e(pic["page"])}" rel="noopener">Wikimedia Commons</a>'))
    dl = "".join(f"<div><dt>{e(k)}</dt><dd>{v}</dd></div>" for k, v in facts)
    # The same facts in a line under the name, for a phone, where the card
    # falls below the biography.
    wholes = [w for w in works if lib.texts.get(w)]
    chips = [author["dates"], langs] + [t("commentators.in_full", n=len(lib.texts[w]), divisions=plural(lib.works[w]["divisions"][0]).lower(),
                                        book=lib.books[lib.texts[w][0]["verses"]["start"].split(".")[0]]["en"]) for w in wholes]
    chips = "".join(f'<li>{e(x)}</li>' for x in chips)

    # Four numbers: commentaries, excerpts, verses, hours to read them all.
    stats = ""
    if comments:
        hours = max(1, round(n_words / WORDS_PER_MINUTE / 60))
        # One line set like a title page's imprint, not four dashboard tiles;
        # each number counts up once as it comes into view (web/logia.js).
        stats = " · ".join(f'<span><b data-count="{n}">{n:,}</b> {e(t(k))}</span>' for n, k in (
            (len(works), "commentators.stat_works"), (len(comments), "commentators.stat_excerpts"),
            (n_verses, "commentators.stat_verses"), (hours, "commentators.stat_hours")))
        # Led by the most human figure: how long it takes to read them all.
        stats = (f'<p class="lg-glance"><b>{e(t("commentators.glance", n=hours, name=short) if hours != 1 else t("commentators.glance_one", name=short))}</b> '
                 f'<span>{e(t("commentators.glance_on", n=len(works)) if len(works) != 1 else t("commentators.glance_on_one"))}</span></p>'
                 f'<p class="lg-stat-line">{stats}</p>')

    # Each work as a card: its book, title, translator, how much of the book
    # it covers, and a way in at its first chapter.
    cards = []
    for w in works:
        x = lib.works[w]
        mine = [c for c in comments if c["work"] == w]
        wcov = author_covered(lib, mine)
        meters = "".join(
            f'<span class="lg-meter" aria-hidden="true"><span style="width:{100 * len(vs) / totals[b]:.0f}%"></span></span>'
            f'<span class="lg-quiet">{e(t("commentators.coverage", book=lib.books[b]["en"], n=f"{len(vs):,}", total=f"{totals[b]:,}"))}</span>'
            for b, vs in wcov.items())
        go = ""
        if mine:
            b, ch, _v = ref_parts(mine[0]["start"])
            go = (f'<a class="button ghost" href="{work_chapter_url(w, b, ch)}">'
                  f'{e(t("commentators.read_from", chapter=lib.books[b]["en"] + f" {ch}"))}</a>')
        label = " · ".join(lib.books[b]["en"] for b in wcov)
        compare = "".join(compare_with(lib, w, b) for b in wcov)
        cards.append(f'<li><p class="lg-wk-book">{e(label)}</p><a class="lg-wk-title" href="/works/{w}/"><i>{e(x["title"])}</i></a>'
                     + (f'<span class="lg-quiet">{e(card_edition(x, name))}</span>' if x["edition"] else "")
                     + f'{meters}{go}{compare}</li>')
    # Lay the cards on a six-column grid so every row is full: three to a row
    # (span 2) or two (span 3), with the last row or two widened so no card
    # sits alone beside a hole (five cards: three, then two).
    n = len(cards)
    if n % 3 == 0:
        spans = [2] * n
    elif n % 2 == 0:
        spans = [3] * n
    else:
        wide = 2 if n % 3 == 2 else 4
        spans = [2] * (n - wide) + [3] * wide
    cards = [c.replace("<li>", f'<li style="--span:{k}">', 1) for c, k in zip(cards, spans)]
    works_block = (f'<section class="lg-works" aria-labelledby="works-{aid}"><h2 class="label" id="works-{aid}">{e(t("commentators.works"))}</h2>'
                   f'<ul class="lg-wk-cards">{"".join(cards)}</ul></section>' if cards else "")

    # The Bible, Genesis to Revelation, with the books they comment on filled
    # in, deeper the more of the book's verses they cover; under it, those
    # books by name, with how many verses, each a link to its chapters here.
    book_total = {b: sum(len(lib.verses(b, ch)) for bb, ch in lib.chapters if bb == b) for b in covered}

    def share(b):
        return f'{t("commentators.coverage", book=lib.books[b]["en"], n=f"{len(covered[b]):,}", total=f"{book_total[b]:,}")}'
    cells = "".join(f'<a href="#ch-{b.lower()}-{first_ch[b]}" class="lg-on" style="--depth:{35 + 65 * len(covered[b]) / max(book_total[b], 1):.0f}%" '
                    f'title="{e(share(b))}" aria-label="{e(share(b))}"></a>'
                    if b in covered else f'<i title="{e(x["en"])}"></i>' for b, x in lib.books.items())
    named = " · ".join(f'<a href="#ch-{b.lower()}-{first_ch[b]}">{e(share(b))}</a>' for b in lib.books if b in covered)
    canon = (f'<figure class="lg-bstrip"><figcaption class="label">{e(t("commentators.canon", name=short))}</figcaption>'
             f'<div class="lg-bstrip-cells">{cells}</div><p class="lg-quiet"><span>{e(lib.books["GEN"]["en"])}</span>'
             f'<span>{e(lib.books["REV"]["en"])}</span></p><p class="lg-bstrip-named">{named}</p></figure>' if comments else "")

    # In their own words: a sentence from the passages the commentators discuss
    # most; a script shows a different one each day, and another on request.
    ranked = most_shared_first(lib, comments)
    pool = own_words(lib, author)
    words_q = ""
    if pool:
        p0 = pool[0]
        words_q = (f'<figure class="lg-own" data-quotes="{e(json.dumps(pool, ensure_ascii=False))}">'
                   f'<figcaption class="label">{e(t("commentators.own_words", name=short))}</figcaption>'
                   f'<blockquote><p>{in_quotes(p0["q"])}</p></blockquote>'
                   f'<p class="lg-quiet"><a href="{e(p0["href"])}">{e(p0["ref"])}</a> · <i>{e(p0["work"])}</i>'
                   f' <button type="button" class="button ghost lg-own-next" hidden>{e(t("commentators.own_next"))}</button></p></figure>')

    # Start here: the passages to read first, three from each book.
    picks = []
    for b in books_here:
        picks += [(b, i, c) for i, c in enumerate(start_here(lib, [c for c in comments if c["start"].startswith(b + ".")]))]
    if several:
        picks.sort(key=lambda x: (x[1], books_here.index(x[0])))
    starts = "".join(
        f'<li data-book="{b}" data-rank="{i}"{" hidden" if several and i else ""}><a href="{excerpt_href(lib, c)}"><b>{e(scripture.label(c["start"], c["end"]))}</b>'
        f'<span class="lg-start-text">{e(snippet(c["text"], 30))}</span>'
        f'<span class="lg-quiet">{e(locus_label(lib.works[c["work"]], c["locus"]) if c.get("locus") else lib.works[c["work"]]["title"])}</span></a></li>'
        for b, i, c in picks)
    start = (f'<section class="lg-block lg-start" id="start"><h2>{e(t("commentators.start_here"))}</h2>'
             f'<p class="lg-quiet">{e(t("commentators.start_note_books" if several else "commentators.start_note", name=short))}</p><ul>{starts}</ul></section>'
             if starts else "")

    # One book or all of them: a switch that filters the sections below.
    picker = ""
    if several:
        picker = (f'<div class="lg-bookpick" role="group" aria-label="{e(t("commentators.pick_book"))}" hidden>'
                  f'<button type="button" class="lg-bp" aria-pressed="true" data-book="">{e(t("commentators.all_books"))}</button>'
                  + "".join(f'<button type="button" class="lg-bp" aria-pressed="false" data-book="{b}">{e(lib.books[b]["en"])}</button>' for b in books_here)
                  + "</div>")

    # Two voices on one verse: them, and another commentator from another
    # era, on the most discussed verse they share.
    others_rank = {}
    mine_keys = {k for k, ws in lib.voices_on.items() if any(w in works for w in ws)}
    for k in mine_keys:
        for w in lib.voices_on[k]:
            a = lib.works[w]["author"]
            if a != aid:
                others_rank[a] = others_rank.get(a, 0) + 1
    by_start = comments_by_start(lib)
    pair = ""
    for c in ranked[:200]:
        k = ref_parts(c["start"])
        mine_q = quote_of(c, hi=40)
        if not mine_q or k not in lib.voices_on:
            continue
        cands = sorted((w for w in lib.voices_on[k] if lib.works[w]["author"] != aid
                        and lib.authors[lib.works[w]["author"]]["era"] != author["era"]),
                       key=lambda w: (-others_rank.get(lib.works[w]["author"], 0), w))
        for w in cands:
            theirs = next((q for o in by_start.get((w, c["start"]), []) if (q := quote_of(o, hi=40))), None)
            if not theirs:
                continue
            other = lib.authors[lib.works[w]["author"]]
            o = by_start[(w, c["start"])][0]
            b, ch, v = k
            ref = verse_ref(lib, b, ch, v)
            pair = (f'<section class="lg-block lg-pair" id="voices"><h2>{e(t("commentators.pair", ref=ref))}</h2>'
                    f'<p class="lg-quiet">{e(t("commentators.pair_note", name=short, other=short_name(other)))}</p>'
                    f'<div class="lg-pair-two">{pair_side(author, mine_q, excerpt_href(lib, c))}{pair_side(other, theirs, excerpt_href(lib, o))}</div>'
                    f'<p><a class="lg-more" href="{verse_url(b, ch, v)}">{e(t("commentators.pair_all", ref=ref, n=len(lib.voices_on[k])))} {icon("arrow", 15)}</a></p></section>')
            break
        if pair:
            break

    # Verse by verse, or each homily whole; a box that goes to a verse.
    first = comments[0] if comments else None
    example = (f'{lib.books[books_here[-1]]["en"]} ' if several else "") + "3:16"
    names = {b: [lib.books[b]["en"].lower(), b.lower()] for b in books_here}
    jump = (f'<form class="lg-goto" data-books="{e(json.dumps(names))}" data-none="{e(t("commentators.jump_none", name=short))}">'
            f'<label for="jump-{aid}">{e(t("commentators.jump_label"))}</label>'
            f'<input id="jump-{aid}" type="text" inputmode="text" autocomplete="off" placeholder="{e(example)}" '
            f'aria-describedby="jump-{aid}-hint">'
            f'<button type="submit" class="button ghost">{e(t("commentators.jump_go"))}</button>'
            f'<span class="lg-quiet" id="jump-{aid}-hint" role="status">{e(t("commentators.jump_hint", example=example))}</span></form>'
            if first else "")
    # The chapters after the first are files of their own under /parts/,
    # which render.yaml keeps out of search engines (X-Robots-Tag): they are
    # pieces of this page, with no title of their own.
    by_verse = excerpt_list(lib, comments, show_work=len(works) > 1, tools=jump, lazy=f"/parts/{aid}/",
                            lazy_page=f"/commentators/{aid}/")
    # "Keep … for offline": this page, its chapters of rows, and every page of
    # the commentary in order and of its whole texts (web/logia.js, data-keep).
    keep_urls = [f"/commentators/{aid}/"]
    if len(comments) > LAZY_LIST:
        keep_urls += [f"/parts/{aid}/{b.lower()}-{ch}.html"
                      for b, ch in list(dict.fromkeys(ref_parts(c["start"])[:2] for c in comments))[1:]]
    keep_urls += sorted({work_chapter_url(w, b, ch) for w, b, ch in lib.work_chapter_pages if w in works})
    keep_urls += [f"/works/{w}/{x['locus']}/" for w in works for x in lib.texts.get(w, [])]
    keep = (f'<p class="lg-keep" data-keep="{e(json.dumps(keep_urls))}" data-saving="{e(t("commentators.keep_saving"))}" '
            f'data-done="{e(t("commentators.keep_done", name=short))}" data-failed="{e(t("commentators.keep_failed"))}" hidden>'
            f'<button type="button" class="button ghost">{e(t("commentators.keep", name=short))}</button> '
            f'<span class="lg-quiet" role="status">{e(t("commentators.keep_note", n=len(keep_urls)))}</span></p>')
    if wholes:
        division = lib.works[wholes[0]]["divisions"][0].lower()
        lists = "".join((f'<h3 class="label">{e(lib.works[w]["title"])}</h3>' if len(wholes) > 1 else "")
                        + f'<ul class="lg-wholes">{wholes_list(lib, w)}</ul>' for w in wholes)
        tabs = (f'<div class="lg-tabs" role="tablist" hidden>'
                f'<button type="button" role="tab" id="tab-{aid}-v" aria-controls="by-verse" aria-selected="true">{e(t("commentators.by_verse"))}</button>'
                f'<button type="button" role="tab" id="tab-{aid}-w" aria-controls="by-whole" aria-selected="false">'
                f'{e(t("commentators.by_division", division=division))}</button></div>')
        says = (f'{tabs}<div id="by-verse" role="tabpanel" aria-labelledby="tab-{aid}-v">{by_verse}</div>'
                f'<div id="by-whole" role="tabpanel" aria-labelledby="tab-{aid}-w">'
                f'<h3 class="lg-tab-title">{e(t("commentators.by_division", division=division))}</h3>'
                f'<p class="lg-quiet">{e(t("commentators.whole_note", division=division))}</p>{lists}</div>')
    else:
        says = by_verse

    # The shape of the work: what it covers, the Scripture it cites, where it
    # says the most, and the words it uses more than the others.
    maps = "".join(coverage_map(lib, author, b, vs) for b, vs in covered.items())
    cited = {}
    for c in comments:
        here = c["start"].split(".")[0]
        for x in c["cites"]:
            b = x["start"].split(".")[0]
            if b != here and b in lib.books:
                cited[b] = cited.get(b, 0) + 1
    top_cited = sorted(cited.items(), key=lambda kv: (-kv[1], list(lib.books).index(kv[0])))[:6]
    cites = (f'<div><h3 class="label">{e(t("commentators.cited", name=short))}</h3><ul class="lg-pbars">'
             + count_bars([(e(lib.books[b]["en"]), n) for b, n in top_cited], top_cited[0][1])
             + f'</ul><p class="lg-quiet">{e(t("commentators.cited_note"))}</p></div>' if top_cited else "")
    longest = sorted(comments, key=lambda c: (-len(c["text"].split()), order_key(c)))[:5]
    longest = "".join(f'<li data-book="{c["start"].split(".")[0]}"><a href="{excerpt_href(lib, c)}"><b>{e(scripture.label(c["start"], c["end"]))}</b>'
                      f'<span>{e(snippet(c["text"], 12))}</span></a>'
                      f'<span class="lg-quiet">{e(t("commentators.words", n=f"{len(c['text'].split()):,}"))}</span></li>' for c in longest)
    vocab = distinctive_words(lib, author)
    vocab = (f'<div class="lg-vocab"><h3 class="label">{e(t("commentators.vocab", name=short))}</h3><ul>'
             + "".join(f'<li class="lg-v{min(3, i // 4 + 1)}" title="{e(t("commentators.vocab_n", n=f"{n:,}"))}">{e(w)}</li>' for i, (w, n) in enumerate(vocab))
             + f'</ul><p class="lg-quiet">{e(t("commentators.vocab_note", name=short))} '
             f'<a href="/jhn/traditions/">{e(t("commentators.vocab_link"))}</a></p></div>' if len(vocab) >= 6 else "")
    shape = (f'<section class="lg-block" id="shape"><h2>{e(t("commentators.shape"))}</h2>'
             f'<p class="lg-quiet">{e(t("commentators.map_note"))}</p><div class="lg-cov-maps">{maps}</div>'
             f'<div class="lg-shape">{cites}<div><h3 class="label">{e(t("commentators.longest", name=short))}</h3>'
             f'<ol class="lg-longest">{longest}</ol></div>{vocab}</div></section>' if comments else "")

    # Read alongside: who comments on the same verses, and how often the
    # Catena quotes them.
    others = []
    for a in lib.ordered_authors():
        if a["id"] != aid and others_rank.get(a["id"]):
            others.append((f'<a href="/commentators/{a["id"]}/" title="{e(a["name"])}">{e(short_name(a))}</a>', others_rank[a["id"]]))
    others.sort(key=lambda r: -r[1])
    quoted = sum(1 for c in lib.comments for q in c["quotes"] if q["work"] in works)
    catena = (f'<p class="lg-catq"><b>{quoted:,}</b> <span>{e(t("commentators.catena"))} '
              f'<a href="/works/catena/fathers/">{e(t("commentators.catena_link"))}</a></span></p>' if quoted and "catena" in lib.works else "")
    alike = [(lib.authors[b], sim) for sim, b in word_likeness(lib).get(aid, [])[:5] if b in lib.authors and sim >= .1]
    alike = (f'<div class="lg-alike"><h3 class="label">{e(t("commentators.alike", name=short))}</h3><ul class="lg-pbars">'
             + "".join(f'<li><span><a href="/commentators/{a["id"]}/" title="{e(a["name"])}">{e(short_name(a))}</a></span><span class="lg-hbar"><span style="width:{100 * sim / alike[0][1]:.1f}%">'
                       f'</span></span><span class="lg-quiet">{e(a["dates"])}</span></li>' for a, sim in alike)
             + f'</ul><p class="lg-quiet">{e(t("commentators.alike_note"))}</p></div>' if alike else "")
    alongside = (f'<section class="lg-block" id="alongside"><h2>{e(t("commentators.alongside"))}</h2>'
                 f'<p class="lg-quiet">{e(t("commentators.alongside_note", name=short))}</p>'
                 f'<ul class="lg-pbars lg-bars-gold">{count_bars(others, len(mine_keys))}</ul>{catena}{names_line(lib, aid)}{alike}</section>' if others else "")

    # More on Logia: the era page, the guides to the books they comment on,
    # and the glossary terms they use most.
    related = [(f'{era_url(author["era"])}', t("eras." + author["era"]), t("commentators.rel_era"))]
    related += [(g["path"], g["title"], t("commentators.rel_guide")) for g in guides()
                if g.get("book") in covered and not g.get("groups")]
    for g in guides():
        if not g.get("groups"):
            continue
        terms = []
        for i, grp in enumerate(g["groups"], 1):
            for x in grp["terms"]:
                pat = re.compile(x["match"])
                hits = sum(1 for c in comments if pat.search(c["text"]))
                if hits >= 5:
                    terms.append((-hits, x["term"], f'{g["path"]}#t{i}', hits))
        related += [(href, term, t("commentators.rel_term", n=f"{hits:,}")) for _h, term, href, hits in sorted(terms)[:4]]
    # The topics with most of their excerpts on the topic's passages, up to four.
    on_topic = []
    for tp in topics(lib):
        n = sum(1 for c in comments for x in tp["items"] if topic_holds(x, c))
        if n >= 3:
            on_topic.append((-n, t(f"topics.{tp['id']}.heading"), f"/topics/{tp['id']}/", n))
    related += [(href, heading, t("commentators.rel_topic", n=f"{n:,}")) for _n, heading, href, n in sorted(on_topic)[:4]]
    # The questions on which the traditions read a passage differently, where
    # this commentator's own words are among those set out.
    mine = set(works)
    disputes = [(pg, sum(len(cs) for w, cs in on.items() if w in mine)) for pg, on, _p in differ_pages(lib) if mine & set(on)]
    differs = (f'<section class="lg-block" id="differs"><h2>{e(t("commentators.differs", name=short))}</h2>'
               f'<p class="lg-quiet">{e(t("commentators.differs_note", name=short))}</p><ul class="lg-related">'
               + "".join(f'<li><a href="{pg["path"]}"><b>{e(pg["title"])}</b><span class="lg-quiet">'
                         f'{e(scripture.label(pg["start"], pg["end"]))} · {e(t("passage.n_excerpts" if n != 1 else "passage.n_excerpts_one", n=n))}</span></a></li>'
                         for pg, n in disputes)
               + "</ul></section>") if disputes else ""
    related = (f'<section class="lg-block" id="more"><h2>{e(t("commentators.related", name=short))}</h2><ul class="lg-related">'
               + "".join(f'<li><a href="{href}"><b>{e(title)}</b><span class="lg-quiet">{e(what)}</span></a></li>' for href, title, what in related)
               + "</ul></section>")

    # About the text: each work's edition, rights and citation.
    about = "".join(
        f'<div class="lg-about-work"><h3><a href="/works/{w}/"><i>{e(lib.works[w]["title"])}</i></a></h3>'
        f'<p>{e(lib.works[w]["translation"] or lib.works[w]["edition"])}</p>'
        f'<p class="lg-pills">{rights_pills(lib.works[w])}</p>{cite_short(author, lib.works[w])}'
        f'<p class="lg-about-links"><a href="{e(lib.works[w]["full_text_url"])}" rel="noopener">{e(t("commentators.full_text"))} ↗</a> · '
        f'<a href="/open-data/">{e(t("commentators.open_data"))}</a></p></div>' for w in works)
    about = f'<section class="lg-block" id="about-text"><h2>{e(t("commentators.about_text"))}</h2><div class="lg-about-works">{about}</div></section>'

    # The commentators before and after them in time.
    order = lib.ordered_authors()
    at = next(i for i, a in enumerate(order) if a["id"] == aid)
    steps = ((neighbour_link(order[at - 1], "lg-prev", "commentators.before") if at > 0 else "<span></span>")
             + (neighbour_link(order[at + 1], "lg-next", "commentators.after") if at + 1 < len(order) else "<span></span>"))
    neighbours = f'<nav class="lg-nbrs" aria-label="{e(t("commentators.neighbours"))}">{steps}</nav>'

    # A bar of the page's sections that stays in view.
    secs = [("start", t("commentators.start_here"), start), ("voices", t("commentators.sec_voices"), pair),
            ("shape", t("commentators.shape"), shape), ("alongside", t("commentators.alongside"), alongside),
            ("says", t("commentators.sec_says"), says), ("differs", t("commentators.sec_differs"), differs),
            ("more", t("commentators.sec_more"), related),
            ("about-text", t("commentators.about_text"), about)]
    secbar = (f'<nav class="lg-secbar" aria-label="{e(t("commentators.sections"))}"><div class="lg-secbar-in">'
              + "".join(f'<a href="#{i}">{e(label)}</a>' for i, label, there in secs if there) + f'</div>{picker}</nav>')

    era = ERAS.index(author["era"])
    body = f"""
<div class="lg-author">
<div class="lg-profile lg-era-{era}">
<div class="lg-profile-main"><header class="page-head lg-person-head">{portrait_html(author) or f'<span class="lg-mono" aria-hidden="true">{e(name_initials(author))}</span>'}<div>
{trail((t("commentators.title"), "/commentators/"), (t("eras." + author["era"]), era_url(author["era"])))}
<h1>{e(name)}</h1><p class="dek">{dek}</p>{also_known_as({**lib.identifiers.get(aid, {}), "name": name})}<ul class="lg-chips">{chips}</ul></div></header>
<section class="prose lg-bio">{bio}{draft}</section>{stats}{works_block}{canon}{words_q}{build_extra.follow_button(author, pool)}
{search_within(t("search.within_author", name=short), "commentator", author["name"], t("search.within_placeholder"))}{keep}</div>
<dl class="lg-facts-card">{dl}</dl></div>
{secbar}
{start}{pair}
{shape}{alongside}
<section class="lg-block" id="says"><h2>{e(t("commentators.comments_on", name=name))}</h2>{says}</section>
{build_extra.author_books(lib, aid)}{differs}{related}{about}{neighbours}
{last_line()}
</div>"""
    # The title names at most four books (search engines cut it near 60
    # letters); the description names them all, after who the person was.
    every = [lib.books[b]["en"] for b in covered]
    books = name_list(every if len(every) <= 4 else every[:3] + [t("chapter.more_names", n=len(every) - 3)])
    first_para = author["bio"].split("\n\n")[0]
    # Their works in Logia, so a search for the person reaches what they wrote.
    person = {**person_ld(author, lib.identifiers.get(aid)), "description": first_para,
              "workExample": [{"@type": "Book", "@id": book_id(w), "name": lib.works[w]["title"], "url": SITE_URL + f"/works/{w}/"}
                              for w in works]}
    crumbs = breadcrumbs((t("commentators.title"), "/commentators/"), (name, f'/commentators/{aid}/'))
    return page(lib, name, body, f'/commentators/{aid}/', current="/commentators/",
                head_title=t("commentators.head_title", name=name, books=books) if every else None,
                ld=(person, crumbs),
                description=t("commentators.description", name=name, dates=en_dash(author["dates"]), bio=first_para,
                              n=f"{len(comments):,}", books=name_list(every)) if every else first_para)


def rights_pills(w):
    """A work's rights, said plainly: its status in the US and worldwide as pills."""
    r = w["rights"]
    us = r["basis"].lower().startswith("public domain")
    world = r["worldwide"].lower().startswith("public domain")
    return (f'<span class="lg-pill {"lg-pill-ok" if us else "lg-pill-draft"}">{e(t("work.rights_us" if us else "work.rights_us_check"))}</span> '
            f'<span class="lg-pill {"lg-pill-ok" if world else "lg-pill-draft"}">'
            f'{e(t("work.rights_world" if world else "work.rights_world_check"))}</span>')


def rights_note(w):
    """A work's rights in sentences: why it is free in the US, and what is
    still to confirm for the rest of the world, from its rights record."""
    r = w["rights"]
    us = (t("work.rights_us_note", year=w["published"]) if r["basis"] == "public domain: published before 1931 (US)"
          else r["basis"][:1].upper() + r["basis"][1:].rstrip(".") + ".")
    world = r["worldwide"]
    if world.startswith("to confirm: "):
        rest = world[len("to confirm: "):]
        world = t("work.rights_world_note", what=rest.rstrip("."))
    else:
        world = world[:1].upper() + world[1:].rstrip(".") + "."
    return f"{us} {world}"


def cite_short(a, w):
    """The edition as a citation gives it, in one line, with a copy button
    (on a commentator's page; the work's page gives it in three formats)."""
    edition = re.match(r"^[^;(]+", w["edition"])[0].strip().rstrip(",.")
    citation = t("work.citation", name=a["name"], title=w["title"], edition=edition)
    return (f'<div class="lg-cite-box"><p class="label">{e(t("work.cite"))}</p><p class="lg-cite-text">{e(citation)}</p>'
            f'<button type="button" class="button ghost lg-copy" data-copy="{e(citation)}" data-done="{e(t("work.cite_copied"))}">'
            f'{e(t("work.cite_copy"))}</button></div>')


def cite_edition(w):
    """A work's edition as a full citation gives it: the edition record
    without its notes in brackets, its year (given apart) and the parts that
    say where Logia's copy came from (a scan, CCEL, archive.org)."""
    text = re.sub(r"\s*\([^)]*\)|,\s*CCEL edition", "", w["edition"])
    parts = [p.strip(" ,.") for p in text.split(";")]
    parts = [p for p in parts if p and not re.search(r"\b(scan|scans|CCEL|archive\.org|OCR|text from|transcri)", p, re.I)]
    return "; ".join(parts) or text.strip(" ,.")


# The formats the citation box gives a work in: (key, the text with the
# title in italics, as HTML). The copied text is the same without the tags.
CITE_FORMATS = ("chicago", "mla", "bibtex", "ris")


def cite_box(a, w, wid):
    """How to cite the edition, in three formats, each with a copy button.
    The edition is given up to its first note in brackets or after a
    semicolon, which name the scan or the series."""
    edition = cite_edition(w)
    url = f"{SITE_URL}/works/{wid}/"
    title = e(w["title"])
    forms = {
        "chicago": t("work.cite_chicago", name=e(a["name"]), title=f"<i>{title}</i>", edition=e(edition), year=w["published"], url=url),
        "mla": t("work.cite_mla", name=e(a["name"]), title=f"<i>{title}</i>", edition=e(edition), year=w["published"], url=url[len("https://"):]),
        "bibtex": (f'@book{{{wid.replace("-", "_")},\n  author = {{{e(a["name"])}}},\n  title = {{{title}}},\n'
                   f'  note = {{{e(edition)}}},\n  year = {{{w["published"]}}},\n  url = {{{url}}}\n}}'),
        # RIS, which Zotero, EndNote and Mendeley import.
        "ris": (f'TY  - BOOK\nAU  - {e(a["name"])}\nTI  - {title}\nPY  - {w["published"]}\n'
                f'N1  - {e(edition)}\nUR  - {url}\nER  - '),
    }
    rows = "".join(
        f'<div class="lg-cite-row"><p class="lg-cite-label">{e(t("work.cite_" + k + "_label"))}</p>'
        + (f'<pre class="lg-cite-text lg-cite-code">{v}</pre>' if k in ("bibtex", "ris") else f'<p class="lg-cite-text">{v}</p>')
        + f'<button type="button" class="button ghost lg-copy" data-copy="{e(html.unescape(re.sub(r"<[^>]+>", "", v)))}" '
        f'data-done="{e(t("work.cite_copied"))}" aria-label="{e(t("work.cite_copy_as", style=t("work.cite_" + k + "_label")))}">{e(t("work.cite_copy_short"))}</button></div>'
        for k, v in forms.items())
    return (f'<section class="lg-block lg-cite-box" id="cite" aria-labelledby="cite-h"><h2 id="cite-h">{e(t("work.cite"))}</h2>'
            f'<p class="lg-quiet">{e(t("work.cite_note"))}</p>{rows}</section>')


def division_contents(lib, wid):
    """A work with divisions of its own (homilies, tractates, books): every one
    Logia holds whole, in order, with the verses it is on, each a link to read
    it straight through."""
    w = lib.works[wid]
    texts = lib.texts.get(wid, [])

    def item(x):
        ref = scripture.label(x["verses"]["start"], x["verses"]["end"])
        return (f'<li><a href="/works/{wid}/{x["locus"]}/"><b>{e(locus_label(w, x["locus"]))}</b>'
                f'<span>{e(ref)}</span></a></li>')
    # A long run (Augustine's 124 tractates on John) is grouped by the
    # chapter each begins on, one row a chapter that opens to its tiles,
    # instead of sixty rows of tiles on a phone.
    if len(texts) <= 24:
        return f'<ol class="lg-div-list">{"".join(item(x) for x in texts)}</ol>'
    groups = {}
    for x in texts:
        b, c, _v = scripture.parse(x["verses"]["start"])
        groups.setdefault((b, c), []).append(x)
    division = w["divisions"][0]
    rows = []
    for i, ((b, c), xs) in enumerate(groups.items()):
        first, last = xs[0]["locus"].split(".")[0], xs[-1]["locus"].split(".")[0]
        span = (t("work.group_one", division=division, a=first) if first == last
                else t("work.group_span", divisions=plural(division), a=first, b=last))
        rows.append(f'<details class="lg-div-group"{" open" if i == 0 else ""}><summary><b>{e(cname(lib, b))} {c}</b> '
                    f'<span>{e(span)}</span>{icon("chevron", 15, "icon lg-caret")}</summary>'
                    f'<ol class="lg-div-list">{"".join(item(x) for x in xs)}</ol></details>')
    return f'<div class="lg-div-groups">{"".join(rows)}</div>'


def wholes_list(lib, wid):
    """A work's whole homilies or tractates, in order, each with its opening."""
    w = lib.works[wid]
    return "".join(f'<li><a href="/works/{wid}/{x["locus"]}/"><b>{e(locus_label(w, x["locus"]))}</b></a>'
                   f'<span class="lg-quiet">{e(text_lead(x))}</span></li>' for x in lib.texts.get(wid, []))


def work_start_here(lib, comments, n=3):
    """A work's first excerpt on each of the n verses (one a chapter) that
    the most works in Logia comment on, then the most excerpts in all."""
    total = lib.excerpts_on_verse()
    seen, out = set(), []
    for c in sorted(comments, key=lambda c: (-len(lib.voices_on.get(ref_parts(c["start"]), [])),
                                             -total[ref_parts(c["start"])], order_key(c))):
        b, ch, _v = ref_parts(c["start"])
        if (b, ch) not in seen:
            seen.add((b, ch))
            out.append(c)
        if len(out) == n:
            break
    return sorted(out, key=order_key)


def voices_line(lib, c):
    """How many works in Logia comment on an excerpt's first verse."""
    n = len(lib.voices_on.get(ref_parts(c["start"]), []))
    return t("work.start_voices_one" if n == 1 else "work.start_voices", n=n)


def works_index_page(lib):
    """/works/: every work in the library, each under its commentator in the
    order they lived, with how many excerpts it gives. The address people
    reach by trimming a work's own (/works/calvin-john/)."""
    counts = Counter(c["work"] for c in lib.comments)
    by_author = {}
    for wid in lib.ordered_works():
        by_author.setdefault(lib.author_of(wid)["id"], []).append(wid)
    rows = []
    for author in lib.ordered_authors():
        wids = by_author.get(author["id"])
        if not wids:
            continue
        items = "".join(f'<li><a href="/works/{wid}/"><i>{e(lib.works[wid]["title"])}</i></a> '
                        f'<span class="lg-quiet">{e(t("works_index.excerpts", n=f"{counts[wid]:,}"))}</span></li>' for wid in wids)
        rows.append(f'<section class="lg-block"><h2><a href="/commentators/{author["id"]}/">{e(author["name"])}</a> '
                    f'<span class="lg-quiet">{e(author["dates"])}</span></h2><ul class="lg-works-list">{items}</ul></section>')
    body = f"""
<article class="lg-verse">
<header class="page-head"><p class="eyebrow"><a href="/commentators/">{e(t("commentators.title"))}</a></p>
<h1>{e(t("works_index.title"))}</h1><p class="dek">{e(t("works_index.dek", n=len(lib.works), people=len(by_author)))}</p></header>
{"".join(rows)}
</article>"""
    return page(lib, t("works_index.title"), body, "/works/", current="/commentators/", description=t("works_index.dek", n=len(lib.works), people=len(by_author)),
                ld=(breadcrumbs((t("commentators.title"), "/commentators/"), (t("works_index.title"), "/works/")),))


def work_page(lib, wid):
    w, a = lib.works[wid], lib.author_of(wid)
    comments = sorted((c for c in lib.comments if c["work"] == wid), key=order_key)
    source = (t("work.source_scan", n=len(lib.fixes.get(wid, []))) if w["source_kind"] == "scan"
              else t("work.source_digital"))
    # The record: the translation, or for a work written in English the
    # edition (the citation beside it gives the edition in full), and the
    # year only where that line doesn't already give it.
    facts = [(t("work.original"), w["original_language"]),
             (t("work.translation"), w["translation"]) if w["translation"] else (t("work.edition"), w["edition"])]
    if str(w["published"]) not in facts[-1][1]:
        facts.append((t("work.published"), str(w["published"])))
    # The page's first button starts reading here, at the work's first
    # chapter; the source scan is the quieter one beside it.
    begin = ""
    if comments:
        fb, fc, _fv = ref_parts(comments[0]["start"])
        first = f'{cname(lib, fb)} {fc}'
        begin = (f'<a class="button" href="{work_chapter_url(wid, fb, fc)}">'
                 f'{e(t("work.start_reading", chapter=first, name=short_name(a)))}</a> ')
    covered = author_covered(lib, comments)
    on = "; ".join(t("work.on_verses", n=f"{len(vs):,}", total=f"{sum(len(lib.verses(b, ch)) for bb, ch in lib.chapters if bb == b):,}",
                     book=lib.books[b]["en"]) for b, vs in covered.items())
    facts += [(t("work.source"), source),
              (t("work.in_logia"), t("work.excerpts", n=f"{len(comments):,}") + (f" {on}" if on else ""))]
    dl = "".join(f"<dt>{e(k)}</dt><dd>{e(v)}</dd>" for k, v in facts)
    ids = lib.work_identifiers.get(wid, {})
    if ids:
        # Fetched from Wikidata by scripts/fetch_wikidata.py, never typed.
        bits = [f'<a href="https://www.wikidata.org/wiki/{e(ids["wikidata"])}" rel="noopener">Wikidata {e(ids["wikidata"])}</a>']
        bits += [e(t(f"work.{k}", n=ids[k])) for k in ("cpg", "cpl") if ids.get(k)]
        dl += f'<dt>{e(t("work.identifiers"))}</dt><dd>{" · ".join(bits)}</dd>'
    docs = source_texts(lib, comments)
    if len(docs) > 1:
        dl += (f'<dt>{e(t("work.source_texts"))}</dt><dd><ul class="lg-source-texts">'
               + "".join(f'<li><a href="{e(url)}" rel="noopener">{e(label)} ↗</a> <span class="lg-quiet">{e(span)}</span></li>'
                         for url, label, span in docs) + "</ul></dd>")
    dl += (f'<dt>{e(t("work.rights"))}</dt><dd><span class="lg-pills">{rights_pills(w)}</span>'
           f'<span class="lg-quiet lg-rights-note">{e(rights_note(w))}</span></dd>')
    cite = cite_box(a, w, wid)
    # Start here: three passages to read first, on the verses the most works discuss.
    starts = "".join(
        f'<li><a href="{excerpt_href(lib, c)}"><b>{e(scripture.label(c["start"], c["end"]))}</b>'
        f'<span class="lg-start-text">{e(snippet(c["text"], 30))}</span>'
        f'<span class="lg-quiet">{e(voices_line(lib, c))}</span></a></li>'
        for c in work_start_here(lib, comments))
    start = (f'<section class="lg-block lg-start lg-work-start" id="start"><h2>{e(t("work.start_here"))}</h2>'
             f'<p class="lg-quiet">{e(t("work.start_note"))}</p><ul>{starts}</ul></section>' if starts else "")
    texts = lib.texts.get(wid, [])
    whole = contents = ""
    if texts:
        # The contents by the work's own divisions, near the top of the page;
        # the same divisions by verse are further down.
        division = w["divisions"][0]
        contents = (f'<section class="lg-block lg-div-contents" id="by-{division.lower()}" aria-labelledby="dc-h">'
                    f'<h2 id="dc-h">{e(t("work.contents_by", divisions=plural(division)))}</h2>'
                    f'<p class="lg-quiet">{e(t("work.contents_by_note", n=len(texts), divisions=plural(division).lower()))}</p>'
                    f'{division_contents(lib, wid)}</section>')
        verses = []
        for x in texts:
            b, c, a1 = scripture.parse(x["verses"]["start"])
            _, _, a2 = scripture.parse(x["verses"]["end"])
            verses += [f"{b}.{c}.{v}" for v in range(a1, a2 + 1) if f"{b}.{c}.{v}" not in verses]
        by_verse = "".join(
            f'<li><a href="{e(lib.verse_link(ref) or "")}"><b>{e(scripture.label(ref))}</b></a><span>'
            + " · ".join(f'<a href="{e(r["href"])}">{e(r["where"])}</a>' for r in lib.whole_on(ref) if r["work_id"] == wid)
            + "</span></li>" for ref in verses)
        whole = (f'<section class="lg-block" id="whole"><h2>{e(t("work.straight_through"))}</h2>'
                 f'<p class="lg-quiet">{e(t("work.straight_through_note", divisions=plural(w["divisions"][0]).lower()))}</p>'
                 f'<div><h3 class="label">{e(t("work.by_verse"))}</h3><p class="lg-quiet">{e(t("work.by_verse_note"))}</p>'
                 f'<ul class="lg-wholes lg-by-verse">{by_verse}</ul></div></section>')
    # The top of the page set like the printed edition's title page: the
    # title, a rule, then the translation (when it fits a title page) and the
    # year it was printed, all from the work's record.
    imprint_line = w["translation"] if w["translation"] and len(w["translation"]) <= 160 else ""
    printed = "" if str(w["published"]) in imprint_line else e(t("work.printed", year=w["published"]))
    imprint = f'<p class="lg-tp-imprint">{"<br>".join(x for x in (e(imprint_line), printed) if x)}</p>'
    wmap = work_map(lib, wid, a, comments)
    # A bar of the page's sections that stays in view, the one being read
    # marked (web/logia.js), as on a commentator's page.
    secs = [(f"by-{w['divisions'][0].lower()}" if texts else "", t("work.contents_by", divisions=plural(w["divisions"][0]))),
            ("start" if start else "", t("work.start_here")), ("record", t("work.record")),
            ("whole" if whole else "", t("work.straight_through")), ("contents", t("work.front_to_back")), ("map" if wmap else "", t("work.sec_map"))]
    secbar = (f'<nav class="lg-secbar lg-work-secbar" aria-label="{e(t("commentators.sections"))}"><div class="lg-secbar-in">'
              + "".join(f'<a href="#{i}">{e(label)}</a>' for i, label in secs if i) + "</div></nav>")
    body = f"""
<header class="page-head lg-titlepage">{trail((t("commentators.title"), "/commentators/"), (t("eras." + a["era"]), era_url(a["era"])),
                                   (a["name"], f'/commentators/{a["id"]}/'))}
<h1>{e(w["title"])}</h1><p class="dek lg-tp-by">{t("work.by", name=f'<a href="/commentators/{a["id"]}/">{e(a["name"])}</a>')} ({e(a["dates"])})</p>
{imprint}
<p class="actions">{begin}<a class="button ghost" href="{e(w["full_text_url"])}" rel="noopener">{e(t("work.full_text"))} ↗</a>{f' <a class="button ghost" href="/works/{wid}/fathers/">{e(t("catena.heading"))}</a>' if wid == "catena" else ""}{f' <a class="button ghost" href="{preface_url(lib.prefaces[wid])}">{e(t("preface.button", year=lib.prefaces[wid]["year"]))}</a>' if wid in lib.prefaces else ""}</p></header>
{search_within(t("search.within_work", title=w["title"]), "work", wid, t("search.within_placeholder"))}
{secbar}
{contents}
{start}
<details class="lg-record-fold" id="record" open><summary><b>{e(t("work.record"))}</b><span class="lg-quiet">{e(w["original_language"])} · {w["published"]} · {e(t("work.excerpts", n=f"{len(comments):,}"))}</span></summary>
<section class="lg-record" aria-label="{e(t("work.record"))}"><dl class="lg-facts">{dl}</dl></section></details>
{cite}
{whole}
<section class="lg-block" id="contents"><h2>{e(t("work.front_to_back"))}</h2><p class="lg-quiet">{e(t("work.front_to_back_note"))}</p>
{work_goto(lib, wid, a, comments)}<ol class="lg-tiles">{work_tiles(lib, wid, comments)}</ol></section>
{wmap}
{build_more.work_extras(lib, wid)}
{also_on(lib, wid, comments)}"""
    book = {"@context": "https://schema.org", **work_ld(lib, wid), "isBasedOn": [url for url, _l, _s in docs] or w["full_text_url"]}
    if w["translation"]:
        book["description"] = w["translation"]
    crumbs = breadcrumbs((t("commentators.title"), "/commentators/"), (a["name"], f'/commentators/{a["id"]}/'),
                         (w["title"], f"/works/{wid}/"))
    return page(lib, w["title"], body, f"/works/{wid}/", current="/commentators/", ld=(book, crumbs),
                head_title=work_head_title(lib, wid, comments), card=f'commentator-{a["id"]}.png',
                description=t("work.description", title=work_label(w), name=a["name"], dates=en_dash(a["dates"]),
                              year=w["published"], n=f"{len(comments):,}", books=name_list(work_book_names(lib, comments))),
                meta=citation_meta(a, w))


def citation_meta(a, w, part=""):
    """Highwire citation tags for a work (or a part of it), which Zotero and
    other reference managers read to save the edition in one press."""
    tags = [("citation_title", f'{w["title"]}{": " + part if part else ""}'), ("citation_author", a["name"]),
            ("citation_publication_date", str(w["published"])), ("citation_language", LANG)]
    edition = cite_edition(w)
    if edition:
        tags.append(("citation_publisher", edition))
    return tags


def work_map(lib, wid, a, comments):
    """Every verse of the books a work covers, filled where it comments and
    open where it is silent, each chapter's number linking to its page."""
    covered = author_covered(lib, comments)
    if not covered:
        return ""
    totals = {b: sum(len(lib.verses(b, ch)) for bb, ch in lib.chapters if bb == b) for b in covered}
    note = "; ".join(t("work.map_note_book", book=lib.books[b]["en"], n=f"{len(vs):,}", total=f"{totals[b]:,}",
                       pct=round(100 * len(vs) / totals[b])) for b, vs in covered.items())
    maps = "".join(coverage_map(lib, a, b, vs, works={wid}, link=lambda ch, b=b: work_chapter_url(wid, b, ch))
                   for b, vs in covered.items())
    return (f'<section class="lg-block" id="map"><h2>{e(t("work.map", name=short_name(a)))}</h2>'
            f'<p class="lg-quiet">{e(t("work.map_note", counts=note))}</p><div class="lg-cov-maps">{maps}</div></section>')


def source_doc(url):
    """The book a source page belongs to, as (its address, a short label): a
    CCEL book (calcom35.vii.i.html is in calcom35) or an archive.org item."""
    m = re.match(r"https?://(?:www\.)?ccel\.org/ccel/([^/]+)/([^/.#?]+)", url)
    if m:
        return f"https://www.ccel.org/ccel/{m[1]}/{m[2]}.html", f"CCEL {m[2]}"
    m = re.match(r"https?://archive\.org/(?:details|download|stream)/([^/?#]+)", url)
    if m:
        return f"https://archive.org/details/{m[1]}", f"archive.org {m[1]}"
    return url, re.sub(r"^https?://(www\.)?", "", url).split("#")[0]


def source_texts(lib, comments):
    """The books a work's excerpts were copied from, in the order they are
    first used, each with the passages it supplies ("John 12:1–21:25")."""
    books = list(lib.books)

    def key(ref):
        b, ch, v = ref_parts(ref)
        return books.index(b), ch, v
    out = {}
    for c in comments:
        url, label = source_doc(c["source_url"])
        first, last = out.get(url, (label, c["start"], c["end"]))[1:]
        out[url] = (label, min(first, c["start"], key=key), max(last, c["end"], key=key))
    return [(url, label, scripture.label(a, b)) for url, (label, a, b) in out.items()]


def work_goto(lib, wid, a, comments):
    """A box that goes to a verse: to the excerpt on it in the work's
    chapter page, read in web/logia.js from each chapter's verse ranges."""
    ranges = {}
    for c in comments:
        b, ch, v = ref_parts(c["start"])
        _, ech, ev = ref_parts(c["end"])
        last = ev if ech == ch else max(lib.verses(b, ch), default=v)
        ranges.setdefault(b, {}).setdefault(str(ch), {})[f"{v}-{last}"] = None
    if not ranges:
        return ""
    data = {b: {ch: ",".join(rs) for ch, rs in chs.items()} for b, chs in ranges.items()}
    names = {b: [lib.books[b]["en"].lower(), b.lower()] for b in ranges}
    picks = work_start_here(lib, comments)
    b, ch, v = ref_parts((picks[len(picks) // 2] if picks else comments[0])["start"])
    example = (f'{lib.books[b]["en"]} ' if len(ranges) > 1 else "") + f"{ch}:{v}"
    short = short_name(a)
    return (f'<form class="lg-goto lg-goto-work" data-base="/works/{wid}/" data-books="{e(json.dumps(names))}" '
            f'data-ranges="{e(json.dumps(data, separators=(",", ":")))}" data-none="{e(t("commentators.jump_none", name=short))}">'
            f'<label for="goto-{wid}">{e(t("commentators.jump_label"))}</label>'
            f'<input id="goto-{wid}" type="text" inputmode="text" autocomplete="off" placeholder="{e(example)}" aria-describedby="goto-{wid}-hint">'
            f'<button type="submit" class="button ghost">{e(t("commentators.jump_go"))}</button>'
            f'<span class="lg-quiet" id="goto-{wid}-hint" role="status">{e(t("commentators.jump_hint", example=example))}</span></form>')


def work_tiles(lib, wid, comments):
    """A work's chapters as tiles: the chapter's heading in the Open Word
    Bible, how many excerpts and minutes of reading it holds, and a bar for
    how much the work says on it beside its longest chapter."""
    chapters = work_chapters(comments)
    words = {k: sum(len(c["text"].split()) for c in cs) for k, cs in chapters.items()}
    top = max(words.values(), default=1)
    return "".join(
        f'<li><a href="{work_chapter_url(wid, b, ch)}"><b data-n="{ch}">{e(cname(lib, b))} {ch}</b>'
        f'<span class="lg-tile-title">{e(lib.chapter_title(b, ch))}</span>'
        f'<span class="lg-quiet">{e(t("work.excerpts", n=len(cs)))} · {e(t("commentators.minutes", n=max(1, round(words[(b, ch)] / WORDS_PER_MINUTE))))}</span>'
        f'<span class="lg-tile-bar" title="{e(t("commentators.chapter_words", chapter=f"{cname(lib, b)} {ch}", n=f"{words[(b, ch)]:,}"))}">'
        f'<span style="width:{100 * words[(b, ch)] / top:.0f}%"></span></span></a></li>'
        for (b, ch), cs in chapters.items())

def also_on(lib, wid, comments):
    """The other works in Logia on the same books, oldest first, each with
    its author, era and how many excerpts it has on those books."""
    books = list(dict.fromkeys(ref_parts(c["start"])[0] for c in comments))
    counts = Counter((c["work"], ref_parts(c["start"])[0]) for c in lib.comments
                     if c["work"] != wid and ref_parts(c["start"])[0] in books)
    sections = []
    for b in books:
        rows = "".join(
            f'<li><span class="lg-also-who"><a href="/commentators/{a["id"]}/">{e(a["name"])}</a>'
            f'<span class="lg-quiet">{e(a["dates"])} · {e(t("eras." + a["era"]))}</span></span>'
            f'<a href="/works/{x}/"><i>{e(lib.works[x]["title"])}</i></a>'
            f'<span class="lg-quiet">{e(t("work.excerpts", n=f"{counts[(x, b)]:,}"))}</span></li>'
            for x in lib.ordered_works([x for x in lib.works if counts[(x, b)]]) for a in [lib.author_of(x)])
        if rows:
            sections.append(f'<section class="lg-block" id="also-{b.lower()}"><h2>{e(t("work.also_on", book=lib.books[b]["en"]))}</h2>'
                            f'<p class="lg-quiet">{e(t("work.also_on_note", book=lib.books[b]["en"]))}</p>'
                            f'<ul class="lg-also">{rows}</ul></section>')
    return "".join(sections)


def work_chapters(comments):
    """{(book, chapter): [excerpts]} in canonical order, for a work's excerpts sorted by order_key."""
    out = {}
    for c in comments:
        b, ch, _v = ref_parts(c["start"])
        out.setdefault((b, ch), []).append(c)
    return out


def chapter_h1(ref, heading):
    """A chapter's heading with its reference before it ("Psalm 3: A shield
    all around me"), the reference set small above the heading
    (.lg-h1-ref); only the reference where the chapter has no heading."""
    if not heading or heading == ref:
        return e(ref)
    return f'<span class="lg-h1-ref">{e(t("chapter.h1_ref", ref=ref))}</span> {e(heading)}'


def also_on_chapter(lib, wid, book, chapter):
    """The other commentators' pages on the same chapter, and the chapter in
    the reader: "Also on John 3: Augustine · Calvin · …"."""
    others = [w for w in lib.ordered_works() if w != wid and (w, book, chapter) in lib.work_chapter_pages]
    ref = f"{cname(lib, book)} {chapter}"
    links = [f'<a href="{work_chapter_url(w, book, chapter)}">{e(t("work.chapter_title", name=short_name(lib.author_of(w)), chapter=ref))}</a>'
             for w in others]
    links.append(f'<a href="{chapter_url(book, chapter)}">{e(t("work.also_reader", chapter=ref))}</a>')
    return (f'<nav class="lg-also-on" aria-label="{e(t("work.also_chapter", chapter=ref))}"><p class="label">{e(t("work.also_chapter", chapter=ref))}</p>'
            f'<p>{" · ".join(links)}</p></nav>')


def work_chapter_url(wid, book, chapter):
    return f"/works/{wid}/{book.lower()}/{chapter}/"


def work_contents(lib, wid, comments, current=None):
    """A work's chapters, each linking to its page with how many excerpts it has."""
    return "".join(
        f'<li><a href="{work_chapter_url(wid, b, ch)}"{" aria-current=page" if (b, ch) == current else ""}>'
        f'<span data-n="{ch}">{e(cname(lib, b))} {ch}</span><span class="lg-quiet">{e(t("work.excerpts", n=len(cs)))}</span></a></li>'
        for (b, ch), cs in work_chapters(comments).items())


def rest_html(lib, wid, book, chapter, after):
    """What the work says between its excerpts, after one (None: at the
    chapter's top), copied from the same page (library/rest/): read
    straight through, the chapter is the whole of the work on it."""
    items = lib.rest.get((wid, f"{book}.{chapter}", after))
    if not items:
        return ""
    inner = "".join(f'<h3 class="lg-rest-h">{e(x["text"])}</h3>' if x["kind"] == "heading" else f"<p>{e(x['text'])}</p>"
                    for x in items)
    return f'<div class="lg-rest">{inner}</div>'


def chapter_opening(lib, book, chapter):
    """(text, work) of Matthew Henry's opening of a chapter, where his
    commentary on it begins with one (library/rest/, copied from the same
    page), or None."""
    for wid in sorted(w for w in lib.works if w == "henry" or w.startswith("henry-")):
        items = lib.rest.get((wid, f"{book}.{chapter}", None))
        if items and items[0]["kind"] == "text" and len(items[0]["text"].split()) >= 12:
            return items[0]["text"], wid
    return None


def opening_html(lib, book, chapter):
    """Henry's opening of the chapter, quoted and credited, on its Bible page."""
    found = chapter_opening(lib, book, chapter)
    if not found:
        return ""
    text, wid = found
    a = lib.author_of(wid)
    return (f'<section class="lg-opening" aria-labelledby="h-opening"><h2 id="h-opening">{e(t("chapter.opening_heading", name=short_name(a), chapter=f"{one(lib.books[book]["en"])} {chapter}"))}</h2>'
            f'<blockquote><p>{e(text)}</p></blockquote>'
            f'<p class="lg-quiet">{e(t("chapter.opening_from", name=a["name"], title=short_title(lib.works[wid])))} '
            f'<a href="{work_chapter_url(wid, book, chapter)}">{e(t("chapter.opening_more", name=short_name(a)))}</a></p></section>')


def work_chapter_page(lib, wid, book, chapter, comments):
    """One chapter of a work: its excerpts in order, beside the work's contents."""
    w, a = lib.works[wid], lib.author_of(wid)
    chapters = list(work_chapters(comments))
    here = work_chapters(comments)[(book, chapter)]
    name = f'{cname(lib, book)} {chapter}'
    full = []
    text = lib.plain(book, chapter)
    shown, anchored = None, set()
    src = Counter(c.get("source_url", "") for c in here).most_common(1)[0][0]
    for c in here:
        b, ch, v = ref_parts(c["start"])
        _, ech, ev = ref_parts(c["end"])
        ref = f"{cname(lib, b)} {ch}:{v}" + (f"–{ev}" if (ech, ev) != (ch, v) else "")
        heading = lemma_html(c["heading"])
        paras = "".join(f"<p>{e(p.strip())}</p>" for p in c["text"].split("\n\n"))
        # The verse being commented on, in the margin, once for a run of
        # excerpts on the same verses (at most three verses of it).
        side, label = "", ""
        if (v, ech, ev) != shown:
            shown = (v, ech, ev)
            last = min(ev if ech == ch else max(text), v + 2)
            words = " ".join(f'<sup>{x}</sup>{e(text[x])}' for x in range(v, last + 1) if x in text)
            more = " …" if last < (ev if ech == ch else max(text)) else ""
            side = (f'<div class="lg-side"><p class="label">{e(ref)} · {e(t("work.bible_text"))}</p>'
                    f'<p class="lg-side-text">{words}{more}</p></div>') if words else ""
            anchor = f' id="v{v}"' if v not in anchored else ""
            anchored.add(v)
            # The reference links to the excerpt on its verse page, the page
            # that is its main home for search engines, where there is one.
            home = excerpt_href(lib, c)
            home = home if not home.startswith("/works/") else f"{chapter_url(b, ch)}#v{v}"
            label = (f'<p class="lg-ref"{anchor}><a href="{home}" '
                     f'title="{e(t("work.open_verse", ref=ref))}">{e(ref)}</a></p>')
        actions = excerpt_actions(lib, c, work_chapter_url(wid, book, chapter), lean=True, page_src=src)
        full.append(f'<article class="lg-excerpt lg-excerpt-side" id="{e(c["id"])}">{label}{heading}<div class="lg-text">{paras}</div>{side}{actions}</article>')
        full.append(rest_html(lib, wid, book, chapter, c["id"]))
    top = rest_html(lib, wid, book, chapter, None)
    rest_note = (f'<p class="lg-rest-note">{e(t("work.rest_note", name=short_name(a)))}</p>'
                 if top or any(lib.rest.get((wid, f"{book}.{chapter}", c["id"])) for c in here) else "")
    i = chapters.index((book, chapter))
    turns = [f'<a rel="prev" href="{work_chapter_url(wid, *chapters[i - 1])}">&larr; {e(cname(lib, chapters[i - 1][0]))} {chapters[i - 1][1]}</a>'
             if i else "<span></span>",
             f'<a rel="next" href="{work_chapter_url(wid, *chapters[i + 1])}">{e(cname(lib, chapters[i + 1][0]))} {chapters[i + 1][1]} &rarr;</a>'
             if i + 1 < len(chapters) else "<span></span>"]
    body = f"""
<div class="lg-work-layout">
<nav class="lg-work-toc" aria-labelledby="toc-h"><p class="label" id="toc-h"><a href="/works/{wid}/#contents">{e(t("work.contents"))}</a></p>
<ol class="lg-contents">{work_contents(lib, wid, comments, (book, chapter))}</ol></nav>
<article class="lg-work-main">
<header class="page-head"><p class="eyebrow"><a href="/commentators/{a["id"]}/">{e(a["name"])}</a> · <a href="/works/{wid}/">{e(w["title"])}</a></p>
<h1>{e(t("work.chapter_title", name=a["name"], chapter=name))}</h1><p class="dek">{e(t("work.chapter_dek", n=len(here), name=name))}</p></header>
{rest_note}<div class="lg-book lg-book-side">{top}{"".join(full)}</div>{xact_template(lib, wid, work_chapter_url(wid, book, chapter), src)}
<nav class="lg-turns" aria-label="{e(w["title"])}">{"".join(turns)}</nav>
{also_on_chapter(lib, wid, book, chapter)}
{last_line()}
</article></div>"""
    crumbs = breadcrumbs((t("commentators.title"), "/commentators/"), (a["name"], f'/commentators/{a["id"]}/'),
                         (w["title"], f"/works/{wid}/"), (name, work_chapter_url(wid, book, chapter)))
    # What the page is: one chapter of a work, by its commentator, about a
    # chapter of the Bible.
    own = SITE_URL + work_chapter_url(wid, book, chapter)
    about = {"@context": "https://schema.org", "@type": "WebPage", "name": t("work.chapter_title", name=a["name"], chapter=name),
             "url": own, "inLanguage": LANG, "isAccessibleForFree": True,
             "about": {"@type": "CreativeWork", "name": name, "isPartOf": {"@type": "Book", "name": lib.books[book]["en"]}},
             "mainEntity": {"@type": "Chapter", "name": name, "url": own, "author": {"@id": person_id(a)},
                            "isPartOf": work_ld(lib, wid)}}
    return page(lib, t("work.chapter_title", name=a["name"], chapter=name), body, work_chapter_url(wid, book, chapter),
                current="/commentators/", ld=(about, crumbs), card=f'commentator-{a["id"]}.png',
                head_title=(t("work.chapter_head_known", known=NAMES["works"][wid], name=a["name"], chapter=name)
                            if wid in NAMES["works"] else t("work.chapter_head_title", name=a["name"], chapter=name)),
                description=t("work.chapter_description", name=a["name"], title=work_label(w), year=w["published"],
                              chapter=name, n=len(here)))


def text_titled(x):
    """1 if a whole text opens with its title ("Homily LV."), else 0: Homily LIV
    of Chrysostom on Matthew has no page of its own and opens on its first words."""
    first = x["paragraphs"][0] if x["paragraphs"] else None
    return 1 if first and len(first["text"]) < 60 and not first["excerpts"] else 0


def text_lead(x):
    """The short headings under a homily's title: "John i. 1", "Chapter I. 1–5"."""
    out = []
    start = text_titled(x)
    if not start:
        return ""
    for p in x["paragraphs"][start:start + 2]:
        if len(p["text"]) >= 60 or p["excerpts"] or re.match(r"\d+\.\s", p["text"]):   # a section's heading
            break
        out.append(p["text"])
    return " · ".join(out)


def text_body(x):
    """A whole text's paragraphs after its title and the headings under it:
    the ones its page sets out, each with its id."""
    lead = text_lead(x)
    return x["paragraphs"][text_titled(x) + (lead.count(" · ") + 1 if lead else 0):]


def linked_html(lib, text, cites):
    """Text with the Scripture it cites made into links."""
    h, pos = [], 0
    for c in sorted(cites, key=lambda c: c["at"]):
        if c["at"] < pos:
            continue
        href = verse_href(lib, c["start"])
        words = e(text[c["at"]:c["at"] + len(c["text"])])
        label = e(scripture.label(c["start"], c["end"]))
        h.append(e(text[pos:c["at"]]))
        h.append(f'<a class="lg-cite" href="{e(href)}" title="{label}">{words}</a>' if href
                 else f'<span class="lg-cite" title="{label}">{words}</span>')
        pos = c["at"] + len(c["text"])
    return lang_spans("".join(h) + e(text[pos:]))


def text_page(lib, wid, x):
    """A whole homily or tractate, paragraph by paragraph, marking the
    passages Logia sets beside a verse and those the Catena quotes."""
    w, a = lib.works[wid], lib.author_of(wid)
    name = locus_label(w, x["locus"])
    lead = text_lead(x)
    paras = text_body(x)
    quoted = {}
    for c in lib.comments:
        for q in c["quotes"]:
            if q["work"] == wid and q["para"]:
                quoted.setdefault(q["para"], []).append(q)
    body, section, dropped = [], None, False
    for n, p in enumerate(paras):
        sec = p["locus"].split(".")[-1] if p["locus"] else None
        if sec != section:
            if section is not None:
                body.append("</section>")
            # The section's number as the edition gives it (Hom. 4.2), a link
            # to itself, so a passage can be cited and shared.
            label = f'{x["locus"]}.{sec}' if sec and sec != x["locus"] else ""
            body.append(f'<section class="lg-section" id="s{sec}">'
                        + (f'<a class="lg-sec-n" href="#s{sec}" title="{e(locus_label(w, label))}">{e(label)}</a>' if label else ""))
            section = sec
        if p["verse"] and p["verse"] != (paras[n - 1]["verse"] if n else None):
            href = verse_href(lib, p["verse"])
            label = e(scripture.label(p["verse"]))
            body.append('<p class="lg-verse">' + (f'<a href="{e(href)}">{label}</a>' if href else label) + "</p>")
        head = len(p["text"]) < 60 and not p["cites"] and not re.search(r"[.?!”]$", p["text"])
        cls = " ".join(k for k, on in (("lg-head", head), ("lg-held", p["excerpts"])) if on)
        h, more = dress_para(linked_html(lib, p["text"], p["cites"]), drop=not head and not dropped)
        dropped = dropped or "lg-dropped" in more
        cls = " ".join(([cls] if cls else []) + more)
        body.append(f'<p id="{e(p["id"])}"' + (f' class="{cls}"' if cls else "") + f'>{h}</p>')
        marks = []
        after = paras[n + 1]["excerpts"] if n + 1 < len(paras) else []
        for cid in (cid for cid in p["excerpts"] if cid not in after):     # once, under its last paragraph
            c = lib.by_id[cid]
            href = lib.verse_link(c["start"], wid)
            if href:
                marks.append(f'<a href="{e(href)}">{e(t("text.in_logia", ref=scripture.label(c["start"], c["end"])))}</a>')
        for q in quoted.get(p["id"], []):
            cat = lib.by_id[q["in"]]
            href = lib.verse_link(cat["start"], cat["work"])
            ref = e(scripture.label(cat["start"], cat["end"]))
            link = f'<a href="{e(href)}">{ref}</a>' if href else ref
            note = "" if q["status"] == "reviewed" else " " + e(t("reader.unchecked"))
            marks.append(f'<span>{t("text.quoted", name=e(lib.author_of(cat["work"])["name"]), title="<i>" + e(lib.works[cat["work"]]["title"].split(":")[0]) + "</i>", ref=link)}{note}</span>')
        if marks:
            body.append(f'<div class="lg-marks">{"".join(marks)}</div>')
    if section is not None:
        body.append("</section>")
    minutes = t("commentators.minutes", n=reading_minutes(" ".join(p["text"] for p in paras)))
    siblings = lib.texts[wid]
    i = siblings.index(x)
    turns = [f'<a rel="prev" href="/works/{wid}/{siblings[i - 1]["locus"]}/">&larr; {e(locus_label(w, siblings[i - 1]["locus"]))}</a>'
             if i else "<span></span>",
             f'<a rel="next" href="/works/{wid}/{siblings[i + 1]["locus"]}/">{e(locus_label(w, siblings[i + 1]["locus"]))} &rarr;</a>'
             if i + 1 < len(siblings) else "<span></span>"]
    # The work's divisions beside the text, this one marked, each with its verses.
    toc = "".join(f'<li><a href="/works/{wid}/{y["locus"]}/"{" aria-current=page" if y is x else ""}>'
                  f'<span>{e(locus_label(w, y["locus"]))}</span><span class="lg-quiet">{e(scripture.label(y["verses"]["start"], y["verses"]["end"]))}</span></a></li>'
                  for y in siblings)
    html_body = f"""
<div class="lg-work-layout lg-text-layout">
<nav class="lg-work-toc" aria-labelledby="toc-h"><p class="label" id="toc-h"><a href="/works/{wid}/">{e(t("text.contents", divisions=plural(w["divisions"][0])))}</a></p>
{f'<input type="search" class="lg-toc-find" placeholder="{e(t("text.toc_find"))}" aria-label="{e(t("text.toc_find"))}" hidden>' if len(siblings) > 12 else ""}
<ol class="lg-contents" data-read-key="logia-texts-read">{toc}</ol></nav>
<article class="lg-work-main">
<header class="page-head"><p class="eyebrow"><a href="/works/{wid}/">{e(w["title"])}</a> · {e(scripture.label(x["verses"]["start"], x["verses"]["end"]))}</p>
<h1>{e(name)} <span class="lg-h1-sub">{e(t("text.h1_sub", name=short_name(a), title=short_title(w)))}</span></h1><p class="dek">{e(lead)}</p>
<p class="lg-quiet lg-text-byline">{t("text.byline", name=f'<a href="/commentators/{a["id"]}/">{e(a["name"])}</a>',
                                         source=f'<a href="{e(x["url"])}" rel="noopener">{e(t("text.source_ccel"))} ↗</a>',
                                         minutes=e(minutes))}</p>
<p class="actions lg-text-listen">{listen_button()}</p>
<nav class="lg-turns lg-turns-top" aria-label="{e(w["title"])}">{"".join(turns)}</nav></header>
<div class="lg-read-progress" aria-hidden="true"><span></span></div>
<div class="lg-whole">{"".join(body)}</div>
{text_finis(lib, wid, x, siblings, minutes)}
<nav class="lg-turns" aria-label="{e(t("text.turns_end", title=w["title"]))}">{"".join(turns)}</nav>
<p class="lg-quiet lg-whole-note">{e(t("text.note", edition=w["edition"]))}</p>
{last_line()}
</article></div>"""
    head_title = t("text.head_title", name=a["name"], where=name, book=lib.books[ref_parts(x["verses"]["start"])[0]]["en"],
                   ref=scripture.label(x["verses"]["start"], x["verses"]["end"]))
    # What the homily is on, by the heading of the passage it opens on
    # ("… (Matthew 13:10–11): Why Jesus speaks in parables"), where the
    # title still fits a results page.
    subject = section_heading(lib, x["verses"]["start"])
    if subject and len(head_title) + len(subject) <= 100:
        head_title = t("text.head_title_on", title=head_title.removesuffix(" · Logia"), subject=subject)
    path = f"/works/{wid}/{x['locus']}/"
    # The homily as a part of its book, by its author, on its passage, from
    # its source; the same Person and Book the verse pages give.
    chapter_ld = {"@context": "https://schema.org", "@type": "Chapter", "name": name, "url": SITE_URL + path,
                  "author": {k: v for k, v in person_ld(a, lib.identifiers.get(a["id"])).items() if k != "@context"},
                  "isPartOf": work_ld(lib, wid), "about": scripture.label(x["verses"]["start"], x["verses"]["end"]),
                  "isBasedOn": x["url"], "inLanguage": LANG, "isAccessibleForFree": True}
    crumbs = breadcrumbs((t("commentators.title"), "/commentators/"), (a["name"], f'/commentators/{a["id"]}/'),
                         (w["title"], f"/works/{wid}/"), (name, path))
    return page(lib, f'{a["name"]}, {name}', html_body, path, current="/commentators/",
                head_title=head_title, ld=(chapter_ld, crumbs),
                description=t("text.description", name=a["name"], title=w["title"], where=name), meta=citation_meta(a, w, name))


def preface_url(x):
    return f'/works/{x["works"][0]}/preface/'


def preface_text(x, text):
    """A paragraph of a preface with the scan's misreadings corrected, in order, as excerpts are."""
    for c in x["corrections"]:
        text = text.replace(c["from"], c["to"])
    return text


def preface_page(lib, x):
    """The preface an edition printed, copied from its scan: what its editors
    said about how it was made and what its labels mean."""
    wid = x["works"][0]
    w = lib.works[wid]
    path = preface_url(x)
    parts, words = [], []
    for sec in x["sections"]:
        paras = [preface_text(x, p) for p in sec["paragraphs"]]
        words += paras
        sid = sec["heading"].lower()
        body = "".join(f'<p class="lg-dateline">{e(p)}</p>' if len(p) < 40 else f"<p>{e(p)}</p>" for p in paras)
        sign = f'<p class="lg-signed">{e(sec["signed"])}</p>' if sec.get("signed") else ""
        parts.append(f'<section class="lg-section" id="{e(sid)}"><h2>{e(sec["heading"])}</h2>{body}{sign}</section>')
    others = [f'<a href="/works/{o}/">{e(lib.works[o]["title"].split(":")[0])}{e(" (" + name_list(work_books(lib, o)) + ")") if work_books(lib, o) else ""}</a>'
              for o in x["works"] if o in lib.works]
    minutes = t("commentators.minutes", n=reading_minutes(" ".join(words)))
    body = f"""
<article class="lg-work-main lg-preface">
<header class="page-head"><p class="eyebrow"><a href="/works/{wid}/"><i>{e(w["title"].split(":")[0])}</i></a></p>
<h1>{e(x["title"])}</h1><p class="dek">{e(t("preface.dek", by=x["by"], edition=x["edition"]))}</p>
<p class="lg-quiet lg-text-byline">{e(t("preface.byline", minutes=minutes))} · <a href="{e(x["source_url"])}" rel="noopener">{e(t("preface.scan"))} ↗</a></p>
<p class="lg-quiet">{e(t("preface.works"))} {" · ".join(others)}</p></header>
<p class="lg-guide-draft">{ai_mark(x["status"])} {e(t("preface.draft_note"))}</p>
<div class="lg-whole">{"".join(parts)}</div>
<p class="lg-quiet lg-whole-note">{e(t("preface.note", n=len(x["corrections"])))}</p>
{last_line()}
</article>"""
    crumbs = breadcrumbs((t("commentators.title"), "/commentators/"), (w["title"], f"/works/{wid}/"), (x["title"], path))
    return path, page(lib, x["title"], body, path, current="/commentators/", ld=(crumbs,),
                      description=t("preface.description", title=x["title"], by=x["by"]))


def last_line():
    """A long page's quiet ending above the footer: a fleuron and one line."""
    return (f'<div class="lg-lastline"><span class="lg-fleuron" aria-hidden="true">❧</span>'
            f'<p>{e(t("beauty.last_line"))}</p></div>')


def text_finis(lib, wid, x, siblings, minutes):
    """The end of a whole text, as a printed book marks it: a fleuron, "End
    of Tractate 12" with its reading time, and the next one's name and first
    words (a catchword) to lead the reader on."""
    w = lib.works[wid]
    i = siblings.index(x)
    nxt = ""
    if i + 1 < len(siblings):
        y = siblings[i + 1]
        first = next((p["text"] for p in text_body(y) if len(p["text"]) >= 60), "")
        first = PARA_NUM.sub("", first, count=1)
        catch = f' <span class="lg-catch">{e(snippet(first, 6))}</span>' if first else ""
        nxt = (f'<p class="lg-finis-next"><a href="/works/{wid}/{y["locus"]}/">'
               f'{e(t("beauty.finis_next", name=locus_label(w, y["locus"]), ref=scripture.label(y["verses"]["start"], y["verses"]["end"])))} &rarr;</a>{catch}</p>')
    return (f'<aside class="lg-finis" aria-label="{e(t("beauty.finis", name=locus_label(w, x["locus"])))}"><span class="lg-fleuron" aria-hidden="true">❧</span>'
            f'<p class="lg-finis-h">{e(t("beauty.finis", name=locus_label(w, x["locus"])))}</p>'
            f'<p class="lg-quiet">{e(minutes)}</p>{nxt}</aside>')


def signed_in_page(lib):
    """Where Open Word Bible sends a reader back with a single-use code
    (#code=...&to=...); web/account.js trades it for a token and goes on."""
    body = f"""
<section class="auth" id="signed-in"><div class="auth-card auth-message">
{MARK}
<h1>{e(t("account.signed_in_title"))}</h1>
<p class="auth-dek">{e(t("account.signed_in_dek"))}</p>
<p id="signed-in-status" role="status"></p>
<p><a class="button" id="signed-in-retry" href="{OWB_SITE}/handoff/?site=logia&amp;to=%2F" hidden>{e(t("account.try_again"))}</a></p>
</div></section>"""
    return page(lib, t("account.signed_in_title"), body, "/signed-in/", description=t("account.signed_in_dek"),
                noindex=True)


# The sections of /saved/ ("Your Logia"), in the order of its tabs; each
# tab's count is filled in by web/plans.js.
MINE_TABS = ("plans", "saved-page", "notes", "highlights", "sheets", "recent", "searches", "offline")


def saved_page(lib):
    """The reader's saved comments; web/account.js fills it in. Signed out,
    it shows what saving does, with an excerpt as it would be kept."""
    sample = ""
    on = sorted((c for c in lib.comments if c["start"] == c["end"] == SAVED_EXAMPLE), key=lambda c: (lib.ordered_works().index(c["work"]), c["id"]))
    calvin = [c for c in on if c["work"] == "calvin"] or on
    if calvin:
        c = calvin[0]
        a = lib.author_of(c["work"])
        sample = (f'<div class="lg-saved lg-saved-sample" aria-hidden="true"><p class="lg-saved-eg">{e(t("mine.example"))}</p><p class="lg-saved-who"><b>{e(a["name"])}</b> '
                  f'{e(t("commentators.on", ref=scripture.label(c["start"])))}</p><p class="lg-saved-text">{e(snippet(c["text"], 26))}</p></div>')
    href = f"{OWB_SITE}/handoff/?site=logia&to={quote('/saved/', safe='')}"
    body = f"""
<header class="page-head"><p class="eyebrow">{e(t("account.saved_title"))}</p>
<h1>{e(t("mine.heading"))}</h1><p class="dek">{e(t("mine.dek"))}</p>
<p class="lg-plate" aria-hidden="true"><i>{e(t("beauty.plate"))}</i><b>{e(t("account.saved_title"))}</b></p></header>
<nav class="lg-saved-tabs" aria-label="{e(t("mine.tabs"))}">{"".join(f'<a href="#{k}" data-count="{k}">{e(t("mine.tab_" + k))}<span class="lg-saved-n"></span></a>' for k in MINE_TABS)}</nav>
<section class="lg-block" id="plans" data-study="plans"></section>
<section class="lg-block" id="saved-page"><h2 id="h-saved">{e(t("account.saved_heading"))}</h2><p class="lg-quiet" id="saved-note" role="status"></p>
<div class="lg-saved-tools" id="saved-tools" hidden><div class="lg-saved-colls" id="saved-collections" role="group" aria-label="{e(t("account.ui.collection"))}"></div>
<p class="lg-saved-export"><button type="button" class="button ghost" id="saved-copy">{e(t("account.ui.copy_all"))}</button>
<button type="button" class="button ghost" id="saved-download">{e(t("account.ui.download"))}</button></p></div>
<datalist id="saved-collection-names"></datalist>
<ul class="lg-saved-list" id="saved-list"></ul>
<div class="lg-saved-empty" id="saved-empty" hidden>{sample}
<h2>{e(t("account.saved_empty_title"))}</h2><p>{e(t("account.saved_empty_text"))}</p>
<p class="actions"><a class="button" href="{e(href)}" data-login>{icon("user")} {e(t("account.saved_empty_sign_in"))}</a>
<a class="button ghost" href="/jhn/3/#v16">{e(t("account.saved_empty_try"))}</a></p></div></section>
<section class="lg-block" id="notes" data-study="notes"></section>
<section class="lg-block" id="highlights" data-study="highlights" data-names="{e(json.dumps({"books": {k: one(v["en"]) for k, v in lib.books.items()}, "works": {w: (lib.author_of(w).get("short_name") or lib.author_of(w)["name"]) for w in lib.works}}, ensure_ascii=False, separators=(",", ":")))}"></section>
<section class="lg-block" id="sheets" data-study="sheets"></section>
<section class="lg-block" id="recent" data-study="recent"></section>
<section class="lg-block" id="searches" data-study="searches"></section>
<section class="lg-block" id="offline" data-study="offline" hidden></section>"""
    return page(lib, t("account.saved_title"), body, "/saved/", noindex=True, styles=("logia-saved.css", "logia-plan.css"))


def offline_page(lib):
    """What the service worker (web/sw.js) shows for a page not saved on
    this device when there is no connection. web/logia.js lists what is."""
    body = f"""
<header class="page-head"><p class="eyebrow"><a href="/about/">{e(t("nav.about"))}</a></p><h1>{e(t("offline.heading"))}</h1><p class="dek">{e(t("offline.dek"))}</p></header>
<section class="lg-block" aria-labelledby="h-saved"><h2 id="h-saved">{e(t("offline.saved"))}</h2>
<ul class="lg-offline-list" id="lg-offline-list" data-none="{e(t("offline.none"))}"></ul></section>
<p class="actions"><a class="button" href="/">{e(t("offline.home"))}</a></p>"""
    return page(lib, t("offline.title"), body, "/offline/", description=t("offline.dek"), noindex=True, canonical=False)


APP_ICONS = (("icon-192.png", "192x192", "any"), ("icon-512.png", "512x512", "any"), ("maskable-512.png", "512x512", "maskable"))
# The service worker keeps these from its first visit: the page frame and the
# offline page (web/sw.js).
SHELL_FONTS = ("/fonts/hanken-grotesk-latin-wght-normal.woff2", "/fonts/gentium-book-plus-latin-400-normal.woff2")


def app_manifest():
    """The web app manifest, so Logia can be installed to a home screen."""
    return json.dumps({
        "name": t("site.name"), "short_name": t("site.name"), "description": t("site.description"),
        "lang": LANG, "start_url": "/", "scope": "/", "display": "standalone",
        "background_color": "#faf6ef", "theme_color": "#f4eee3",
        "icons": [{"src": f"/icons/{n}", "sizes": z, "type": "image/png", "purpose": p} for n, z, p in APP_ICONS],
    }, ensure_ascii=False, indent=1) + "\n"


def service_worker(offline_html, lib=None):
    """web/sw.js with its list of files to keep from the first visit (the
    header's menus among them, for offline reading), and a version that
    changes whenever any of them does."""
    shell = [asset(n) for n in ("style.css", "logia.css", "site.js", "account.js", "logia.js", "study.js", "plans.js", "sheets.js", "reader.js", *JS_PARTS)]
    shell += ([menus_file(lib)[1]] if lib else []) + ["/favicon.svg", "/offline/", *SHELL_FONTS]
    version = hashlib.sha256((json.dumps(shell) + offline_html).encode()).hexdigest()[:10]
    text = published("sw.js")
    return text.replace("var SHELL = [];", f"var SHELL = {json.dumps(shell)};", 1).replace(
        'var VERSION = "dev";', f'var VERSION = "{version}";', 1)


def not_found_page(lib):
    """Served by Render for any address with no page (/404.html). It can be
    served at any depth, so every link on it is absolute; signing in from it
    returns to the home page."""
    body = f"""
<section class="auth lg-not-found"><div class="auth-card auth-message">
{MARK}
<h1>{e(t("not_found.heading"))}</h1>
<p class="lg-guess" id="nf-guess" data-text="{e(t("not_found.guess"))}" hidden></p>
<p class="auth-dek">{e(t("not_found.dek"))}</p>
{search_box(lib, "nf-q", "hero-search lg-nf-search", inline=False)}
<p class="hero-try lg-nf-try">{e(t("search.try"))} <a href="/jhn/1/#v1">John 1:1</a> <a href="/jhn/3/#v16">John 3:16</a> <a href="/jhn/14/#v6">John 14:6</a></p>
<p class="lg-not-found-links"><a class="button" href="/">{e(t("not_found.home"))}</a>
<a class="button ghost" href="/read/">{e(t("not_found.read"))}</a></p>
</div></section>"""
    return page(lib, t("not_found.title"), body, "/", description=t("not_found.dek"), noindex=True, canonical=False)


def chapter_file(lib, book, chapter):
    """A chapter's commentary as JSON, for the Saved page (/data/<BOOK>.<chapter>.json)."""
    bible = lib.bible(book, chapter)
    by_work = lib.in_chapter(book, chapter, bible["verses"][-1])
    return {"book": book, "chapter": chapter, "bookName": lib.books[book]["en"], "commentaries": [
        {"work_id": w, "author": lib.author_of(w)["name"], "title": lib.works[w]["title"],
         "era": lib.author_of(w)["era"], "dates": lib.author_of(w)["dates"],
         "entries": [{"start": x["start"], "end": x["end"], "excerpt": x["excerpt"]} for x in by_work[w]]}
        for w in lib.ordered_works(by_work)]}


# The About page's real examples, read from the library: one excerpt
# followed through the checks, the verse the name comes from, and a
# correction from each of four scans (work, the scan's reading).
ABOUT_EXAMPLE = "ryle.JHN.1.1.1"
ABOUT_NAME_VERSE = "ROM.3.2"
ABOUT_FIXES = (("ryle", "Let ns"), ("westcott", "which twos eternally"), ("bengel-romans", "of one mail"), ("godet-romans", "Bomans"))
ABOUT_RECENT = 3


def day_label(iso):
    d = datetime.date.fromisoformat(iso)
    return f"{d.day} {t('plan.months')[d.month - 1]} {d.year}"


def manifest_files():
    return load(os.path.join(ROOT, "sources", "manifest.json"))["files"]


def works_added():
    """{work: the day its record was first committed}, from the git history.
    Empty where there is none to read (a shallow clone), and the page then
    leaves the list out."""
    try:
        shallow = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT, capture_output=True,
                                 text=True, timeout=30).stdout.strip()
        if shallow != "false":
            return {}
        out = subprocess.run(["git", "log", "--diff-filter=A", "--format=%ad", "--date=short", "--name-only", "--",
                              "library/works/"], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    added, day = {}, None
    for line in out.splitlines():
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", line):
            day = line
        elif line.startswith("library/works/") and line.endswith(".json") and day:
            added[os.path.basename(line)[:-5]] = day   # oldest last, so the first commit wins
    return added


def about_stats(lib):
    """The library's size: excerpts, commentators, works, books and scan fixes."""
    books = [lib.books[b]["en"] for b in lib.books if any(x == b for x, _c in lib.coverage())]
    items = ((f"{len(lib.comments):,}", t("about.stats.excerpts")), (str(len(lib.authors)), t("about.stats.commentators")),
             (str(len(lib.works)), t("about.stats.works")), (str(len(books)), t("about.stats.books")),
             (f"{sum(len(v) for v in lib.fixes.values()):,}", t("about.stats.fixes")))
    # Five equal columns of a number and a one-word label; the books are
    # named on a line of their own, so no caption is longer than the rest.
    return ('<ul class="lg-ab-stats">' + "".join(f"<li><b>{n}</b><span>{e(label)}</span></li>" for n, label in items) + "</ul>"
            f'<p class="lg-ab-books">{e(t("about.stats.books_list", books=name_list(books)))}</p>')


def about_example(lib):
    """A verse and the opening of one commentator's excerpt on it, as copied."""
    c = lib.by_id.get(ABOUT_EXAMPLE)
    if not c:
        return ""
    book, chapter, verse = ref_parts(c["start"])
    a, w = lib.author_of(c["work"]), lib.works[c["work"]]
    ref = f'{cname(lib, book)} {chapter}:{verse}'
    text = plain_verses(lib.bible(book, chapter)).get(verse, "")
    lead = next(p for p in c["text"].split("\n\n") if p.strip())
    n = len({x["work"] for x in lib.comments if x["start"] <= c["start"] <= x["end"] and ref_parts(x["start"])[0] == book})
    href = chapter_url(book, chapter) + f"#v{verse}"
    return (f'<figure class="lg-ab-example"><p class="eyebrow">{e(t("about.example_label"))}</p>'
            f'<blockquote class="lg-ab-verse"><p>{e(text)}</p><footer><a href="{href}">{e(ref)}</a></footer></blockquote>'
            f'<div class="lg-ab-voice"><p class="lg-ab-who"><a href="/commentators/{a["id"]}/"><b>{e(a["name"])}</b></a> '
            f'<span>{e(a["tradition"])} · {e(a["dates"])}</span></p>'
            f'<p class="lg-ab-excerpt">{e(snippet(lead, 60))}</p>'
            f'<p class="lg-quiet"><i>{e(t("about.example_from", title=w["title"], year=w["published"]))}</i> '
            f'<a href="{excerpt_href(lib, c)}">{e(t("about.example_whole"))}</a></p></div>'
            f'<p><a class="lg-more" href="{href}">{e(t("about.example_more", ref=ref, n=n))} {icon("arrow", 15)}</a></p></figure>')


def about_name(lib):
    """Where the name comes from, with the verse as the Open Word Bible reads it."""
    book, chapter, verse = ref_parts(ABOUT_NAME_VERSE)
    text = plain_verses(lib.bible(book, chapter)).get(verse, "") if (book, chapter) in lib.chapters else ""
    href = lib.verse_link(ABOUT_NAME_VERSE)
    note = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", e(t("about.name_note")))
    verse_html = (f'<p class="lg-ab-name-verse">{e(text)} <a href="{href}">{e(cname(lib, book))} {chapter}:{verse}</a></p>'
                  if text and href else "")
    more = (f'<p><a class="lg-more" href="{href}">{e(t("about.name_more"))} {icon("arrow", 15)}</a></p>'
            if href and href.startswith("/") else "")
    return (f'<div class="lg-ab-name"><p class="eyebrow">{e(t("about.name_label"))}</p>'
            f'<p class="lg-ab-name-words"><i>{e(t("about.name_words"))}</i></p>{verse_html}<p>{note}</p>{more}</div>')


def about_voices(lib):
    """The commentators on one line of centuries, and their traditions."""
    traditions = "".join(f'<span class="lg-pill lg-pill-ok">{e(x)}</span>'
                         for x in dict.fromkeys(a["tradition"] for a in lib.ordered_authors()))
    return (f'<p>{e(t("about.voices"))}</p>{timeline(lib)}'
            f'<p class="label lg-ab-label">{e(t("about.traditions"))}</p>'
            f'<p class="lg-pills">{traditions}</p>')


def about_library(lib):
    """Each book with commentary: how many works, how many of its verses, and
    the works fetched most recently."""
    cov = lib.coverage()
    rows = []
    for book in lib.books:
        chapters = [c for b, c in cov if b == book]
        if not chapters:
            continue
        works = {c["work"] for c in lib.comments if ref_parts(c["start"])[0] == book}
        done = sum(len(set(cov[(book, c)][1]) & set(chapter_verses(book, c))) for c in chapters)
        total = sum(len(chapter_verses(b, c)) for b, c in lib.chapters if b == book)
        rows.append(f'<tr><td><a href="/{book.lower()}/">{e(lib.books[book]["en"])}</a></td><td>{len(works)}</td>'
                    f'<td>{e(t("about.library_count", n=f"{done:,}", total=f"{total:,}"))}</td></tr>')
    table = (f'<div class="lg-table-wrap" tabindex="0"><table class="lg-words lg-ab-books"><thead><tr><th>{e(t("about.library_book"))}</th>'
             f'<th>{e(t("about.library_works"))}</th><th>{e(t("about.library_verses"))}</th></tr></thead>'
             f'<tbody>{"".join(rows)}</tbody></table></div>')
    added = works_added()
    recent = sorted((w for w in added if w in lib.works), key=lambda w: (added[w], w), reverse=True)[:ABOUT_RECENT]
    if not recent:
        return table
    items = "".join(f'<li><a href="/works/{w}/"><b>{e(lib.author_of(w)["name"])}</b> '
                    f'<span>{e(t("about.recent_row", title=lib.works[w]["title"], year=lib.works[w]["published"]))}</span></a>'
                    f'<span class="lg-quiet">{e(day_label(added[w]))}</span></li>' for w in recent)
    return (f'{table}<h3>{e(t("about.recent"))}</h3><ul class="lg-ab-recent">{items}</ul>'
            f'<p><a class="lg-more" href="/new/">{e(t("new.all"))} {icon("arrow", 15)}</a></p>')


def about_trail(lib):
    """The five steps, each shown for one real excerpt: its edition, the file
    it was copied from, how it was checked, a correction in it and its verse."""
    c = lib.by_id.get(ABOUT_EXAMPLE)
    titles = t("about.steps")
    if not c:
        return "".join(f'<li><b>{e(a)}</b><span>{e(b)}</span></li>' for a, b in titles)
    w = lib.works[c["work"]]
    book, chapter, verse = ref_parts(c["start"])
    ref = f'{cname(lib, book)} {chapter}:{verse}'
    src = c["sources"][0]
    rec = next((f for f in manifest_files() if f["work"] == c["work"] and os.path.basename(f["path"]) == src), None)
    with open(os.path.join(ROOT, "library", "comments", c["work"], f"{book}.json"), encoding="utf-8") as f:
        raw = next(x["text"] for x in json.load(f)["entries"] if x["id"] == c["id"])
    fix = next(((a, b) for a, b in lib.fixes.get(c["work"], []) if a.strip() and a in raw), None)
    saved = (t("about.trail_saved", file=rec["path"], date=day_label(rec["retrieved"])) if rec else "")
    examples = (t("about.trail_edition", edition=short_edition(w["edition"])),
                saved,
                t("about.trail_scan") if w.get("source_kind") == "scan" else t("about.trail_digital"),
                t("about.trail_fix", a=fix[0], b=fix[1]) if fix else t("about.trail_nofix"),
                t("about.trail_placed", ref=ref))
    links = (w["full_text_url"], f'{GITHUB_URL}/blob/main/{rec["path"]}' if rec else "", "", "",
             chapter_url(book, chapter) + f"#v{verse}")
    steps = "".join(
        f'<li><b>{e(a)}</b><span>{e(b)}</span>'
        + (f'<a class="lg-ab-eg" href="{e(link)}">{e(x)}</a>' if link else f'<span class="lg-ab-eg">{e(x)}</span>') + '</li>'
        for (a, b), x, link in zip(titles, examples, links))
    return steps, t("about.trail_title", name=lib.author_of(c["work"])["name"], ref=ref)


def checking_figure(lib):
    """How an excerpt reaches Logia, step by step for one real excerpt, then
    real correction pairs from four scans as the build applies them."""
    trail = about_trail(lib)
    steps, title = trail if isinstance(trail, tuple) else (trail, "")
    rows = []
    for work, wrong in ABOUT_FIXES:
        right = dict(lib.fixes.get(work, [])).get(wrong)
        if right and work in lib.works:
            name = f'{short_name(lib.author_of(work))}, {lib.books[ref_parts(next(c["start"] for c in lib.comments if c["work"] == work))[0]]["en"]}'
            rows.append(f'<tr><td><a href="/works/{work}/">{e(name)}</a></td><td><del>{e(wrong)}</del></td>'
                        f'<td><ins>{e(right)}</ins></td><td>{len(lib.fixes[work]):,}</td></tr>')
    fixes = ""
    if rows:
        fixes = (f'<h3>{e(t("about.fixes_title"))}</h3><div class="lg-table-wrap" tabindex="0"><table class="lg-words lg-ab-fixes"><thead><tr>'
                 f'<th>{e(t("about.fixes_work"))}</th><th>{e(t("about.fixes_scan"))}</th><th>{e(t("about.fixes_page"))}</th>'
                 f'<th>{e(t("about.fixes_n"))}</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
                 f'<p><a class="lg-more" href="{GITHUB_URL}/tree/main/library/corrections" rel="noopener">{e(t("about.fixes_all"))} ↗</a></p>')
    total = sum(len(v) for v in lib.fixes.values())
    cap = f'<p class="label lg-ab-label">{e(title)}</p>' if title else ""
    return (f'<figure class="lg-steps-fig">{cap}<ol class="lg-steps">{steps}</ol>'
            f'<figcaption class="lg-quiet">{e(t("about.steps_note", n=f"{len(lib.comments):,}", fixes=f"{total:,}"))}</figcaption></figure>'
            f'{fixes}<details class="lg-ab-details"><summary>{e(t("about.details"))}</summary><p>{e(t("about.details_text"))}</p></details>')


def about_open():
    tiles = "".join(f'<li><b>{e(a)}</b><span class="lg-pill lg-pill-ok">{e(b)}</span><span>{e(c)}</span></li>'
                    for a, b, c in t("about.open"))
    return (f'<ul class="lg-ab-tiles">{tiles}</ul><p class="lg-quiet">{e(t("about.open_note"))}</p>'
            f'<p class="lg-ab-actions"><a class="button" href="/open-data/">{e(t("open_data.about_link"))}</a> '
            f'<a class="button ghost" href="{GITHUB_URL}" rel="noopener">{e(t("about.github"))} ↗</a></p>')


def about_cite():
    citation = t("about.citation", url=SITE_URL + "/")
    return (f'<p>{e(t("about.cite"))}</p><div class="lg-cite-box"><p class="lg-cite-text">{e(citation)}</p>'
            f'<button type="button" class="button ghost lg-copy" data-copy="{e(citation)}" data-done="{e(t("work.cite_copied"))}">'
            f'{e(t("work.cite_copy"))}</button></div><p class="lg-quiet">{e(t("about.cite_note"))}</p>')


def about_help():
    items = "".join(f'<li><a href="{GITHUB_URL}/issues/new?template={e(tpl)}" rel="noopener"><b>{e(a)} ↗</b><span>{e(b)}</span></a></li>'
                    for a, b, tpl in t("about.help_items"))
    return (f'<p>{e(t("about.help"))}</p><ul class="lg-ab-tiles lg-ab-help">{items}</ul>'
            f'<p><a class="lg-more" href="/about/help/">{e(t("help.heading"))} {icon("arrow", 15)}</a> '
            f'<a class="lg-more" href="/translators/">{e(t("translators.heading"))} {icon("arrow", 15)}</a></p>')


def about_thanks(lib):
    """The sites Logia's texts were copied from, with the works from each,
    read from sources/manifest.json; then the Bible text and Sefaria."""
    hosts = {}
    for f in manifest_files():
        if f["work"] in lib.works:
            host = f["url"].split("/")[2]
            hosts.setdefault(host, {}).setdefault(lib.works[f["work"]]["author"], f["work"])
    names = t("about.hosts")
    rows = []
    for host, by in hosts.items():
        kinds = {lib.works[w].get("source_kind") for w in by.values()}
        who = name_list([short_name(a) for a in lib.ordered_authors() if a["id"] in by])
        key = "about.thanks_scans" if kinds == {"scan"} else "about.thanks_texts"
        rows.append(f'<tr><td><a href="https://{e(host)}/" rel="noopener">{e(names.get(host, host))}</a></td><td>{e(t(key, works=who))}</td></tr>')
    for (name, what), url in ((t("about.thanks_owb"), OWB_SITE + "/"), (t("about.thanks_sefaria"), "https://www.sefaria.org/")):
        rows.append(f'<tr><td><a href="{e(url)}" rel="noopener">{e(name)}</a></td><td>{e(what)}</td></tr>')
    return (f'<p>{e(t("about.thanks"))}</p><div class="lg-table-wrap" tabindex="0"><table class="lg-words lg-ab-thanks"><tbody>'
            f'{"".join(rows)}</tbody></table></div>')


def about_questions():
    return "".join(f'<details class="lg-ab-details"><summary>{e(q)}</summary><p>{e(a)}</p></details>' for q, a in t("about.questions"))


def colophon_page(lib):
    """How Logia's pages are made, set as a private press sets its colophon:
    the typefaces and who drew them, where the texts come from, and the
    ornaments, centred under a fleuron."""
    paras = "".join(f"<p>{e(x)}</p>" for x in t("beauty.colophon"))
    body = f"""
<article class="lg-colophon">
<header class="page-head"><p class="eyebrow"><a href="/about/">{e(t("about.title"))}</a></p>
<h1>{e(t("beauty.colophon_title"))}</h1></header>
<span class="lg-fleuron" aria-hidden="true">❧</span>
<div class="prose">{paras}</div>
<p class="lg-colophon-end">{e(t("beauty.colophon_end", n=f"{len(lib.comments):,}", date=datetime.date.today().isoformat()))}</p>
</article>"""
    return page(lib, t("beauty.colophon_title"), body, "/colophon/", current="/about/", description=t("beauty.colophon_description"),
                ld=(breadcrumbs((t("about.title"), "/about/"), (t("beauty.colophon_title"), "/colophon/")),))


def design_page(lib):
    """Logia's book touches in one place (seen in each theme by switching it
    in Settings), so they stay alike as they spread: seals, fleurons, a drop cap, a rubric, a manicule,
    the end of a text, a caption. Not for search engines."""
    seals = "".join(f'<span class="lg-mono lg-era-{i}">{e(name_initials(a))}</span>'
                    for i, a in ((ERAS.index(a["era"]), a) for a in [next(x for x in lib.ordered_authors() if x["era"] == era) for era in ERAS]))
    sample = (f'<div class="lg-ds-sample"><p class="lg-ds-label">{e(t("beauty.ds.seals"))}</p><p class="lg-ds-seals">{seals}</p>'
              f'<p class="lg-ds-label">{e(t("beauty.ds.fleurons"))}</p><p class="lg-ds-fleurons"><span class="lg-fleuron">❧</span> <span class="lg-fleuron">⁂</span> <span class="lg-fleuron">✠</span></p>'
              f'<hr class="ornament">'
              f'<p class="lg-ds-label">{e(t("beauty.ds.dropcap"))}</p><div class="lg-whole">{dressed_p(e(t("beauty.ds.dropcap_sample")), drop=True)}</div>'
              f'<p class="lg-ds-label">{e(t("beauty.ds.rubric"))}</p><p class="lg-rubric">{e(t("beauty.ds.rubric_sample"))}</p>'
              f'<p class="lg-ds-label">{e(t("beauty.ds.manicule"))}</p><p><a class="lg-start-here" href="/jhn/1/">{e(t("beauty.ds.manicule_sample"))}</a></p>'
              f'<p class="lg-ds-label">{e(t("beauty.ds.caption"))}</p><p class="lg-credit">{e(t("beauty.ds.caption_sample"))}</p></div>')
    themes = f'<section class="lg-ds-theme">{sample}</section>'
    body = f"""
<header class="page-head"><p class="eyebrow"><a href="/colophon/">{e(t("beauty.colophon_title"))}</a></p>
<h1>{e(t("beauty.ds.title"))}</h1><p class="dek">{e(t("beauty.ds.dek"))}</p></header>
<div class="lg-ds">{themes}</div>"""
    return page(lib, t("beauty.ds.title"), body, "/design/", noindex=True, description=t("beauty.ds.dek"))


def about_page(lib):
    sections = (("what", "".join(f"<p>{e(p)}</p>" for p in t("about.what")) + about_example(lib) + about_name(lib)),
                ("voices", about_voices(lib)),
                ("library", about_library(lib)),
                ("checked", f'<p>{e(t("about.checked"))}</p>' + checking_figure(lib)),
                ("bible", "".join(f"<p>{e(p)}</p>" for p in t("about.bible"))),
                ("languages", "".join(f"<p>{e(p)}</p>" for p in t("about.languages"))),
                ("open", about_open()),
                ("privacy", "".join(f"<p>{e(p)}</p>" for p in t("about.privacy"))
                 + (f'<p>{e(t("about.privacy_counter"))}</p>' if GOATCOUNTER else "")),
                ("cite", about_cite()),
                ("access", "".join(f"<p>{e(p)}</p>" for p in t("about.access"))
                 + f'<p><a href="{GITHUB_URL}/issues/new">{e(t("about.access_report"))}</a></p>'),
                ("help", about_help()),
                ("thanks", about_thanks(lib) + f'<p><a href="/colophon/">{e(t("beauty.colophon_link"))}</a></p>'),
                ("questions", about_questions()))
    toc = "".join(f'<li><a href="#{k}">{e(t("about.h." + k))}</a></li>' for k, _ in sections)
    parts = "".join(f'<section class="lg-ab-sec" id="{k}"><h2>{e(t("about.h." + k))}</h2>{html_}</section>' for k, html_ in sections)
    body = f"""
<header class="page-head"><p class="eyebrow">{e(t("about.title"))}</p>
<h1>{e(t("about.heading"))}</h1><p class="dek">{e(t("about.dek"))}</p>{about_stats(lib)}</header>
<div class="lg-ab-layout"><nav class="lg-ab-toc" aria-label="{e(t("about.toc"))}"><p class="label">{e(t("about.toc"))}</p><ul>{toc}</ul></nav>
<div class="prose lg-ab">{parts}</div></div>"""
    about = {"@context": "https://schema.org", "@type": "AboutPage", "name": t("about.title"), "url": SITE_URL + "/about/",
             "inLanguage": LANG, "about": {"@id": ORG_ID}}
    return page(lib, t("about.title"), body, "/about/", current="/about/", description=t("about.description"),
                ld=(about, breadcrumbs((t("about.title"), "/about/"))))


# --- Collections (/<book>/<id>/): passages that belong together -------------
#
# A collection is a set of verses or passages readers look for together,
# such as the "I am" sayings, listed in library/collections.json. Its page
# shows each one's text and, for each commentator, the opening words of
# their first excerpt on it, linked to where it is printed in full.

def collections(lib):
    return load(os.path.join(ROOT, "library", "collections.json"))["collections"]


def collection_path(col):
    """/<book>/<slug>/: a collection's id names its words in the catalog; its
    slug, where it has one, is its address (two books can each have parables)."""
    return f'/{col["book"].lower()}/{col.get("slug", col["id"])}/'


def collection_items(lib, key, items):
    """The blocks of a collection or topic page, one per passage: its
    reference, each commentator's first words on it and a link to read them
    all. Returns (blocks, contents links, excerpts in all, [work ids])."""
    blocks, toc, total, works = [], [], 0, []
    for i, item in enumerate(items, 1):
        book, sc, sv = ref_parts(item["start"])
        _b, ec, ev = ref_parts(item["end"])
        voices = in_passage(lib, book, (sc, sv), (ec, ev))
        n = sum(len(cs) for _w, cs in voices)
        total += n
        works += [w for w, _cs in voices if w not in works]
        single = (sc, sv) == (ec, ev)
        ref = verse_ref(lib, book, sc, sv) if single else passage_ref(lib, book, (sc, sv), (ec, ev))
        label = t(f'{key}.items.{item["key"]}')
        text = chapter_plain(book, sc).get(sv, "") if single else ""
        quote = f'<blockquote class="lg-vtext lg-ctext"{speech_attrs()}><p>{e(text)}</p></blockquote>' if text else ""
        rows = []
        for wid, cs in voices:
            a = lib.author_of(wid)
            c = cs[0]
            more = f' <span class="lg-quiet">{e(t("collection.and_more", n=len(cs) - 1))}</span>' if len(cs) > 1 else ""
            rows.append(f'<li><p class="lg-ex-ref"><a href="{excerpt_href(lib, c)}"><b>{e(short_name(a))}</b></a>'
                        f' <span class="lg-quiet">{e(a["dates"])}</span>{more}</p><div><p>{e(snippet(c["text"], 30))}</p></div></li>')
        where = verse_url(book, sc, sv) if single else section_url(lib, book, (sc, sv))
        all_link = (f'<p class="lg-vx-links"><a href="{where}">{e(t("collection.read_all" if single else "collection.read_passage", n=n, k=len(voices), ref=ref))}</a></p>'
                    if voices else "")
        anchor_id = item["key"]
        blocks.append(f'<section class="lg-voice" id="{e(anchor_id)}"><h3><span class="lg-cnum">{i}</span> {e(label)}</h3>'
                      f'<p class="lg-vmeta">{e(ref)}</p>{quote}<ul class="lg-excerpts">{"".join(rows)}</ul>{all_link}</section>')
        toc.append(f'<a href="#{e(anchor_id)}">{e(label)}</a>')
    return blocks, toc, total, works


def collection_page(lib, col):
    key = f'collections.{col["id"]}'
    book = col["book"]
    name = lib.books[book]["en"]
    path = collection_path(col)
    blocks, toc, total, _works = collection_items(lib, key, col["items"])
    note = f'<p class="lg-quiet">{e(t(key + ".note"))}</p>' if t(key + ".note") else ""
    body = f"""
<article class="lg-verse lg-collection">
<header class="page-head"><p class="eyebrow"><a href="/{book.lower()}/">{e(name)}</a> · {e(t("collection.eyebrow"))}</p>
<h1>{e(t(key + ".heading"))}</h1><p class="dek">{e(t(key + ".dek"))}</p>
<nav class="lg-chbar" aria-label="{e(t("verse.contents"))}">{"".join(toc)}</nav></header>
<section class="lg-block" id="items"><h2>{e(t("collection.passages"))}</h2>{"".join(blocks)}</section>
{note}
<p class="lg-quiet">{e(t("collection.how", n=total))}</p>
</article>
<script type="application/ld+json">{breadcrumbs_ld([("Logia", "/"), (name, f"/{book.lower()}/"), (t(key + ".heading"), path)])}</script>"""
    return path, page(lib, t(key + ".heading"), body, path, current="/read/",
                      head_title=t(key + ".title") + " · Logia", description=t(key + ".description"))


def section_url(lib, book, at):
    """The passage page of the section a verse is in, or the verse in the reader."""
    for _h, start, end in book_sections(book, lib.books[book]["chapters"]):
        if start <= at <= end and not passage_too_long(book, start, end):
            return passage_url(book, start, end)
    return f"{chapter_url(book, at[0])}#v{at[1]}"


def collection_links(lib, book):
    return " · ".join(f'<a href="{collection_path(c)}">{e(t("collections." + c["id"] + ".heading"))}</a>'
                      for c in collections(lib) if c["book"] == book)


# --- Topics (/topics/<id>/) ---------------------------------------------------
#
# A subject readers look up across the books in Logia (baptism, the Lord's
# Supper, election), as the passages of Scripture on it. A topic chooses
# passages, never excerpts: every commentator Logia holds on each passage
# is shown, so the page takes no side where the traditions differ.

def topics(lib):
    """The topics with at least one passage that has commentary, as
    library/topics.json lists them, each with only those passages."""
    out = []
    for tp in load(os.path.join(ROOT, "library", "topics.json"))["topics"]:
        items = [x for x in tp["items"] if in_passage(lib, *topic_span(x))]
        if items:
            out.append({**tp, "items": items})
    return out


def topic_holds(item, c):
    """Whether an excerpt begins within a topic's passage."""
    book, start, end = topic_span(item)
    b, ch, v = ref_parts(c["start"])
    return b == book and start <= (ch, v) <= end


def topic_span(item):
    book, sc, sv = ref_parts(item["start"])
    _b, ec, ev = ref_parts(item["end"])
    return book, (sc, sv), (ec, ev)


def topic_item_url(lib, item):
    """The page a topic's passage links to: its verse, or its section's passage page."""
    book, start, end = topic_span(item)
    return verse_url(book, *start) if start == end else section_url(lib, book, start)


def topic_reach(lib, tp):
    """(works heard on a topic, (book, chapter) its passages touch), kept on lib."""
    cache = lib.__dict__.setdefault("_topic_reach", {})
    if tp["id"] not in cache:
        works, chapters = set(), set()
        for x in tp["items"]:
            book, sc, sv = ref_parts(x["start"])
            _b, ec, ev = ref_parts(x["end"])
            works.update(w for w, _cs in in_passage(lib, book, (sc, sv), (ec, ev)))
            chapters.update((book, ch) for ch in range(sc, ec + 1))
        cache[tp["id"]] = (works, chapters)
    return cache[tp["id"]]


def related_topics(lib, tp, n=3):
    """The topics nearest one: those of its family (library/topics.json)
    first, then those whose passages share its chapters and books, the
    voices heard on both breaking ties."""
    family = {x: f["id"] for f in load(os.path.join(ROOT, "library", "topics.json")).get("families", []) for x in f["topics"]}
    works, chapters = topic_reach(lib, tp)
    books = {b for b, _c in chapters}
    scored = []
    for other in topics(lib):
        if other["id"] == tp["id"]:
            continue
        ow, oc = topic_reach(lib, other)
        ob = {b for b, _c in oc}
        jac = lambda a, b: len(a & b) / (len(a | b) or 1)  # noqa: E731
        score = (bool(family.get(tp["id"]) and family.get(tp["id"]) == family.get(other["id"]))
                 + 2 * jac(chapters, oc) + 0.5 * jac(books, ob) + 0.2 * jac(works, ow))
        scored.append((-score, t("topics." + other["id"] + ".heading"), other))
    return [x for _s, _h, x in sorted(scored)[:n]]


def topic_page(lib, tp):
    key = f'topics.{tp["id"]}'
    path = f'/topics/{tp["id"]}/'
    blocks, toc, total, works = collection_items(lib, key, tp["items"])
    names = [short_name(lib.author_of(w)) for w in lib.ordered_works(works)]
    names = list(dict.fromkeys(names))
    books = list(dict.fromkeys(lib.books[ref_parts(x["start"])[0]]["en"] for x in tp["items"]))
    note = f'<p class="lg-quiet">{e(t(key + ".note"))}</p>' if t(key + ".note") else ""
    others = "".join(f'<li><a href="/topics/{x["id"]}/"><b>{e(t("topics." + x["id"] + ".heading"))}</b></a></li>'
                     for x in topics(lib) if x["id"] != tp["id"])
    near = "".join(f'<li><a class="lg-card" href="/topics/{x["id"]}/"><b>{e(t("topics." + x["id"] + ".heading"))}</b>'
                   f'<span>{e(t("topics." + x["id"] + ".dek"))}</span></a></li>' for x in related_topics(lib, tp))
    heading = t(key + ".heading")
    # A reading path (web/logia.js): each passage can be marked read, with
    # a link on to the next, and how far through shows at the top; kept on
    # the device, and shown on the topics page too.
    path_ui = e(json.dumps({k: t("topic." + k) for k in ("mark_read", "marked_read", "next", "progress", "done")}, ensure_ascii=False))
    body = f"""
<article class="lg-verse lg-collection lg-path" data-path="{path}" data-ui="{path_ui}">
<header class="page-head"><p class="eyebrow"><a href="/topics/">{e(t("topic.eyebrow"))}</a> · {e(name_list(books))}</p>
<h1>{e(heading)}</h1><p class="dek">{e(t(key + ".dek"))}</p>
{build_extra.key_verse(tp["items"])}
<p class="dek lg-vlead">{e(t("topic.lead", n=len(tp["items"]), k=len(names), names=name_list(names), total=total))}</p>
<div class="lg-path-progress" hidden><span class="lg-path-bar"><span></span></span><span class="lg-path-n"></span></div>
<p class="lg-print-row"><button type="button" class="lg-linkish" data-print hidden>{e(t("topic.print_handout"))}</button>
<button type="button" class="lg-linkish" data-topic-image="{e(t("home.share_done"))}" data-names="{e(name_list(names))}" data-heard="{e(t("topic.heard"))}">{e(t("home.share_image"))}</button></p>
<nav class="lg-chbar" aria-label="{e(t("verse.contents"))}">{"".join(toc)}</nav></header>
<div class="lg-side-layout"><div class="lg-side-main">
<section class="lg-block" id="items"><h2>{e(t("collection.passages"))}</h2>{"".join(blocks)}</section>
{note}
<p class="lg-quiet">{e(t("topic.how"))}</p>
{build_extra.topic_questions(tp["id"])}
<section class="lg-block lg-near-topics"><h2>{e(t("topic.nearest"))}</h2><ul class="lg-cards">{near}</ul></section>
<section class="lg-block"><h2>{e(t("topic.others"))}</h2><ul class="lg-people lg-wide">{others}</ul></section>
</div>
<div class="lg-side-col"><nav class="lg-side-toc" data-spy aria-label="{e(t("verse.contents"))}"><p class="label">{e(t("collection.passages"))}</p>
<ol>{"".join(f"<li>{x}</li>" for x in toc)}</ol></nav></div></div>
</article>"""
    crumbs = breadcrumbs((t("topic.eyebrow"), "/topics/"), (heading, path))
    shown = names if len(names) <= 4 else names[:3]
    title_names = name_list(shown) if len(names) <= 4 else t("verse.title_more", names=", ".join(shown), n=len(names) - 3)
    # Where two or more of the voices are Fathers, the words people search
    # with, as on a verse page: "church fathers on baptism".
    fathers = len(fathers_in(lib, works))
    subject, later = t(f'topic.subject.{tp["id"]}'), len({lib.works[w]["author"] for w in works}) - fathers
    head_title = (t("topic.title", heading=heading, books=name_list(books), names=title_names) if fathers < 2
                  else t("topic.title_fathers", subject=subject, n=later) if later else t("topic.title_fathers_only", subject=subject))
    collection = collection_ld(heading, path, [(t(f'{key}.items.{x["key"]}'), topic_item_url(lib, x)) for x in tp["items"]])
    return path, page(lib, heading, body, path, current="/read/", ld=(collection, crumbs),
                      head_title=head_title,
                      description=t("topic.description", heading=heading, dek=t(key + ".dek"), names=name_list(names)))


def topic_canon(lib, tp):
    """A topic's reach: Genesis to Revelation as a line, a dot where each of its passages falls."""
    canon = list(lib.books)
    dots = []
    for x in tp["items"]:
        book, (ch, _v), _end = topic_span(x)
        at = (canon.index(book) + (ch - 1) / max(1, lib.books[book]["chapters"])) / len(canon)
        dots.append(f'<i style="left:{100 * at:.1f}%"></i>')
    return f'<span class="lg-topic-canon" aria-hidden="true">{"".join(dots)}</span>'


def topics_page(lib):
    """Every topic, in its family (library/topics.json), as a card with its
    passages, books, and how many excerpts and voices are on them."""
    cards = {}
    for tp in topics(lib):
        key = f'topics.{tp["id"]}'
        books = list(dict.fromkeys(lib.books[ref_parts(x["start"])[0]]["en"] for x in tp["items"]))
        found = [in_passage(lib, *topic_span(x)) for x in tp["items"]]
        n = len({c["id"] for f in found for _w, cs in f for c in cs})
        voices = len({lib.works[w]["author"] for f in found for w, _cs in f})
        cards[tp["id"]] = (f'<li><a class="lg-card lg-topic-card" href="/topics/{tp["id"]}/" data-path="/topics/{tp["id"]}/" data-items="{len(tp["items"])}"><b>{e(t(key + ".heading"))}</b>'
                           f'<span>{e(t("topic.card", n=len(tp["items"]), books=name_list(books)))}</span>'
                           f'<span class="lg-topic-n">{e(t("topic.card_counts", n=f"{n:,}", k=voices))}</span>'
                           f'{topic_canon(lib, tp)}'
                           f'<span class="lg-topic-read" hidden data-text="{e(t("topic.progress"))}"></span></a></li>')
    families = load(os.path.join(ROOT, "library", "topics.json")).get("families", [])
    placed = {x for f in families for x in f["topics"]}
    # Columns that each family's cards fill (six in two rows of three; two
    # side by side), so no card sits alone beside a gap.
    def cols(n):
        return 3 if n % 3 == 0 or n > 4 else n
    sections = "".join(
        f'<section class="lg-block lg-topic-family" aria-labelledby="tf-{f["id"]}"><h2 id="tf-{f["id"]}">{e(t("topic.family_" + f["id"]))}</h2>'
        f'<ul class="lg-cards lg-topic-cards" style="--cols:{cols(sum(x in cards for x in f["topics"]))}">'
        f'{"".join(cards[x] for x in f["topics"] if x in cards)}</ul></section>'
        for f in families if any(x in cards for x in f["topics"]))
    rest = [c for k, c in cards.items() if k not in placed]
    if rest:
        sections += f'<ul class="lg-cards lg-topic-cards">{"".join(rest)}</ul>'
    body = f"""
<header class="page-head"><p class="eyebrow"><a href="/explore/">{e(t("nav.explore"))}</a></p><h1>{e(t("topic.index_heading"))}</h1><p class="dek">{e(t("topic.index_dek"))}</p></header>
{sections}
<p class="lg-block lg-quiet">{e(t("topic.how"))}</p>"""
    return page(lib, t("topic.index_heading"), body, "/topics/", current="/read/",
                ld=(breadcrumbs((t("topic.eyebrow"), "/topics/")),),
                head_title=t("topic.index_title"), description=t("topic.index_description"))


# --- Reading plans (/<book>/lent/) ------------------------------------------
#
# A book read through in Lent's forty days (Sundays are not counted), a few
# of its passages a day, with the dates of a given year. The plan is a
# schedule and links: nothing in it is commentary.

def easter_day(year):
    """Western Easter (the anonymous Gregorian computus)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e_ = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    lq = (32 + 2 * e_ + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * lq) // 451
    month, day = divmod(h + lq - 7 * m + 114, 31)
    return datetime.date(year, month, day + 1)


def lent_days(year):
    """The forty days of Lent, Ash Wednesday to Holy Saturday, without the Sundays."""
    ash = easter_day(year) - datetime.timedelta(days=46)
    days = [ash + datetime.timedelta(days=i) for i in range(46)]
    return [d for d in days if d.weekday() != 6]


def section_verses(book, start, end):
    return sum(1 for c in range(start[0], end[0] + 1) for v in chapter_verses(book, c) if start <= (c, v) <= end)


def plan_days(lib, book, n_days):
    """The book's passages shared out over n_days in order, about the same number of verses each day."""
    secs = book_sections(book, lib.books[book]["chapters"])
    sizes = [section_verses(book, s_, e_) for _h, s_, e_ in secs]
    total, days, run, done = sum(sizes), [], [], 0
    for i, (sec, size) in enumerate(zip(secs, sizes)):
        run.append(sec)
        done += size
        left = len(secs) - i - 1          # sections still to share out
        to_fill = n_days - len(days) - 1  # days after this one
        if to_fill and (done >= total * (len(days) + 1) / n_days or left == to_fill) and left >= to_fill:
            days.append(run)
            run = []
    return days + [run] if run else days


def plan_data(pid, title, url, days, dated=False):
    """A reading plan's days for web/plans.js, which keeps the reader's
    progress on this device: [{label, href, paths, date}], where paths are
    the pages that, read to their end, finish the day."""
    data = json.dumps({"id": pid, "title": title, "url": url, "dated": dated, "days": days}, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/json" id="plan-data">{data}</script>'


def plan_tools():
    """Where web/plans.js puts Start, today's day and the group link on a plan's page."""
    return '<div class="lg-plan-tools" id="plan-tools" hidden></div>'


def lent_page(lib, book, year):
    name = lib.books[book]["en"]
    dates = lent_days(year)
    days = plan_days(lib, book, len(dates))
    # A passage has a page of its own only where there is commentary on it (Psalms,
    # Job): the others are read in the chapter.
    pages = {passage_url(book, s_, e_) for _h, s_, e_, _v in passages_with_commentary(lib, book)}
    href = lambda s_, e_: (passage_url(book, s_, e_) if passage_url(book, s_, e_) in pages     # noqa: E731
                           else f"{chapter_url(book, s_[0])}#v{s_[1]}")
    rows = []
    for i, (date, secs) in enumerate(zip(dates, days), 1):
        links = " · ".join(f'<a href="{href(s_, e_)}">{e(h)}</a> <span class="lg-quiet">{e(passage_ref(lib, book, s_, e_).replace(name + " ", ""))}</span>'
                           for h, s_, e_ in secs)
        special = ""
        if i == 1:
            special = f' <span class="lg-badge">{e(t("plan.ash_wednesday"))}</span>'
        elif date == easter_day(year) - datetime.timedelta(days=2):
            special = f' <span class="lg-badge">{e(t("plan.good_friday"))}</span>'
        rows.append(f'<li><p class="lg-plan-day"><b>{e(t("plan.day", n=i))}</b> <span class="lg-quiet">{e(t("plan.date", weekday=t("plan.weekdays")[date.weekday()], day=date.day, month=t("plan.months")[date.month - 1], year=date.year))}</span>{special}</p>'
                    f'<p>{links}</p></li>')
    easter = easter_day(year)
    body = f"""
<article class="lg-verse lg-plan">
<header class="page-head">{trail((name, f"/{book.lower()}/"), (t("occasions.eyebrow"), "/readings/"))}
<h1>{e(t("plan.heading", book=name, n=len(dates)))}</h1><p class="dek">{e(t("plan.dek", book=name, year=year, start=f"{dates[0].day} {t('plan.months')[dates[0].month - 1]}", easter=f"{easter.day} {t('plan.months')[easter.month - 1]}"))}</p></header>
{plan_tools()}
<ol class="lg-plan-days">{"".join(rows)}</ol>
<p class="lg-quiet">{e(t("plan.note"))} <a href="/easter/">{e(t("plan.easter_link"))}</a></p>
{plan_data(f"lent-{book.lower()}-{year}", t("plan.heading", book=name, n=len(dates)), f"/{book.lower()}/lent/", [
        {"label": passage_ref(lib, book, secs[0][1], secs[-1][2]), "href": href(secs[0][1], secs[0][2]), "date": d.isoformat(),
         "paths": list(dict.fromkeys(href(s_, e_).split("#")[0] for _h, s_, e_ in secs))}
        for d, secs in zip(dates, days)], dated=True)}
</article>"""
    return page(lib, t("plan.heading", book=name, n=len(dates)), body, f"/{book.lower()}/lent/", current="/read/",
                head_title=t("plan.title", book=name, year=year) + " · Logia",
                description=t("plan.description", book=name, year=year),
                ld=(breadcrumbs((name, f"/{book.lower()}/"), (t("plan.heading", book=name, n=len(dates)), f"/{book.lower()}/lent/")),))


# --- The Scripture cited (/<book>/scripture-cited/) --------------------------
#
# Counts of the Scripture the excerpts cite, from library/citations/ (found
# by scripts/find_refs.py, each still to be reviewed). Counts only.

def citations_on(book):
    """[citation] in every work's excerpts on a book, leaving out those a person rejected."""
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "library", "citations", "*", f"{book}.json"))):
        data = load(path)
        out.extend({**x, "work": data["work"]} for x in data["citations"] if x.get("status") != "rejected")
    return out


def chapter_list(lib, book):
    return range(1, lib.books[book]["chapters"] + 1)


def cited_page(lib, book, top=20):
    name = lib.books[book]["en"]
    cites = citations_on(book)
    codes = list(lib.books)
    by_book, by_verse, by_work = {}, {}, {}
    for x in cites:
        b = x["start"].split(".")[0]
        by_book[b] = by_book.get(b, 0) + 1
        by_verse[(x["start"], x["end"])] = by_verse.get((x["start"], x["end"]), 0) + 1
        by_work[x["work"]] = by_work.get(x["work"], 0) + 1
    own = by_book.get(book, 0)
    ot = sum(n for b, n in by_book.items() if b in lib.books and codes.index(b) < OT_BOOKS)
    others = sorted(((b, n) for b, n in by_book.items() if b != book), key=lambda kv: -kv[1])

    def bars(rows, href, label):
        peak = max(n for _k, n in rows)
        return "".join(f'<li><a href="{href(k)}"><span class="lg-bar-label">{e(label(k))}</span>'
                       f'<span class="lg-bar"><span style="width:{n / peak * 100:.1f}%"></span></span>'
                       f'<span class="lg-bar-n">{n}</span></a></li>' for k, n in rows)

    def verse_text(ref):
        b, ch, v = ref_parts(ref)
        return snippet(chapter_plain(b, ch).get(v, ""), 12) if b in lib.books and ch in chapter_list(lib, b) else ""

    def verse_rows(rows, text=True):
        # Only within the book is the text shown: elsewhere the printed numbering
        # can differ from the Open Word Bible's (Micah 5:2 in English is its 5:1).
        return "".join(f'<tr><td><a href="{e(verse_href(lib, a))}"><b>{e(scripture.label(a, z))}</b></a></td><td>{n}</td>'
                       + (f'<td class="lg-quiet">{e(verse_text(a))}</td>' if text else "") + "</tr>"
                       for (a, z), n in rows)
    outside = sorted(((k, n) for k, n in by_verse.items() if not k[0].startswith(book + ".")), key=lambda kv: (-kv[1], kv[0]))[:top]
    inside = sorted(((k, n) for k, n in by_verse.items() if k[0].startswith(book + ".")), key=lambda kv: (-kv[1], kv[0]))[:top]
    head = "".join(f"<th>{e(x)}</th>" for x in t("cited.columns"))
    head2 = "".join(f"<th>{e(x)}</th>" for x in t("cited.columns")[:2])
    works = sorted(by_work.items(), key=lambda kv: -kv[1])
    body = f"""
<article class="lg-verse lg-most">
<header class="page-head">{trail((name, f"/{book.lower()}/"))}
<h1>{e(t("cited.heading", book=name))}</h1>
<p class="dek">{e(t("cited.dek", n=f"{len(cites):,}", book=name, own=f"{own:,}", ot=f"{ot:,}", others=len(others)))}</p></header>
<section class="lg-block" id="books"><h2>{e(t("cited.books_title", book=name))}</h2>
<ol class="lg-bars lg-bars-wide">{bars(others[:20], lambda b: f"/{b.lower()}/" if b in lib.books else "#outside", lambda b: scripture.BOOK_NAMES[b])}</ol></section>
<section class="lg-block" id="outside"><h2>{e(t("cited.outside_title", n=top, book=name))}</h2>
<div class="lg-table-wrap" tabindex="0"><table class="lg-words lg-rank lg-narrow"><thead><tr>{head2}</tr></thead><tbody>{verse_rows(outside, text=False)}</tbody></table></div></section>
<section class="lg-block" id="inside"><h2>{e(t("cited.inside_title", n=top, book=name))}</h2>
<p class="lg-quiet">{e(t("cited.inside_note", book=name))}</p>
<div class="lg-table-wrap" tabindex="0"><table class="lg-words lg-rank"><thead><tr>{head}</tr></thead><tbody>{verse_rows(inside)}</tbody></table></div></section>
<section class="lg-block" id="works"><h2>{e(t("cited.works_title"))}</h2>
<ol class="lg-bars lg-bars-wide">{bars(works, lambda w: f"/works/{w}/", lambda w: short_name(lib.author_of(w)))}</ol></section>
<section class="lg-block"><h2>{e(t("most.how_title"))}</h2><p>{e(t("cited.how"))}</p></section>
</article>"""
    return page(lib, t("cited.heading", book=name), body, f"/{book.lower()}/scripture-cited/", current="/read/",
                description=t("cited.description", book=name, n=f"{len(cites):,}"),
                ld=(breadcrumbs((name, f"/{book.lower()}/"), (t("cited.heading", book=name), f"/{book.lower()}/scripture-cited/")),))


# --- Who the Catena quotes (/works/catena/fathers/) --------------------------
#
# The Catena Aurea is a chain of quotations, each opened by the Father's
# name as the edition prints it ("CHRYS.", "AUG."). This counts those
# labels in Logia's excerpts. A label the scan misread is not counted.

CATENA_LABELS = {"AUG.": "augustine", "CHRYS.": "chrysostom", "THEOPHYL.": "theophylact", "ALCUIN.": "alcuin",
                 "ORIGEN.": "origen", "BEDE.": "bede", "GREG.": "greg", "HILARY.": "hilary", "BASIL.": "basil",
                 "HAYMO.": "haymo", "GLOSS.": "gloss", "JEROME.": "jerome"}
CATENA_LABEL = re.compile(r"(?:^|(?<=[.;:?!\"”)\]] )|(?<=\n))(" + "|".join(re.escape(k) for k in CATENA_LABELS) + r")(?= )")


# The Catena on Matthew (Oxford, 1841) opens each quotation on a new
# paragraph with the Father's name and where the passage is, then a colon:
# "Jerome, Ez, i. 5. Hier. Prolog. in Com. in Matt.: ...", "Rabanus: ...".
# The names, as that edition abbreviates them; one it misprints is left alone.
CATENA_NAMES = {
    "Jerome": "jerome", "Chrys.": "chrysostom", "Chrys": "chrysostom", "Aug.": "augustine", "Aug": "augustine",
    "Augustine": "augustine", "Aug. Serm.": "augustine", "Pseudo-Chrys.": "pseudo_chrysostom", "Remig.": "remigius",
    "Remig": "remigius", "Remigius": "remigius", "Hilary": "hilary", "Hil.": "hilary", "Origen": "origen",
    "Raban.": "rabanus", "Raban": "rabanus", "Rabanus": "rabanus", "Greg.": "greg", "Greg": "greg", "Gregory": "greg",
    "Gloss.": "gloss", "Gloss": "gloss", "Gloss. Ordinaria": "gloss", "Gloss. Anselm": "gloss", "Ambrose": "ambrose",
    "Leo": "leo", "Bede": "bede", "Pseudo-Aug.": "pseudo_augustine", "Cyprian": "cyprian",
    "Pseudo-Origen": "pseudo_origen", "Chrysol.": "chrysologus", "Chrysol": "chrysologus",
    "Chrysologus": "chrysologus", "Cassian": "cassian", "Haymo": "haymo", "Euseb.": "eusebius", "Cyril": "cyril",
    "Isidore": "isidore", "Isid.": "isidore", "Damascenus": "damascene", "Damas.": "damascene",
    "Damasc.": "damascene", "Theodotus": "theodotus", "Gregory Nyss.": "gregory_nyssa", "Anselm": "anselm",
    "Josephus": "josephus", "Maximus": "maximus", "Gennadius": "gennadius", "Ambrosiaster": "ambrosiaster",
    "Nemesius": "nemesius", "Dionysius": "dionysius", "Dionys.": "dionysius",
    # the Catena on Mark, with the misprints its pages carry
    "Theophylact": "theophylact", "Theophlyact": "theophylact", "Theophyact": "theophylact",
    "Pseudo-Jerome": "pseudo_jerome", "Chrysostom": "chrysostom", "Severianus": "severianus",
    "Pseudo-Augustine": "pseudo_augustine", "Psuedo-Chrys.": "pseudo_chrysostom", "Pseudo-Chyrs.": "pseudo_chrysostom",
    "Origin": "origen", "Greg. Nyss.": "gregory_nyssa", "Titus": "titus"}
CATENA_HEAD = re.compile(r"(?:^|(?<=\n\n))([A-Z][A-Za-z\-]+\.?(?: [A-Z][A-Za-z]+\.?)?)(,[^:\n]{0,90})?:(?= )")


def catena_speakers(work, text):
    """Where each Father's name opens a quotation in a Catena excerpt, so the
    reader can set it apart and name who is quoted: [{at, len, who}]."""
    if not work.startswith("catena"):
        return []
    out = [{"at": m.start(1), "len": len(m.group(1)), "who": CATENA_LABELS[m.group(1)]} for m in CATENA_LABEL.finditer(text)]
    out += [{"at": m.start(1), "len": m.end() - m.start(1), "who": CATENA_NAMES[m.group(1)]}
            for m in CATENA_HEAD.finditer(text) if m.group(1) in CATENA_NAMES]
    return sorted(out, key=lambda x: x["at"])


def catena_labels(lib, work="catena"):
    """{label: [excerpt]} for each Father's label in the Catena's excerpts, in the work's order."""
    out = {}
    for c in sorted((c for c in lib.comments if c["work"] == work), key=order_key):
        for m in CATENA_LABEL.finditer(c["text"]):
            out.setdefault(m.group(1), []).append(c)
    return out


def catena_fathers_page(lib, work="catena"):
    w = lib.works[work]
    labels = catena_labels(lib, work)
    rows = sorted(labels.items(), key=lambda kv: -len(kv[1]))
    total = sum(len(cs) for _k, cs in rows)
    peak = len(rows[0][1])
    traced = {}
    for path in glob.glob(os.path.join(ROOT, "library", "quotations", work, "*.json")):
        for q in load(path)["quotations"]:
            if q.get("status") != "rejected":
                traced[q["work"]] = traced.get(q["work"], 0) + 1
    items = []
    for label, cs in rows:
        who = CATENA_LABELS[label]
        name = t(f"catena.names.{who}")
        held = ""
        if who in lib.authors:
            wid = next(x for x in lib.ordered_works() if lib.works[x]["author"] == who)
            held = (f'<p class="lg-quiet">{e(t("catena.held", name=name, n=traced.get(wid, 0)))} '
                    f'<a href="/commentators/{who}/">{e(t("catena.held_link", name=name))}</a></p>')
        seen, examples = set(), []
        for c in cs:
            if c["id"] in seen:
                continue
            seen.add(c["id"])
            examples.append(f'<a href="{excerpt_href(lib, c)}">{e(scripture.label(c["start"], c["end"]))}</a>')
            if len(examples) == 4:
                break
        items.append(f'<li><div class="lg-bars-row"><span class="lg-bar-label"><b>{e(name)}</b> <code>{e(label)}</code></span>'
                     f'<span class="lg-bar"><span style="width:{len(cs) / peak * 100:.1f}%"></span></span>'
                     f'<span class="lg-bar-n">{len(cs)}</span></div>'
                     f'<p class="lg-quiet lg-catena-ex">{e(t("catena.for_example"))} {" · ".join(examples)}</p>{held}</li>')
    path = f"/works/{work}/fathers/"
    body = f"""
<article class="lg-verse lg-most lg-catena">
<header class="page-head"><p class="eyebrow"><a href="/works/{work}/"><i>{e(t("catena.short_title"))}</i></a></p>
<h1>{e(t("catena.heading"))}</h1><p class="dek">{e(t("catena.dek", n=f"{total:,}", k=len(rows)))}</p></header>
<section class="lg-block"><ol class="lg-bars lg-bars-catena">{"".join(items)}</ol></section>
<section class="lg-block"><h2>{e(t("most.how_title"))}</h2><p>{e(t("catena.how", edition=short_edition(w["edition"])))}</p></section>
</article>"""
    return path, page(lib, t("catena.heading"), body, path, current="/commentators/",
                      description=t("catena.description", n=f"{total:,}"),
                      ld=(breadcrumbs((t("catena.short_title"), f"/works/{work}/"), (t("catena.heading"), path)),))


# --- The eras (/commentators/era/<era>/) -------------------------------------
#
# Each era's commentators on a book side by side: who they are, the chapters
# and verses they say most on, and the opening words of what each says on a
# few well-known verses, linking to the whole excerpt. Counts and copied
# words only.

ERA_SLUGS = {"Early church": "early-church", "Middle Ages": "middle-ages", "Reformation": "reformation",
             "Puritans and the 1700s": "1700s", "The 1800s": "1800s"}
# Well-known verses each era page shows every commentator of the era on.
ERA_VERSES = ("JHN.1.1", "JHN.1.14", "JHN.3.16", "JHN.6.53", "JHN.10.30", "JHN.14.6", "JHN.20.28")


def era_url(era):
    return f"/commentators/era/{ERA_SLUGS[era]}/"


def book_era_url(book, era):
    """A book in one era: /rom/early-church/, what that era's commentators say on it."""
    return f"/{book.lower()}/{ERA_SLUGS[era]}/"


def era_books(lib, era):
    """[(book, [authors])]: the books the era's commentators comment on, in canonical order."""
    people = {a["id"] for a in lib.authors.values() if a["era"] == era}
    by_book = {}
    for c in lib.comments:
        a = lib.works[c["work"]]["author"]
        if a in people:
            by_book.setdefault(ref_parts(c["start"])[0], set()).add(a)
    return [(b, [a for a in lib.ordered_authors() if a["id"] in by_book[b]]) for b in lib.books if b in by_book]


def era_links(lib, here=None, book=None):
    """The eras with commentators, as links (the one shown is plain); for a
    book, only the eras with a voice on it, each to the book's era page."""
    eras = [era for era in ERAS if any(a["era"] == era for a in lib.authors.values())]
    if book:
        eras = [era for era in eras if any(b == book for b, _p in era_books(lib, era))]
    return " · ".join(
        (f'<b>{e(t("eras." + era))}</b>' if era == here else
         f'<a href="{book_era_url(book, era) if book else era_url(era)}">{e(t("eras." + era))}</a>')
        for era in eras)


def first_on(lib, works, ref):
    """The excerpt, in any of the works, that comments most closely on ref:
    of those whose verses include it, the one that begins nearest it (the
    first in order where several begin there)."""
    b, ch, v = ref_parts(ref)
    best = None
    for c in sorted(lib.comments_in(b, ch), key=order_key):
        _, sc, sv = ref_parts(c["start"])
        _, ec, ev = ref_parts(c["end"])
        if c["work"] in works and sc == ch and sv <= v and (ec != ch or v <= ev):
            if best is None or sv > ref_parts(best["start"])[2]:
                best = c
    return best


def era_on_book(lib, era, book):
    """The words that link to a book's page for an era."""
    name = lib.books[book]["en"]
    return (t("era.fathers_on_book", book=name) if era == ERAS[0]
            else t("era.on_book", book=name, era=t("era.in." + era)))


def fathers_in(lib, works):
    """The Fathers among the authors of the works, by id."""
    return {lib.works[w]["author"] for w in works if lib.author_of(w)["era"] == ERAS[0]}


def fathers_more(lib, works):
    """The rest of the church fathers' page: the topics and the disputed
    passages where two or more of them speak, and their works to read whole."""
    def block(key, rows):
        items = "".join(f'<li><a href="{href}"><b>{e(words)}</b></a></li>' for href, words in rows)
        return (f'<section class="lg-block"><h2>{e(t("era.fathers_" + key))}</h2><p class="lg-quiet">{e(t(f"era.fathers_{key}_note"))}</p>'
                f'<ul class="lg-people lg-wide">{items}</ul></section>') if rows else ""
    on_topics = [(f'/topics/{tp["id"]}/', t(f'topics.{tp["id"]}.heading')) for tp in topics(lib)
                 if len(fathers_in(lib, {w for x in tp["items"] for w, _cs in in_passage(lib, *topic_span(x))})) > 1]
    disputed = [(pg["path"], f'{pg["title"]} ({scripture.label(pg["start"], pg["end"])})')
                for pg, on, _present in differ_pages(lib) if fathers_in(lib, on)]
    whole = [(f"/works/{w}/", f'{short_name(lib.author_of(w))}, {short_title(lib.works[w])}') for w in lib.ordered_works(works)]
    return block("topics", on_topics) + block("differ", disputed) + block("works", whole)


def era_page(lib, era, book=None):
    """An era's commentators: across every book at /commentators/era/<era>/,
    or on one book at /<book>/<era>/ (the early church on Romans)."""
    name = lib.books[book]["en"] if book else ""
    everyone = [a for a in lib.ordered_authors() if a["era"] == era]
    books = era_books(lib, era)
    people = [a for a in everyone if not book or any(b == book and a in ps for b, ps in books)]
    works = {w for w, x in lib.works.items() if x["author"] in {a["id"] for a in people}}
    mine = [c for c in lib.comments if c["work"] in works and (not book or c["start"].startswith(book + "."))]
    lo, hi = next((a, b) for x, a, b in ERA_SPANS if x == era)
    cards = "".join(
        f'<li><a class="lg-person lg-era-{ERAS.index(era)}" href="/commentators/{a["id"]}/"><span><b>{e(a["name"])}</b>'
        f'<span class="lg-dates">{e(a["dates"])} · {e(a["tradition"])}</span>'
        + "".join(f'<span class="lg-meta"><i>{e(lib.works[w]["title"])}</i> · {e(t("work.excerpts", n=sum(1 for c in mine if c["work"] == w)))}</span>'
                  for w in lib.ordered_works([w for w in works if lib.works[w]["author"] == a["id"]])
                  if any(c["work"] == w for c in mine))
        + "</span></a></li>" for a in people)
    # The verses they say most on: excerpts whose verses include each one.
    counts = {}
    for c in mine:
        b, sc, sv = ref_parts(c["start"])
        _, ec, ev = ref_parts(c["end"])
        if sc == ec:
            for v in range(sv, ev + 1):
                counts[(b, sc, v)] = counts.get((b, sc, v), 0) + 1
    top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    verses = "".join(
        f'<tr><td><a href="{verse_url(b, ch, v)}"><b>{e(verse_ref(lib, b, ch, v))}</b></a></td><td>{n}</td>'
        f'<td class="lg-quiet">{e(snippet(chapter_plain(b, ch).get(v, ""), 12) or t("most.left_out"))}</td></tr>'
        for (b, ch, v), n in top)
    head = "".join(f"<th>{e(x)}</th>" for x in t("era.columns"))
    # What each of them says on a few well-known verses (the book's most
    # discussed in the era, for a book other than John): the opening words.
    picks = [r for r in ERA_VERSES if not book or r.startswith(book + ".")]
    if book and not picks:
        # The book's most-discussed verses (by every era) that this era speaks on.
        everyone_on = verse_counts_cached(lib, book)
        best = sorted(counts, key=lambda k: (-everyone_on.get((k[1], k[2]), 0), k))[:3]
        picks = [f"{b}.{ch}.{v}" for b, ch, v in sorted(best)]
    samples = ""
    for ref in picks:
        b, ch, v = ref_parts(ref)
        items = ""
        for a in people:
            c = first_on(lib, {w for w in works if lib.works[w]["author"] == a["id"]}, ref)
            if c:
                items += (f'<li><b>{e(short_name(a))}</b> {in_quotes(opening_words(c))} '
                          f'<a href="{excerpt_href(lib, c)}">{e(t("era.read_on"))}</a></li>')
        if items:
            samples += (f'<section class="lg-era-verse"><h3><a href="{verse_url(b, ch, v)}">{e(verse_ref(lib, b, ch, v))}</a></h3>'
                        f'<p class="lg-quiet">{e(snippet(chapter_plain(b, ch).get(v, ""), 40))}</p><ul class="lg-era-says">{items}</ul></section>')
    era_in = t("era.in." + era)
    # The early church's pages go by the name people search for, and its page
    # across every book gathers the other ways in to the Fathers.
    fathers, more = era == ERAS[0], ""
    if book:
        # The chapters they say most on, by excerpts.
        by_ch = {}
        for c in mine:
            ch = ref_parts(c["start"])[1]
            by_ch[ch] = by_ch.get(ch, 0) + 1
        peak = max(by_ch.values(), default=1)
        chapters = "".join(
            f'<li><a href="{chapter_url(book, ch)}"><span class="lg-bar-label">{e(one(name))} {ch}</span>'
            f'<span class="lg-bar"><span style="width:{n / peak * 100:.1f}%"></span></span><span class="lg-bar-n">{n}</span></a></li>'
            for ch, n in sorted(by_ch.items()))
        extra = f'<section class="lg-block"><h2>{e(t("era.chapters_title"))}</h2><ol class="lg-bars">{chapters}</ol></section>'
        title = t("era.fathers_on_book", book=name) if fathers else t("era.book_heading", book=name, era=era_in)
        path = book_era_url(book, era)
        eyebrow = f'<a href="/{book.lower()}/">{e(name)}</a> · {e(t("era.eyebrow"))}'
        others = era_links(lib, era, book)
        crumbs = breadcrumbs((name, f"/{book.lower()}/"), (title, path))
        head_title = t("era.book_head_title", book=name, era=era_in)
        description = t("era.book_description", book=name, era=era_in, names=name_list([a["name"] for a in people]))
        if fathers:
            few = [short_name(a) for a in people]
            few = name_list(few) if len(few) <= 4 else t("verse.title_more", names=", ".join(few[:3]), n=len(few) - 3)
            head_title = t("era.fathers_book_head_title", book=name, names=few)
            description = t("era.fathers_book_description", book=name, names=name_list([a["name"] for a in people]))
    else:
        # Every book the era's commentators comment on, each to its own page.
        tiles = "".join(
            f'<li><a class="lg-person lg-era-{ERAS.index(era)}" href="{book_era_url(b, era)}"><span><b>{e(lib.books[b]["en"])}</b>'
            f'<span class="lg-dates">{e(name_list([short_name(a) for a in ps]))}</span></span></a></li>' for b, ps in books)
        extra = f'<section class="lg-block"><h2>{e(t("era.books_title", era=era_in))}</h2><ul class="lg-grid lg-people-grid">{tiles}</ul></section>'
        title = t("era.fathers_heading") if fathers else t("era.hub_heading", era=era_in)
        path = era_url(era)
        eyebrow = f'<a href="/commentators/">{e(t("commentators.title"))}</a> · {e(t("era.eyebrow"))}'
        others = era_links(lib, era)
        crumbs = breadcrumbs((t("commentators.title"), "/commentators/"), (title, path))
        head_title = t("era.hub_head_title", era=era_in)
        description = t("era.hub_description", era=era_in, names=name_list([a["name"] for a in people]),
                        books=name_list([lib.books[b]["en"] for b, _p in books]))
        if fathers:
            head_title = t("era.fathers_head_title")
            description = t("era.fathers_description", names=name_list([short_name(a) for a in people]),
                            books=name_list([lib.books[b]["en"] for b, _p in books]))
            more = fathers_more(lib, works)
    dek = t("era.dek", n=f"{len(mine):,}", names=name_list([a["name"] for a in people]),
            book=name or name_list([lib.books[b]["en"] for b, _p in books]), a=lo, b=hi)
    if fathers:
        who = name_list([a["name"] for a in people])
        dek = (t("era.fathers_dek", n=f"{len(mine):,}", book=name, names=who) if book
               else t("era.fathers_hub_dek", n=f"{len(mine):,}", k=len(books), names=who))
    body = f"""
<article class="lg-verse lg-era-page">
<header class="page-head"><p class="eyebrow">{eyebrow}</p>
<h1>{e(title)}</h1><p class="dek">{e(dek)}</p>
<p class="lg-quiet">{others}</p></header>
{build_extra.era_room(lib, era, people, mine) + extra if not book else ""}
<section class="lg-block"><h2>{e(t("era.people"))}</h2><ul class="lg-grid lg-people-grid">{cards}</ul></section>
<section class="lg-block"><h2>{e(t("era.on_verses"))}</h2><p class="lg-quiet">{e(t("era.on_verses_note"))}</p>{samples}</section>
<section class="lg-block"><h2>{e(t("era.verses_title", n=len(top)))}</h2>
<div class="lg-table-wrap" tabindex="0"><table class="lg-words lg-rank"><thead><tr>{head}</tr></thead><tbody>{verses}</tbody></table></div></section>
{extra if book else more}
</article>"""
    items = ([(f"{verse_ref(lib, b, ch, v)}", verse_url(b, ch, v)) for (b, ch, v), _n in top] if book
             else [(lib.books[b]["en"], book_era_url(b, era)) for b, _p in books])
    return page(lib, title, body, path, current="/read/" if book else "/commentators/", head_title=head_title + " · Logia",
                description=description, ld=(collection_ld(title, path, items), crumbs))


# --- Guides (library/guides/en/<id>.json) -----------------------------------
#
# Logia's own writing about the commentaries: short notes that frame a
# passage, never commentary. Each guide is a draft (status "ai_draft") until
# a named person reviews it, and its page says so. Where a guide points to a
# passage, the commentators then speak for themselves: the opening words of
# what each says on it, linked to the whole excerpt.

def guides():
    return [load(p) for p in sorted(glob.glob(os.path.join(ROOT, "library", "guides", "en", "*.json")))]


def opening_words(c, words=40):
    """An excerpt's first words, past a first paragraph that only quotes the verse."""
    paras = [x for x in c["text"].split("\n\n") if x.strip()]
    while len(paras) > 1 and len(paras[0].split()) < 30:
        paras.pop(0)
    return snippet(paras[0], words)


def voices_list(lib, ref, works=None):
    """Each work's excerpt nearest ref, as a list of opening words and links."""
    b, ch, v = ref_parts(ref)
    items = ""
    for w in lib.voices_on.get((b, ch, v), []):
        if works is not None and w not in works:
            continue
        c = first_on(lib, {w}, ref)
        if c:
            a = lib.author_of(w)
            items += (f'<li><b>{e(short_name(a))}</b> <span class="lg-quiet">{e(a["tradition"])}</span> '
                      f'{in_quotes(opening_words(c))} <a href="{excerpt_href(lib, c)}">{e(t("era.read_on"))}</a></li>')
    return f'<ul class="lg-era-says">{items}</ul>' if items else ""


def guide_links(book):
    """ · and a link to each guide on the book, for its book page."""
    return "".join(f' · <a href="{g["path"]}">{e(g["title"])}</a>' for g in guides() if g.get("book") == book)


def draft_note(g):
    return (f'<p class="lg-guide-draft">{ai_mark("ai_draft")} '
            f'{e(t("guide.draft_note"))}</p>' if g["status"] == "ai_draft" else "")


def prose(paras):
    return "".join("<p>" + re.sub(r"\*([^*]+)\*", r"<i>\1</i>", e(p)) + "</p>" for p in paras)


def gloss_query(pattern):
    """Words to search for a glossary term's uses (/search/), from the first
    alternative of its pattern ("(?i)only[- ]begotten" -> "only-begotten"),
    or None when the pattern doesn't come down to plain words."""
    q = pattern.split("|")[0].replace("(?i)", "").replace("\\b", "")
    q = re.sub(r"\(\?:[^)]*\)\?", "", q)                       # an optional group
    q = re.sub(r"\(\?:([^|)]*)[^)]*\)", r"\1", q)              # a group: its first choice
    q = re.sub(r"\[(.)[^\]]*\]", r"\1", q)                      # a class: its first character
    q = re.sub(r".\?", "", q).strip()                            # an optional letter
    return q if q and re.fullmatch(r"[\w .'-]+", q) else None


def gloss_id(term):
    """A glossary term's anchor: "The Word (Logos)" -> "g-the-word-logos"."""
    return "g-" + re.sub(r"[^a-z0-9]+", "-", term.lower()).strip("-")


@functools.lru_cache(maxsize=None)
def glossary_terms():
    """[(pattern, term, its entry's address)] from the glossary."""
    out = []
    for g in guides():
        for grp in g.get("groups", []):
            for x in grp["terms"]:
                out.append((re.compile(x["match"]), x["term"], f'{g["path"]}#{gloss_id(x["term"])}'))
    return tuple(out)


def glossary_line(text, n=8):
    """"Words explained in the glossary: Logos · Only-begotten": the terms an
    excerpt uses, linked to their entries in the page itself, where search
    engines follow them (web/logia.js also marks each term where it is used)."""
    hits = [(term, href) for pat, term, href in glossary_terms() if pat.search(text)][:n]
    if not hits:
        return ""
    return (f'<p class="lg-quiet lg-terms-line"><span class="label">{e(t("guide.terms_here"))}</span> '
            + " · ".join(f'<a href="{href}">{e(term)}</a>' for term, href in hits) + "</p>")


def glossary_json():
    """The glossary's terms for web/logia.js, which marks the first use of
    each on a page of excerpts: the pattern (as JavaScript reads it), the
    term, what it means and where its entry is."""
    out = []
    for g in guides():
        for grp in g.get("groups", []):
            for x in grp["terms"]:
                pat, flags = x["match"], ""
                if pat.startswith("(?i)"):
                    pat, flags = pat[4:], "i"
                pat = pat.replace("(?i)", "")
                out.append({"m": pat, "f": flags, "t": x["term"], "d": x["text"], "h": f'{g["path"]}#{gloss_id(x["term"])}'})
    return json.dumps({"ui": {"more": t("guide.gloss_more"), "close": t("reader.close")}, "terms": out},
                      ensure_ascii=False, separators=(",", ":"))


def guide_page(lib, g):
    # A guide is on one book, or (with "book": null, the glossary) on all of them.
    book = g.get("book")
    name = lib.books[book]["en"] if book else None
    parts = []
    for i, x in enumerate(g.get("topics", []), 1):
        _b, sc, sv = ref_parts(x["start"])
        _b, ec, ev = ref_parts(x["end"])
        _b, fc, fv = ref_parts(x["focus"])
        where = section_url(lib, book, (sc, sv))
        parts.append(
            f'<section class="lg-block lg-guide-topic" id="t{i}"><h2>{e(x["title"])}</h2>'
            f'<p class="lg-ex-ref"><a href="{where}">{e(scripture.label(x["start"], x["end"]))}</a></p>'
            f'<blockquote class="lg-guide-verse"><p>{e(" ".join(chapter_plain(book, c_).get(v_, "") for c_ in range(sc, ec + 1) for v_ in chapter_verses(book, c_) if (sc, sv) <= (c_, v_) <= (ec, ev)))}</p></blockquote>'
            f'<div class="prose">{prose(x["note"])}</div>'
            f'<h3 class="label">{e(t("guide.voices", ref=verse_ref(lib, book, fc, fv)))}</h3>{voices_list(lib, x["focus"])}'
            + "".join(f'<p><a href="{pg["path"]}">{e(t("guide.differ", ref=scripture.label(pg["start"], pg["end"])))}</a></p>'
                      for pg, _on, _p in differ_pages(lib) if pg.get("guide") == g["id"] and pg.get("topic") == i)
            + '</section>')
    # A glossary's terms: what each means, how many excerpts on the book use
    # it, and the first of them.
    # In Bible order, so the first use named is the first in Scripture.
    canon = list(lib.books)
    mine = sorted((c for c in lib.comments if not book or c["start"].startswith(book + ".")),
                  key=lambda c: (canon.index(ref_parts(c["start"])[0]), ref_parts(c["start"])[1:], order_key(c)))
    for i, grp in enumerate(g.get("groups", []), 1):
        rows = ""
        for x in grp["terms"]:
            pat = re.compile(x["match"])
            hits = [c for c in mine if pat.search(c["text"])]
            links = []
            if x.get("see"):
                sb, ch, v = ref_parts(x["see"])
                links.append(f'<a href="{verse_url(sb, ch, v)}">{e(verse_ref(lib, sb, ch, v))}</a>')
            if x.get("link"):
                links.append(f'<a href="{x["link"]}">{e(x["link_label"])}</a>')
            if hits:
                first = hits[0]
                links.append(f'<a href="{excerpt_href(lib, first)}">{e(t("guide.used", n=len(hits), who=short_name(lib.author_of(first["work"])), ref=scripture.label(first["start"], first["end"])))}</a>')
                q = gloss_query(x["match"])
                if q and len(hits) > 1:
                    links.append(f'<a href="/search/?q={quote(q)}">{e(t("guide.all_uses", n=f"{len(hits):,}"))}</a>')
            rows += (f'<div id="{gloss_id(x["term"])}"><dt>{e(x["term"])}</dt><dd><p>{e(x["text"])}</p>'
                     f'<p class="lg-quiet lg-gloss-links">{" · ".join(links)}</p></dd></div>')
        parts.append(f'<section class="lg-block" id="t{i}"><h2>{e(grp["title"])}</h2><dl class="lg-gloss">{rows}</dl></section>')
    # A guide's steps: its own words, then links to the pages they mean.
    for i, x in enumerate(g.get("sections", []), 1):
        links = " · ".join(f'<a href="{href}">{e(label)}</a>' for label, href in x.get("links", []))
        parts.append(f'<section class="lg-block" id="t{i}"><h2>{e(x["title"])}</h2><div class="prose">{prose(x["text"])}</div>'
                     + (f'<p class="lg-gloss-links">{links}</p>' if links else "") + "</section>")
    toc = "".join(f'<li><a href="#t{i}">{e(x["title"])}</a></li>'
                  for i, x in enumerate(g.get("topics", []) or g.get("groups", []) or g.get("sections", []), 1))
    # A glossary: every term A to Z as well, the letters as a bar, and a box
    # that narrows the entries to those that match (web/logia.js).
    az = ""
    if g.get("groups"):
        terms = sorted((x["term"] for grp in g["groups"] for x in grp["terms"]), key=lambda x: re.sub(r"^The ", "", x).lower())
        by_letter = {}
        for term in terms:
            by_letter.setdefault(re.sub(r"^The ", "", term)[0].upper(), []).append(term)
        letters = "".join(f'<a href="#az-{k}">{k}</a>' for k in by_letter)
        lists = "".join(f'<div id="az-{k}"><b>{k}</b><ul>' + "".join(f'<li><a href="#{gloss_id(term)}">{e(term)}</a></li>' for term in v) + "</ul></div>"
                        for k, v in by_letter.items())
        az = (f'<section class="lg-block lg-gloss-az" aria-labelledby="az-h"><h2 id="az-h">{e(t("guide.az"))}</h2>'
              f'<p class="lg-gloss-find" hidden><label for="gloss-q">{e(t("guide.find"))}</label> '
              f'<input type="search" id="gloss-q" autocomplete="off" placeholder="{e(t("guide.find_placeholder"))}"></p>'
              f'<nav class="lg-az-bar" aria-label="{e(t("guide.az"))}">{letters}</nav><div class="lg-az-lists">{lists}</div></section>')
    body = f"""
<article class="lg-verse lg-guide">
<header class="page-head"><p class="eyebrow">{f'<a href="/{book.lower()}/">{e(name)}</a> · ' if book else ""}{e(t("guide.eyebrow"))}</p>
<h1>{e(g["title"])}</h1><p class="dek">{e(g["dek"])}</p>{draft_note(g)}</header>
<div class="prose">{prose(g.get("intro", []))}</div>
{f'<nav class="lg-block"><ol class="lg-guide-toc">{toc}</ol></nav>' if toc else ""}{az}
{"".join(parts)}
</article>"""
    # A glossary's entries as schema.org DefinedTerms, each at its own anchor:
    # the shape a definition question ("what does Paraclete mean") is answered from.
    terms = [x for grp in g.get("groups", []) for x in grp["terms"]]
    term_set = ({"@context": "https://schema.org", "@type": "DefinedTermSet", "@id": SITE_URL + g["path"] + "#terms",
                 "name": g["title"], "url": SITE_URL + g["path"], "inLanguage": LANG, "hasDefinedTerm": [
                     {"@type": "DefinedTerm", "name": x["term"], "description": x["text"],
                      "url": SITE_URL + g["path"] + "#" + gloss_id(x["term"]), "inDefinedTermSet": {"@id": SITE_URL + g["path"] + "#terms"}}
                     for x in terms]},) if terms else ()
    return page(lib, g["title"], body, g["path"], current="/read/", head_title=g["head_title"] + " · Logia",
                description=g["description"], ld=(*term_set, breadcrumbs(*([(name, f"/{book.lower()}/")] if book else []), (g["title"], g["path"]))))


# --- Creeds and councils (/creeds/, /creeds/<id>/) ---------------------------
#
# The creeds, conciliar decrees and confessions, each whole, as Schaff and the
# Nicene and Post-Nicene Fathers print them in English. They are not
# commentary: the verse pages list them apart, under the Scripture each
# section cites as a proof, oldest first and without counts, since some
# traditions print long lists of proof texts and others few.

def creed_url(d, sec=None):
    return f'/creeds/{d["id"]}/' + (f'#{sec["id"]}' if sec else "")


def verse_creeds(lib, book, chapter, verse, ref):
    rows = lib.creed_cites.get((book, chapter, verse), [])
    if not rows:
        return ""
    items = "".join(f'<li><a href="{creed_url(d, sec)}"><b>{e(d["title"])}</b> <span>{e(sec["label"] or "")}</span></a> '
                    f'<span class="lg-quiet">{e(creed_when(d))}</span></li>' for d, sec in rows)
    return (f'<section class="lg-block" id="creeds"><h2>{e(t("creeds.on_verse", ref=ref))}</h2>'
            f'<p class="lg-quiet">{e(t("creeds.on_verse_note"))}</p><ul class="lg-people lg-wide">{items}</ul></section>')


def creed_when(d):
    """Its tradition, and its year where the edition gives one."""
    return creed_tradition(d) + (f' · {d["year"]}' if d["year"] else "")


def creed_tradition(d):
    return t("creeds.shared") if d["tradition"] == "Shared by the churches" else d["tradition"]


ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII")


def creed_page(lib, d):
    """A creed, council or confession: its text first, as the edition sets
    it out (a short creed larger, its unlabelled articles numbered), then the
    record of the edition it is copied from."""
    short = d["kind"] == "creed" and len(d["sections"]) <= len(ROMAN)
    secs = "".join(f'<section class="lg-creed-sec" id="{e(sec["id"])}">'
                   + (f'<h2 class="lg-creed-label">{e(sec["label"])}</h2>' if sec["label"]
                      else (f'<span class="lg-creed-n" aria-hidden="true">{ROMAN[i]}</span>' if short and len(d["sections"]) > 1 else ""))
                   + f'<div class="lg-text">{verse_html(lib, sec["text"], creed_cites(lib, sec))}</div>{creed_proofs(lib, sec)}</section>'
                   for i, sec in enumerate(d["sections"]))
    r = d["rights"]
    facts = [(t("creeds.kind_label"), t(f'creeds.kind.{d["kind"]}')), (t("creeds.tradition"), creed_tradition(d)),
             (t("creeds.year"), str(d["year"]) if d["year"] else t("creeds.no_year")), (t("work.edition"), d["edition"])]
    if d.get("translation"):
        facts.append((t("work.translation"), d["translation"]))
    facts.append((t("work.rights"), r["basis"] + (f'. {t("work.rights_world_note", what=r["worldwide"].removeprefix("to confirm: ").rstrip("."))}'
                                                     if r.get("worldwide") else "")))
    dl = "".join(f"<dt>{e(k)}</dt><dd>{e(v)}</dd>" for k, v in facts)
    body = f"""
<article class="lg-verse lg-creed">
<header class="page-head"><p class="eyebrow"><a href="/creeds/">{e(t("creeds.eyebrow"))}</a> · {e(creed_tradition(d))}</p>
<h1>{e(d["title"])}</h1>
<p class="actions"><a class="button ghost" href="{e(d["full_text_url"])}" rel="noopener">{e(t("work.full_text"))} ↗</a></p></header>
<p class="lg-quiet">{e(t("creeds.not_commentary"))}</p>
{f'<p class="actions lg-creed-tools"><button type="button" class="button ghost" data-recite hidden>{e(t("creeds.recite"))}</button>' + (f' <a class="button ghost" href="/creeds/compare/?a={d["id"]}">{e(t("creeds.compare_link"))}</a>' if d in compare_creeds(lib) else "") + "</p>" if short else ""}
<div class="lg-creed-body{" lg-creed-short" if short else ""}">{secs}</div>
<dialog class="lg-recite" aria-label="{e(d["title"])}"><button type="button" class="lg-cmp-close" data-recite-close aria-label="{e(t("reader.close"))}">×</button>
<div class="lg-recite-text" aria-live="polite"></div><p class="lg-recite-nav"><button type="button" class="button ghost" data-recite-prev>{e(t("creeds.recite_prev"))}</button>
<span class="lg-recite-n"></span><button type="button" class="button" data-recite-next>{e(t("creeds.recite_next"))}</button></p></dialog>
<details class="lg-record-fold lg-creed-record"><summary><b>{e(t("creeds.record"))}</b><span class="lg-quiet">{e(creed_when(d))}</span></summary>
<dl class="lg-facts">{dl}</dl></details>
</article>"""
    # Its everyday name ("Nicene Creed"), and Scripture references promised
    # only where the edition prints them
    known = CATALOG["creeds"]["search"].get(d["id"], d["title"])
    # throughout (not one here and there).
    cites = sum(len(sec["cites"]) for sec in d["sections"]) * 4 >= len(d["sections"])
    heads = [t(k, title=known) for k in (("creeds.head_title_cites",) if cites else ()) + ("creeds.head_title",)]
    head_title = next((h for h in heads if len(h.removesuffix(" · Logia")) <= 70), f"{known} · Logia")
    return page(lib, d["title"], body, creed_url(d), current="/read/", head_title=head_title,
                description=t("creeds.description" if cites else "creeds.description_plain", title=known, when=creed_when(d)),
                ld=(breadcrumbs((t("creeds.eyebrow"), "/creeds/"), (d["title"], creed_url(d))),))


def creed_proofs(lib, sec):
    """The proof texts an edition prints in a footnote to the section, linked, once each."""
    seen, links = set(), []
    for c in sec["cites"]:
        if not c.get("note") or c["text"] in seen or not scripture.parse(c["start"]):
            continue
        seen.add(c["text"])
        a, _b = scripture.english_span(c["start"], c["end"])
        href = lib.verse_link(a)
        links.append(f'<a href="{e(href)}">{e(c["text"])}</a>' if href else e(c["text"]))
    return f'<p class="lg-quiet lg-creed-proofs">{e(t("creeds.proofs"))}: {" · ".join(links)}</p>' if links else ""


def creed_cites(lib, sec):
    """A section's cites printed in its text, in the shape verse_html takes, linked on Logia's (Hebrew) numbering."""
    out = []
    for c in sec["cites"]:
        if c.get("note"):
            continue
        if scripture.parse(c["start"]) and scripture.parse(c["end"]):
            a, b = scripture.english_span(c["start"], c["end"])
            out.append({**c, "start": a, "end": b})
    return out


def creeds_timeline(lib):
    """Every dated document on one line of years, oldest first, one row each,
    a dot at its year in its tradition's colour (shared ones in gold), so the
    order by date that the page keeps can be seen. Undated ones are named
    under it."""
    dated = sorted((d for d in lib.creeds if d["year"]), key=lambda d: (d["year"], d["title"]))
    if not dated:
        return ""
    lo, hi = 300, 1900

    def pos(y):
        return (y - lo) / (hi - lo) * 100
    rows = "".join(
        f'<li class="lg-ct-{"shared" if d["tradition"] == "Shared by the churches" else tradition_kind(d)}{" lg-ct-flip" if pos(d["year"]) > 55 else ""}" style="--x:{pos(d["year"]):.2f}%">'
        f'<a href="{creed_url(d)}"><b>{e(d["title"])}</b> <span>{d["year"]}</span></a></li>' for d in dated)
    ticks = "".join(f'<span style="left:{pos(y):.2f}%">{y}</span>' for y in range(400, hi + 1, 300))
    undated = [d for d in lib.creeds if not d["year"]]
    note = (f'<p class="lg-quiet">{e(t("creeds.undated", names=name_list([d["title"] for d in undated])))}</p>' if undated else "")
    return (f'<figure class="lg-ct" aria-labelledby="ct-cap"><ol class="lg-ct-rows">{rows}</ol>'
            f'<div class="lg-ct-axis" aria-hidden="true">{ticks}</div>'
            f'<figcaption class="lg-quiet" id="ct-cap">{e(t("creeds.timeline_note"))}</figcaption>{note}</figure>')


def compare_creeds(lib):
    """The creeds the churches share, each whole, any two side by side
    (/creeds/compare/, web/logia.js). Each is printed in the page as its
    edition sets it out; nothing is matched across them."""
    docs = [d for d in lib.creeds if d["tradition"] == "Shared by the churches"]
    return docs


def creeds_compare_page(lib):
    docs = compare_creeds(lib)
    if len(docs) < 2:
        return None
    first, second = ("apostles", "constantinople") if {"apostles", "constantinople"} <= {d["id"] for d in docs} else (docs[0]["id"], docs[1]["id"])

    def options(chosen):
        return "".join(f'<option value="{d["id"]}"{" selected" if d["id"] == chosen else ""}>{e(d["title"])}</option>' for d in docs)
    texts = "".join(
        f'<div class="lg-cc-doc" data-doc="{d["id"]}" hidden><p class="lg-quiet">{e(creed_when(d))} · <a href="{creed_url(d)}">{e(t("creeds.compare_open"))}</a></p>'
        + "".join((f'<h3 class="lg-creed-label">{e(sec["label"])}</h3>' if sec["label"] else "")
                  + f'<div class="lg-text">{verse_html(lib, sec["text"], creed_cites(lib, sec))}</div>' for sec in d["sections"])
        + "</div>" for d in docs)
    body = f"""
<article class="lg-creed lg-cc">
<header class="page-head"><p class="eyebrow"><a href="/creeds/">{e(t("creeds.eyebrow"))}</a></p>
<h1>{e(t("creeds.compare_heading"))}</h1><p class="dek">{e(t("creeds.compare_dek"))}</p></header>
<div class="lg-cc-cols">
<section><label for="cc-a" class="label">{e(t("creeds.compare_left"))}</label><select id="cc-a" class="lg-cc-pick">{options(first)}</select><div class="lg-cc-slot" data-slot="a"></div></section>
<section><label for="cc-b" class="label">{e(t("creeds.compare_right"))}</label><select id="cc-b" class="lg-cc-pick">{options(second)}</select><div class="lg-cc-slot" data-slot="b"></div></section>
</div>
<div class="lg-cc-texts">{texts}</div>
<noscript><p>{e(t("creeds.compare_noscript"))}</p></noscript>
</article>"""
    return page(lib, t("creeds.compare_heading"), body, "/creeds/compare/", current="/read/",
                head_title=t("creeds.compare_heading") + " · Logia", description=t("creeds.compare_dek"), styles=("logia-compare.css",))


def creeds_index(lib):
    shared = [d for d in lib.creeds if d["tradition"] == "Shared by the churches"]
    rest = [d for d in lib.creeds if d["tradition"] != "Shared by the churches"]
    def row(d):
        kind = t("creeds.kind." + d["kind"])
        return (f'<li><a href="{creed_url(d)}"><b>{e(d["title"])}</b></a> '
                f'<span class="lg-quiet">{e(creed_when(d))} · {e(kind)}</span></li>')
    body = f"""
<article class="lg-verse lg-creed">
<header class="page-head"><p class="eyebrow">{e(t("creeds.eyebrow"))}</p><h1>{e(t("creeds.index_title"))}</h1>
<p class="dek">{e(t("creeds.index_dek"))}</p></header>
{creeds_timeline(lib)}
<p><a class="button ghost" href="/creeds/compare/">{e(t("creeds.compare_link"))}</a></p>
<div class="prose">{prose(t("creeds.index_intro"))}</div>
<section class="lg-block"><h2>{e(t("creeds.shared_heading"))}</h2><ul class="lg-creed-list">{"".join(map(row, shared))}</ul></section>
<section class="lg-block"><h2>{e(t("creeds.each_heading"))}</h2><p class="lg-quiet">{e(t("creeds.each_note"))}</p>
<ul class="lg-creed-list">{"".join(map(row, rest))}</ul></section>
</article>"""
    return page(lib, t("creeds.index_title"), body, "/creeds/", current="/read/",
                head_title=t("creeds.index_title") + " · Logia", description=t("creeds.index_dek"),
                ld=(collection_ld(t("creeds.index_title"), "/creeds/", [(d["title"], creed_url(d)) for d in shared + rest]),
                    breadcrumbs((t("creeds.index_title"), "/creeds/"))))


# --- Where the churches read a passage differently (/differ/<id>/) ------------
#
# Logia's short note on how the readings differ (a draft until reviewed),
# then every work Logia holds on the passage, in the order its author died,
# each by its opening words. Nothing is chosen: a page shows all of them, and
# is published only when they come from enough traditions (scripts/differ.py).

def differ_pages(lib):
    """[(page, {work: excerpts on it}, family ids present)] for the pages fair enough to publish."""
    if not hasattr(lib, "_differ"):
        rows = [(c["work"], c["start"], c["end"], c) for c in lib.comments]
        fam = differ.families()
        out = []
        for pg in differ.pages():
            if "missing" in pg:
                continue
            on = differ.works_on(pg, rows)
            present = {differ.family(lib.author_of(w)["tradition"], fam) for w in on} - {None}
            if differ.balance(present, fam)[0]:
                out.append((pg, on, present))
        lib._differ = out
    return lib._differ


def differ_title(lib, pg):
    return t("differ.title", title=pg["title"], ref=scripture.label(pg["start"], pg["end"]))


def differ_readings(pg):
    """How the readings differ: what all of them hold in common, then each
    reading side by side under its label (the note's own sentences, regrouped:
    scripts/validate.py checks they are), then anything said of them all.
    A note not yet set out that way is printed as it is."""
    if not pg.get("readings"):
        return f'<div class="prose">{prose(pg["note"])}</div>'
    cols = "".join(f'<div class="lg-differ-reading"><h3>{e(r["who"])}</h3><p>{e(r["note"])}</p></div>' for r in pg["readings"])
    after = f'<p class="lg-differ-after">{e(pg["after"])}</p>' if pg.get("after") else ""
    return (f'<p class="lg-differ-common"><b>{e(t("differ.common"))}</b> {e(pg["common"])}</p>'
            f'<div class="lg-differ-readings" style="--n:{len(pg["readings"])}">{cols}</div>{after}')


def differ_strip(lib, on):
    """The voices on a passage on one line of years, at the year each died,
    a dot each in the colour of its kind of tradition, named."""
    lo, hi = 150, 1950

    def pos(y):
        return (y - lo) / (hi - lo) * 100
    # Each name takes the first row where it clears the names already
    # placed, its width reckoned at about 15 years a letter on a page-wide line.
    rows_end, dots = [], []
    for w in sorted(on, key=lambda w: lib.author_of(w)["died"]):
        a = lib.author_of(w)
        label = f'{short_name(a)} {a["died"]}'
        flip = pos(a["died"]) > 70
        span = (a["died"] - len(label) * 15 - 20, a["died"]) if flip else (a["died"], a["died"] + len(label) * 15 + 20)
        row = next((r for r, end in enumerate(rows_end) if span[0] > end), len(rows_end))
        if row == len(rows_end):
            rows_end.append(span[1])
        else:
            rows_end[row] = span[1]
        dots.append(f'<li class="lg-ds-{tradition_kind(a)}{" lg-ds-flip" if flip else ""}" style="--x:{pos(a["died"]):.2f}%;--row:{row}">'
                    f'<span>{e(label)}</span></li>')
    dots = "".join(dots)
    ticks = "".join(f'<span style="left:{pos(y):.2f}%">{y}</span>' for y in range(300, hi, 300))
    key = "".join(f'<li class="lg-ds-{k}">{e(t("kinds." + k))}</li>' for k in KINDS if any(tradition_kind(lib.author_of(w)) == k for w in on))
    return (f'<figure class="lg-dstrip" aria-hidden="true" style="--rows:{max(len(rows_end), 1)}"><ol>{dots}</ol><div class="lg-ds-axis">{ticks}</div>'
            f'<ul class="lg-ds-key">{key}</ul></figure>')


def differ_turns(lib, pg):
    """The passages before and after this one, in the index's Bible order."""
    canon = list(lib.books)
    order = [p for p, _on, _pr in sorted(differ_pages(lib), key=lambda x: (canon.index(ref_parts(x[0]["start"])[0]), ref_parts(x[0]["start"])[1:]))]
    i = next(k for k, p in enumerate(order) if p["id"] == pg["id"])
    prev = f'<a rel="prev" href="{order[i - 1]["path"]}">&larr; {e(order[i - 1]["title"])}</a>' if i else "<span></span>"
    nxt = f'<a rel="next" href="{order[i + 1]["path"]}">{e(order[i + 1]["title"])} &rarr;</a>' if i + 1 < len(order) else "<span></span>"
    return f'<nav class="lg-turns" aria-label="{e(t("differ.eyebrow"))}">{prev}{nxt}</nav>'


def differ_page(lib, pg, on, present):
    book, sc, sv = ref_parts(pg["start"])
    _b, ec, ev = ref_parts(pg["end"])
    name = lib.books[book]["en"]
    verse = " ".join(chapter_plain(book, c_).get(v_, "") for c_ in range(sc, ec + 1)
                     for v_ in chapter_verses(book, c_) if (sc, sv) <= (c_, v_) <= (ec, ev))
    fam = differ.families()
    strip = "".join(f'<li><b>{e(t("families." + f["id"]))}</b> {sum(1 for w in on if differ.family(lib.author_of(w)["tradition"], fam) == f["id"])}</li>'
                    for f in fam["families"] if f["id"] in present)
    cards = ""
    for w in lib.ordered_works(on):
        a = lib.author_of(w)
        es = sorted(on[w], key=order_key)
        focus = ref_parts(pg["focus"])[1:]
        c = next((x for x in es if ref_parts(x["start"])[1:] <= focus <= ref_parts(x["end"])[1:]), es[0])
        cards += (f'<li class="lg-differ-voice"><p class="lg-differ-who"><b><a href="/commentators/{a["id"]}/">{e(a["name"])}</a></b> '
                  f'<span class="lg-quiet">{e(a["dates"])} · {e(a["tradition"])}</span></p>'
                  f'<p class="lg-quiet">{e(t("differ.on" if len(es) != 1 else "differ.on_one", ref=scripture.label(c["start"], c["end"]), n=len(es)))}</p>'
                  f'<blockquote><p>{e(opening_words(c, 60))}</p></blockquote>'
                  f'<p><a href="{excerpt_href(lib, c)}">{e(t("era.read_on"))}</a></p></li>')
    review = (f'<p class="lg-guide-draft">{ai_mark("ai_draft")} '
              f'{e(t("differ.draft_note"))}</p>' if pg["status"] == "ai_draft" else "")
    link = f'<a href="{pg.get("guide_path")}">{e(t("differ.guide_link"))}</a>'
    guide = f'<p class="lg-quiet">{e(t("differ.in_guide")).replace("{link}", link)}</p>' if pg.get("guide_path") else ""
    title = differ_title(lib, pg)
    body = f"""
<article class="lg-verse lg-differ">
<header class="page-head"><p class="eyebrow"><a href="/differ/">{e(t("differ.eyebrow"))}</a> · <a href="/{book.lower()}/">{e(name)}</a></p>
<h1>{e(title)}</h1><p class="lg-ex-ref"><a href="{section_url(lib, book, (sc, sv))}">{e(scripture.label(pg["start"], pg["end"]))}</a></p></header>
<blockquote class="lg-guide-verse lg-clamp" id="passage"><p>{e(verse)}</p></blockquote>
<button type="button" class="lg-linkish lg-clamp-more" aria-controls="passage" aria-expanded="false" hidden>{e(t("differ.whole_passage"))}</button>
<section class="lg-block"><h2>{e(t("differ.how"))}</h2>{review}{differ_readings(pg)}{guide}</section>
<section class="lg-block"><h2>{e(t("differ.voices", n=len(on)))}</h2>
<p class="lg-quiet">{e(t("differ.voices_note"))}</p>
<ul class="lg-differ-families" aria-label="{e(t("differ.families_label"))}">{strip}</ul>
{differ_strip(lib, on)}
<ol class="lg-differ-voices">{cards}</ol></section>
{differ_turns(lib, pg)}
</article>"""
    return page(lib, title, body, pg["path"], current="/read/", head_title=t(f'differ.search.{pg["id"]}') + " · Logia",
                description=t("differ.description", title=pg["title"], ref=scripture.label(pg["start"], pg["end"]), n=len(on)),
                ld=(breadcrumbs((t("differ.eyebrow"), "/differ/"), (title, pg["path"])),))


def differ_index(lib):
    """Every published passage as a card: its title, reference, the focus
    verse, how many commentators, and which kinds of tradition they come
    from. Then the passages held back, each with what it still lacks."""
    fam = differ.families()
    kind_of = {f["id"]: f["kind"] for f in fam["families"]}
    canon = list(lib.books)

    def order(pg):
        return canon.index(ref_parts(pg["start"])[0]), ref_parts(pg["start"])[1:]
    cards = []
    for pg, on, present in sorted(differ_pages(lib), key=lambda x: order(x[0])):
        b, ch, v = ref_parts(pg["focus"])
        kinds = {kind_of[f] for f in present if f in kind_of}
        marks = "".join(f'<li class="{"lg-has" if k in kinds else "lg-not"}">{e(t("kinds." + k))}</li>' for k in KINDS)
        cards.append(f'<li><a class="lg-card lg-differ-card" href="{pg["path"]}"><b>{e(pg["title"])}</b>'
                     f'<span class="lg-quiet">{e(scripture.label(pg["start"], pg["end"]))} · {e(t("differ.count", n=len(on)))}</span>'
                     f'<span class="lg-differ-quote">{e(snippet(chapter_plain(b, ch).get(v, ""), 22))}</span>'
                     f'<ul class="lg-differ-kinds" aria-label="{e(t("differ.kinds_label"))}">{marks}</ul></a></li>')
    published = {pg["id"] for pg, _on, _p in differ_pages(lib)}
    rows = [(c["work"], c["start"], c["end"], c) for c in lib.comments]
    waiting = []
    for pg in sorted((p_ for p_ in differ.pages() if "missing" not in p_ and p_["id"] not in published), key=order):
        on = differ.works_on(pg, rows)
        present = {differ.family(lib.author_of(w)["tradition"], fam) for w in on} - {None}
        # What it lacks, in the catalog's words (differ.balance says it in
        # English for validate.py): each kind of tradition the rule needs and
        # no commentator brings, then how many more traditions in all.
        have = {kind_of[f] for f in present if f in kind_of}
        missing = [t("differ.or").join(t("kinds." + k) for k in need.split("|"))
                   for need in fam["rule"]["need"] if not have & set(need.split("|"))]
        if len(present) < fam["rule"]["families"]:
            more = fam["rule"]["families"] - len(present)
            missing.append(t("differ.more_one" if more == 1 else "differ.more", n=more))
        b, sc, sv = ref_parts(pg["start"])
        _b, ec, ev = ref_parts(pg["end"])
        waiting.append(f'<li><a href="{section_url(lib, b, (sc, sv))}"><b>{e(pg["title"])}</b></a> '
                       f'<span class="lg-quiet">{e(scripture.label(pg["start"], pg["end"]))} · '
                       f'{e(t("differ.lacks", what=", ".join(missing)))}</span></li>')
    held = (f'<section class="lg-block" id="waiting"><h2>{e(t("differ.waiting"))}</h2><p class="lg-quiet">{e(t("differ.waiting_note"))}</p>'
            f'<ul class="lg-differ-waiting">{"".join(waiting)}</ul></section>' if waiting else "")
    body = f"""
<article class="lg-verse lg-differ">
<header class="page-head"><p class="eyebrow">{e(t("differ.eyebrow"))}</p><h1>{e(t("differ.index_title"))}</h1>
<p class="dek">{e(t("differ.index_dek"))}</p></header>
<div class="prose">{prose(t("differ.index_intro"))}</div>
<ul class="lg-cards lg-differ-cards">{"".join(cards)}</ul>
{held}
</article>"""
    return page(lib, t("differ.index_title"), body, "/differ/", current="/read/", head_title=t("differ.index_title") + " · Logia",
                description=t("differ.index_dek"), ld=(breadcrumbs((t("differ.index_title"), "/differ/")),))


# --- The most-discussed verses (/<book>/most-discussed/) ----------------------
#
# Counts only: how many excerpts in the library are on each verse and
# chapter, how many words they run to, and how often other excerpts cite the
# verse. Nothing on the page is commentary or opinion. The first lines a
# reader can open on a row are copied by web/logia.js from the verse page.

MD_TOP, MD_SHOWN = 100, 25


def verse_counts(lib, book):
    """{(chapter, verse): excerpts on it}, an excerpt on a range counting on each of its verses."""
    n = {}
    for c in lib.comments:
        b, sc, sv = ref_parts(c["start"])
        _, ec, ev = ref_parts(c["end"])
        if b != book or sc != ec:
            continue
        for v in range(sv, ev + 1):
            n[(sc, v)] = n.get((sc, v), 0) + 1
    return n


def rank_with_ties(scores):
    """{key: (rank, tied)} for the keys scoring above nothing: one more than
    how many score higher, and whether another has the same score."""
    vals = sorted((x for x in scores.values() if x), reverse=True)
    first = {}
    for i, x in enumerate(vals):
        first.setdefault(x, i + 1)
    same = Counter(vals)
    return {k: (first[x], same[x] > 1) for k, x in scores.items() if x}


def rank_label(rank, tied):
    return t("most.rank_tied", n=rank) if tied else str(rank)


def most_data(lib, book):
    """What the most-discussed page counts for a book, worked out once per
    build: its works in the library's order; {(chapter, verse): {work:
    excerpts}} and the same in words, an excerpt on a run of verses counting
    on each; {(chapter, verse): excerpts elsewhere that cite the verse while
    commenting on another}, as the verse page lists them; the totals and
    their ranks."""
    memo = lib.__dict__.setdefault("_most_data", {})
    if book in memo:
        return memo[book]
    per, words = {}, {}
    for c in lib.comments:
        b, sc, sv = ref_parts(c["start"])
        _, ec, ev = ref_parts(c["end"])
        if b != book or sc != ec:
            continue
        n = len(c["text"].split())
        for v in range(sv, ev + 1):
            here, said = per.setdefault((sc, v), {}), words.setdefault((sc, v), {})
            here[c["work"]] = here.get(c["work"], 0) + 1
            said[c["work"]] = said.get(c["work"], 0) + n
    chapters = [ch for b, ch in lib.chapters if b == book]
    cited = {}
    for ch in chapters:
        seen = {}
        for c, x in lib.cites_by_chapter.get((book, ch), []):
            cb, cc, cv = ref_parts(c["start"])
            _, ce, cev = ref_parts(c["end"])
            _b, xc, xv = scripture.parse(x["start"])
            _b, xe, xev = scripture.parse(x["end"])
            for v in chapter_verses(book, ch):
                if (xc, xv) <= (ch, v) <= (xe, xev) and not (cb == book and (cc, cv) <= (ch, v) <= (ce, cev)):
                    seen.setdefault(v, set()).add(c["id"])
        cited.update({(ch, v): len(ids) for v, ids in seen.items()})
    totals = {k: sum(d.values()) for k, d in per.items()}
    memo[book] = types.SimpleNamespace(
        works=lib.ordered_works({w for d in per.values() for w in d}), per=per, words=words, cited=cited,
        totals=totals, ranks=rank_with_ties(totals), chapters=chapters)
    return memo[book]


def work_initials(lib, works):
    """{work: the fewest first letters of its commentator's short name that
    tell it from the others}: "Ca" and "Ch" for Calvin and Chrysostom."""
    names = {w: short_name(lib.author_of(w)) for w in works}
    out = {}
    for w, n in names.items():
        # Never more than two letters: the first, then the first later one
        # that tells it apart ("We" Wesley but "Wl" and "Wt" beside Westcott).
        others = [names[o] for o in works if o != w and names[o][:1] == n[:1]]
        k = 1
        while k < len(n) - 1 and any(len(o) > k and o[k] == n[k] for o in others) and others:
            k += 1
        out[w] = n[:1] + n[k] if len(n) > 1 else n
    return out


def most_books(lib):
    """The books with a most-discussed page, in the Bible's order."""
    have = {b for b, _c, _v in lib.voices_on}
    return [b for b in lib.books if b in have]


def most_row(lib, book, md, key, metric, peak, hidden, ini):
    """One row of the most-discussed table. web/logia.js draws the same
    row from data.json when a reader ranks by words or picks commentators."""
    ch, v = key
    d = md.per.get(key, {})
    n, said, cited = md.totals.get(key, 0), sum(md.words.get(key, {}).values()), md.cited.get(key, 0)
    rank, tied = md.ranks[key]
    canon = list(lib.books).index(book)
    url = verse_url(book, ch, v)

    def num(value, kind, text):
        bar = (f'<span class="lg-rank-bar" aria-hidden="true"><span style="width:{value / peak * 100:.0f}%"></span></span>'
               if kind == metric and peak else "")
        return f'<td class="lg-num" data-sort="{value}">{bar}{text}</td>'

    topics = "".join(f'<a class="lg-md-topic" href="/topics/{x}/">{e(t("topics." + x + ".heading"))}</a>'
                     for x in topics_on_verse(lib).get((book, ch, v), []))
    dots = "".join(f'<i class="lg-era-{ERAS.index(lib.author_of(w)["era"])}{" on" if w in d else ""}" title="{e(lib.author_of(w)["name"])}">{e(ini[w])}</i>'
                   for w in md.works)
    text = chapter_plain(book, ch).get(v, "")
    cited_text = f'<a href="{url}#cited">{cited:,}</a>' if cited else "–"
    return (f'<tr{" hidden" if hidden else ""} data-href="{url}" data-n="{n}"><td class="lg-quiet lg-md-rank" data-sort="{rank}">{e(rank_label(rank, tied))}</td>'
            f'<td class="lg-md-ref" data-sort="{canon * 1000000 + ch * 1000 + v}"><a href="{url}"><b>{e(verse_ref(lib, book, ch, v))}</b></a>{topics}'
            f'<button type="button" class="lg-md-peek" aria-expanded="false">{e(t("most.peek"))}</button></td>'
            + num(n, "excerpts", f"{n:,}") + num(said, "words", f"{said:,}")
            + f'<td class="lg-num" data-sort="{cited}">{cited_text}</td>'
            f'<td class="lg-md-who" data-sort="{len(d)}"><span class="lg-dots" aria-hidden="true">{dots}</span>'
            f'<span class="sr-only">{e(t("most.of", n=len(d), total=len(md.works)))}</span></td>'
            f'<td class="lg-rank-text"><span class="lg-clamp">{e(text or t("most.left_out"))}</span></td></tr>')


def most_table(lib, book, md, ini):
    ranked = sorted(md.ranks, key=lambda k: (md.ranks[k][0], k))[:MD_TOP]
    peak = max((md.totals[k] for k in ranked), default=0)
    rows = "".join(most_row(lib, book, md, k, "excerpts", peak, i >= MD_SHOWN, ini) for i, k in enumerate(ranked))
    head = "".join(f'<th scope="col"><button type="button" data-sort-col="{i}">{e(x)}</button></th>' if i < 6
                   else f'<th scope="col">{e(x)}</th>' for i, x in enumerate(t("most.columns")))
    return ranked, (f'<div class="lg-table-wrap" tabindex="0"><table class="lg-words lg-rank lg-sortable lg-md-table"><thead><tr>{head}</tr></thead>'
                    f'<tbody>{rows}</tbody></table></div>')


def most_controls(lib, book, md):
    """Rank by excerpts, words or citations, and count only some
    commentators: drawn by web/logia.js from data.json, hidden without it."""
    metrics = "".join(f'<button type="button" data-metric="{m}" aria-pressed="{"true" if m == "excerpts" else "false"}">{e(t("most.metric_" + m))}</button>'
                      for m in ("excerpts", "words", "cited"))
    out = (f'<div class="lg-md-controls" hidden><div class="lg-md-group" role="group" aria-labelledby="md-by">'
           f'<span class="label" id="md-by">{e(t("most.rank_by"))}</span>{metrics}</div>')
    if len(md.works) > 1:
        works = "".join(f'<button type="button" data-work="{w}" aria-pressed="true">{e(short_name(lib.author_of(w)))}</button>' for w in md.works)
        out += (f'<div class="lg-md-group" role="group" aria-labelledby="md-who">'
                f'<span class="label" id="md-who">{e(t("most.counting"))}</span>{works}</div>')
    return out + '<p class="lg-quiet lg-md-status" aria-live="polite"></p></div>'


def most_data_json(lib, book, md):
    """/<book>/most-discussed/data.json: every verse with commentary or a
    citation, for the page's controls (web/logia.js)."""
    ini = work_initials(lib, md.works)
    rows = []
    for key in sorted(set(md.per) | set(md.cited)):
        ch, v = key
        d, said = md.per.get(key, {}), md.words.get(key, {})
        rows.append([ch, v, verse_ref(lib, book, ch, v), [d.get(w, 0) for w in md.works], [said.get(w, 0) for w in md.works],
                     md.cited.get(key, 0), chapter_plain(book, ch).get(v, ""), topics_on_verse(lib).get((book, ch, v), [])])
    used = sorted({x for r in rows for x in r[7]})
    return json.dumps({"works": [{"id": w, "name": lib.author_of(w)["name"], "short": short_name(lib.author_of(w)), "ini": ini[w],
                                  "era": ERAS.index(lib.author_of(w)["era"])}
                                 for w in md.works],
                       "topics": {x: t("topics." + x + ".heading") for x in used}, "rows": rows},
                      ensure_ascii=False, separators=(",", ":"))


def most_csv(lib, book, md):
    """/<book>/most-discussed/<book>-most-discussed.csv: every verse of the
    book with what the page counts on it, one column per commentary too."""
    buf = io.StringIO()
    out = csv.writer(buf, lineterminator="\n")
    out.writerow(["reference", "chapter", "verse", "excerpts", "commentators", "words", "cited_elsewhere"] + md.works)
    for ch in md.chapters:
        # The verses the Open Word Bible prints, and any it leaves out that an excerpt is on (John 5:4).
        for v in sorted(set(chapter_verses(book, ch)) | {v for c, v in md.per if c == ch}):
            d = md.per.get((ch, v), {})
            out.writerow([verse_ref(lib, book, ch, v), ch, v, md.totals.get((ch, v), 0), len(d),
                          sum(md.words.get((ch, v), {}).values()), md.cited.get((ch, v), 0)] + [d.get(w, 0) for w in md.works])
    return buf.getvalue()


def most_csv_path(book):
    return f"/{book.lower()}/most-discussed/{book.lower()}-most-discussed.csv"


def most_podium(lib, book, md, ranked):
    """The top three verses as cards, with their text and a way to read them."""
    items = []
    for i, key in enumerate(ranked[:3]):
        ch, v = key
        n, rank = md.totals[key], md.ranks[key]
        url = verse_url(book, ch, v)
        items.append(f'<li><span class="lg-md-rk">{e(rank_label(*rank))}</span>'
                     f'<a class="lg-md-pref" href="{url}">{e(verse_ref(lib, book, ch, v))}</a>'
                     f'<p class="lg-md-vtext">{e(chapter_plain(book, ch).get(v, "") or t("most.left_out"))}</p>'
                     f'<p class="lg-quiet">{e(t("most.card_counts", n=f"{n:,}", works=len(md.per[key])))}</p>'
                     f'<a class="button{"" if i == 0 else " ghost"}" href="{url}">{e(t("most.read_all", n=f"{n:,}"))}</a></li>')
    return f'<ol class="lg-md-podium" aria-label="{e(t("most.podium_label"))}">{"".join(items)}</ol>'


def most_book_menu(lib, book):
    """The other books with this page, each with its own top verse."""
    items = []
    for b in most_books(lib):
        m = most_data(lib, b)
        top = min(m.ranks, key=lambda k: (m.ranks[k][0], k)) if m.ranks else None
        ref = f"{top[0]}:{top[1]}" if top else ""
        current = ' aria-current="page"' if b == book else ""
        items.append(f'<li><a href="/{b.lower()}/most-discussed/"{current}><b>{e(lib.books[b]["en"])}</b>'
                     f'<span>{e(ref)}</span></a></li>')
    if len(items) < 2:
        return ""
    return (f'<details class="lg-md-books"><summary>{e(t("most.other_books"))}</summary>'
            f'<ul>{"".join(items)}</ul></details>')


def most_passages(lib, book, md, top=12):
    """The sections under the Open Word Bible's headings with the most
    excerpts, each with a small chart of the verses in it."""
    rows = []
    for heading, start, end in book_sections(book, lib.books[book]["chapters"]):
        if passage_too_long(book, start, end):
            continue             # a heading with none after it for chapters on end: not one passage
        voices = in_passage(lib, book, start, end)
        n = sum(len(cs) for _w, cs in voices)
        if n:
            rows.append((n, start, end, heading, len(voices)))
    rows.sort(key=lambda r: (-r[0], r[1]))
    if len(rows) < 2:
        return ""
    peak = rows[0][0]
    items = []
    for n, start, end, heading, k in rows[:top]:
        verses = [(ch, v) for ch in range(start[0], end[0] + 1) for v in chapter_verses(book, ch) if start <= (ch, v) <= end]
        most = max((md.totals.get(x, 0) for x in verses), default=0) or 1
        spark = "".join(f'<i style="height:{max(6, md.totals.get(x, 0) / most * 100):.0f}%"></i>' for x in verses)
        items.append(f'<li><a href="{passage_url(book, start, end)}"><span class="lg-md-ptext"><b>{e(heading)}</b>'
                     f'<span class="lg-quiet">{e(passage_ref(lib, book, start, end))} · {e(t("most.passage_who", n=k))}</span></span>'
                     f'<span class="lg-md-spark" aria-hidden="true">{spark}</span>'
                     f'<span class="lg-bar" aria-hidden="true"><span style="width:{n / peak * 100:.1f}%"></span></span>'
                     f'<span class="lg-bar-n">{n:,}</span></a></li>')
    return (f'<section class="lg-block" id="passages"><h2>{e(t("most.passages_title", n=min(top, len(rows))))}</h2>'
            f'<p class="lg-quiet">{e(t("most.passages_note"))}</p><ol class="lg-md-passages">{"".join(items)}</ol></section>')


def most_chapters(lib, book):
    starts = chapter_excerpts(lib, book)
    peak = max(starts.values())
    top_ch = max(starts, key=starts.get)
    bars = "".join(f'<li><a href="{chapter_url(book, ch)}"><span class="lg-bar-label">{e(t("chapter.eyebrow", chapter=ch))}</span>'
                   f'<span class="lg-bar"><span style="width:{starts[ch] / peak * 100:.1f}%"></span></span>'
                   f'<span class="lg-bar-n">{starts[ch]}</span></a></li>' for ch in sorted(starts))
    legend = "".join(f'<span class="chap lg-has lg-heat-{i}" aria-hidden="true"></span>' for i in range(5))
    return (f'<section class="lg-block" id="chapters"><h2>{e(t("most.chapters_title"))}</h2>'
            f'<p class="lg-quiet">{e(t("most.chapters_note", chapter=top_ch, n=starts[top_ch]))}</p>'
            f'<div class="chap-pills lg-md-heat">{heat_pills(lib, book, lib.coverage())}</div>'
            f'<p class="lg-md-legend lg-quiet">{e(t("most.heat_fewer"))} {legend} {e(t("most.heat_more"))}</p>'
            f'<details class="lg-md-list"><summary>{e(t("most.chapters_list"))}</summary><ol class="lg-bars">{bars}</ol></details></section>')


def most_commentators(lib, book, md):
    """Each commentator's own most-discussed verses."""
    if len(md.works) < 2:
        return ""
    cards = []
    for w in md.works:
        mine = {k: d[w] for k, d in md.per.items() if w in d}
        a = lib.author_of(w)
        top = max(mine.values())
        if top <= 1:
            what = f'<p class="lg-quiet">{e(t("most.who_even", n=f"{len(mine):,}"))}</p>'
        else:
            best = sorted(k for k, n in mine.items() if n == top)
            links = ", ".join(f'<a href="{verse_url(book, ch, v)}#{w}">{ch}:{v}</a>' for ch, v in best[:3])
            more = f' {e(t("collection.and_more", n=len(best) - 3))}' if len(best) > 3 else ""
            what = f'<p>{links}{more}</p><p class="lg-quiet">{e(t("most.who_n", n=top))}</p>'
        cards.append(f'<li><a class="lg-md-name" href="/commentators/{a["id"]}/">{e(a["name"])}</a>'
                     f'<span class="lg-quiet">{e(a["dates"])} · {e(a["tradition"])}</span>{what}</li>')
    return (f'<section class="lg-block" id="commentators"><h2>{e(t("most.who_title"))}</h2>'
            f'<p class="lg-quiet">{e(t("most.who_note"))}</p><ul class="lg-md-whos">{"".join(cards)}</ul></section>')


def most_quiet(lib, book, md):
    """The verses no excerpt is on, in the chapters that have commentary,
    as runs, and how many have only one commentator."""
    runs = []
    for ch in sorted({ch for ch, _v in md.per}):
        plain = chapter_plain(book, ch)
        for v in chapter_verses(book, ch):
            if (ch, v) in md.per or not plain.get(v):
                continue
            if runs and runs[-1][0] == ch and runs[-1][2] == v - 1:
                runs[-1][2] = v
            else:
                runs.append([ch, v, v])
    alone = sum(1 for d in md.per.values() if len(d) == 1)
    if not runs:
        lead = t("most.quiet_none")
    else:
        lead = t("most.quiet_lead", n=sum(b - a + 1 for _c, a, b in runs))
    shown = 40
    chips = "".join(f'<a class="chap lg-md-q" href="{chapter_url(book, ch)}#v{a}">{ch}:{a}{"–" + str(b) if b != a else ""}</a>'
                    for ch, a, b in runs[:shown])
    more = f'<span class="lg-quiet">{e(t("collection.and_more", n=len(runs) - shown))}</span>' if len(runs) > shown else ""
    alone_text = t("most.quiet_alone", n=f"{alone:,}") if len(md.works) > 1 else ""
    return (f'<section class="lg-block" id="quiet"><h2>{e(t("most.quiet_title"))}</h2><p>{e(lead)}</p>'
            + (f'<div class="lg-md-quiet">{chips}{more}</div>' if runs else "")
            + (f'<p class="lg-quiet">{e(alone_text)}</p>' if alone_text else "")
            + "</section>")


def most_how(lib, book, md, ranked):
    """How it is counted: one excerpt on a run of verses, drawn, then the words."""
    example = None
    for key in ranked:
        ch, v = key
        for c in lib.comments_in(book, ch):
            _b, sc, sv = ref_parts(c["start"])
            _b, ec, ev = ref_parts(c["end"])
            if sc == ec == ch and sv <= v <= ev and 1 <= ev - sv <= 2:
                example = (c, ch, sv, ev)
                break
        if example:
            break
    works = len(md.works)
    words = t("most.how" if works != 1 else "most.how_one", works=works)
    figure = ""
    if example:
        c, ch, sv, ev = example
        who = short_name(lib.author_of(c["work"]))
        plus = "".join(f'<span class="lg-md-plus">{e(t("most.how_plus", ref=f"{ch}:{v}"))}</span>' for v in range(sv, ev + 1))
        figure = (f'<figure class="lg-md-how"><p><span class="lg-md-ex">{e(t("most.how_example", name=who, ref=verse_ref(lib, book, ch, sv, ev)))}</span></p>'
                  f'<p>{plus} <span class="lg-quiet">{e(t("most.how_table"))}</span></p>'
                  f'<p><span class="lg-md-plus">{e(t("most.how_plus", ref=t("chapter.eyebrow", chapter=ch)))}</span> '
                  f'<span class="lg-quiet">{e(t("most.how_chart"))}</span></p></figure>')
    return (f'<section class="lg-block" id="how"><h2>{e(t("most.how_title"))}</h2>{figure}'
            f'<details class="lg-md-list"><summary>{e(t("most.how_more"))}</summary><p>{e(words)}</p></details>'
            f'<p><a class="lg-more" href="{most_csv_path(book)}" download>{e(t("most.csv", book=lib.books[book]["en"]))} {icon("arrow", 15)}</a></p>'
            f'<p><a class="lg-more" href="/open-data/">{e(t("open_data.about_link"))} {icon("arrow", 15)}</a></p></section>')


def most_discussed_page(lib, book):
    name = lib.books[book]["en"]
    md = most_data(lib, book)
    ini = work_initials(lib, md.works)
    all_works = len(md.works)
    every = sum(1 for (b, _c, _v), ws in lib.voices_on.items() if b == book and len(ws) == all_works)
    # Both counts on the same verses: those the Bible text has, and those it
    # leaves out (John 5:4, 7:53-8:11) where the commentators still comment.
    with_voices = {(c, v) for (b, c, v) in lib.voices_on if b == book}
    verses_with = len(with_voices)
    in_book = len(with_voices | {(ch, v) for ch in md.chapters for v in chapter_verses(book, ch)})
    excerpts = sum(chapter_excerpts(lib, book).values())
    ranked, table = most_table(lib, book, md, ini)
    lead = t("most.lead" if all_works != 1 else "most.lead_one", book=name, verses=f"{verses_with:,}", every=every,
             works=all_works, n=f"{excerpts:,}")
    stats = "".join(f'<div><b>{e(v)}</b><span>{e(x)}</span></div>' for v, x in (
        (f"{verses_with:,}", t("most.stat_verses", n=f"{in_book:,}")),
        (str(all_works), t("most.stat_works", n=all_works)),
        (f"{excerpts:,}", t("most.stat_excerpts"))))
    ui = {k: t("most.ui." + k) for k in CATALOG["most"]["ui"]}
    show_all = (f'<p><button type="button" class="button ghost" data-show-rows>{e(t("most.show_all", n=len(ranked)))}</button></p>'
                if len(ranked) > MD_SHOWN else "")
    body = f"""
<article class="lg-verse lg-most">
<header class="page-head">{trail((name, f"/{book.lower()}/"))}
<h1>{e(t("most.heading", book=name))}</h1>
<div class="lg-stats lg-stats-3">{stats}</div>
<p class="dek">{e(lead)}</p>{most_book_menu(lib, book)}</header>
{most_podium(lib, book, md, ranked)}
<section class="lg-block lg-most-wide" id="verses" data-md="/{book.lower()}/most-discussed/data.json" data-book="{book.lower()}"
 data-ui="{e(json.dumps(ui, ensure_ascii=False))}"><h2>{e(t("most.verses_title", n=len(ranked)))}</h2>
<p class="lg-quiet lg-md-sortnote">{e(t("most.sort_note"))}</p>{most_controls(lib, book, md)}
{table}
{show_all}</section>
{most_passages(lib, book, md)}
{most_chapters(lib, book)}
{most_commentators(lib, book, md)}
{most_quiet(lib, book, md)}
{most_how(lib, book, md, ranked)}
</article>
<script type="application/ld+json">{breadcrumbs_ld([("Logia", "/"), (name, f"/{book.lower()}/"), (t("most.heading", book=name), f"/{book.lower()}/most-discussed/")])}</script>"""
    first = ranked[0]
    return page(lib, t("most.heading", book=name), body, f"/{book.lower()}/most-discussed/", current="/read/",
                description=t("most.description", book=name, ref=verse_ref(lib, book, *first), n=md.totals[first]))


def verse_rank_line(lib, book, chapter, verse):
    """On a verse page: where the verse stands on its book's most-discussed
    page, when it is among the rows shown first there."""
    rank, tied = most_data(lib, book).ranks.get((chapter, verse), (0, False))
    if not rank or rank > MD_SHOWN:
        return ""
    name = lib.books[book]["en"]
    key = ("most.verse_first" if rank == 1 else "most.verse_ranked") + ("_tied" if tied else "")
    return (f'<p class="lg-md-rankline"><a href="/{book.lower()}/most-discussed/#verses">'
            f'<span class="lg-pill lg-md-pill">{e(t(key, book=name, n=rank))}</span> {e(t("most.verse_list"))}</a></p>')


def most_discussed_all(lib, top=100, shown=25):
    """/most-discussed/: the verses with the most excerpts in the whole
    library, ranked as a book's page ranks them, and each book's total."""
    canon = list(lib.books)
    books = [b for b in canon if any(bb == b for bb, _c in lib.coverage())]
    counts = {(b, ch, v): n for b in books for (ch, v), n in verse_counts_cached(lib, b).items()}
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], canon.index(kv[0][0]), kv[0][1:]))[:top]
    works_on = {b: len({c["work"] for c in lib.comments if c["start"].startswith(b + ".")}) for b in books}
    most = ranked[0][1] if ranked else 1
    rows = []
    for i, ((b, ch, v), n) in enumerate(ranked, 1):
        ws = lib.voices_on.get((b, ch, v), [])
        rows.append(f'<tr{" hidden" if i > shown else ""}><td class="lg-quiet" data-sort="{i}">{i}</td>'
                    f'<td data-sort="{canon.index(b) * 1000000 + ch * 1000 + v}"><a href="{verse_url(b, ch, v)}"><b>{e(verse_ref(lib, b, ch, v))}</b></a></td>'
                    f'<td class="lg-num" data-sort="{n}"><span class="lg-rank-bar"><span style="width:{n / most * 100:.0f}%"></span></span>{n}</td>'
                    f'<td class="lg-num" data-sort="{len(ws)}">{e(t("most.of", n=len(ws), total=works_on[b]))}</td>'
                    f'<td class="lg-rank-text">{e(snippet(chapter_plain(b, ch).get(v, ""), 26) or t("most.left_out"))}</td></tr>')
    head = "".join((f'<th scope="col"><button type="button" data-sort-col="{i}">{e(x)}</button></th>' if i < 4 else f'<th scope="col">{e(x)}</th>')
                   for i, x in enumerate(t("most.all_columns")))
    per_book = {b: sum(n for (bb, _c, _v), n in counts.items() if bb == b) for b in books}
    peak = max(per_book.values(), default=1)
    bars = "".join(f'<li><a href="/{b.lower()}/most-discussed/"><span class="lg-bar-label">{e(lib.books[b]["en"])}</span>'
                   f'<span class="lg-bar"><span style="width:{per_book[b] / peak * 100:.1f}%"></span></span>'
                   f'<span class="lg-bar-n">{per_book[b]:,}</span></a></li>' for b in books)
    body = f"""
<article class="lg-verse lg-most">
<header class="page-head"><p class="eyebrow"><a href="/read/">{e(t("read.title"))}</a></p>
<h1>{e(t("most.all_heading"))}</h1><p class="dek">{e(t("most.all_lead", n=f"{len(counts):,}", books=len(books)))}</p></header>
<section class="lg-block lg-most-wide" id="verses"><h2>{e(t("most.verses_title", n=len(ranked)))}</h2>
<p class="lg-quiet">{e(t("most.sort_note"))}</p>
<div class="lg-table-wrap" tabindex="0"><table class="lg-words lg-rank lg-sortable"><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>
{f'<p><button type="button" class="button ghost" data-show-rows>{e(t("most.show_all", n=len(ranked)))}</button></p>' if len(ranked) > shown else ""}</section>
<section class="lg-block" id="books"><h2>{e(t("most.books_title"))}</h2><p class="lg-quiet">{e(t("most.books_note"))}</p><ol class="lg-bars">{bars}</ol></section>
<section class="lg-block"><h2>{e(t("most.how_title"))}</h2><p>{e(t("most.how_all"))}</p></section>
</article>"""
    first = ranked[0]
    return page(lib, t("most.all_heading"), body, "/most-discussed/", current="/read/",
                description=t("most.all_description", ref=verse_ref(lib, *first[0]), n=first[1]),
                ld=(breadcrumbs((t("most.all_heading"), "/most-discussed/")),))


# --- Open data (/open-data/ and /downloads/) ---------------------------------
#
# Every excerpt as one file, with its scan corrections applied, so someone
# can build on the library without cloning the repository. The repository
# stays the record: these are written from it at every build.

DOWNLOAD_FIELDS = ("id", "work", "author", "start", "end", "heading", "text", "locus", "source_url")


def download_rows(lib):
    for c in sorted(lib.comments, key=lambda c: (lib.ordered_works().index(c["work"]), order_key(c))):
        yield {**{k: c.get(k) or "" for k in DOWNLOAD_FIELDS}, "author": lib.works[c["work"]]["author"]}


def downloads(lib):
    """{file name: text} for /downloads/: the excerpts as JSON and CSV."""
    rows = list(download_rows(lib))
    works = {w: {k: lib.works[w][k] for k in ("title", "author", "edition", "translation", "published",
                                              "full_text_url", "rights", "status")}
             for w in lib.ordered_works()}
    authors = {a["id"]: {k: a[k] for k in ("name", "dates", "died", "era", "tradition")} for a in lib.ordered_authors()}
    data = {"about": t("open_data.file_about"), "licence": "CC0-1.0", "source": GITHUB_URL,
            "authors": authors, "works": works, "excerpts": rows}
    buf = io.StringIO()
    out = csv.DictWriter(buf, fieldnames=DOWNLOAD_FIELDS, lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
    return {"logia-en.json": json.dumps(data, ensure_ascii=False, indent=0) + "\n", "logia-en.csv": buf.getvalue()}


# The shape of /downloads/logia-en.json as a JSON Schema (2020-12), at
# /downloads/logia-en.schema.json. Its descriptions are the field notes on
# /open-data/; schema_errors() checks the file against it on every build.
REF_PATTERN = r"^[1-3A-Z][A-Z0-9]{2}\.[0-9]+\.[0-9]+$"


def download_schema():
    fields = {}
    for k, note in t("open_data.fields"):
        for key in k.split(", "):
            fields[key] = note
    excerpt = {"type": "object", "additionalProperties": False, "required": list(DOWNLOAD_FIELDS),
               "properties": {k: {"type": "string", "description": fields.get(k, "")} for k in DOWNLOAD_FIELDS}}
    excerpt["properties"]["id"]["pattern"] = r"^[a-z0-9-]+\.[1-3A-Z][A-Z0-9]{2}\.[0-9]+\.[0-9]+(-[0-9]+)?\.[0-9]+$"
    for k in ("start", "end"):
        excerpt["properties"][k]["pattern"] = REF_PATTERN
    text = {"type": "string"}
    author = {"type": "object", "required": ["name", "dates", "died", "era", "tradition"],
              "properties": {"name": text, "dates": text, "died": {"type": "integer"}, "era": {"enum": list(ERAS)}, "tradition": text}}
    work = {"type": "object", "required": ["title", "author", "edition", "translation", "published", "full_text_url", "rights", "status"],
            "properties": {"title": text, "author": text, "edition": text, "translation": {"type": ["string", "null"]},
                           "published": {"type": "integer"}, "full_text_url": {"type": "string", "format": "uri"},
                           "rights": {"type": "object", "required": ["basis"], "properties": {"basis": text, "worldwide": text}},
                           "status": {"enum": ["ai_draft", "reviewed"]}}}
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": SITE_URL + "/downloads/logia-en.schema.json",
            "title": t("open_data.schema_title"), "description": t("open_data.file_about"), "type": "object",
            "required": ["about", "licence", "source", "authors", "works", "excerpts"],
            "properties": {"about": text, "licence": {"const": "CC0-1.0"}, "source": {"type": "string", "format": "uri"},
                           "authors": {"type": "object", "additionalProperties": {"$ref": "#/$defs/author"}},
                           "works": {"type": "object", "additionalProperties": {"$ref": "#/$defs/work"}},
                           "excerpts": {"type": "array", "items": {"$ref": "#/$defs/excerpt"}}},
            "$defs": {"author": author, "work": work, "excerpt": excerpt}}


def schema_errors(schema, data, root=None, at="$"):
    """What in data the schema refuses: the parts of JSON Schema it uses
    (type, required, properties, additionalProperties, items, enum, const,
    pattern, $ref), so the build needs no library to check it."""
    root = root or schema
    if "$ref" in schema:
        return schema_errors(root["$defs"][schema["$ref"].rsplit("/", 1)[1]], data, root, at)
    kinds = {"string": str, "integer": int, "object": dict, "array": list, "null": type(None)}
    want = schema.get("type")
    if want and not any(isinstance(data, kinds[k]) and not (k == "integer" and isinstance(data, bool))
                        for k in ([want] if isinstance(want, str) else want)):
        return [f"{at}: not {want}"]
    out = []
    if "enum" in schema and data not in schema["enum"]:
        out.append(f"{at}: {data!r} not one of {schema['enum']}")
    if "const" in schema and data != schema["const"]:
        out.append(f"{at}: not {schema['const']!r}")
    if "pattern" in schema and not re.search(schema["pattern"], data):
        out.append(f"{at}: {data!r} does not match {schema['pattern']}")
    if isinstance(data, dict):
        out += [f"{at}: no {k}" for k in schema.get("required", ()) if k not in data]
        props = schema.get("properties", {})
        for k, v in data.items():
            if k in props:
                out += schema_errors(props[k], v, root, f"{at}.{k}")
            elif schema.get("additionalProperties") is False:
                out.append(f"{at}: {k} not allowed")
            elif isinstance(schema.get("additionalProperties"), dict):
                out += schema_errors(schema["additionalProperties"], v, root, f"{at}.{k}")
    if isinstance(data, list) and "items" in schema:
        for i, v in enumerate(data):
            out += schema_errors(schema["items"], v, root, f"{at}[{i}]")
    return out


def download_parts(lib):
    """{path under /downloads/: CSV text}: the excerpts one book and one work
    at a time (books/<BOOK>.csv, works/<work>.csv), for a spreadsheet."""
    out = {}
    groups = {}
    for row in download_rows(lib):
        groups.setdefault(("books", row["start"].split(".")[0]), []).append(row)
        groups.setdefault(("works", row["work"]), []).append(row)
    for (kind, key), rows in groups.items():
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=DOWNLOAD_FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        out[f"{kind}/{key}.csv"] = buf.getvalue()
    return out


def size_label(n):
    return f"{n / 1_000_000:.1f} MB" if n >= 1_000_000 else f"{n // 1000} KB"


def open_data_parts(lib, parts):
    """The smaller files: a book or a work at a time, each a link with its size."""
    if not parts:
        return ""

    def links(kind, label):
        return " · ".join(f'<a href="/downloads/{kind}/{key}.csv" download>{e(label(key))}</a> '
                          f'<span class="lg-quiet">{size_label(len(parts[f"{kind}/{key}.csv"].encode("utf-8")))}</span>'
                          for key in (list(lib.books) if kind == "books" else lib.ordered_works()) if f"{kind}/{key}.csv" in parts)
    # The commentaries by commentator, each named by the books it is on
    # (Henry's volumes share a title), with its title as the tooltip.
    canon = list(lib.books)
    books_of = {}
    for c in lib.comments:
        books_of.setdefault(c["work"], set()).add(c["start"].split(".")[0])
    by_author = ""
    for a in lib.ordered_authors():
        mine = [w for w in lib.ordered_works() if lib.works[w]["author"] == a["id"] and f"works/{w}.csv" in parts]
        if not mine:
            continue
        cells = " · ".join(f'<a href="/downloads/works/{w}.csv" download title="{e(lib.works[w]["title"])}">'
                           f'{e(", ".join(lib.books[b]["en"] for b in sorted(books_of.get(w, ()), key=canon.index)))}</a> '
                           f'<span class="lg-quiet">{size_label(len(parts[f"works/{w}.csv"].encode("utf-8")))}</span>' for w in mine)
        by_author += f'<li><b>{e(a["name"])}</b> {cells}</li>'
    return (f'<h3>{e(t("open_data.parts_title"))}</h3><p class="lg-quiet">{e(t("open_data.parts_note"))}</p>'
            f'<p class="lg-data-parts"><b>{e(t("open_data.by_book"))}</b> {links("books", lambda k: lib.books[k]["en"])}</p>'
            f'<p class="lg-data-parts"><b>{e(t("open_data.by_work"))}</b></p><ul class="lg-data-works">{by_author}</ul>')


def open_data_sample(lib):
    """One excerpt as the JSON file holds it, its text cut short, so the shape
    of a record can be seen before downloading."""
    c = next((c for c in lib.comments if c["start"] == c["end"] == SAVED_EXAMPLE and c["work"] == "calvin"), lib.comments[0])
    row = {**{k: c.get(k) or "" for k in DOWNLOAD_FIELDS}, "author": lib.works[c["work"]]["author"]}
    row["text"] = snippet(row["text"], 24)
    return (f'<h3>{e(t("open_data.sample_title"))}</h3><p class="lg-quiet">{e(t("open_data.sample_note"))}</p>'
            f'<pre class="lg-data-sample"><code>{e(json.dumps(row, ensure_ascii=False, indent=2))}</code></pre>')


OPEN_DATA_PY = """import json, urllib.request

url = "https://logia.faith/downloads/logia-en.json"
data = json.load(urllib.request.urlopen(url))
for x in data["excerpts"]:
    if x["start"] == "JHN.3.16":
        work = data["works"][x["work"]]
        print(work["title"], "|", x["text"][:80])
"""


def open_data_code():
    """The schema of the download, and a few lines of Python to read it."""
    return (f'<section class="lg-block" id="code"><h2>{e(t("open_data.code_title"))}</h2><p>{e(t("open_data.code_note"))}</p>'
            f'<ul class="lg-people lg-wide"><li><a href="/downloads/logia-en.schema.json"><b>logia-en.schema.json</b> '
            f'<span>{e(t("open_data.schema_link"))}</span></a></li></ul>'
            + "".join(f'<h3>{e(label)}</h3><p class="lg-quiet">{e(note)}</p><div class="lg-code"><pre class="lg-data-sample"><code>{e(code)}</code></pre>'
                      f'<button type="button" class="button ghost lg-copy" data-copy="{e(code)}" data-done="{e(t("open_data.code_copied"))}">{e(t("open_data.code_copy"))}</button></div>'
                      for label, note, code in ((t("open_data.code_py"), t("open_data.code_py_note"), OPEN_DATA_PY),))
            + "</section>")


def open_data_page(lib, files, parts=None):
    n = len(lib.comments)
    cov = lib.coverage()
    books = [lib.books[c]["en"] for c in lib.books if any(b == c for b, _c in cov)]
    dl = "".join(
        f'<li><a href="/downloads/{name}" download><b>{e(name)}</b> '
        f'<span>{e(t("open_data.file_" + name.rsplit(".", 1)[1]))} · {size_label(len(text.encode("utf-8")))}</span></a></li>'
        for name, text in files.items())
    fields = "".join(f"<tr><td><code>{e(k)}</code></td><td>{e(v)}</td></tr>" for k, v in t("open_data.fields"))
    repo = "".join(f'<tr><td><a href="{GITHUB_URL}/tree/main/{e(path)}" rel="noopener"><code>{e(path)}</code></a></td><td>{e(what)}</td></tr>'
                   for path, what in t("open_data.repo"))
    licences = "".join(f"<li>{e(x)}</li>" for x in t("open_data.licences"))
    ld = {"@context": "https://schema.org", "@type": "Dataset", "name": t("open_data.ld_name"),
          "description": t("open_data.ld_description", n=n, works=len(lib.works), books=name_list(books)),
          "url": SITE_URL + "/open-data/", "license": "https://creativecommons.org/publicdomain/zero/1.0/",
          "isAccessibleForFree": True, "inLanguage": LANG, "sameAs": GITHUB_URL,
          "creator": {"@type": "Organization", "name": "Logia", "url": SITE_URL},
          "keywords": t("open_data.ld_keywords") + books,
          "distribution": [{"@type": "DataDownload", "encodingFormat": "application/json" if name.endswith(".json") else "text/csv",
                            "contentUrl": f"{SITE_URL}/downloads/{name}"} for name in files]}
    body = f"""
<header class="page-head"><p class="eyebrow">{e(t("about.title"))}</p>
<h1>{e(t("open_data.heading"))}</h1><p class="dek">{e(t("open_data.dek", n=f"{n:,}", works=len(lib.works), authors=len(lib.authors)))}</p></header>
<section class="lg-block"><h2>{e(t("open_data.download"))}</h2><p class="lg-quiet">{e(t("open_data.download_note"))}</p>
<ul class="lg-people lg-wide">{dl}</ul>{open_data_parts(lib, parts or {})}{open_data_sample(lib)}</section>
{open_data_code()}
<section class="lg-block" id="releases"><h2>{e(t("open_data.releases_title"))}</h2><p>{e(t("open_data.releases_note"))}</p>
<ul class="lg-people lg-wide"><li><a href="{GITHUB_URL}/releases" rel="noopener"><b>{e(t("footer.releases"))}</b> <span>{e(t("open_data.releases_link"))}</span></a></li>
<li><a href="{GITHUB_URL}/blob/main/docs/data.md" rel="noopener"><b>docs/data.md</b> <span>{e(t("open_data.releases_docs"))}</span></a></li></ul></section>
<section class="lg-block"><h2>{e(t("open_data.fields_title"))}</h2><div class="lg-table-wrap" tabindex="0"><table class="lg-words lg-fields"><tbody>{fields}</tbody></table></div></section>
<section class="lg-block"><h2>{e(t("open_data.repo_title"))}</h2><p class="lg-quiet">{e(t("open_data.repo_note"))}</p>
<div class="lg-table-wrap" tabindex="0"><table class="lg-words lg-fields"><tbody>{repo}</tbody></table></div></section>
<section class="lg-block"><h2>{e(t("open_data.licences_title"))}</h2><ul class="lg-licences">{licences}</ul>
<p class="lg-quiet">{e(t("open_data.rights_note"))}</p></section>"""
    return page(lib, t("open_data.heading"), body, "/open-data/", current="/about/",
                description=t("open_data.description", n=f"{n:,}", books=name_list(books)), ld=(ld,))


# --- How Logia uses AI (/ai/) and the two AI marks ----------------------------
#
# Anything Logia drafts with AI (biographies, guides, notes on passages the
# churches read differently) carries one of two marks, as Sefaria marks its
# own: a filled star for a draft no one has reviewed, an outlined star with
# the reviewer's name once a person has. The marks link to /ai/, which says
# what is drafted and what AI never does. Text copied from an edition has no
# mark.

AI_DRAFT, AI_REVIEWED = "✦", "✧"


def ai_mark(status, reviewer=""):
    """The mark for a record's status: a draft, or reviewed by a named person.
    A record marked reviewed with no reviewer's name gets no mark."""
    if status == "ai_draft":
        star, label, title, kind = AI_DRAFT, t("ai.mark_draft"), t("ai.mark_draft_title"), "draft"
    elif status == "reviewed" and reviewer:
        star, label, kind = AI_REVIEWED, t("ai.mark_reviewed", name=reviewer), "reviewed"
        title = t("ai.mark_reviewed_title", name=reviewer)
    else:
        return ""
    return (f'<a class="lg-ai lg-ai-{kind}" href="/ai/" title="{e(title)}">'
            f'<span class="lg-ai-star" aria-hidden="true">{star}</span>{e(label)}</a>')


@functools.cache
def citation_counts():
    """(citations found in the excerpts, how many a person has reviewed)."""
    n = reviewed = 0
    for path in glob.glob(os.path.join(ROOT, "library", "citations", "*", "*.json")):
        for x in load(path)["citations"]:
            n += 1
            reviewed += x.get("status") == "reviewed"
    return n, reviewed


def ai_page(lib):
    marks = "".join(
        f'<li>{ai_mark("ai_draft" if kind == "draft" else "reviewed", "" if kind == "draft" else t("ai.example_reviewer"))}'
        f'<p>{e(text)}</p></li>' for kind, text in t("ai.marks"))
    never = "".join(f"<li>{e(x)}</li>" for x in t("ai.never"))
    gs = guides()
    notes = [pg for pg, _on, _p in differ_pages(lib)]
    n_cites, cites_ok = citation_counts()
    rows = (("bios", len(lib.authors), sum(a.get("bio_status") == "reviewed" for a in lib.authors.values())),
            ("guides", len(gs), sum(g.get("status") == "reviewed" for g in gs)),
            ("differ", len(notes), sum(pg.get("status") == "reviewed" for pg in notes)),
            ("works", len(lib.works), sum(w.get("status") == "reviewed" for w in lib.works.values())),
            ("bible", t("ai.bible_n"), 0),
            ("citations", n_cites, cites_ok))
    cols = "".join(f'<th scope="col">{e(c)}</th>' for c in t("ai.drafted_cols"))
    body_rows = "".join(
        f'<tr><td>{e(t("ai.drafted." + k))}</td><td class="lg-num">{e(f"{n:,}" if isinstance(n, int) else n)}</td>'
        f'<td class="lg-num">{ok:,}</td></tr>' for k, n, ok in rows)
    how = "".join(f"<p>{e(x)}</p>" for x in t("ai.how"))
    body = f"""
<header class="page-head"><p class="eyebrow">{e(t("about.title"))}</p>
<h1>{e(t("ai.heading"))}</h1><p class="dek">{e(t("ai.dek"))}</p></header>
<div class="prose lg-ai-page">
<section class="lg-block" id="marks"><h2>{e(t("ai.marks_title"))}</h2><ul class="lg-ai-marks">{marks}</ul>
<p class="lg-quiet">{e(t("ai.marks_note"))}</p></section>
<section class="lg-block" id="never"><h2>{e(t("ai.never_title"))}</h2><ul>{never}</ul></section>
<section class="lg-block" id="drafted"><h2>{e(t("ai.drafted_title"))}</h2>
<div class="lg-table-wrap" tabindex="0"><table class="lg-words lg-fields"><thead><tr>{cols}</tr></thead><tbody>{body_rows}</tbody></table></div>
<p class="lg-quiet">{e(t("ai.drafted_note"))}</p></section>
<section class="lg-block" id="how"><h2>{e(t("ai.how_title"))}</h2>{how}
<p>{e(t("ai.help"))} <a href="{GITHUB_URL}/issues/new" rel="noopener">{e(t("ai.help_link"))}</a></p></section>
</div>"""
    return page(lib, t("ai.title"), body, "/ai/", current="/about/", description=t("ai.description"),
                ld=(breadcrumbs((t("about.title"), "/about/"), (t("ai.title"), "/ai/")),))


# --- New on Logia (/new/, /new.xml) and the library in numbers ----------------
#
# Each work's day comes from the commit that first added its record
# (works_added), so the list writes itself as works are added. Without the
# history (a shallow clone) the list is left out and the numbers stay.

NEW_FEED = 30
EXPLORE_FATHERS = 16


def library_numbers(lib):
    """(figure, label) pairs, all counted from the library at build time."""
    books = {ref_parts(c["start"])[0] for c in lib.comments}
    n_cites, _ok = citation_counts()
    return ((f"{len(lib.works):,}", t("new.n.works")), (f"{len(lib.authors):,}", t("new.n.authors")),
            (f"{len(lib.comments):,}", t("new.n.excerpts")),
            (f"{sum(len(c['text'].split()) for c in lib.comments):,}", t("new.n.words")),
            (f"{len(books):,}", t("new.n.books")), (f"{len(lib.voices_on):,}", t("new.n.verses")),
            (f"{sum(len(x) for x in lib.texts.values()):,}", t("new.n.texts")), (f"{n_cites:,}", t("new.n.citations")),
            (f"{sum(len(v) for v in lib.fixes.values()):,}", t("new.n.fixes")))


def new_works(lib):
    """[(day, work)], newest first."""
    added = works_added()
    return sorted(((added[w], w) for w in lib.works if w in added), reverse=True)


def work_books(lib, wid):
    seen = {ref_parts(c["start"])[0] for c in lib.comments if c["work"] == wid}
    return [lib.books[b]["en"] for b in lib.books if b in seen]


def new_wanted():
    """What the library still lacks for the Sunday readings (docs/coverage.json,
    scripts/coverage.py): the books most read that Logia has none of."""
    path = os.path.join(ROOT, "docs", "coverage.json")
    if not os.path.exists(path):
        return ""
    lec = load(path)["lectionary"]
    rows = "".join(f'<li><b>{e(x["book"])}</b> <span class="lg-quiet">{e(t("new.wanted_row", n=x["readings"]))}</span></li>'
                   for x in lec["books_to_add"][:8])
    return (f'<section class="lg-block" id="wanted"><h2>{e(t("new.wanted"))}</h2>'
            f'<p>{e(t("new.wanted_dek", share=round(lec["share"] * 100), n=format(lec["readings"], ",")))}</p>'
            f'<ol class="lg-wanted">{rows}</ol><p class="lg-quiet">{e(t("new.wanted_note", gospels=len(lec["thin_gospels"])))}</p></section>')


def new_page(lib):
    days = {}
    for day, w in new_works(lib):
        days.setdefault(day, []).append(w)
    count = Counter(c["work"] for c in lib.comments)

    def row(w):
        x, a = lib.works[w], lib.author_of(w)
        return (f'<li><a href="/works/{w}/"><b>{e(a["name"])}</b> <span>{e(t("about.recent_row", title=x["title"], year=x["published"]))}</span></a>'
                f'<span class="lg-quiet">{e(t("new.row_note", books=name_list(work_books(lib, w)), n=f"{count[w]:,}"))}</span></li>')

    groups = "".join(f'<section class="lg-new-day"><h3>{e(day_label(day))}</h3><ul class="lg-ab-recent">{"".join(row(w) for w in ws)}</ul></section>'
                     for day, ws in days.items())
    numbers = "".join(f"<li><b>{n}</b><span>{e(label)}</span></li>" for n, label in library_numbers(lib))
    feed = (f'<p class="lg-quiet"><a href="/new.xml">{e(t("new.feed"))}</a> · {e(t("new.feed_note"))} · <a href="/feeds/">{e(t("feeds.heading"))}</a></p>' if days else "")
    body = f"""
<header class="page-head"><p class="eyebrow">{e(t("about.title"))}</p>
<h1>{e(t("new.heading"))}</h1><p class="dek">{e(t("new.dek"))}</p></header>
<section class="lg-block" id="numbers"><h2>{e(t("new.numbers"))}</h2><ul class="lg-ab-stats lg-new-stats">{numbers}</ul>
<p class="lg-quiet">{e(t("new.numbers_note"))}</p></section>
<section class="lg-block" id="added"><h2>{e(t("new.added"))}</h2>{feed}{groups or f'<p class="lg-quiet">{e(t("new.no_history"))}</p>'}</section>{new_wanted()}"""
    return page(lib, t("new.title"), body, "/new/", current="/about/", description=t("new.description"),
                ld=(breadcrumbs((t("about.title"), "/about/"), (t("new.title"), "/new/")),))


def new_feed(lib):
    """/new.xml: an Atom feed of the works as they are added."""
    items = new_works(lib)[:NEW_FEED]
    updated = items[0][0] if items else datetime.date.today().isoformat()
    count = Counter(c["work"] for c in lib.comments)
    entries = "".join(
        f"""<entry><title>{e(lib.author_of(w)["name"])}: {e(t("about.recent_row", title=lib.works[w]["title"], year=lib.works[w]["published"]))}</title>
<link href="{SITE_URL}/works/{w}/"/><id>{SITE_URL}/works/{w}/</id><updated>{day}T00:00:00Z</updated>
<summary>{e(t("new.row_note", books=name_list(work_books(lib, w)), n=f"{count[w]:,}"))}</summary></entry>
""" for day, w in items)
    return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="{LANG}">
<title>{e(t("new.feed_title"))}</title><subtitle>{e(t("new.dek"))}</subtitle>
<link href="{SITE_URL}/new.xml" rel="self"/><link href="{SITE_URL}/new/"/><id>{SITE_URL}/new/</id>
<updated>{updated}T00:00:00Z</updated><author><name>Logia</name></author>
{entries}</feed>
"""


# --- Explore the library (/explore/): three pictures drawn from the data -----
#
# Who the Catena quotes (from the Fathers' names that open each quotation),
# which chapters of Scripture the commentators cite (library/citations/), and
# how much each century wrote. All counted at build time; nothing is typed.

def catena_quoted(lib):
    """[(who, count)] across the Catenas, most quoted first."""
    n = Counter()
    for c in lib.comments:
        for x in catena_speakers(c["work"], c["text"]):
            n[x["who"]] += 1
    return n.most_common()


@functools.cache
def cited_chapters():
    """Counter of (book, chapter) for every Scripture reference found in an excerpt."""
    n = Counter()
    for path in glob.glob(os.path.join(ROOT, "library", "citations", "*", "*.json")):
        for x in load(path)["citations"]:
            if x.get("status") != "rejected":
                n[ref_parts(x["start"])[:2]] += 1
    return n


def explore_bars(rows, peak):
    """[(label html, n, note)] as rows of bars, scaled to peak."""
    return "".join(f'<li><span class="lg-bar-label">{label}</span><span class="lg-bar"><span style="width:{max(n / peak * 100, .8):.1f}%"></span></span>'
                   f'<span class="lg-bar-n">{e(note)}</span></li>' for label, n, note in rows)


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def explore_page(lib):
    quoted = catena_quoted(lib)
    fathers = ""
    if quoted:
        link = (f'<a href="/works/catena/fathers/">{e(t("explore.catena_on", book=name_list(work_books(lib, "catena"))))}</a>'
                if "catena" in lib.works else "")
        rows = [(e(CATALOG["catena"]["names"].get(who, who)), n, f"{n:,}") for who, n in quoted[:EXPLORE_FATHERS]]
        fathers = (f'<section class="lg-block" id="catena"><h2>{e(t("explore.catena"))}</h2><p class="lg-quiet">{e(t("explore.catena_note"))}</p>'
                   f'<ol class="lg-xbars">{explore_bars(rows, quoted[0][1])}</ol><p class="lg-quiet">{link}</p></section>')
    cited = cited_chapters()
    peak = max(cited.values(), default=1)
    groups = []
    order = list(lib.books)
    for testament, codes in (("old", order[:39]), ("new", order[39:])):
        rows = []
        for b in codes:
            cells = []
            for ch in range(1, lib.books[b]["chapters"] + 1):
                n = cited.get((b, ch), 0)
                level = 0 if not n else min(4, 1 + int(4 * math.log(n) / math.log(peak + 1)))
                tip = e(t("explore.cell", ref=f'{cname(lib, b)} {ch}', n=n))
                cells.append(f'<a class="lg-hm lg-hm-{level}" href="{chapter_url(b, ch)}" title="{tip}" aria-label="{tip}"></a>' if n
                             else '<span class="lg-hm lg-hm-0"></span>')
            total = sum(cited.get((b, ch), 0) for ch in range(1, lib.books[b]["chapters"] + 1))
            rows.append(f'<li><a class="lg-hm-book" href="/{b.lower()}/">{e(lib.books[b]["en"])}</a>'
                        f'<span class="lg-hm-row">{"".join(cells)}</span><span class="lg-bar-n">{total:,}</span></li>')
        groups.append(f'<h3>{e(t("testaments." + testament))}</h3><ol class="lg-hm-rows">{"".join(rows)}</ol>')
    top = sorted(cited.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    top_line = ", ".join(f'<a href="{chapter_url(b, ch)}">{e(cname(lib, b))} {ch}</a> ({n:,})' for (b, ch), n in top
                         if b in lib.books)
    words = Counter()
    for c in lib.comments:
        words[(lib.author_of(c["work"])["died"] - 1) // 100 + 1] += len(c["text"].split())
    cent = [(e(t("explore.century", n=ordinal(k))), n, t("explore.words", n=f"{n:,}")) for k, n in sorted(words.items())]
    body = f"""
<header class="page-head"><p class="eyebrow">{e(t("nav.explore"))}</p>
<h1>{e(t("explore.heading"))}</h1><p class="dek">{e(t("explore.dek"))}</p></header>
{fathers}
<section class="lg-block" id="cited"><h2>{e(t("explore.cited"))}</h2><p class="lg-quiet">{e(t("explore.cited_note", n=f"{sum(cited.values()):,}"))}</p>
<p>{t("explore.cited_top", list=top_line)}</p>
<p><a class="lg-more" href="/explore/most-cited/">{e(t("nav.most_cited"))} {icon("arrow", 15)}</a> <a class="lg-more" href="/loved/">{e(t("loved.heading"))} {icon("arrow", 15)}</a> <a class="lg-more" href="/random/">{e(t("nav.random"))} {icon("arrow", 15)}</a></p>
<div class="lg-hm-wrap">{"".join(groups)}</div></section>
<section class="lg-block" id="centuries"><h2>{e(t("explore.centuries"))}</h2><p class="lg-quiet">{e(t("explore.centuries_note"))}</p>
<ol class="lg-xbars">{explore_bars(cent, max(words.values(), default=1))}</ol>
<p><a class="lg-more" href="/commentators/">{e(t("explore.timeline"))} {icon("arrow", 15)}</a></p></section>"""
    return page(lib, t("explore.title"), body, "/explore/", current="/explore/", description=t("explore.description"),
                ld=(breadcrumbs((t("explore.title"), "/explore/")),))


# --- The topics a verse belongs to (from library/topics.json) ---------------

def topics_on_verse(lib):
    """{(book, chapter, verse): [topic id]} for every verse in a topic's passages."""
    if not hasattr(lib, "_topics_on"):
        out = {}
        for tp in topics(lib):
            for item in tp["items"]:
                book, (sc, sv), (ec, ev) = topic_span(item)
                for ch in range(sc, ec + 1):
                    for v in chapter_verses(book, ch):
                        if (sc, sv) <= (ch, v) <= (ec, ev):
                            here = out.setdefault((book, ch, v), [])
                            if tp["id"] not in here:
                                here.append(tp["id"])
        lib._topics_on = out
    return lib._topics_on


def verse_topics(lib, book, chapter, verse):
    here = topics_on_verse(lib).get((book, chapter, verse), [])
    if not here:
        return ""
    links = " · ".join(f'<a href="/topics/{x}/">{e(t("topics." + x + ".heading"))}</a>' for x in here)
    return f'<p class="lg-topics-line"><span class="label">{e(t("topic.on_verse"))}</span> {links}</p>'


@functools.lru_cache(maxsize=1)
def occasions_on_verse(lib):
    """{(book, chapter, verse): [occasion ids]} for the readings of the church year."""
    out = {}
    for oid, book, start, end, _voices in occasions(lib):
        for ch in range(start[0], end[0] + 1):
            last = end[1] if ch == end[0] else max(chapter_plain(book, ch), default=0)
            for v in range(start[1] if ch == start[0] else 1, last + 1):
                out.setdefault((book, ch, v), []).append(oid)
    return out


def reading_verses(text):
    """Every verse a lectionary reading covers: [(book, chapter, verse)]."""
    out = []
    for book, start, end in parse_reading_parts(text):
        for ch in range(start[0], end[0] + 1):
            for v in chapter_verses(book, ch):
                if start <= (ch, v) <= end:
                    out.append((book, ch, v))
    return out


def day_readings(d):
    """A lectionary day's readings, each once, in the order the day lists them."""
    r = d["readings"]
    return list(dict.fromkeys(r["first_and_psalm"] + r["epistle"] + r["gospel"]))


def lectionary_days():
    """The lectionary's days, one to a date: where two share one (Palm
    Sunday's two liturgies, Christmas's three propers), the last, which is
    the one whose page /readings/<date>/ is."""
    data = sundays()
    return list({d["date"]: d for d in (data["days"] if data else [])}.values())


@functools.lru_cache(maxsize=1)
def sundays_on_verse():
    """{(book, chapter, verse): [lectionary day]} for every verse read on a
    Sunday or holy day of the Revised Common Lectionary."""
    out = {}
    for d in lectionary_days():
        for x in day_readings(d):
            for key in reading_verses(x):
                here = out.setdefault(key, [])
                if d not in here:
                    here.append(d)
    return out


# How many of the days a verse is read on its page names.
SUNDAYS_SHOWN = 4


def sundays_line(keys, today=None):
    """'Read on these days': the lectionary days whose readings hold any of
    the verses (keys), the coming ones first, each with its year, linking
    to its page."""
    on = sundays_on_verse()
    days = list({d["date"]: d for k in keys for d in on.get(k, [])}.values())
    if not days:
        return ""
    today = today or datetime.date.today().isoformat()
    days = (sorted((d for d in days if d["date"] >= today), key=lambda d: d["date"])
            + sorted((d for d in days if d["date"] < today), key=lambda d: d["date"], reverse=True))
    links = " · ".join(f'<a href="{reading_url(d["date"])}">{e(t("sundays.on_day", name=sunday_name(d), y=lectionary_year(datetime.date.fromisoformat(d["date"]))))}</a>'
                       for d in days[:SUNDAYS_SHOWN])
    more = f' <span class="lg-quiet">{e(t("sundays.on_more", n=len(days) - SUNDAYS_SHOWN))}</span>' if len(days) > SUNDAYS_SHOWN else ""
    return f'<p class="lg-topics-line lg-sundays-line"><span class="label">{e(t("sundays.on_verse"))}</span> {links}{more}</p>'


def topics_in_readings(lib, d, n=6):
    """The topics whose passages hold the most verses of a day's readings."""
    count = Counter()
    on = topics_on_verse(lib)
    for x in day_readings(d):
        for key in reading_verses(x):
            count.update(on.get(key, []))
    return [tid for tid, _n in sorted(count.items(), key=lambda p: (-p[1], p[0]))[:n]]


def verse_hubs(lib, book, chapter, verse, authors):
    """Links from a verse page up to the hubs it belongs to: its book in each
    era that speaks on it, and the feasts whose readings include it."""
    eras = [era for era in ERAS if any(a["era"] == era for a in authors)]
    links = [f'<a href="{book_era_url(book, era)}">{e(era_on_book(lib, era, book))}</a>' for era in eras]
    links += [f'<a href="{t(f"occasions.{o}.path")}">{e(t(f"occasions.{o}.name"))}</a>'
              for o in occasions_on_verse(lib).get((book, chapter, verse), [])]
    if not links:
        return ""
    return f'<p class="lg-topics-line lg-hubs-line"><span class="label">{e(t("verse.hubs"))}</span> {" · ".join(links)}</p>'


# --- The linker (/linker.js, /linker/<BOOK>.<chapter>.json, /linker/) ---------
#
# A script other sites add, which links the Bible references in their pages
# to Logia, with a card of the verse and who comments on it (web/linker.js).
# Its data is one small file per chapter, numbered as English Bibles number
# it, since that is how other sites cite: Psalm 51:1 is the Open Word Bible's
# PSA.51.3. CORS headers for these addresses are in render.yaml.

def linker_names():
    """({name: book}, {name: [first, second, third book]}) for the script."""
    single, numbered = {}, {}
    for code, names in scripture.NAMES.items():
        for n in names.split():
            single[n] = code
    for b, x in scripture._BOOKS.items():
        if not re.match(r"[1-3]", b):
            single.setdefault(x["en"], b)
    single.update({"Psalm": "PSA", "Song of Songs": "SNG", "Song of Solomon": "SNG", "Revelation": "REV"})
    for names, codes in scripture.NUMBERED.items():
        for n in names.split():
            numbered[n] = list(codes)
    return single, numbered


def linker_js():
    single, numbered = linker_names()
    config = {"site": SITE_URL, "books": single, "numbered": numbered, "ui": CATALOG["linker"]["ui"]}
    text = published("linker.js")
    return re.sub(r"/\*LOGIA\*/.*?/\*END\*/", lambda _m: json.dumps(config, ensure_ascii=False), text, count=1, flags=re.S)


def linker_chapters(lib):
    """{"PSA.51": {...}}: each chapter as English Bibles number it, with each
    verse's text, the commentators on it and where to read them."""
    english = load(os.path.join(ROOT, "bible", "owb", "versification.json"))["english"]
    out = {}
    for book, x in lib.books.items():
        for ch in range(1, x["chapters"] + 1):
            text = chapter_plain(book, ch)
            on = {}
            for c in lib.comments_in(book, ch):
                _b, sc, sv = ref_parts(c["start"])
                _b, ec, ev = ref_parts(c["end"])
                for v in text:
                    if (sc, sv) <= (ch, v) <= (ec, ev):
                        on.setdefault(v, []).append(c["work"])
            for v, words in text.items():
                ids = english.get(f"{book}.{ch}.{v}", [f"{book}.{ch}.{v}"])
                works = list(dict.fromkeys(on.get(v, [])))
                voices = list(dict.fromkeys(short_name(lib.author_of(w)) for w in lib.ordered_works(works)))
                href = verse_url(book, ch, v) if (book, ch, v) in lib.voices_on else chapter_url(book, ch) + f"#v{v}"
                for en in ids:
                    _b, ech, ev = ref_parts(en)
                    chapter_ = out.setdefault(f"{book}.{ech}", {"book": book, "name": x["en"], "chapter": ech, "verses": {}})
                    verse = chapter_["verses"].setdefault(str(ev), {"text": "", "voices": [], "n": 0, "href": href})
                    verse["text"] = (verse["text"] + " " + words).strip()
                    verse["voices"] += [n for n in voices if n not in verse["voices"]]
                    verse["n"] += len(works)
    return out


def linker_page(lib):
    snippet_html = f'&lt;script src="{SITE_URL}/linker.js" defer&gt;&lt;/script&gt;'
    steps = "".join(f"<li>{e(x)}</li>" for x in t("linker.steps"))
    body = f"""
<header class="page-head logia-skip"><p class="eyebrow">{e(t("about.title"))}</p>
<h1>{e(t("linker.heading"))}</h1><p class="dek">{e(t("linker.dek"))}</p></header>
<div class="prose">
<section class="lg-block logia-skip"><h2>{e(t("linker.install"))}</h2><p>{e(t("linker.install_note"))}</p>
<pre class="lg-code"><code>{snippet_html}</code></pre><ol>{steps}</ol></section>
<section class="lg-block lg-linker-demo"><h2>{e(t("linker.try"))}</h2><p class="lg-quiet">{e(t("linker.try_note"))}</p>
<blockquote><p>{e(t("linker.demo"))}</p></blockquote></section>
<section class="lg-block logia-skip"><h2>{e(t("linker.details"))}</h2>{"".join(f"<p>{e(x)}</p>" for x in t("linker.details_text"))}</section>
</div>
<script src="/linker.js" defer></script>"""
    return page(lib, t("linker.heading"), body, "/linker/", current="/about/", description=t("linker.description"),
                ld=(breadcrumbs((t("about.title"), "/about/"), (t("linker.heading"), "/linker/")),))


# --- Study sheets (/sheets/) ------------------------------------------------
#
# A reader's own handout of excerpts and notes, made in the browser by
# web/sheets.js and shared by a link that carries the whole sheet. The
# sheet's notes are the reader's, and are always shown apart from the
# commentary. Nothing is stored on a server.

def sheets_page(lib):
    ui = json.dumps(CATALOG["sheets"]["ui"], ensure_ascii=False).replace("</", "<\\/")
    how = "".join(f"<li>{e(x)}</li>" for x in t("sheets.how"))
    body = f"""
<header class="page-head lg-sheet-head"><p class="eyebrow">{e(t("nav.read"))}</p>
<h1>{e(t("sheets.heading"))}</h1><p class="dek">{e(t("sheets.dek"))}</p></header>
<section class="lg-block lg-sheet" id="sheet-app"><noscript><p>{e(t("sheets.noscript"))}</p></noscript></section>
<section class="lg-block lg-sheet-how"><ol>{how}</ol><p class="lg-quiet">{e(t("sheets.kept_note"))}</p></section>
<script type="application/json" id="sheets-text">{ui}</script>"""
    return page(lib, t("sheets.title"), body, "/sheets/", current="/read/", description=t("sheets.description"),
                scripts=("sheets.js",))


# --- Sunday readings (/readings/#sundays) -------------------------------------
#
# The Revised Common Lectionary's Sundays and holy days, from
def sunday_name(d):
    """A lectionary day's name as printed: "Nativity of the Lord – Proper I",
    with its note in one pair of brackets ("Holy Name of Jesus (Mary, Mother
    of God)"), even where the imported note already carries its own."""
    name = d["name"].replace(" - ", " – ")
    note = (d.get("note") or "").strip()
    if note.startswith("(") and note.endswith(")"):
        note = note[1:-1].strip()
    return name + (f" ({note})" if note else "")


# library/lectionary/rcl.json (scripts/import_rcl.py), each reading linked to
# the commentary on it, as a section of /readings/ above the great days from
# John (library/occasions.json). The table numbers the readings as English
# Bibles do; the Old Testament is mapped to the Open Word Bible's numbering.

READINGS_AHEAD = 10
READING_REF = re.compile(r"^(.+?)\s+(\d+)(?::\s?(\d+)[a-c]?(?:\s?[-–]\s?(?:(\d+):)?(\d+)[a-c]?)?)?")


@functools.cache
def reading_books():
    single, numbered = linker_names()
    names = dict(single)
    for base, codes in numbered.items():
        for i, c in enumerate(codes, 1):
            names[f"{i} {base}"] = c
    names.update({"Song of Solomon": "SNG", "Psalm": "PSA", "Psalms": "PSA"})
    return names


def parse_reading_parts(text):
    """Every passage of a reading, in order, as parse_reading gives one:
    'Psalm 80:1-7, 17-19' -> verses 1-7 and 17-19; 'Ecclesiastes 1:2, 12-14;
    2:18-23' -> three; the optional verses in brackets are included. Each
    part is parsed by parse_reading, so the numbering rules stay in one
    place."""
    m = re.match(r"^(.+?)\s+(\d+):(.*)$", text)
    if not m:
        got = parse_reading(text)
        return [got] if got else []
    book, chapter, out = m[1], m[2], []
    for token in re.split(r"[,;()]+", m[3]):
        token = token.strip()
        if not token:
            continue
        # "18:10-16" names its chapter; "57-18:5" runs on from the last one.
        spec = token if re.match(r"\d+:", token) else f"{chapter}:{token}"
        got = parse_reading(f"{book} {spec}")
        if not got:
            continue
        ends = re.findall(r"(\d+):", spec)
        chapter = ends[-1] if ends else chapter
        if got not in out:
            out.append(got)
    return out


def parse_reading(text):
    """'Luke 2:1-14, (15-20)' -> (book, (2, 1), (2, 14)) in the Open Word
    Bible's numbering: the first passage of a reading, or None."""
    m = READING_REF.match(text.replace("(", "").replace(")", ""))
    if not m:
        return None
    book = reading_books().get(m[1].strip())
    if not book or book not in scripture.CHAPTERS or book in scripture.DEUTEROCANON:
        return None
    ch = int(m[2])
    if not m[3]:
        if ch > scripture.CHAPTERS[book]:
            return None
        n = max(chapter_verses(book, ch))
        lo, hi = scripture.english_span(f"{book}.{ch}.1", f"{book}.{ch}.1")[0], f"{book}.{ch}.{n}"
    else:
        ech = int(m[4]) if m[4] else ch
        ev = int(m[5]) if m[5] else int(m[3])
        lo, hi = scripture.english_span(f"{book}.{ch}.{m[3]}", f"{book}.{ech}.{ev}")
    _b, sc, sv = ref_parts(lo)
    _b, ec, ev = ref_parts(hi)
    if sc > scripture.CHAPTERS[book] or ec > scripture.CHAPTERS[book]:
        return None
    return book, (sc, sv), (ec, ev)


def reading_link(lib, text):
    """A reading, linked to its passage, and how many excerpts are on it."""
    got = parse_reading(text)
    if not got:
        return e(text), 0
    book, start, end = got
    voices = in_passage(lib, book, start, end) if (book, start[0]) in lib.coverage() else []
    # The count covers every part of the reading; the link goes to the first.
    seen, works = set(), set()
    for part in parse_reading_parts(text):
        if (part[0], part[1][0]) in lib.coverage():
            for wid, cs in in_passage(lib, *part):
                works.add(wid)
                seen.update(c["id"] for c in cs)
    n = len(seen)
    href = (verse_url(book, *start) if start == end and (book, *start) in lib.voices_on
            else section_url(lib, book, start) if voices else lib.verse_link(f"{book}.{start[0]}.{start[1]}"))
    note = f' <span class="lg-quiet">{e(t("sundays.n" if len(works) != 1 else "sundays.n_one", n=f"{n:,}", k=len(works)))}</span>' if n else ""
    return (f'<a href="{e(href)}">{e(text)}</a>{note}' if href else e(text)), n


def reading_parallels(lib, text, n=2):
    """Under a Sunday's Gospel from Matthew, Mark or Luke: the same words in
    another Gospel where more voices comment ("More on the same words:
    Matthew 24:29–51, 8 voices"), from the Harmony's parallels."""
    got = parse_reading(text)
    if not got or got[0] not in ("MAT", "MRK", "LUK"):
        return ""
    book, start, end = got
    here = len(in_passage(lib, book, start, end)) if (book, start[0]) in lib.coverage() else 0
    more = [p for p in parallels_of(lib, book, start, end) if p["voices"] > here][:n]
    if not more:
        return ""
    links = "".join(f'<li><a href="{e(p["href"])}">{e(p["ref"])}</a> <span class="lg-quiet">{e(t("verse.parallel_voices", n=p["voices"]))}</span></li>' for p in more)
    return f'<div class="lg-sunday-par"><p>{e(t("sundays.same_words"))}</p><ul>{links}</ul></div>'


def reading_faces(lib, text, n=5):
    """The voices on a reading, as era-coloured initials, earliest first."""
    got = parse_reading(text)
    if not got or (got[0], got[1][0]) not in lib.coverage():
        return ""
    authors = list(dict.fromkeys(lib.author_of(w)["id"] for w, _cs in in_passage(lib, *got)))
    people = sorted((lib.authors[x] for x in authors), key=born)[:n]
    return "".join(f'<a class="lg-face lg-era-{ERAS.index(a["era"])}" href="/commentators/{a["id"]}/" title="{e(a["name"])}">{e(name_initials(a))}</a>'
                   for a in people)


def sundays():
    path = os.path.join(ROOT, "library", "lectionary", "rcl.json")
    return load(path) if os.path.exists(path) else None


@functools.lru_cache(maxsize=None)
def reading_paths():
    """{date: the day's page}: /readings/first-sunday-of-advent-year-b/, the
    lectionary's name for the day and its year, an address that comes round
    again every three years (each name and year is one day in the table)."""
    out = {}
    for d in (sundays() or {"days": []})["days"]:
        name = d["name"] + (f' {d["note"]}' if d.get("note") else "")
        year = lectionary_year(datetime.date.fromisoformat(d["date"]))
        slug = re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()).strip("-")
        out[d["date"]] = f"/readings/{slug}-year-{year.lower()}/"
    return out


def reading_url(date):
    """A day's page: its lasting address where the lectionary names it (the
    dated one, /readings/2026-11-29/, redirects there)."""
    return reading_paths().get(date, f"/readings/{date}/")


def moved_page(lib, path, to):
    """A page that has moved: it sends the reader on at once (search engines
    read an immediate refresh as a permanent redirect) and names the new
    address as canonical."""
    body = (f'<section class="auth"><div class="auth-card auth-message"><h1>{e(t("moved.heading"))}</h1>'
            f'<p class="auth-dek"><a href="{e(to)}">{e(t("moved.link"))}</a></p></div></section>')
    html_text = page(lib, t("moved.heading"), body, path, noindex=True, canonical_path=to)
    return html_text.replace("<head>\n", f'<head>\n<meta http-equiv="refresh" content="0; url={e(to)}">\n', 1)


def reading_texts(parts):
    """All the parts of a reading, each as reading_text gives it, folded
    together when long."""
    bits = [reading_text(*p, fold=False) for p in parts]
    bits = [b for b in bits if b]
    if not bits:
        return ""
    quote = '<p class="lg-rt-gap" aria-hidden="true">…</p>'.join(bits)
    n = sum(b.count('class="lg-rt-v"') for b in bits)
    words = sum(len(re.sub(r"<[^>]+>", " ", b).split()) for b in bits)
    if words <= 260:
        return quote
    return f'<details class="lg-reading-fold"><summary>{e(t("sundays.read_text", n=n))}</summary>{quote}</details>'


def reading_text(book, start, end, fold=True):
    """A reading's verses in the Open Word Bible (the imported text, as the
    reader shows it), each with its number; folded when long."""
    verses = []
    for ch in range(start[0], end[0] + 1):
        plain = chapter_plain(book, ch)
        lo = start[1] if ch == start[0] else min(plain or [1])
        hi = end[1] if ch == end[0] else max(plain or [0])
        verses += [(ch, v, plain[v]) for v in sorted(plain) if lo <= v <= hi]
    if not verses:
        return ""
    # Numbered as English Bibles number them, as the reading's own reference
    # is (Psalm 80:1 is the Open Word Bible's PSA.80.2, the title being 80:1).
    english = scripture._load("versification.json")["english"]

    def number(c, v):
        en = english.get(f"{book}.{c}.{v}")
        if en is None:
            return f"{c}:{v}" if start[0] != end[0] else str(v)
        if not en:
            return ""
        _b, ec, ev = scripture.parse(en[0])
        return f"{ec}:{ev}" if start[0] != end[0] or ec != c else str(ev)
    inner = " ".join(f'<span class="lg-rt-v"><sup>{number(c, v)}</sup> {e(text)}</span>' for c, v, text in verses)
    words = sum(len(text.split()) for _c, _v, text in verses)
    quote = f'<blockquote class="lg-vtext lg-reading-text"><p>{inner}</p></blockquote>'
    if words <= 260 or not fold:
        return quote
    return (f'<details class="lg-reading-fold"><summary>{e(t("sundays.read_text", n=len(verses)))}</summary>{quote}</details>')


def sunday_page(lib, d, prev=None, nxt=None, days=()):
    """/readings/<date>/: one Sunday or holy day of the Revised Common
    Lectionary, each of its readings with every commentator's first words on
    it and a link to read them all, on one page for whoever is preparing to
    preach or teach it."""
    r = d["readings"]
    name = d["name"] + (f' ({d["note"]})' if d.get("note") else "")
    # heard keeps the order the voices came in, so that two commentators born
    # the same year (Henry and Tong) are listed the same way every build.
    sections, toc, heard = [], [], {}
    for kind, texts in (("gospel", r["gospel"]), ("others", list(dict.fromkeys(r["epistle"] + r["first_and_psalm"])))):
        for x in texts:
            slug = re.sub(r"[^a-z0-9]+", "-", x.lower()).strip("-")
            # Every part of the reading ("Psalm 80:1-7, 17-19" is two): its
            # voices gathered over all of them, each excerpt once.
            parts = parse_reading_parts(x)
            merged = {}
            for part in parts:
                if (part[0], part[1][0]) in lib.coverage():
                    for wid, cs in in_passage(lib, *part):
                        have = merged.setdefault(wid, [])
                        have += [c for c in cs if c not in have]
            voices = [(wid, cs) for wid, cs in merged.items()]
            heard.update(dict.fromkeys(merged))
            rows = []
            for wid, cs in voices:
                a = lib.author_of(wid)
                c = cs[0]
                more = f' <span class="lg-quiet">{e(t("collection.and_more", n=len(cs) - 1))}</span>' if len(cs) > 1 else ""
                rows.append(f'<li><p class="lg-ex-ref"><a href="{excerpt_href(lib, c)}"><b>{e(short_name(a))}</b></a>'
                            f' <span class="lg-quiet">{e(a["dates"])}</span>{more}</p><div><p>{e(snippet(c["text"], 30))}</p></div></li>')
            link, n = reading_link(lib, x)
            text = reading_texts(parts)
            body = text + (f'<ul class="lg-excerpts">{"".join(rows)}</ul>' if rows
                    else f'<p class="lg-quiet">{e(t("sundays.none_yet"))}</p>')
            sections.append(f'<section class="lg-voice" id="{slug}"><p class="label">{e(t("sundays.gospel_label" if kind == "gospel" else "sundays.reading_label"))}</p>'
                            f'<h2>{link}</h2>{body}</section>')
            toc.append(f'<a href="#{slug}">{e(x)}</a>')
    # The lectionary's year, and the same day in its other years (the same
    # name, other readings).
    year = lectionary_year(datetime.date.fromisoformat(d["date"]))
    same = [x for x in days if x["name"] == d["name"] and x["date"] != d["date"]]
    others_years = (f'<p class="lg-quiet lg-sunday-years">{e(t("sundays.other_years"))} '
                    + " · ".join(f'<a href="{reading_url(x["date"])}">{e(t("sundays.year", y=lectionary_year(datetime.date.fromisoformat(x["date"]))))} '
                                 f'({e(day_label(x["date"]))})</a>' for x in same) + "</p>") if same else ""
    people = sorted({lib.author_of(w)["id"]: lib.author_of(w) for w in heard}.values(), key=born)
    heard_names = [short_name(a) for a in people][:8] + ([t("sundays.and_others", n=len(people) - 8)] if len(people) > 8 else [])
    tids = topics_in_readings(lib, d)
    topics_line = (f'<p class="lg-topics-line lg-sunday-topics"><span class="label">{e(t("sundays.topics"))}</span> '
                   + " · ".join(f'<a href="/topics/{x}/">{e(t("topics." + x + ".heading"))}</a>' for x in tids) + "</p>") if tids else ""
    turns = ((f'<a rel="prev" href="{reading_url(prev["date"])}">&larr; {e(prev["name"])}</a>' if prev else "<span></span>")
             + (f'<a rel="next" href="{reading_url(nxt["date"])}">{e(nxt["name"])} &rarr;</a>' if nxt else ""))
    body = f"""
<article class="lg-verse lg-collection lg-sunday-page lg-cy-{day_colour(d)}" data-notes="{e(t("sundays.notes_label"))}" data-notes-hint="{e(t("sundays.notes_hint"))}" data-day="{e(t("sundays.notes_day", name=name, date=day_label(d["date"])))}">
<header class="page-head"><p class="eyebrow"><a href="/readings/">{e(t("occasions.eyebrow"))}</a> · {e(day_label(d["date"]))} · {e(t("sundays.year", y=year))}</p>
<h1>{e(name)} <span class="lg-h1-sub">{e(t("sundays.year", y=year))}</span></h1><p class="dek">{e(t("sundays.page_dek"))}</p>{others_years}{topics_line}
<p class="lg-print-row"><button type="button" class="lg-linkish" data-print hidden>{e(t("topic.print_handout"))}</button>
<a class="lg-linkish" href="/readings/{d["date"]}/sheet/">{e(t("sundays.sheet_link"))}</a>
<button type="button" class="lg-linkish" data-sunday-image="{e(t("home.share_done"))}" data-names="{e(name_list(heard_names))}" data-heard="{e(t("topic.heard"))}"
 data-when="{e(day_label(d["date"]) + " · " + t("sundays.year", y=year))}">{e(t("home.share_image"))}</button></p>
<nav class="lg-chbar" aria-label="{e(t("verse.contents"))}">{"".join(toc)}</nav></header>
{"".join(sections)}
<nav class="lg-turns">{turns}</nav>
<p class="lg-quiet lg-sunday-rights">{e(t("sundays.rights"))} {t("chapter.owb_hint", link=f'<a href="{OWB_SITE}/" rel="noopener">Open Word Bible</a>')}</p>
</article>"""
    # The title carries the date: each Sunday has a page for each year of
    # the lectionary, and they would otherwise share one title.
    ld = [{"@context": "https://schema.org", "@type": "WebPage", "name": f'{name}, {day_label(d["date"])}',
           "url": SITE_URL + f'{reading_url(d["date"])}', "datePublished": d["date"],
           "about": [{"@type": "CreativeWork", "name": x} for x in r["gospel"] + r["epistle"] + r["first_and_psalm"]]}]
    return page(lib, name, body, f'{reading_url(d["date"])}', current="/read/", ld=ld,
                head_title=t("sundays.head_title", name=name, year=year),
                description=t("sundays.page_description", name=name, date=day_label(d["date"])))


def sheet_quote(lib, cs):
    """An excerpt for a preacher's sheet: a sentence that stands alone, else
    its first words; with the excerpt it comes from."""
    for c in cs:
        q = quote_of(c)
        if q:
            return q, c
    return opening_words(cs[0], 45), cs[0]


def sunday_sheet(lib, d):
    """/readings/<date>/sheet/: a preacher's sheet, one printed page: the
    day's readings, and on the Gospel one voice from each tradition (the
    early church, Catholic, Orthodox, Protestant), on each other reading one
    voice, each a sentence copied as it reads, with who said it and where."""
    name = sunday_name(d)
    year = lectionary_year(datetime.date.fromisoformat(d["date"]))
    r = d["readings"]
    blocks = []
    for kind, texts in (("gospel", r["gospel"]), ("others", list(dict.fromkeys(r["first_and_psalm"] + r["epistle"])))):
        for x in texts:
            merged = {}
            for part in parse_reading_parts(x):
                if (part[0], part[1][0]) in lib.coverage():
                    for wid, cs in in_passage(lib, *part):
                        merged.setdefault(wid, []).extend(c for c in cs if c not in merged.get(wid, []))
            voices = sorted(merged.items(), key=lambda p: born(lib.author_of(p[0])))
            if kind == "gospel":
                picks = []
                for k in KINDS:
                    got = next(((w, cs) for w, cs in voices if tradition_kind(lib.author_of(w)) == k), None)
                    if got:
                        picks.append((k, got))
            else:
                picks = [(tradition_kind(lib.author_of(voices[0][0])), voices[0])] if voices else []
            quotes = []
            for k, (wid, cs) in picks:
                q, c = sheet_quote(lib, cs)
                a = lib.author_of(wid)
                quotes.append(f'<li><blockquote><p>{in_quotes(q)}</p></blockquote><p class="lg-psheet-who"><b>{e(a["name"])}</b> '
                              f'<span class="lg-quiet">{e(a["dates"])} · {e(t("kinds." + k))} · <i>{e(lib.works[wid]["title"])}</i>, '
                              f'{e(t("commentators.on", ref=scripture.label(c["start"], c["end"])))}</span></p></li>')
            label = t("sundays.gospel_label" if kind == "gospel" else "sundays.reading_label")
            body = f'<ul class="lg-psheet-quotes">{"".join(quotes)}</ul>' if quotes else f'<p class="lg-quiet">{e(t("sundays.none_yet"))}</p>'
            blocks.append(f'<section class="lg-psheet-reading"><h2><span class="label">{e(label)}</span> {e(x)}</h2>{body}</section>')
    body = f"""
<article class="lg-psheet">
<header class="page-head"><p class="eyebrow"><a href="{reading_url(d["date"])}">{e(name)}</a> · {e(day_label(d["date"]))} · {e(t("sundays.year", y=year))}</p>
<h1>{e(t("sundays.sheet_heading", name=name))}</h1><p class="dek">{e(t("sundays.sheet_dek"))}</p>
<p class="lg-print-row"><button type="button" class="button" data-print hidden>{e(t("sundays.sheet_print"))}</button>
<a href="{reading_url(d["date"])}">{e(t("sundays.sheet_back"))}</a></p></header>
{"".join(blocks)}
<p class="lg-quiet lg-psheet-foot">logia.faith{reading_url(d["date"])} · {e(t("sundays.rights"))}</p>
</article>"""
    return page(lib, t("sundays.sheet_heading", name=t("sundays.on_day", name=name, y=year)), body, f'/readings/{d["date"]}/sheet/', current="/read/", noindex=True,
                description=t("sundays.sheet_dek"))


def advent_start(year):
    """The First Sunday of Advent: the fourth Sunday before Christmas."""
    xmas = datetime.date(year, 12, 25)
    return xmas - datetime.timedelta(days=(xmas.weekday() + 1) % 7 or 7) - datetime.timedelta(weeks=3)


def lectionary_year(day):
    """The Revised Common Lectionary's year, A, B or C, for a date: the church
    year from Advent, named by the calendar year it ends in (2026: A)."""
    ends = day.year + 1 if day >= advent_start(day.year) else day.year
    return "ABC"[(ends - 1) % 3]


def church_season(day):
    """The season of the Western church year a date falls in: advent,
    christmas, epiphany (the time after it), lent (Ash Wednesday to Holy
    Saturday), easter (Easter Day to Pentecost) or ordinary (the time after
    Pentecost)."""
    xmas = datetime.date(day.year, 12, 25)
    if day >= advent_start(day.year) and day < xmas - datetime.timedelta(days=1):
        return "advent"
    if day >= xmas - datetime.timedelta(days=1) or day < datetime.date(day.year, 1, 6):
        return "christmas"
    easter = easter_day(day.year)
    if day < easter - datetime.timedelta(days=46):
        return "epiphany"
    if day < easter:
        return "lent"
    if day <= easter + datetime.timedelta(days=49):
        return "easter"
    return "ordinary"


# The two Sundays the Western church may mark in rose, halfway through Advent
# (Gaudete) and Lent (Laetare).
ROSE_DAYS = ("Third Sunday of Advent", "Fourth Sunday in Lent")


def day_colour(d):
    """A lectionary day's colour class: its season, rose on the two rose
    Sundays, red at Pentecost."""
    if d["name"] in ROSE_DAYS:
        return "rose"
    if d["name"].startswith("Day of Pentecost"):
        return "pentecost"
    return church_season(datetime.date.fromisoformat(d["date"]))


def sundays_block(lib, today=None):
    data = sundays()
    if not data:
        return ""
    today = today or datetime.date.today().isoformat()
    ahead = [d for d in data["days"] if d["date"] >= today]
    rows = []
    for d in data["days"]:
        r = d["readings"]
        gospel = " · ".join(reading_link(lib, x)[0] for x in r["gospel"]) or "–"
        faces = "".join(reading_faces(lib, x) for x in r["gospel"][:1])
        faces = f'<span class="lg-faces lg-sunday-faces">{faces}</span>' if faces else ""
        faces += reading_parallels(lib, r["gospel"][0]) if r["gospel"] else ""
        others = "".join(f"<li>{reading_link(lib, x)[0]}</li>" for x in dict.fromkeys(r["epistle"] + r["first_and_psalm"]))
        name = sunday_name(d)
        hidden = "" if d in ahead[:READINGS_AHEAD] else " hidden"
        season = church_season(datetime.date.fromisoformat(d["date"]))
        if not rows or rows[-1][0] != season:
            rows.append((season, f'<li class="lg-season-h lg-cy-{season}" data-season-h{hidden}><span>{e(t("sundays.seasons." + season))}</span></li>'))
        rows.append((season, f'<li class="lg-sunday lg-cy-{season}{" lg-cy-rose" if d["name"] in ROSE_DAYS else ""}" data-date="{d["date"]}"{hidden}><p class="lg-sunday-day"><b>{e(day_label(d["date"]))}</b> '
                    f'<a href="{reading_url(d["date"])}">{e(name)}</a> <span class="lg-sunday-year">{e(t("sundays.year", y=lectionary_year(datetime.date.fromisoformat(d["date"]))))}</span></p><p class="lg-sunday-gospel">{e(t("sundays.gospel"))} {gospel}</p>{faces}'
                    f'<p class="lg-sunday-also">{e(t("sundays.others"))}</p><ul class="lg-sunday-others">{others}</ul></li>'))
    # The build's date picks the coming Sundays; the reader's own date moves
    # them on between builds.
    script = ("<script>(function(){var t=new Date(),d=t.getFullYear()+'-'+String(t.getMonth()+1).padStart(2,'0')+'-'+String(t.getDate()).padStart(2,'0'),"
              f"n=0;document.querySelectorAll('.lg-sunday').forEach(function(li){{var on=li.getAttribute('data-date')>=d&&n<{READINGS_AHEAD};"
              "li.hidden=!on;li.classList.toggle('lg-next',on&&n===0);if(on)n++;});"
              # A season's heading shows while any of its days does.
              "var heads=function(){document.querySelectorAll('[data-season-h]').forEach(function(h){var x=h.nextElementSibling,any=false;"
              "while(x&&!x.hasAttribute('data-season-h')){if(!x.hidden)any=true;x=x.nextElementSibling;}h.hidden=!any;});};heads();"
              "var all=document.getElementById('sundays-all');if(all)all.addEventListener('click',function(){"
              "document.querySelectorAll('.lg-sunday').forEach(function(li){li.hidden=false;});heads();all.remove();});})();</script>")
    return (f'<section class="lg-block" id="sundays"><div class="lg-sundays-head"><h2>{e(t("sundays.heading"))}</h2>'
            f'<a class="button ghost" href="/readings.ics" download>{icon("list", 16)} {e(t("occasions.ics_link"))}</a>'
            f' <a class="button ghost" href="/readings/sunday.xml">{e(t("sundays.feed_link"))}</a></div>'
            f'<p class="lg-quiet">{e(t("sundays.dek"))}</p>'
            f'<ol class="lg-sundays">{"".join(r for _s, r in rows)}</ol><p><button type="button" class="button ghost" id="sundays-all">{e(t("sundays.all", n=len(data["days"])))}</button></p>'
            f'<p class="lg-quiet lg-sunday-rights">{e(t("sundays.rights"))}</p>{script}</section>')


def ics_text(text):
    """Text as an iCalendar value: backslash, comma, semicolon and newline escaped."""
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def ics_fold(line):
    """An iCalendar line folded at 75 octets, continuation lines starting with a space."""
    out, raw = [], line.encode("utf-8")
    while len(raw) > (75 if not out else 74):
        cut = 75 if not out else 74
        while cut and (raw[cut] & 0xC0) == 0x80:     # not inside a character
            cut -= 1
        out.append(raw[:cut].decode("utf-8"))
        raw = raw[cut:]
    out.append(raw.decode("utf-8"))
    return "\r\n ".join(out)


def readings_events(lib):
    """(day, uid, summary, url, description) for the great days (for three
    years) and the coming Sundays and holy days of the Revised Common
    Lectionary, oldest first: /readings.ics and /readings.xml."""
    year = datetime.date.today().year
    events = []
    data = {o["id"]: o for o in load(os.path.join(ROOT, "library", "occasions.json"))["occasions"]}
    for oid, book, start, end, _voices in occasions(lib):
        for day in occasion_dates(data[oid], (year, year + 1, year + 2)):
            events.append((day, f"{oid}-{day.isoformat()}", f'{t(f"occasions.{oid}.name")}: {passage_ref(lib, book, start, end)}',
                           SITE_URL + t(f"occasions.{oid}.path"), t(f"occasions.{oid}.read")))
    rcl = sundays()
    for d in (rcl["days"] if rcl else []):
        gospel = "; ".join(d["readings"]["gospel"])
        others = "; ".join(dict.fromkeys(d["readings"]["epistle"] + d["readings"]["first_and_psalm"]))
        events.append((datetime.date.fromisoformat(d["date"]), f'rcl-{d["date"]}', f'{sunday_name(d)} ({t("sundays.year", y=lectionary_year(datetime.date.fromisoformat(d["date"])))}): {gospel}',
                       SITE_URL + f"{reading_url(d['date'])}", t("sundays.ics_others", others=others)))
    return sorted(events)


def readings_ics(lib):
    """/readings.ics: readings_events, each an all-day event with its Gospel
    and a link to its page, to add to a calendar."""
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Logia//Readings//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             f"X-WR-CALNAME:{ics_text(t('occasions.ics_name'))}", f"X-WR-CALDESC:{ics_text(t('occasions.ics_desc'))}"]
    for day, uid, summary, url, desc in readings_events(lib):
        nxt = day + datetime.timedelta(days=1)
        lines += ["BEGIN:VEVENT", f"UID:{uid}@logia.faith", f"DTSTAMP:{stamp}", f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{nxt:%Y%m%d}", f"SUMMARY:{ics_text(summary)}", f"DESCRIPTION:{ics_text(desc + chr(10) + url)}",
                  f"URL:{url}", "TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(ics_fold(x) for x in lines) + "\r\n"


def search_words(lib):
    """/search-words.txt: the words of four letters or more used at least
    five times in the excerpts, commonest first, one line: what "Did you
    mean…" on /search/ (web/logia.js) offers in place of a misspelt word."""
    count = Counter()
    for c in lib.comments:
        count.update(w.lower() for w in re.findall(r"[A-Za-z]+", c["text"]))
    return " ".join(w for w, n in sorted(count.items(), key=lambda x: (-x[1], x[0])) if n >= 5 and len(w) >= 4) + "\n"


def opensearch_xml():
    """/opensearch.xml: Logia as a search engine a browser can add, so
    "logia John 3:16" in the address bar searches here (/search/ offers a
    reference's own page above the word search)."""
    return f"""<?xml version="1.0" encoding="utf-8"?>
<OpenSearchDescription xmlns="http://a9.com/-/spec/opensearch/1.1/" xmlns:moz="http://www.mozilla.org/2006/browser/search/">
<ShortName>Logia</ShortName>
<Description>{e(t("search.opensearch"))}</Description>
<InputEncoding>UTF-8</InputEncoding>
<Image width="16" height="16" type="image/svg+xml">{SITE_URL}/favicon.svg</Image>
<Url type="text/html" method="get" template="{SITE_URL}/search/?q={{searchTerms}}"/>
<moz:SearchForm>{SITE_URL}/search/</moz:SearchForm>
</OpenSearchDescription>
"""


def readings_feed(lib, today=None):
    """/readings.xml: an Atom feed of the readings from a week ago to six
    weeks ahead, each entry dated a week before its day (never later than
    the build), so a feed reader shows what is coming in good time."""
    today = today or datetime.date.today()
    rows = [x for x in readings_events(lib) if today - datetime.timedelta(days=7) <= x[0] <= today + datetime.timedelta(days=42)]

    def posted(day):
        return min(day - datetime.timedelta(days=7), today)
    entries = "".join(
        f"""<entry><title>{e(t("occasions.feed_entry", date=f"{day:%A} {day.day} {day:%B %Y}", what=summary))}</title>
<link href="{e(url)}"/><id>tag:logia.faith,{day.year}:{e(uid)}</id><updated>{posted(day).isoformat()}T00:00:00Z</updated>
<summary>{e(desc)}</summary></entry>
""" for day, uid, summary, url, desc in sorted(rows, key=lambda x: x[0], reverse=True))
    updated = max((posted(x[0]) for x in rows), default=today)
    return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="{LANG}">
<title>{e(t("occasions.feed_title"))}</title><subtitle>{e(t("occasions.feed_desc"))}</subtitle>
<link href="{SITE_URL}/readings.xml" rel="self"/><link href="{SITE_URL}/readings/"/><id>{SITE_URL}/readings.xml</id>
<updated>{updated.isoformat()}T00:00:00Z</updated><author><name>Logia</name></author>
{entries}</feed>
"""


def sunday_feed(lib, today=None):
    """/readings/sunday.xml: an Atom feed for whoever preaches, one entry a
    Sunday from three weeks ago to three weeks ahead, posted on the Monday
    before (never later than the build). Each holds the day's readings with
    how many commentators speak on each, its topics, and a link to its page."""
    today = today or datetime.date.today()
    rows = []
    for d in lectionary_days():
        day = datetime.date.fromisoformat(d["date"])
        if day.weekday() != 6 or not today - datetime.timedelta(days=21) <= day <= today + datetime.timedelta(days=21):
            continue
        posted = min(day - datetime.timedelta(days=6), today)
        year = lectionary_year(day)
        items = []
        for x in day_readings(d):
            works = set()
            for part in parse_reading_parts(x):
                if (part[0], part[1][0]) in lib.coverage():
                    works.update(w for w, _cs in in_passage(lib, *part))
            items.append(f'<li>{e(x)}{" · " + e(t("sundays.feed_voices" if len(works) != 1 else "sundays.feed_voices_one", n=len(works))) if works else ""}</li>')
        tids = topics_in_readings(lib, d, 4)
        topics = (f'<p>{e(t("sundays.topics"))}: ' + ", ".join(e(t("topics." + x + ".heading")) for x in tids) + "</p>") if tids else ""
        url = f'{SITE_URL}{reading_url(d["date"])}'
        content = (f'<p>{e(day_label(d["date"]))} · {e(t("sundays.year", y=year))}</p><ul>{"".join(items)}</ul>{topics}'
                   f'<p><a href="{url}">{e(t("sundays.feed_open"))}</a></p>')
        rows.append((posted, f"""<entry><title>{e(t("sundays.feed_entry", name=sunday_name(d), y=year))}</title>
<link href="{url}"/><id>tag:logia.faith,{day.year}:sunday-{d["date"]}</id><updated>{posted.isoformat()}T00:00:00Z</updated>
<content type="html">{e(content)}</content></entry>
"""))
    rows.sort(key=lambda r: r[0], reverse=True)
    updated = rows[0][0] if rows else today
    return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="{LANG}">
<title>{e(t("sundays.feed_title"))}</title><subtitle>{e(t("sundays.feed_desc"))}</subtitle>
<link href="{SITE_URL}/readings/sunday.xml" rel="self"/><link href="{SITE_URL}/readings/"/><id>{SITE_URL}/readings/sunday.xml</id>
<updated>{updated.isoformat()}T00:00:00Z</updated><author><name>Logia</name></author>
{"".join(r for _p, r in rows)}</feed>
"""


# --- Editorial rules (/about/rules/) ------------------------------------------
#
# The rules every text follows (CLAUDE.md, docs/adding-a-work.md), in plain
# words, and every work's edition, source, rights basis and review, read
# from its record, so anyone can audit the library (roadmap, item 22).

def rules_page(lib):
    rules = "".join(f"<h3>{e(title)}</h3><p>{e(text)}</p>" for title, text in t("rules.rules"))
    docs = t("rules.procedure",
             adding=f'<a href="{GITHUB_URL}/blob/main/docs/adding-a-work.md" rel="noopener">docs/adding-a-work.md</a>',
             references=f'<a href="{GITHUB_URL}/blob/main/docs/references.md" rel="noopener">docs/references.md</a>')
    rows = []
    for wid in lib.ordered_works():
        w = lib.works[wid]
        kind = t("rules." + w["source_kind"]) if w.get("source_kind") in ("scan", "digital") else ""
        src = f'<a href="{e(w["full_text_url"])}" rel="noopener">{e(kind or t("rules.digital"))}</a>' if w.get("full_text_url") else "–"
        fixes = len(lib.fixes.get(wid, []))
        fixed = f'<br><span class="lg-quiet">{e(t("rules.fixes", n=f"{fixes:,}"))}</span>' if fixes else ""
        review = ai_mark(w["status"], w.get("reviewer") or "") or e(t("rules.reviewed"))
        rows.append(f'<tr><td><a href="/works/{wid}/"><i>{e(w["title"])}</i></a><br>'
                    f'<span class="lg-quiet">{e(lib.author_of(wid)["name"])}</span></td>'
                    f'<td>{e(w["edition"])}<br><span class="lg-quiet">{e(w.get("translation") or w["original_language"])}</span></td>'
                    f'<td class="lg-num">{e(str(w["published"] or "–"))}</td><td>{src}{fixed}</td>'
                    f'<td>{e(w["rights"]["basis"])}<br><span class="lg-quiet">{e(w["rights"]["worldwide"])}</span></td>'
                    f'<td>{review}</td></tr>')
    head = "".join(f'<th scope="col">{e(t("rules.col_" + k))}</th>'
                   for k in ("work", "edition", "published", "source", "rights", "review"))
    body = f"""
<header class="page-head"><p class="eyebrow"><a href="/about/">{e(t("about.title"))}</a></p>
<h1>{e(t("rules.heading"))}</h1><p class="dek">{e(t("rules.dek"))}</p></header>
<section class="prose lg-block lg-rules" id="rules"><h2>{e(t("rules.rules_heading"))}</h2>{rules}<p>{docs}</p></section>
<section class="lg-block" id="rights"><h2>{e(t("rules.rights_heading"))}</h2><p class="lg-quiet">{e(t("rules.rights_note"))}</p>
<div class="lg-table-wrap" tabindex="0"><table class="lg-words lg-rights-table"><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>
<p class="lg-quiet">{e(t("rules.report"))} <a href="{GITHUB_URL}/issues/new" rel="noopener">{e(t("ai.help_link"))}</a></p></section>"""
    return page(lib, t("rules.title"), body, "/about/rules/", current="/about/", description=t("rules.description"),
                ld=(breadcrumbs((t("about.title"), "/about/"), (t("rules.title"), "/about/rules/")),))


# --- Build --------------------------------------------------------------------

# --- For search engines and answer engines ------------------------------------

def indexed(lib, path):
    """Whether a page is for search engines: every page but a book or a
    chapter with no commentary, which is only the Open Word Bible's text,
    and every page built with a noindex tag."""
    if path in NOINDEXED:
        return False
    p = re.fullmatch(r"/([0-9a-z]{3})/(\d+)/(\d+)-(\d+)/", path)
    if p and p[1].upper() in lib.books and whole_chapter(p[1].upper(), (int(p[2]), int(p[3])), (int(p[2]), int(p[4]))):
        return False                            # a whole chapter: the chapter page is its canonical
    m = re.fullmatch(r"/([0-9a-z]{3})/(?:(\d+)/)?", path)
    if not m or m[1].upper() not in lib.books:
        return True
    cov = lib.coverage()
    book = m[1].upper()
    return (book, int(m[2])) in cov if m[2] else any(b == book for b, _c in cov)


# The crawlers of the answer engines, named so that robots.txt says plainly
# they are welcome: Logia's data is CC0 and its texts are in the public domain.
AI_CRAWLERS = ("GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Claude-User",
               "PerplexityBot", "Google-Extended", "Applebot-Extended", "CCBot")


def security_txt():
    """/.well-known/security.txt (RFC 9116): where to report a security
    problem, now that the site shares sign-in with openwordbible.org. It
    expires a year after the build, so a site left unbuilt stops vouching."""
    expires = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=365)).strftime("%Y-%m-%dT00:00:00Z")
    return ("Contact: https://github.com/jdegreef/logia/security/advisories/new\n"
            f"Expires: {expires}\n"
            "Preferred-Languages: en\n"
            f"Canonical: {SITE_URL}/.well-known/security.txt\n")


def robots_txt():
    # One group: a crawler named in a group of its own would follow only that group.
    named = "".join(f"User-agent: {name}\n" for name in ("*",) + AI_CRAWLERS)
    return f"{named}Allow: /\nDisallow: /signed-in/\nDisallow: /saved/\nDisallow: /votd/\n\nSitemap: {SITE_URL}/sitemap.xml\n"


def write_indexnow(lib, pages):
    write(f"/{indexnow.KEY}.txt", indexnow.KEY)
    write("/indexnow.json", json.dumps(indexnow.manifest(SITE, [p for p in pages if indexed(lib, p)], build_commit()),
                                       separators=(",", ":")))


@functools.lru_cache(maxsize=None)
def build_commit():
    """The commit the site is built from (Render names it; git otherwise)."""
    import subprocess
    if os.environ.get("RENDER_GIT_COMMIT"):
        return os.environ["RENDER_GIT_COMMIT"]
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def git_dates():
    """{path in the repository: the date of the last commit that changed it},
    or {} where the history is not all here (a shallow clone), since a date
    taken from a partial history would be wrong."""
    import subprocess
    try:
        shallow = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT,
                                 capture_output=True, text=True, check=True).stdout.strip()
        if shallow != "false":
            return {}
        log = subprocess.run(["git", "log", "--format=%x00%cs", "--name-only", "--", "library", "bible"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return {}
    dates, when = {}, None
    for line in log.splitlines():
        if line.startswith("\0"):
            when = line[1:]
        elif line and when:
            dates.setdefault(line, when)
    return dates


def work_dates(dates):
    """{work id: the newest date among its files} and {author id: the newest
    date among the author's file and works}, from git_dates(); worked out once."""
    if WORK_DATES.get("for") is not dates:
        works = {}
        for f, when in dates.items():
            m = (re.match(r"library/(?:comments|texts)/([^/]+)/", f)
                 or re.fullmatch(r"library/(?:works|corrections|texts)/([^/]+)\.json", f))
            if m:
                works[m[1]] = max(works.get(m[1], ""), when)
        WORK_DATES.update({"for": dates, "works": works})
    return WORK_DATES["works"]


WORK_DATES = {}


def last_changed(lib, path, dates):
    """When the text of a page last changed: for a Bible page its chapter of
    the Bible or the commentary on its book; for a work's pages the work's
    files; for a commentator the author's file and works (None for others)."""
    if not dates:
        return None
    w = re.match(r"/works/([^/]+)/", path)
    if w:
        return work_dates(dates).get(w[1])
    a = re.fullmatch(r"/commentators/([a-z-]+)/", path)
    if a and a[1] in lib.authors:
        works = work_dates(dates)
        found = [works[wid] for wid in lib.works if lib.works[wid]["author"] == a[1] and wid in works]
        found += [dates[f] for f in (f"library/authors/{a[1]}.json",) if f in dates]
        return max(found, default=None)
    m = re.fullmatch(r"/([0-9a-z]{3})/(\d+)/(?:\d+/)?", path)
    if not m or m[1].upper() not in lib.books:
        return None
    book = m[1].upper()
    files = [f"bible/owb/en/{book}.{m[2]}.json"] + [f"library/comments/{w}/{book}.json" for w in lib.works]
    return max((dates[f] for f in files if f in dates), default=None)


def sitemap_rows(lib, pages, dates):
    rows = []
    for p in pages:
        if not indexed(lib, p):
            continue
        when = last_changed(lib, p, dates)
        rows.append(f"<url><loc>{SITE_URL}{p}</loc>{f'<lastmod>{when}</lastmod>' if when else ''}</url>\n")
    return "".join(rows)


def sitemap_xml(lib, pages):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + sitemap_rows(lib, pages, git_dates()) + "</urlset>\n")


def sitemap_files(lib, pages):
    """sitemap.xml as an index of one sitemap per book and one for the rest,
    so a crawler can come back to the book that changed."""
    dates = git_dates()
    return build_more.sitemaps(lib, pages, lambda ps: sitemap_rows(lib, ps, dates))


def llms_txt(lib):
    """/llms.txt: what Logia is and how its pages are addressed, for answer
    engines (llmstxt.org). Every line comes from the catalog or the library."""
    cov = lib.coverage()
    books = [b for b in lib.books if any(x == b for x, _c in cov)]
    L = CATALOG["llms"]
    lines = ["# Logia", "", f"> {t('site.description')}", "",
             t("llms.holds", excerpts=f"{len(lib.comments):,}", works=len(lib.works), authors=len(lib.authors),
               books=name_list([lib.books[b]["en"] for b in books])), "", L["rules"], "",
             f"## {L['addresses']}", ""]
    lines += [f"- {SITE_URL}{path}: {text}" for path, text in L["address_list"]]
    lines += ["", f"## {L['books']}", ""]
    for b in books:
        n = sum(1 for x, _c in cov if x == b)
        lines.append(f"- [{lib.books[b]['en']}]({SITE_URL}/{b.lower()}/): "
                     + t("llms.book", n=n, chapters=lib.books[b]["chapters"]))
    lines += ["", f"## {L['commentators']}", ""]
    for a in lib.ordered_authors():
        lines.append(f"- [{a['name']}]({SITE_URL}/commentators/{a['id']}/) ({a['dates']}), {a['tradition']}")
    lines += ["", f"## {L['guides']}", ""]
    lines += [f"- [{g['title']}]({SITE_URL}{g['path']}): {g['description']}" for g in guides()]
    lines += ["", f"## {L['more']}", ""]
    lines += [f"- [{text}]({SITE_URL}{path})" for path, text in L["more_list"]]
    lines += ["", f"## {L['cite']}", "", L["cite_how"], ""]
    return "\n".join(lines)


# --- Searching the words ------------------------------------------------------
#
# /search/ finds words in every excerpt. The index is Pagefind's
# (pagefind.app), built from one small page per excerpt with its commentator,
# era, tradition and book as filters, into site/pagefind/, which the browser
# fetches a piece at a time. Pagefind is the build's one dependency, pinned in
# render.yaml and the CI workflow; without it the site builds as before and
# the search page says the words can't be searched in this build.
PAGEFIND_VERSION = "1.5.2"


# Latin letters for the Greek ones, by their Unicode names, so a lemma can be
# found as it sounds ("logos"); generated from the data, never typed.
GREEK_LATIN = {"ALPHA": "a", "BETA": "b", "GAMMA": "g", "DELTA": "d", "EPSILON": "e", "ZETA": "z", "ETA": "e", "THETA": "th",
               "IOTA": "i", "KAPPA": "k", "LAMDA": "l", "MU": "m", "NU": "n", "XI": "x", "OMICRON": "o", "PI": "p", "RHO": "r",
               "SIGMA": "s", "TAU": "t", "UPSILON": "u", "PHI": "ph", "CHI": "ch", "PSI": "ps", "OMEGA": "o"}


def plain_letters(word):
    """A word without its accents and breathings (λόγος -> λογος, ʾĕlōhiym -> elohiym)."""
    return "".join(ch for ch in unicodedata.normalize("NFD", word) if not unicodedata.combining(ch)).replace("ʾ", "").replace("ʿ", "")


def greek_latin(word):
    """A Greek word in Latin letters by its letters' Unicode names; a rough
    breathing on the first vowel gives an h (ἁμαρτία -> hamartia)."""
    out = []
    for i, ch in enumerate(unicodedata.normalize("NFC", word)):
        name = unicodedata.name(ch, "")
        if not name.startswith("GREEK"):
            continue
        letter = next((v for k, v in GREEK_LATIN.items() if f" LETTER {k}" in name and (f" LETTER {k} " in name + " " or name.endswith(k))), "")
        if "FINAL SIGMA" in name:
            letter = "s"
        if i == 0 and "DASIA" in name:
            letter = "h" + letter
        out.append(letter)
    return "".join(out)


def verse_lemmas(lib, book, chapter, verse):
    """The Greek or Hebrew words a verse translates, for the word search:
    each lemma as the data gives it, without its marks, in Latin letters
    (Greek) or by the data's transliteration (Hebrew), and its Strong's
    number (G3056, H430)."""
    bible = lib.bible(book, chapter)
    hebrew = bible["source"] == "hbo"
    out = []
    for w in bible["words"].get(str(verse), []):
        forms = [w["lemma"], plain_letters(w["lemma"])]
        if hebrew and w.get("transliteration"):
            forms += [w["transliteration"], plain_letters(w["transliteration"])]
        elif not hebrew:
            forms.append(greek_latin(w["lemma"]))
        if w.get("strong"):
            forms.append(("H" if hebrew else "G") + w["strong"].lstrip("0"))
        out += [f for f in forms if f and f not in out]
    return " ".join(out)


def search_records(lib):
    """(path, html) for each record Pagefind indexes: every excerpt, then
    every verse of the Bible text. Pagefind searches a record's metadata as
    well as its text, so a record holds only the words to be found and one
    code (x: work, book, verses); the search page names the result from that
    code. The record's path is where it is printed, which Pagefind gives back
    as its address but does not search: /jhn/3/16/calvin.JHN.3.16.1.html is
    /jhn/3/16/#calvin.JHN.3.16.1 (web/logia.js)."""
    canon = list(lib.books)
    works = lib.ordered_works()
    for c in lib.comments:
        a = lib.author_of(c["work"])
        b, ch, v = ref_parts(c["start"])
        _b, ech, ev = ref_parts(c["end"])
        filters = {"source": t("search.source_comm"), "era": t("eras." + a["era"]), "tradition": t("kinds." + tradition_kind(a)),
                   "commentator": a["name"], "book": lib.books[b]["en"], "work": c["work"]}
        hidden = "".join(f'<span data-pagefind-filter="{k}">{e(x)}</span>' for k, x in filters.items())
        code = f'{works.index(c["work"])}~{canon.index(b)}~{ch}~{v}~{ech}~{ev}'
        order = f"{canon.index(b):02d}{ch:03d}{v:03d}"
        heading = f"<p>{e(c['heading'])}</p>" if c.get("heading") else ""
        paras = "".join(f"<p>{e(x.strip())}</p>" for x in c["text"].split("\n\n") if x.strip())
        page_path, _hash, cid = excerpt_href(lib, c).partition("#")
        yield (f"{page_path}{cid}.html", f'<!doctype html><html lang="{LANG}"><head><title>-</title></head><body>'
               f'<div hidden>{hidden}<span data-pagefind-meta="x">{code}</span><span data-pagefind-sort="order">{order}</span>'
               f'<span data-pagefind-sort="died">{a["died"]:04d}</span></div>'
               f'<main data-pagefind-body>{heading}{paras}</main></body></html>')
    # The Bible text too, a record a verse (Balanced, at the default
    # wording), so a verse can be found by the words remembered from it.
    for b, ch in lib.chapters:
        for v, text in sorted(chapter_plain(b, ch).items()):
            hidden = (f'<span data-pagefind-filter="source">{e(t("search.source_bible"))}</span>'
                      f'<span data-pagefind-filter="book">{e(lib.books[b]["en"])}</span>')
            order = f"{canon.index(b):02d}{ch:03d}{v:03d}"
            yield (f"{chapter_url(b, ch)}v{v}.html", f'<!doctype html><html lang="{LANG}"><head><title>-</title></head><body>'
                   f'<div hidden>{hidden}<span data-pagefind-meta="x">b~{canon.index(b)}~{ch}~{v}</span>'
                   f'<span data-pagefind-meta="w">{e(verse_lemmas(lib, b, ch, v))}</span><span data-pagefind-sort="order">{order}</span></div>'
                   f'<main data-pagefind-body><p>{e(text)}</p></main></body></html>')


def install_pagefind():
    """On Render only, install the pinned Pagefind into this Python when the
    build command didn't, and say whether it can now be imported. Render's
    build command is the service's own copy, which can lag render.yaml (its
    Blueprint sync failed from 22 Dec 2026 and kept a "pip install --user" that
    Render's virtualenv refuses), so the build doesn't rely on it."""
    if not os.environ.get("RENDER"):
        return False
    print(f"search: installing Pagefind {PAGEFIND_VERSION}")
    out = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", f"pagefind[bin]=={PAGEFIND_VERSION}",
                          f"pagefind-bin=={PAGEFIND_VERSION}"], capture_output=True, text=True)
    if out.returncode:
        print(f"search: pip could not install Pagefind:\n{out.stdout}{out.stderr}")
        return False
    import importlib
    importlib.invalidate_caches()
    try:
        import pagefind  # noqa: F401
    except ImportError:
        return False
    return True


def build_search_index(lib):
    """Write site/pagefind/ from search_records; False when Pagefind isn't
    installed (pip install "pagefind[bin]==1.5.2")."""
    try:
        import pagefind  # noqa: F401
    except ImportError:
        if not install_pagefind():
            print(f"search: Pagefind is not installed, so the words are not indexed (pip install 'pagefind[bin]=={PAGEFIND_VERSION}')")
            return False
    # Two indexes: the commentary (/pagefind/), which every search loads, and
    # the Bible's verses with their Greek and Hebrew words (/pagefind-bible/),
    # which web/logia.js loads only when "Bible text" is chosen, so a search
    # of the commentary downloads about a quarter less.
    records = list(search_records(lib))
    for folder, bible in (("pagefind", False), ("pagefind-bible", True)):
        with tempfile.TemporaryDirectory() as tmp:
            for url, text in records:
                if bool(BIBLE_RECORD.match(url)) != bible:
                    continue
                path = os.path.join(tmp, url.strip("/"))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
            out = subprocess.run([sys.executable, "-m", "pagefind", "--site", tmp, "--output-path", os.path.join(SITE, folder),
                                  "--force-language", LANG, "--quiet"], capture_output=True, text=True)
        if out.returncode:
            raise SystemExit(f"search: Pagefind failed:\n{out.stdout}{out.stderr}")
    return True


# A Bible verse's search record (search_records): /<book>/<chapter>/v<verse>.html.
BIBLE_RECORD = re.compile(r"^/[a-z0-9]{3}/\d+/v\d+\.html$")


# How many of the best results "Group by passage" gathers (web/logia.js):
# each needs its own small file, so not all of a big search.
GROUP_TOP = 120
# And how many "Download" and "Copy as a list" take.
EXPORT_TOP = 500


def search_within(label, field, value, placeholder):
    """A box on a work's or commentator's page that searches only their words
    (/search/ with that filter chosen); it needs no script to send."""
    return (f'<form class="lg-within" role="search" action="/search/"><label for="within-q">{e(label)}</label>'
            f'<span class="lg-within-box">{SEARCH_ICON}<input type="search" id="within-q" name="q" placeholder="{e(placeholder)}">'
            f'<input type="hidden" name="{field}" value="{e(value)}"><button type="submit" class="button">{e(t("search.go"))}</button></span></form>')


def search_counts(lib):
    """How many records hold each filter's values, in the order the chips
    show them: the whole library's counts, before anything is searched."""
    out = {"source": {}, "era": {}, "tradition": {}, "book": {}, "commentator": {}}
    canon = list(lib.books)
    for c in sorted(lib.comments, key=lambda c: canon.index(ref_parts(c["start"])[0])):
        a = lib.author_of(c["work"])
        for k, v in (("source", t("search.source_comm")), ("era", t("eras." + a["era"])), ("tradition", t("kinds." + tradition_kind(a))),
                     ("book", lib.books[ref_parts(c["start"])[0]]["en"]), ("commentator", a["name"])):
            out[k][v] = out[k].get(v, 0) + 1
    out["source"][t("search.source_bible")] = sum(len(chapter_plain(b, ch)) for b, ch in lib.chapters)
    out["era"] = {t("eras." + x): out["era"][t("eras." + x)] for x in ERAS if t("eras." + x) in out["era"]}
    return out


# Example searches on the empty search page, one of each kind it understands.
SEARCH_EXAMPLES = (("try_word", "grace"), ("try_phrase", "born again"), ("try_greek", "logos"),
                   ("try_strong", "G3056"), ("try_name", "Chrysostom humility"))


def search_examples():
    """What the search page can do, before anything is typed: an example of
    each kind of search, and (web/logia.js) the reader's own recent ones."""
    rows = "".join(f'<li><a class="lg-fts-ex" href="/search/?q={quote(q)}"><b>{e(q)}</b><span>{e(t("search." + k))}</span></a></li>'
                   for k, q in SEARCH_EXAMPLES)
    return (f'<section class="lg-fts-try" id="fts-try" aria-labelledby="fts-try-h"><h2 class="label" id="fts-try-h">{e(t("search.try_heading"))}</h2>'
            f'<ul class="lg-fts-exs">{rows}</ul><div class="lg-fts-recent" hidden><h2 class="label">{e(t("search.recent"))}</h2><ul class="lg-fts-exs"></ul></div></section>')


def search_page(lib, indexed):
    """The page that searches the words of every excerpt (web/logia.js runs it
    with Pagefind), narrowed by era, tradition, book and commentator."""
    # What the page needs to name a result from its code (search_records):
    # each work's title, commentator and dates, and the books' names.
    fts_ui = {**CATALOG["search"]["fts"], "group_top": GROUP_TOP, "export_top": EXPORT_TOP, "export_head": t("search.export_head"),
              "exporting": t("search.exporting"), "exported": t("search.exported"), "group_head": t("search.group_head"),
              "group_head_one": t("search.group_head_one"), "result_title": t("search.result_title"), "owb": t("search.owb"),
              "works": [[lib.works[w]["title"], lib.author_of(w)["name"], lib.author_of(w)["dates"], ERAS.index(lib.author_of(w)["era"])]
                        for w in lib.ordered_works()],
              "books": [x["en"] for x in lib.books.values()],
              "counts": search_counts(lib)}
    groups = "".join(f'<fieldset class="lg-fts-group" data-filter="{k}" hidden><legend>{e(t("search.filter_" + k))}</legend>'
                     f'<div class="lg-fts-chips"></div></fieldset>' for k in ("source", "era", "tradition", "book"))
    groups += (f'<label class="lg-fts-group lg-fts-who" data-filter="commentator" hidden><span>{e(t("search.filter_commentator"))}</span>'
               f'<select id="fts-who"><option value="">{e(t("search.any_commentator"))}</option></select></label>')
    body = f"""
<header class="page-head"><p class="eyebrow">{e(t("search.eyebrow"))}</p>
<h1>{e(t("search.heading"))}</h1><p class="dek">{e(t("search.dek", n=f"{len(lib.comments):,}", authors=len(lib.authors)))} {e(t("search.dek_bible"))}</p></header>
<div class="lg-fts-layout">
<form class="lg-fts" role="search" data-pagefind="{"/pagefind/pagefind.js" if indexed else ""}" data-pagefind-bible="{"/pagefind-bible/pagefind.js" if indexed else ""}" data-ui="{e(json.dumps(fts_ui, ensure_ascii=False))}">
<label class="sr-only" for="fts-q">{e(t("search.words_label"))}</label>
<div class="lg-fts-box">{SEARCH_ICON}<input id="fts-q" name="q" type="search" autocomplete="off" spellcheck="false" placeholder="{e(t("search.words_placeholder"))}">
<button type="submit" class="button">{e(t("search.go"))}</button></div>
<div class="lg-fts-filters">{groups}</div>
</form>
<div class="lg-fts-view" hidden role="toolbar" aria-label="{e(t("search.toolbar"))}">
<label class="lg-fts-tool"><span>{e(t("search.sort"))}</span> <select id="fts-sort"><option value="">{e(t("search.sort_best"))}</option>
<option value="asc">{e(t("search.sort_oldest"))}</option><option value="desc">{e(t("search.sort_newest"))}</option></select></label>
<label class="lg-fts-tool lg-fts-toggle" title="{e(t("search.group_note", n=GROUP_TOP))}"><input type="checkbox" id="fts-group"> <span>{e(t("search.group"))}</span></label>
<details class="lg-fts-tool lg-fts-export"><summary>{e(t("search.export"))}</summary><div class="lg-fts-export-menu">
<button type="button" data-export="csv">{e(t("search.export_csv"))}</button><button type="button" data-export="list">{e(t("search.export_list"))}</button></div></details>
<button type="button" class="lg-fts-tool" data-fts-link data-done="{e(t("search.copied_link"))}">{e(t("search.copy_link"))}</button>
<button type="button" class="lg-fts-tool" data-fts-keep data-done="{e(t("search.kept"))}">{e(t("search.keep"))}</button>
<span class="lg-quiet lg-fts-said" role="status"></span>
</div>
<p class="lg-fts-status" id="fts-status" aria-live="polite">{e(t("search.fts.start" if indexed else "search.fts.unavailable"))}</p>
{search_examples()}
<ol class="lg-fts-results" id="fts-results"></ol>
<p class="lg-fts-morep"><button type="button" class="button ghost lg-fts-more" id="fts-more" hidden>{e(t("search.more"))}</button></p>
</div>
<noscript><p>{e(t("search.fts.noscript"))}</p></noscript>"""
    return page(lib, t("search.heading"), body, "/search/", description=t("search.description", n=f"{len(lib.comments):,}"), scripts=("fts.js",), styles=("logia-search.css",))


def write(rel, text):
    path = os.path.join(SITE, rel.strip("/"), "index.html") if not rel.endswith((".svg", ".xml", ".txt", ".html", ".js", ".json", ".csv")) \
        else os.path.join(SITE, rel.strip("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if path.endswith(".html"):
        text = divine_caps(text)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def build():
    lib = Library()
    if os.path.isdir(SITE):
        shutil.rmtree(SITE)
    os.makedirs(SITE)
    for name in ("style.css", "logia.css", *CSS_PARTS, "logia-do.js", "site.js", "account.js", "logia.js", "fts.js", "reader.js", "sheets.js", "study.js", "plans.js", "review.js", *JS_PARTS):
        with open(os.path.join(SITE, name), "w", encoding="utf-8") as f:
            f.write(published(name))
    shutil.copytree(os.path.join(WEB, "fonts"), os.path.join(SITE, "fonts"))
    write("/favicon.svg", FAVICON)
    shutil.copy(os.path.join(WEB, "card.png"), os.path.join(SITE, "card.png"))
    if os.path.isdir(os.path.join(WEB, "portraits")):
        shutil.copytree(os.path.join(WEB, "portraits"), os.path.join(SITE, "portraits"), dirs_exist_ok=True)
    if os.path.isdir(os.path.join(WEB, "cards")):
        shutil.copytree(os.path.join(WEB, "cards"), os.path.join(SITE, "cards"), dirs_exist_ok=True)
    shutil.copytree(os.path.join(WEB, "icons"), os.path.join(SITE, "icons"))
    # Browsers and bots ask for /favicon.ico whatever the page names; answer
    # with the icon rather than the 404 page.
    shutil.copy(os.path.join(WEB, "icons", "favicon.ico"), os.path.join(SITE, "favicon.ico"))
    build_more.setup(sys.modules[__name__])
    build_extra.setup(sys.modules[__name__])
    build_more.prepare(lib)
    global LIB
    LIB = lib                       # for build_words.index(), which verse pages ask
    build_words.setup(sys.modules[__name__])
    pages = ["/"]
    write("/", home_page(lib))
    for i, ref in enumerate(votd_refs(lib)):
        write(f"/votd/{i}.html", home_verse_panel(lib, ref, "hv"))
    write("/read/", read_page(lib))
    write("/colophon/", colophon_page(lib))
    write("/design/", design_page(lib))
    write("/rose.svg", rose_svg(lib))
    pages.append("/read/")
    for book in dict.fromkeys(b for b, _c in lib.chapters):
        write(f"/{book.lower()}/", book_page(lib, book))
        pages.append(f"/{book.lower()}/")
    for book, chapter in lib.chapters:
        html_text, panel, comm = chapter_page(lib, book, chapter, lib.chapters)
        write(chapter_url(book, chapter), html_text)
        for folder, text in (("panel", panel), ("comm", comm)):
            if text is None:
                continue
            os.makedirs(os.path.join(SITE, folder), exist_ok=True)
            with open(os.path.join(SITE, folder, f"{book}.{chapter}.json"), "w", encoding="utf-8") as f:
                f.write(text)
        pages.append(chapter_url(book, chapter))
        if (book, chapter) in side_chapters(lib):
            write(chapter_url(book, chapter) + "side-by-side/", side_by_side_page(lib, book, chapter, comm))
            pages.append(chapter_url(book, chapter) + "side-by-side/")
        here = lib.verse_pages(book, chapter)
        if here:
            bible = lib.bible(book, chapter)
            cited_by = lib.cited_by(book, chapter, bible["verses"])
            for verse in here:
                write(verse_url(book, chapter, verse), verse_page(lib, book, chapter, verse, bible, here, cited_by))
                pages.append(verse_url(book, chapter, verse))
    for book in dict.fromkeys(b for b, _c in lib.chapters):
        for heading, start, end, voices in passages_with_commentary(lib, book):
            write(passage_url(book, start, end), passage_page(lib, book, heading, start, end, voices))
            pages.append(passage_url(book, start, end))
    for col in collections(lib):
        path, text = collection_page(lib, col)
        write(path, text)
        pages.append(path)
    write("/topics/", topics_page(lib))
    pages.append("/topics/")
    for tp in topics(lib):
        path, text = topic_page(lib, tp)
        write(path, text)
        pages.append(path)
    for book in dict.fromkeys(b for b, _c, _v in lib.voices_on):
        write(f"/{book.lower()}/lent/", lent_page(lib, book, LENT_YEAR))
        pages.append(f"/{book.lower()}/lent/")
        write(f"/{book.lower()}/scripture-cited/", cited_page(lib, book))
        pages.append(f"/{book.lower()}/scripture-cited/")
        if len({c["work"] for c in lib.comments_in_book(book)}) > 1:
            write(f"/{book.lower()}/side-by-side/", book_side_page(lib, book))
            pages.append(f"/{book.lower()}/side-by-side/")
        write(f"/{book.lower()}/most-discussed/", most_discussed_page(lib, book))
        write(f"/{book.lower()}/most-discussed/data.json", most_data_json(lib, book, most_data(lib, book)))
        write(most_csv_path(book), most_csv(lib, book, most_data(lib, book)))
        pages.append(f"/{book.lower()}/most-discussed/")
    write("/most-discussed/", most_discussed_all(lib))
    pages.append("/most-discussed/")
    for g in guides():
        write(g["path"], guide_page(lib, g))
        pages.append(g["path"])
    if lib.creeds:
        write("/creeds/", creeds_index(lib))
        pages.append("/creeds/")
        for d in lib.creeds:
            write(creed_url(d), creed_page(lib, d))
            pages.append(creed_url(d))
        compare = creeds_compare_page(lib)
        if compare:
            write("/creeds/compare/", compare)
            pages.append("/creeds/compare/")
    write("/differ/", differ_index(lib))
    pages.append("/differ/")
    for pg, on, present in differ_pages(lib):
        write(pg["path"], differ_page(lib, pg, on, present))
        pages.append(pg["path"])
    for era in ERAS:
        if any(a["era"] == era for a in lib.authors.values()):
            write(era_url(era), era_page(lib, era))
            pages.append(era_url(era))
            for book, _people in era_books(lib, era):
                write(book_era_url(book, era), era_page(lib, era, book))
                pages.append(book_era_url(book, era))
    for oid, book, start, end, voices in occasions(lib):
        path = t(f"occasions.{oid}.path")
        write(path, passage_page(lib, book, "", start, end, voices, occasion=f"occasions.{oid}"))
        pages.append(path)
    write("/readings/", readings_page(lib))
    days = (sundays() or {"days": []})["days"]
    for i, d in enumerate(days):
        write(reading_url(d["date"]), sunday_page(lib, d, days[i - 1] if i else None, days[i + 1] if i + 1 < len(days) else None, days))
        pages.append(reading_url(d["date"]))
        if reading_url(d["date"]) != f'/readings/{d["date"]}/':
            write(f'/readings/{d["date"]}/', moved_page(lib, f'/readings/{d["date"]}/', reading_url(d["date"])))
    for d in lectionary_days():
        write(f'/readings/{d["date"]}/sheet/', sunday_sheet(lib, d))
    with open(os.path.join(SITE, "readings.ics"), "w", encoding="utf-8", newline="") as f:
        f.write(readings_ics(lib))
    write("/readings.xml", readings_feed(lib))
    write("/readings/sunday.xml", sunday_feed(lib))
    write("/opensearch.xml", opensearch_xml())
    write("/search-words.txt", search_words(lib))
    pages.append("/readings/")
    write("/commentators/", commentators_page(lib))
    pages.append("/commentators/")
    write("/works/", works_index_page(lib))
    pages.append("/works/")
    for author in lib.ordered_authors():
        write(f'/commentators/{author["id"]}/', author_page(lib, author))
        pages.append(f'/commentators/{author["id"]}/')
    for wid in lib.ordered_works():
        write(f"/works/{wid}/", work_page(lib, wid))
        pages.append(f"/works/{wid}/")
        comments = sorted((c for c in lib.comments if c["work"] == wid), key=order_key)
        for book, chapter in work_chapters(comments):
            write(work_chapter_url(wid, book, chapter), work_chapter_page(lib, wid, book, chapter, comments))
            pages.append(work_chapter_url(wid, book, chapter))
        for x in lib.texts.get(wid, []):
            write(f"/works/{wid}/{x['locus']}/", text_page(lib, wid, x))
            pages.append(f"/works/{wid}/{x['locus']}/")
    for x in {id(x): x for x in lib.prefaces.values()}.values():
        path, text = preface_page(lib, x)
        write(path, text)
        pages.append(path)
    if "catena" in lib.works:
        path, text = catena_fathers_page(lib)
        write(path, text)
        pages.append(path)
    indexed = build_search_index(lib)
    write("/search/", search_page(lib, indexed))
    pages.append("/search/")
    write("/about/", about_page(lib))
    pages.append("/about/")
    for path, text in (("/about/rules/", rules_page(lib)), ("/ai/", ai_page(lib)), ("/new/", new_page(lib)), ("/explore/", explore_page(lib)),
                       ("/linker/", linker_page(lib)), ("/sheets/", sheets_page(lib)), ("/who-names-whom/", who_names_page(lib))):
        write(path, text)
        pages.append(path)
    write("/new.xml", new_feed(lib))
    write("/linker.js", linker_js())
    for key, data in linker_chapters(lib).items():
        write(f"/linker/{key}.json", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    files = downloads(lib)
    os.makedirs(os.path.join(SITE, "downloads"))
    for name, text in files.items():
        with open(os.path.join(SITE, "downloads", name), "w", encoding="utf-8") as f:
            f.write(text)
    schema = download_schema()
    wrong = schema_errors(schema, json.loads(files["logia-en.json"]))
    if wrong:
        sys.exit("downloads/logia-en.json does not fit its schema:\n  " + "\n  ".join(wrong[:20]))
    with open(os.path.join(SITE, "downloads", "logia-en.schema.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(schema, ensure_ascii=False, indent=2) + "\n")
    parts = download_parts(lib)
    for name, text in parts.items():
        path = os.path.join(SITE, "downloads", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    # The search's book names and commentators, for the footer's box on pages
    # that don't carry them (web/logia.js).
    with open(os.path.join(SITE, "search.json"), "w", encoding="utf-8") as f:
        f.write(search_json(lib).replace("<\\/", "</"))
    with open(os.path.join(SITE, "glossary.json"), "w", encoding="utf-8") as f:
        f.write(glossary_json())
    write("/open-data/", open_data_page(lib, files, parts))
    pages.append("/open-data/")
    write("/signed-in/", signed_in_page(lib))
    write("/saved/", saved_page(lib))
    write("/404.html", not_found_page(lib))
    offline = offline_page(lib)
    write("/offline/", offline)
    with open(os.path.join(SITE, "manifest.webmanifest"), "w", encoding="utf-8") as f:
        f.write(app_manifest())
    write(f"/menus-{LANG}.json", menus_file(lib)[0])
    with open(os.path.join(SITE, "sw.js"), "w", encoding="utf-8") as f:
        f.write(service_worker(offline, lib))
    os.makedirs(os.path.join(SITE, "data"))
    for book, chapter in sorted(lib.coverage()):
        with open(os.path.join(SITE, "data", f"{book}.{chapter}.json"), "w", encoding="utf-8") as f:
            json.dump(chapter_file(lib, book, chapter), f, ensure_ascii=False, separators=(",", ":"))
    build_more.build(lib, write, pages)
    build_extra.build(lib, write, pages)
    build_words.build(lib, write, pages)
    for name, text in sitemap_files(lib, pages).items():
        write("/" + name, text)
    # Every short address in render.yaml (scripts/redirects.py) must lead to
    # a page this build wrote: a traditional name whose passage has no
    # commentary would otherwise send readers to a 404.
    import redirects
    built = set(pages)
    lost = {s: d for s, d in redirects.named().items() if d not in built}
    if lost:
        sys.exit("library/names.json: these short addresses lead to no page: "
                 + ", ".join(f"/{s}/ -> {d}" for s, d in sorted(lost.items())))
    write("/robots.txt", robots_txt())
    write("/.well-known/security.txt", security_txt())
    write("/llms.txt", llms_txt(lib))
    # IndexNow (scripts/indexnow.py): the key file, and a digest of each
    # indexed page, so that a deploy tells Bing only what changed.
    write_indexnow(lib, pages)
    print(f"site/: {len(pages)} pages ({len(lib.chapters)} chapters), {len(lib.works)} works, "
          f"{len(lib.authors)} commentators, {len(lib.comments)} excerpts")


if __name__ == "__main__":
    build()
