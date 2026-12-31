"""The pages and pieces of design round nine, built by scripts/build_site.py:

- a seal for every book, a rosette of its chapters (/seals/<book>.svg), and
  the opening of a book page as a printed book opens;
- Logia's sister sites: "Carry on with this verse" on verse pages, a
  commentator's books at Ochorus, a topic's questions at Evangelia, the line
  in the footer and /family/ (library/family.json, scripts/import_family.py);
- /tonight/, a whole homily to fit the time there is; /holy-week/, the week
  day by day; /in-order/, a game of putting voices in the order they lived;
- the lines of /follow/<commentator>.json for the voices a reader follows;
- who names whom, drawn as arcs, and an era page's opening.

Every word on these pages comes from i18n/<lang>.json through t(); every
excerpt, date and count from the library, copied as it reads. Nothing here
writes commentary. As in build_more.py, the functions take build_site as B.
"""
import datetime
import functools
import json
import math
import os
from collections import Counter
from urllib.parse import urlencode

B = None

OCHORUS = "https://ochorus.com"
EVANGELIA = "https://evangelia.life"
TAKE_ROOT = "https://takeroot.bible"
OBSERVER = "https://church.observer"


def setup(module):
    global B
    B = module


def t(key, **values):
    return B.t(key, **values)


def e(text):
    return B.e(text)


def dumps(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


@functools.lru_cache(maxsize=1)
def family():
    return B.load(os.path.join(B.ROOT, "library", "family.json"))


@functools.lru_cache(maxsize=1)
def family_links():
    return B.load(os.path.join(B.ROOT, "library", "family_links.json"))


def out_link(href, text, attrs=""):
    return f'<a href="{e(href)}" rel="noopener"{attrs}>{text}</a>'


# --- A seal for every book ---------------------------------------------------------

# The era colours of web/logia.css (--lg-era-0 to 4) before they are mixed
# with the text's colour: a picture in a file cannot read the page's theme.
SEAL_COLOURS = ("#b27a12", "#8a4fb0", "#18877f", "#2f72b4", "#c2452f")


@functools.lru_cache(maxsize=None)
def seal_petals(lib, book):
    """[(excerpts that begin in the chapter, the era with the most of them or None)], one a chapter."""
    n, eras = Counter(), {}
    for c in lib.comments_in_book(book):
        ch = B.ref_parts(c["start"])[1]
        n[ch] += 1
        eras.setdefault(ch, Counter())[B.ERAS.index(lib.author_of(c["work"])["era"])] += 1
    return [(n[ch], min(eras[ch], key=lambda k: (-eras[ch][k], k)) if n[ch] else None)
            for ch in range(1, lib.books[book]["chapters"] + 1)]


def seal_shapes(lib, book, inline):
    petals = seal_petals(lib, book)
    peak = max((n for n, _e in petals), default=0) or 1
    out = []
    for i, (n, era) in enumerate(petals):
        turn = f'transform="rotate({360 * i / len(petals):.1f})"'
        if not n:
            out.append(f'<circle cy="-20" r="1" {turn}/>')
            continue
        r = 24 + 22 * math.sqrt(n / peak)
        w = min(8.0, math.pi * r / len(petals) * .9)
        mid = (13 + r) / 2
        paint = f'class="lg-era-{era}"' if inline else f'fill="{SEAL_COLOURS[era]}"'
        out.append(f'<path d="M0-13C{w:.1f}-{mid:.0f} {w:.1f}-{r:.0f} 0-{r:.0f}C-{w:.1f}-{r:.0f}-{w:.1f}-{mid:.0f} 0-13Z" {paint} {turn}/>')
    return "".join(out)


def seal_svg(lib, book):
    """/seals/<book>.svg: a petal a chapter, longer where more was written on
    it, in the colour of the era that wrote most."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-50 -50 100 100"><g fill="#9a8f7e" fill-opacity=".85">'
            f'{seal_shapes(lib, book, False)}</g><circle r="9" fill="none" stroke="#b27a12" stroke-width="1.5"/></svg>\n')


def seal_img(book, size=44):
    return f'<img class="lg-seal" src="/seals/{book.lower()}.svg" width="{size}" height="{size}" alt="" loading="lazy" decoding="async">'


# --- A book opens ------------------------------------------------------------------

def best_quote(lib, comments, hi=40):
    """A sentence copied from the first of these excerpts that has one that stands alone, with its excerpt."""
    for c in comments:
        q = B.quote_of(c, hi=hi)
        if q:
            return q, c
    return None


def book_opening(lib, book):
    """The top of a book's page: its seal, its first words, and the first
    voice that speaks on them."""
    mine = lib.comments_in_book(book)
    if not mine:
        return ""
    name = lib.books[book]["en"]
    ch, v, words = 1, 1, ""
    plain = B.chapter_plain(book, 1)
    for v in sorted(plain):
        if plain[v]:
            words = plain[v]
            break
    first = sorted((c for c in mine if B.ref_parts(c["start"])[1] == 1), key=B.order_key)
    got = best_quote(lib, first)
    voice = ""
    if got:
        a = lib.author_of(got[1]["work"])
        voice = (f'<figure class="lg-opening-voice lg-era-{B.ERAS.index(a["era"])}"><blockquote><p>{B.in_quotes(got[0])}</p></blockquote>'
                 f'<figcaption><a href="{B.excerpt_href(lib, got[1])}">{e(a["name"])}</a> <span>{e(a["dates"])} · '
                 f'{e(B.scripture.label(got[1]["start"], got[1]["end"]))}</span></figcaption></figure>')
    seal = (f'<figure class="lg-opening-seal"><svg viewBox="-50 -50 100 100" role="img" aria-label="{e(t("seal.alt", book=name))}">'
            f'{seal_shapes(lib, book, True)}<circle class="lg-opening-eye" r="9"/></svg><figcaption>{e(t("seal.note"))}</figcaption></figure>')
    return (f'<section class="lg-opening" aria-label="{e(t("opening.label", book=name))}">{seal}<div>'
            f'<p class="lg-opening-text">{e(words)}</p><p class="lg-opening-ref"><a href="{B.chapter_url(book, ch)}#v{v}">'
            f'{e(B.verse_ref(lib, book, ch, v))}</a></p>{voice}</div></section>')


# --- Sister sites ------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def sermons_by_chapter():
    out = {}
    for s in family()["sermons"]:
        for lo, hi in s["on"]:
            b, c, v = B.ref_parts(lo)
            _b, ec, ev = B.ref_parts(hi)
            for ch in range(c, ec + 1):
                out.setdefault((b, ch), []).append(((c, v), (ec, ev), s))
    return out


SERMONS_SHOWN = 4


def sermons_on(book, chapter, verse):
    """Ochorus's sermons whose text includes the verse, the closest texts first."""
    here = [(hi[0] - lo[0], hi[1] - lo[1], s["title"], s) for lo, hi, s in sermons_by_chapter().get((book, chapter), [])
            if lo <= (chapter, verse) <= hi]
    return [x[3] for x in sorted(here, key=lambda x: x[:3])]


def take_root_url(book, chapter, verse):
    """Take Root's page for learning a verse, as the Open Word Bible links it (its web/site.js)."""
    return f"{TAKE_ROOT}/memorize?" + urlencode({"translation": f"owb-{B.LANG}", "book": book, "chapter": chapter, "verse": verse})


def carry_on(lib, book, chapter, verse, ref):
    """The end of a verse page: where to go with this verse on Logia's sister sites."""
    chapter_name = f'{B.cname(lib, book)} {chapter}'
    url = B.chapter_url(book, chapter)
    rows = [(t("family.owb"), out_link(B.OWB_SITE + url, e(t("carry.read", ref=chapter_name))), ""),
            (t("family.takeroot"), out_link(take_root_url(book, chapter, verse), e(t("carry.learn", ref=ref))), "")]
    langs = family()["languages"]
    codes = langs["chapters"].get(f"{book}.{chapter}", langs["all"])
    if codes:
        links = " ".join(f'<a href="{B.OWB_SITE}/{c}{url}" hreflang="{c}" lang="{c}" rel="noopener">{e(langs["names"][c])}</a>' for c in codes)
        rows[0] = (*rows[0][:2], f'<details class="lg-carry-langs"><summary>{e(t("carry.languages", n=len(codes)))}</summary><p>{links}</p></details>')
    preached = sermons_on(book, chapter, verse)
    if preached:
        items = "".join(f'<li>{out_link(f"{OCHORUS}/sermons/{s['slug']}/", e(s["title"]))} <span class="lg-quiet">{e(s["by"])} · {e(s["ref"])}</span></li>'
                        for s in preached[:SERMONS_SHOWN])
        rows.append((t("family.ochorus"), e(t("carry.preached")), f"<ul>{items}</ul>"))
    topics = [x for x in B.topics_on_verse(lib).get((book, chapter, verse), []) if family_links()["topics"].get(x)]
    asked = [q for x in topics for q in family_links()["topics"][x]]
    if asked:
        items = "".join(f"<li>{question_link(q)}</li>" for q in list(dict.fromkeys(asked))[:3])
        rows.append((t("family.evangelia"), e(t("carry.asked")), f"<ul>{items}</ul>"))
    cells = "".join(f'<li><b>{e(site)}</b><div>{lead}{more}</div></li>' for site, lead, more in rows)
    return (f'<section class="lg-block lg-carry" id="carry-on"><h2>{e(t("carry.heading"))}</h2>'
            f'<p class="lg-quiet">{e(t("carry.note"))}</p><ul class="lg-carry-rows">{cells}</ul></section>')


def question_link(slug):
    return out_link(f"{EVANGELIA}/questions/{slug}/", e(family()["questions"][slug]))


def author_books(lib, aid):
    """On a commentator's page: their other books, and their page, at Ochorus."""
    slug = family_links()["authors"].get(aid)
    if not slug:
        return ""
    books = family()["books"].get(aid, [])
    name = B.short_name(lib.authors[aid])
    preached = sum(1 for s in family()["sermons"] if s["author"] == slug)
    items = "".join(f"<li>{out_link(f'{OCHORUS}/books/{x["slug"]}/', f'<b>{e(x["title"])}</b>')}</li>" for x in books[:12])
    more = t("carry.author_all_sermons", name=name, n=preached) if preached > 1 else t("carry.author_all", name=name)
    return (f'<section class="lg-block" id="ochorus"><h2>{e(t("carry.author", name=name))}</h2>'
            f'<p class="lg-quiet">{e(t("carry.author_note", name=name))}</p><ul class="lg-related">{items}</ul>'
            f'<p>{out_link(f"{OCHORUS}/authors/{slug}/", f"{e(more)} {B.icon("arrow", 15)}", attrs=" class=lg-more")}</p></section>')


def topic_questions(tid):
    qs = family_links()["topics"].get(tid, [])
    if not qs:
        return ""
    items = "".join(f"<li>{question_link(q)}</li>" for q in qs)
    return (f'<section class="lg-block lg-carry" id="asked"><h2>{e(t("carry.topic"))}</h2><p class="lg-quiet">{e(t("carry.topic_note"))}</p>'
            f'<ul>{items}</ul></section>')


def sites():
    return (("owb", B.OWB_SITE + "/"), ("ochorus", OCHORUS + "/"), ("evangelia", EVANGELIA + "/"), ("takeroot", TAKE_ROOT + "/"), ("observer", OBSERVER + "/"))


def footer_line():
    links = " ".join(out_link(href, e(t(f"family.{k}"))) for k, href in sites())
    return f'<p class="lg-foot-links lg-foot-family"><a href="/family/">{e(t("family.footer"))}</a> {links}</p>'


def family_page(lib):
    d = family()
    facts = {"owb": t("family.owb_fact", n=len(d["languages"]["names"]) + 1), "ochorus": t("family.ochorus_fact", n=len(d["sermons"]), k=len(family_links()["authors"])),
             "evangelia": t("family.evangelia_fact", n=len(d["questions"])), "takeroot": t("family.takeroot_fact"), "observer": t("family.observer_fact")}
    tries = {"owb": (B.OWB_SITE + "/jhn/3/", t("family.owb_try")), "ochorus": (OCHORUS + "/sermons/", t("family.ochorus_try")),
             "evangelia": (EVANGELIA + "/questions/", t("family.evangelia_try")),
             "takeroot": (take_root_url("JHN", 3, 16), t("family.takeroot_try")), "observer": (OBSERVER + "/", t("family.observer_try"))}
    cards = "".join(
        f'<li class="lg-family-card"><h2>{out_link(href, e(t(f"family.{k}")))}</h2><p>{e(t(f"family.{k}_text"))}</p>'
        f'<p class="lg-quiet">{e(facts[k])}</p><p>{out_link(tries[k][0], f"{e(tries[k][1])} {B.icon("arrow", 14)}", " class=lg-more")}</p></li>' for k, href in sites())
    sample = carry_on(lib, "JHN", 3, 16, B.verse_ref(lib, "JHN", 3, 16)) if ("JHN", 3, 16) in lib.voices_on else ""
    body = f"""
<header class="page-head"><p class="eyebrow"><a href="/about/">{e(t("nav.about"))}</a></p>
<h1>{e(t("family.heading"))}</h1><p class="dek">{e(t("family.dek"))}</p></header>
<ul class="lg-family">{cards}</ul>
<section class="lg-block"><h2>{e(t("family.example"))}</h2><p class="lg-quiet">{e(t("family.example_note"))}</p></section>{sample}"""
    return B.page(lib, t("family.heading"), body, "/family/", current="/about/", description=t("family.description"),
                  ld=(B.breadcrumbs((t("nav.about"), "/about/"), (t("family.heading"), "/family/")),))


# --- More to do with a verse (web/logia-do.js) --------------------------------------

DO_TOOLS = ("weave", "centuries", "write", "large", "pass", "sheet")


def do_bar(ref, book, voices_n):
    """The ways to take part on a verse page. The script and styles behind
    them (logia-do.js, logia-do.css) are fetched only when one is chosen."""
    tools = [k for k in DO_TOOLS if voices_n > 1 or k in ("write", "large", "sheet")]
    buttons = "".join(f'<li><button type="button" data-do="{k}"><b>{e(t(f"do.{k}"))}</b> <span>{e(t(f"do.{k}_note"))}</span></button></li>' for k in tools)
    return (f'<details class="lg-dobar" data-do-js="{B.asset("logia-do.js")}" data-do-css="{B.asset("logia-do.css")}" data-ref="{e(ref)}" '
            f'data-seal="/seals/{book.lower()}.svg" data-failed="{e(t("do.failed"))}" hidden><summary>{e(t("do.heading"))}</summary>'
            f'<ul>{buttons}</ul><p class="lg-quiet" role="status"></p></details>')


# --- /tonight/ -----------------------------------------------------------------------

def tonight_texts(lib):
    """Each whole homily, tractate or lecture: who, what, on which verses, how long and how it opens."""
    out = []
    for wid in lib.ordered_works():
        w, a = lib.works[wid], lib.author_of(wid)
        for x in lib.texts.get(wid, []):
            paras = B.text_body(x)
            first = next((p["text"] for p in paras if len(p["text"]) >= 60), "")
            if not first:
                continue
            minutes = max(1, round(sum(len(p["text"].split()) for p in x["paragraphs"]) / B.WORDS_PER_MINUTE))
            out.append({"a": a["name"], "d": a["dates"], "e": B.ERAS.index(a["era"]), "t": f'{w["title"]}, {B.locus_label(w, x["locus"])}',
                        "r": B.scripture.label(x["verses"]["start"], x["verses"]["end"]), "m": minutes,
                        "o": B.snippet(B.PARA_NUM.sub("", first, count=1), 24), "h": f"/works/{wid}/{x['locus']}/"})
    return out


def day_number(day=None):
    return ((day or datetime.date.today()) - B.VOTD_EPOCH).days


def tonight_card(x):
    return (f'<article class="lg-tonight-card lg-era-{x["e"]}"><p class="lg-tonight-min"><b>{x["m"]}</b> {e(t("tonight.minutes"))}</p>'
            f'<div><h2><a href="{x["h"]}">{e(x["t"])}</a></h2><p class="lg-quiet">{e(x["a"])} ({e(x["d"])}) · {e(x["r"])}</p>'
            f'<p class="lg-tonight-open">{e(x["o"])}</p><p><a class="button" href="{x["h"]}">{e(t("tonight.read"))}</a></p></div></article>')


# The step from one evening's homily to the next: a prime, so that neighbours
# in the list (one preacher's homilies in order) are not neighbours in time.
STRIDE = 211


def tonight_page(lib, texts):
    pick = texts[day_number() * STRIDE % len(texts)]
    ui = {k: t("tonight." + k) for k in ("minutes", "read", "none")}
    times = "".join(f'<button type="button" data-max="{m}" aria-pressed="{"true" if not m else "false"}">{e(t("tonight.up_to", n=m) if m else t("tonight.any"))}</button>'
                    for m in (0, 10, 20, 40))
    body = f"""
<header class="page-head"><p class="eyebrow"><a href="/plans/">{e(t("nav.plans"))}</a></p>
<h1>{e(t("tonight.heading"))}</h1><p class="dek">{e(t("tonight.dek", n=f"{len(texts):,}"))}</p></header>
<div id="tonight-app" data-ui="{e(dumps(ui))}" data-epoch="{B.VOTD_EPOCH.isoformat()}" data-stride="{STRIDE}">
<div class="lg-tonight-times" role="group" aria-label="{e(t("tonight.time"))}" hidden><span>{e(t("tonight.time"))}</span>{times}</div>
<div class="lg-tonight-out" aria-live="polite">{tonight_card(pick)}</div>
<p><button type="button" class="button ghost lg-tonight-next" hidden>{e(t("tonight.another"))}</button></p></div>
<p class="lg-quiet">{e(t("tonight.how"))}</p>"""
    return B.page(lib, t("tonight.heading"), body, "/tonight/", current="/read/", description=t("tonight.description"),
                  ld=(B.breadcrumbs((t("nav.plans"), "/plans/"), (t("tonight.heading"), "/tonight/")),))


# --- /holy-week/ ---------------------------------------------------------------------

HOLY_WEEK = (("palm-sunday", "JHN.12.12", "JHN.12.19", -7), ("monday", "MRK.11.15", "MRK.11.19", -6), ("tuesday", "MAT.22.34", "MAT.22.40", -5),
             ("wednesday", "MAT.26.6", "MAT.26.16", -4), ("thursday", "JHN.13.1", "JHN.13.17", -3), ("friday", "JHN.19.16", "JHN.19.30", -2),
             ("saturday", "MAT.27.57", "MAT.27.66", -1), ("easter", "JHN.20.1", "JHN.20.18", 0))


def holy_week_page(lib):
    today = datetime.date.today()
    easter = next(d for d in (B.easter_day(today.year), B.easter_day(today.year + 1)) if d >= today)
    items = [{"key": k, "start": s, "end": x} for k, s, x, _d in HOLY_WEEK]
    blocks, toc, total, _works = B.collection_items(lib, "holy_week", items)
    dated = []
    for block, (_k, _s, _x, off) in zip(blocks, HOLY_WEEK):
        day = easter + datetime.timedelta(days=off)
        dated.append(block.replace('<p class="lg-vmeta">', f'<p class="lg-vmeta"><time datetime="{day.isoformat()}">{e(B.day_label(day.isoformat()))}</time> · ', 1))
    body = f"""
<article class="lg-verse lg-collection lg-holy">
<header class="page-head"><p class="eyebrow"><a href="/readings/">{e(t("occasions.eyebrow"))}</a></p>
<h1>{e(t("holy_week.heading"))}</h1><p class="dek">{e(t("holy_week.dek"))}</p>
<nav class="lg-chbar" aria-label="{e(t("verse.contents"))}">{"".join(toc)}</nav></header>
<section class="lg-block lg-holy-days" id="items"><h2>{e(t("holy_week.days"))}</h2>{"".join(dated)}</section>
<p class="lg-quiet">{e(t("holy_week.note"))}</p><p class="lg-quiet">{e(t("collection.how", n=total))}</p>
</article>"""
    return B.page(lib, t("holy_week.heading"), body, "/holy-week/", current="/read/", description=t("holy_week.description"),
                  ld=(B.breadcrumbs((t("occasions.eyebrow"), "/readings/"), (t("holy_week.heading"), "/holy-week/")),))


# --- /in-order/ ------------------------------------------------------------------------

ORDER_VOICES, ORDER_ROUNDS, ORDER_APART = 4, 240, 60


def order_rounds(lib):
    """Verses with four voices who lived at least ORDER_APART years apart,
    each with a sentence copied from what they say on that verse alone."""
    on = {}
    for c in lib.comments:
        if c["start"] == c["end"]:
            on.setdefault(c["start"], []).append(c)
    loved = set(B.NAMES["loved"])
    out = []
    for ref in sorted(on, key=lambda r: (r not in loved, -len({c["work"] for c in on[r]}), B.scripture.parse(r))):
        voices, years = [], []
        for c in sorted(on[ref], key=lambda c: (B.born(lib.author_of(c["work"])), c["id"])):
            a = lib.author_of(c["work"])
            if years and B.born(a) - years[-1] < ORDER_APART:
                continue
            q = B.quote_of(c, hi=40)
            if q:
                voices.append({"n": a["name"], "d": a["dates"], "e": B.ERAS.index(a["era"]), "q": q, "h": B.excerpt_href(lib, c)})
                years.append(B.born(a))
        if len(voices) >= ORDER_VOICES:
            step = (len(voices) - 1) / (ORDER_VOICES - 1)
            b, ch, v = B.ref_parts(ref)
            out.append({"r": B.verse_ref(lib, b, ch, v), "h": B.verse_url(b, ch, v), "t": B.chapter_plain(b, ch).get(v, ""),
                        "v": [voices[round(i * step)] for i in range(ORDER_VOICES)]})
        if len(out) == ORDER_ROUNDS:
            break
    return out


def order_page(lib):
    ui = B.CATALOG["in_order"]["ui"]
    body = f"""
<header class="page-head"><p class="eyebrow"><a href="/explore/">{e(t("nav.explore"))}</a></p>
<h1>{e(t("in_order.heading"))}</h1><p class="dek">{e(t("in_order.dek"))}</p></header>
<div class="lg-order" id="order-app" data-ui="{e(json.dumps(ui, ensure_ascii=False))}"><noscript><p>{e(t("quiz.noscript"))}</p></noscript></div>
<p><a class="lg-more" href="/quiz/">{e(t("quiz.heading"))} {B.icon("arrow", 15)}</a></p>"""
    return B.page(lib, t("in_order.heading"), body, "/in-order/", current="/explore/", description=t("in_order.description"),
                  ld=(B.breadcrumbs((t("nav.explore"), "/explore/"), (t("in_order.heading"), "/in-order/")),))


# --- Following a voice -----------------------------------------------------------------

def follow_button(author, pool):
    """On a commentator's page: follow them, to meet a line of theirs on the
    home page each day (kept on the device; web/logia-people.js)."""
    if len(pool) < 7:
        return ""
    name = B.short_name(author)
    return (f'<p class="lg-follow-row"><button type="button" class="button ghost" data-follow="{author["id"]}" aria-pressed="false" '
            f'data-on="{e(t("follow.on", name=name))}" data-off="{e(t("follow.off", name=name))}" hidden>{e(t("follow.off", name=name))}</button> '
            f'<span class="lg-quiet">{e(t("follow.note"))}</span></p>')


def home_follow():
    return (f'<section class="lg-block lg-following" aria-labelledby="h-follow" data-epoch="{B.VOTD_EPOCH.isoformat()}" hidden>'
            f'<h2 id="h-follow">{e(t("follow.heading"))}</h2><ul></ul></section>')


# --- Who names whom, drawn ---------------------------------------------------------------

ARCS_SHOWN = 60


def name_arcs(lib, pairs):
    """The commentators in the order they were born, on one line, with an arc
    from each to the earlier ones they name, wider the more often; the names
    under it are links. The same counts are in words below it."""
    top = sorted(((len(cs), a, b) for (a, b), cs in pairs.items() if a != b), reverse=True)[:ARCS_SHOWN]
    if not top:
        return ""
    used = {x for _n, a, b in top for x in (a, b)}
    people = sorted((a for a in lib.authors.values() if a["id"] in used), key=B.born)
    gap, left = 32, 20
    at = {a["id"]: left + i * gap for i, a in enumerate(people)}
    width = left * 2 + gap * (len(people) - 1)
    height = width / 2 * .62
    peak = top[0][0]
    arcs = []
    for n, a, b in reversed(top):
        x, y = sorted((at[a], at[b]))
        r = (y - x) / 2
        tip = t("arcs.arc", a=lib.authors[a]["name"], b=lib.authors[b]["name"], n=f"{n:,}")
        arcs.append(f'<path class="lg-era-{B.ERAS.index(lib.authors[a]["era"])}" d="M{x} {height:.0f}A{r:.0f} {r * .62:.0f} 0 0 1 {y} {height:.0f}" '
                    f'stroke-width="{1 + 7 * math.sqrt(n / peak):.1f}"><title>{e(tip)}</title></path>')
    names = "".join(f'<a href="#n-{a["id"]}" aria-label="{e(a["name"])}" class="lg-era-{B.ERAS.index(a["era"])}"><circle cx="{at[a["id"]]}" cy="{height:.0f}" r="4"/>'
                    f'<text transform="translate({at[a["id"]] + 4} {height + 14:.0f}) rotate(-60)" text-anchor="end">{e(B.short_name(a))}</text></a>'
                    if any(x == a["id"] for (x, _b) in pairs) else
                    f'<g class="lg-era-{B.ERAS.index(a["era"])}"><circle cx="{at[a["id"]]}" cy="{height:.0f}" r="4"/>'
                    f'<text transform="translate({at[a["id"]] + 4} {height + 14:.0f}) rotate(-60)" text-anchor="end">{e(B.short_name(a))}</text></g>'
                    for a in people)
    return (f'<section class="lg-block" id="picture"><h2>{e(t("arcs.heading"))}</h2><p class="lg-quiet">{e(t("arcs.note", n=len(top)))}</p>'
            f'<figure class="lg-arcs" tabindex="0" aria-label="{e(t("arcs.heading"))}"><svg viewBox="0 0 {width} {height + 104:.0f}" style="min-width:{width}px">'
            f'<g class="lg-arcs-lines" aria-hidden="true">{"".join(arcs)}</g>{names}</svg></figure></section>')


# --- An era's room --------------------------------------------------------------------------

def era_room(lib, era, people, comments):
    """The opening of an era's page: from its first birth to its last death, its people's lives on one
    line, and a sentence from three of them."""
    k = B.ERAS.index(era)
    a0, b0 = min(B.born(a) for a in people), max(a["died"] for a in people)
    lives = "".join(f'<li style="--l:{100 * (B.born(a) - a0) / (b0 - a0):.1f}%;--w:{max(1.0, 100 * (a["died"] - B.born(a)) / (b0 - a0)):.1f}%">'
                    f'<a href="/commentators/{a["id"]}/" title="{e(a["name"])}, {e(a["dates"])}"><i></i><span>{e(B.short_name(a))}</span></a></li>'
                    for a in sorted(people, key=B.born))
    quotes, seen = "", set()
    for c in sorted(comments, key=lambda c: (-len(lib.voices_on.get(B.ref_parts(c["start"]), [])), B.order_key(c))):
        a = lib.author_of(c["work"])
        if a["id"] in seen:
            continue
        q = B.quote_of(c, lo=8, hi=32)
        if q:
            seen.add(a["id"])
            quotes += (f'<figure><blockquote><p>{B.in_quotes(q)}</p></blockquote><figcaption><a href="{B.excerpt_href(lib, c)}">'
                       f'{e(B.short_name(a))}</a> · {e(B.scripture.label(c["start"], c["end"]))}</figcaption></figure>')
        if len(seen) == 3:
            break
    return (f'<section class="lg-room lg-era-{k}" aria-label="{e(t("room.label", era=t("era.in." + era)))}"><p class="lg-room-years" aria-hidden="true">{a0}<span>–</span>{b0}</p>'
            f'<h2 class="label">{e(t("room.lives"))}</h2><ol class="lg-room-lives">{lives}</ol><div class="lg-room-quotes">{quotes}</div></section>')


def key_verse(items):
    """A topic's verse, set large under its title: the first of its passages that is a single verse."""
    for x in items:
        if x["start"] == x["end"]:
            b, c, v = B.ref_parts(x["start"])
            text = B.chapter_plain(b, c).get(v, "")
            if text:
                return (f'<figure class="lg-keyverse"><blockquote><p>{e(text)}</p></blockquote>'
                        f'<figcaption><a href="{B.verse_url(b, c, v)}">{e(B.scripture.label(x["start"], x["end"]))}</a></figcaption></figure>')
    return ""


def build(lib, write, pages):
    def page_at(path, text):
        write(path, text)
        pages.append(path)
    for book in dict.fromkeys(b for b, _c in sorted(lib.coverage())):
        write(f"/seals/{book.lower()}.svg", seal_svg(lib, book))
    page_at("/family/", family_page(lib))
    texts = tonight_texts(lib)
    if texts:
        write("/tonight.json", dumps(texts))
        page_at("/tonight/", tonight_page(lib, texts))
    page_at("/holy-week/", holy_week_page(lib))
    write("/in-order.json", dumps(order_rounds(lib)))
    page_at("/in-order/", order_page(lib))
    for a in lib.authors.values():
        pool = B.own_words(lib, a)
        if len(pool) >= 7:
            write(f"/follow/{a['id']}.json", dumps({"name": a["name"], "dates": a["dates"], "era": B.ERAS.index(a["era"]), "quotes": pool}))
