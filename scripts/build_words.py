"""The Greek and Hebrew word pages, built by scripts/build_site.py's build():

    /words/                      the words, by language, most discussed first
    /words/<g25-agapao>/         one word: its dictionary form, glosses, and
                                 every verse it is in, the most discussed first

Everything on them is read from the imported Bible text (bible/owb/en/*.json:
each word's dictionary form, Strong's number, gloss and grammar, copied from
the Open Word Bible, which takes them from MACULA) and from the library's
counts; the Greek and Hebrew are copied, never typed. MACULA's ln and domain
fields are not in the import and are not used. A Greek word's Latin letters
(agapaō) are worked out from its dictionary form by the table below, letter
by letter; a Hebrew word's are the import's own, for a form spelt as the
dictionary form. Only words with meaning of their own (nouns, verbs,
adjectives, names) found in at least MIN_VERSES verses with commentary get a
page, so no page is a bare list of one or two references.
"""
import functools
import glob
import os
import re
import unicodedata
from collections import Counter, defaultdict

B = None
MIN_VERSES = 3      # verses with commentary a word must be in to have a page
LIST_MAX = 300      # verses listed on a word's page, the most discussed first
KINDS = ("Noun", "Verb", "Adjective", "Proper noun", "Name")

# Greek letters in Latin letters, as the Society of Biblical Literature's
# general style writes them (η ē, ω ō, υ y but u in a diphthong, rough
# breathing h). Written as escapes, so no Greek is typed here.
GREEK = {"\u03b1": "a", "\u03b2": "b", "\u03b3": "g", "\u03b4": "d", "\u03b5": "e", "\u03b6": "z", "\u03b7": "\u0113",
         "\u03b8": "th", "\u03b9": "i", "\u03ba": "k", "\u03bb": "l", "\u03bc": "m", "\u03bd": "n", "\u03be": "x",
         "\u03bf": "o", "\u03c0": "p", "\u03c1": "r", "\u03c3": "s", "\u03c2": "s", "\u03c4": "t", "\u03c5": "y",
         "\u03c6": "ph", "\u03c7": "ch", "\u03c8": "ps", "\u03c9": "\u014d"}
GAMMA_NASAL = {"\u03b3", "\u03ba", "\u03be", "\u03c7"}       # γ before γ κ ξ χ is "n"
VOWELS = set("\u03b1\u03b5\u03b7\u03b9\u03bf\u03c5\u03c9")
ROUGH = "\u0314"


def setup(module):
    global B
    B = module


def t(key, **values):
    return B.t(key, **values)


def e(x):
    return B.e(x)


def greek_latin(word):
    """'ἀγαπάω' -> 'agapaō'; 'ἁμαρτία' -> 'hamartia'; 'ῥῆμα' -> 'rhēma'."""
    out, rough_at = [], None
    letters = []
    for ch in unicodedata.normalize("NFD", word.lower()):
        if unicodedata.combining(ch):
            if ch == ROUGH:
                rough_at = len(letters) - 1
            continue
        letters.append(ch)
    for i, ch in enumerate(letters):
        nxt = letters[i + 1] if i + 1 < len(letters) else ""
        prev = letters[i - 1] if i else ""
        if ch == "\u03b3" and nxt in GAMMA_NASAL:
            out.append("n")
        elif ch == "\u03c5" and prev in ("\u03b1", "\u03b5", "\u03b7", "\u03bf"):
            out.append("u")
        elif ch in GREEK:
            out.append(GREEK[ch])
        elif ch.isalpha():
            return None                     # a letter the table doesn't know: no Latin form
    s = "".join(out)
    if rough_at is not None and s:
        # Breathing on the first vowel (or on rho) is an h before the word.
        first = letters[0] if letters else ""
        if first == "\u03c1":
            s = "rh" + s[1:]
        elif first in VOWELS or (rough_at <= 1):
            s = "h" + s
    return s


def ascii_slug(s):
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()).strip("-")


@functools.lru_cache(maxsize=None)
def index():
    """{key: word}: every word with a page, where key is "g25" or "h7225" and
    a word is {lemma, lang, strong, latin, slug, glosses: Counter, kind,
    verses: [(book, chapter, verse)]}."""
    lib = B.LIB
    words = {}
    for path in sorted(glob.glob(os.path.join(B.ROOT, "bible", "owb", "en", "*.json"))):
        name = os.path.basename(path)
        if name.count(".") != 2:
            continue
        book, chapter = name.split(".")[0], int(name.split(".")[1])
        if book not in lib.books:
            continue
        data = B.bible_file(book, chapter)
        for v, ws in data.get("words", {}).items():
            for w in ws:
                strong = re.sub(r"[^0-9a-z]", "", str(w.get("strong") or "").lower())
                if not strong or not w.get("lemma"):
                    continue
                lang = "h" if data.get("source") == "hbo" else "g"
                if lang == "h" and w.get("lang") == "A":
                    lang = "a"                   # Aramaic
                key = lang + strong.lstrip("0")
                x = words.setdefault(key, {"lemma": w["lemma"], "lang": lang, "strong": strong.lstrip("0"),
                                           "glosses": Counter(), "kinds": Counter(), "verses": [], "latin": Counter()})
                x["glosses"][w.get("gloss", "")] += 1
                x["kinds"][(w.get("parse") or "").split(" · ")[0]] += 1
                if lang != "g" and w.get("transliteration") and w["text"] == w["lemma"]:
                    x["latin"][w["transliteration"]] += 1
                ref = (book, chapter, int(v))
                if not x["verses"] or x["verses"][-1] != ref:
                    x["verses"].append(ref)
    out = {}
    for key, x in words.items():
        kind = x["kinds"].most_common(1)[0][0]
        if kind not in KINDS:
            continue
        discussed = [r for r in x["verses"] if r in lib.voices_on]
        if len(discussed) < MIN_VERSES:
            continue
        latin = greek_latin(x["lemma"]) if x["lang"] == "g" else (x["latin"].most_common(1)[0][0] if x["latin"] else None)
        slug = key + (f"-{ascii_slug(latin)}" if latin and ascii_slug(latin) else "")
        glosses = list(dict.fromkeys(plain_gloss(g) for g, _n in x["glosses"].most_common() if plain_gloss(g)))
        out[key] = {**x, "kind": kind, "latin": latin, "slug": slug, "glosses": glosses, "discussed": discussed}
    return out


def plain_gloss(g):
    """A gloss as a reader says it: 'the.covenant.loyalty' -> 'covenant
    loyalty', '[the] word' -> 'word', 'Grace [be]' -> 'grace'."""
    g = re.sub(r"\[[^\]]*\]", " ", (g or "").replace(".", " ")).strip().lower()
    g = re.sub(r"^(?:the|a|an|of|to|in|by|for|and|with|from) (?=\w)", "", g)
    g = re.sub(r"\s+", " ", g).strip(" ,;:-")
    return g


def strong_label(x):
    """"Strong's G1520": Hebrew and Aramaic words share Strong's H numbers."""
    return t("words.strong", n=("G" if x["lang"] == "g" else "H") + x["strong"].upper())


def word_url(key):
    w = index().get(key)
    return f"/words/{w['slug']}/" if w else None


def key_of(bible, w):
    """The index key of a word on a verse page ("g25"), as index() makes it."""
    strong = re.sub(r"[^0-9a-z]", "", str(w.get("strong") or "").lower()).lstrip("0")
    if not strong:
        return None
    lang = "h" if bible.get("source") == "hbo" else "g"
    if lang == "h" and w.get("lang") == "A":
        lang = "a"
    return lang + strong


def lang_attrs(x):
    return ' lang="grc"' if x["lang"] == "g" else (' lang="arc" dir="rtl"' if x["lang"] == "a" else ' lang="hbo" dir="rtl"')


def language(x):
    return t("words.lang_" + x["lang"])


def word_page(lib, key):
    x = index()[key]
    path = f"/words/{x['slug']}/"
    voices = lambda r: len(lib.voices_on.get(r, ()))     # noqa: E731
    ranked = sorted(x["discussed"], key=lambda r: (-voices(r), r))
    total = len(x["verses"])
    glosses = x["glosses"][:6]
    head = f'<span class="cx-gk"{lang_attrs(x)}>{e(x["lemma"])}</span>'
    latin = f' <span class="lg-h1-sub">{e(x["latin"])}</span>' if x["latin"] else ""
    top = "".join(
        f'<li><a href="{B.verse_url(*r)}"><b>{e(B.verse_ref(lib, *r))}</b></a> '
        f'<span class="lg-quiet">{e(t("words.voices" if voices(r) != 1 else "words.voices_one", n=voices(r)))}</span> '
        f'<span>{e(B.snippet(B.chapter_plain(r[0], r[1]).get(r[2], ""), 18))}</span></li>'
        for r in ranked[:20])
    rest = [r for r in x["verses"]]
    by_book = defaultdict(list)
    for r in rest[:LIST_MAX]:
        by_book[r[0]].append(r)
    listing = "".join(
        f'<h3>{e(lib.books[b]["en"])}</h3><p class="lg-word-refs">'
        + " · ".join(f'<a href="{B.verse_href(lib, f"{r[0]}.{r[1]}.{r[2]}")}">{r[1]}:{r[2]}</a>' for r in rs) + "</p>"
        for b, rs in by_book.items())
    more = (f'<p class="lg-quiet">{e(t("words.more", n=f"{total - LIST_MAX:,}"))}</p>' if total > LIST_MAX else "")
    gloss_text = B.name_list(glosses) if glosses else ""
    body = f"""
<article class="lg-verse lg-word">
<header class="page-head"><p class="eyebrow"><a href="/words/">{e(t("words.index_heading"))}</a> · {e(language(x))}</p>
<h1>{head}{latin} <span class="lg-h1-sub">{e(strong_label(x))}</span></h1>
<p class="dek">{e(t("words.dek", kind=x["kind"].lower(), language=language(x), glosses=gloss_text, n=f"{total:,}", k=f"{len(x['discussed']):,}"))}</p>
<p class="lg-quiet">{e(t("words.source"))}</p></header>
<section class="lg-block" id="discussed"><h2>{e(t("words.top", lemma=x["latin"] or x["lemma"]))}</h2><ul class="lg-word-top">{top}</ul></section>
<section class="lg-block" id="every"><h2>{e(t("words.every", n=f"{total:,}"))}</h2>{listing}{more}</section>
</article>"""
    name = f'{x["lemma"]} ({x["latin"]})' if x["latin"] else x["lemma"]
    ld = {"@context": "https://schema.org", "@type": "DefinedTerm", "name": x["lemma"], "url": B.SITE_URL + path,
          "termCode": x["lang"].upper() + x["strong"].upper(), "description": gloss_text,
          "inDefinedTermSet": {"@type": "DefinedTermSet", "name": t("words.set_" + x["lang"]), "url": B.SITE_URL + "/words/"},
          **({"alternateName": x["latin"]} if x["latin"] else {})}
    crumbs = B.breadcrumbs((t("words.index_heading"), "/words/"), (name, path))
    return path, B.page(lib, name, body, path, current="/read/",
                        head_title=t("words.head_title", name=name, gloss=(glosses or [""])[0], language=language(x), strong=strong_label(x)),
                        description=t("words.description", name=name, language=language(x), glosses=gloss_text,
                                      n=f"{total:,}", k=f"{len(x['discussed']):,}"),
                        ld=(ld, crumbs))


def words_index_page(lib):
    groups = []
    for lang in ("g", "h", "a"):
        xs = sorted((x for x in index().values() if x["lang"] == lang), key=lambda x: (-len(x["discussed"]), x["strong"]))
        if not xs:
            continue
        rows = "".join(f'<li><a href="/words/{x["slug"]}/"><span class="cx-gk"{lang_attrs(x)}>{e(x["lemma"])}</span>'
                       + (f' <i>{e(x["latin"])}</i>' if x["latin"] else "") + "</a> "
                       f'<span class="lg-quiet">{e(", ".join(x["glosses"][:3]))} · {e(t("words.in_verses", n=len(x["discussed"])))}</span></li>'
                       for x in xs)
        groups.append(f'<section class="lg-block" id="{lang}"><h2>{e(t("words.set_" + lang))}</h2>'
                      f'<p class="lg-quiet">{e(t("words.count", n=f"{len(xs):,}"))}</p><ul class="lg-word-index">{rows}</ul></section>')
    body = f"""
<header class="page-head"><p class="eyebrow"><a href="/explore/">{e(t("nav.explore"))}</a></p>
<h1>{e(t("words.index_heading"))}</h1><p class="dek">{e(t("words.index_dek", n=f"{len(index()):,}"))}</p>
<p class="lg-quiet">{e(t("words.source"))}</p></header>
{"".join(groups)}"""
    return B.page(lib, t("words.index_heading"), body, "/words/", current="/read/",
                  head_title=t("words.index_title"), description=t("words.index_description", n=f"{len(index()):,}"),
                  ld=(B.breadcrumbs((t("words.index_heading"), "/words/")),))


def build(lib, write, pages):
    write("/words/", words_index_page(lib))
    pages.append("/words/")
    for key in index():
        path, text = word_page(lib, key)
        write(path, text)
        pages.append(path)
