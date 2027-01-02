"""Pages that gather what the library already holds under a new heading,
built by scripts/build_more.py's build():

- /people/ and /people/<id>/: the heretics, councils and writers the
  commentators name who have no commentary of their own in Logia
  (library/people.json), each page the excerpts that name them, with the
  commentator's own words round the name;
- /answers/ and /answers/<id>/: common questions, each answered only by
  excerpts chosen for it (library/answers.json). The question is Logia's
  own short wording, in i18n/<lang>.json; every answer is a commentator's.

Nothing here writes commentary. Every interface word comes from
i18n/<lang>.json through t().
"""
import json
import os
import re
from collections import OrderedDict

B = None
MIN_INDEXED = 5        # a person named in fewer excerpts than this has a page, but not for search engines
CONTEXT = 220          # letters either side of a name


def setup(module):
    global B
    B = module


def t(key, **values):
    return B.t(key, **values)


def e(text):
    return B.e(text)


def load(name):
    with open(os.path.join(B.ROOT, "library", name), encoding="utf-8") as f:
        return json.load(f)


# ---- People -------------------------------------------------------------

def around(text, start, end):
    """The sentence or so round a name, cut at words, with the name marked."""
    lo = max(0, start - CONTEXT)
    hi = min(len(text), end + CONTEXT)
    if lo:
        lo = text.find(" ", lo) + 1 or lo
    if hi < len(text):
        cut = text.rfind(" ", end, hi)
        hi = cut if cut > 0 else hi
    before, name, after = text[lo:start], text[start:end], text[end:hi]
    return (("…" if lo else "") + e(before).replace("\n\n", " ") + f"<mark>{e(name)}</mark>"
            + e(after).replace("\n\n", " ") + ("…" if hi < len(text) else ""))


def people_found(lib):
    """{person id: [(excerpt, at, end)]} in Bible order, catenas left out
    (their names are the labels of their quotations)."""
    found = OrderedDict((p["id"], []) for p in load("people.json")["people"])
    pats = {p["id"]: re.compile(p["match"]) for p in load("people.json")["people"]}
    for c in sorted(lib.comments, key=B.order_key):
        if c["work"].startswith("catena"):
            continue
        for pid, rx in pats.items():
            m = rx.search(c["text"])
            if m:
                found[pid].append((c, m.start(), m.end()))
    return found


def person_page(lib, pid, rows):
    name = t(f"people.names.{pid}")
    by = OrderedDict()
    for c, a, b in rows:
        by.setdefault(lib.works[c["work"]]["author"], []).append((c, a, b))
    order = [a["id"] for a in lib.ordered_authors() if a["id"] in by]
    blocks = ""
    for aid in order:
        au = lib.authors[aid]
        items = "".join(
            f'<li><p class="lg-people-head"><a class="lg-people-ref" href="{B.excerpt_href(lib, c)}">{e(B.scripture.label(c["start"], c["end"]))}</a>'
            f' <span class="lg-quiet">{e(lib.works[c["work"]]["title"])}</span></p><p>{around(c["text"], a, b)}</p></li>'
            for c, a, b in by[aid])
        blocks += (f'<section class="lg-people-one"><h3><a href="/commentators/{aid}/">{e(au["name"])}</a> '
                   f'<span class="lg-quiet">{e(au["dates"])} · {e(au["tradition"])}</span></h3><ul class="lg-people-list">{items}</ul></section>')
    n, m = len(rows), len(order)
    dek = t("people.page_dek", name=name, n=f"{n:,}", m=m) if m != 1 else t("people.page_dek_one", name=name, n=f"{n:,}")
    body = f"""
<article class="lg-people">
<header class="page-head"><p class="eyebrow"><a href="/people/">{e(t("people.heading"))}</a></p>
<h1>{e(name)}</h1><p class="dek">{e(dek)}</p></header>
<section class="lg-block">{blocks}</section>
<section class="lg-block"><h2>{e(t("people.how_title"))}</h2><p>{e(t("people.how"))}</p></section>
</article>"""
    path = f"/people/{pid}/"
    return B.page(lib, t("people.page_title", name=name), body, path, current="/explore/",
                  description=dek, noindex=n < MIN_INDEXED,
                  ld=(B.breadcrumbs((t("people.heading"), "/people/"), (name, path)),))


def people_index(lib, found):
    kinds = {p["id"]: p["kind"] for p in load("people.json")["people"]}
    sections = ""
    for kind in load("people.json")["kinds"]:
        rows = sorted(((len(v), pid) for pid, v in found.items() if kinds[pid] == kind and v), reverse=True)
        if not rows:
            continue
        items = "".join(f'<li><a href="/people/{pid}/">{e(t(f"people.names.{pid}"))}</a> '
                        f'<span class="lg-quiet">{e(t("people.n", n=f"{n:,}") if n != 1 else t("people.one"))}</span></li>'
                        for n, pid in rows)
        sections += (f'<section class="lg-block"><h2>{e(t(f"people.kinds_{kind}"))}</h2>'
                     f'<ul class="lg-people-index">{items}</ul></section>')
    body = f"""
<article class="lg-people">
<header class="page-head"><p class="eyebrow"><a href="/explore/">{e(t("explore.title"))}</a></p>
<h1>{e(t("people.heading"))}</h1><p class="dek">{e(t("people.dek"))}</p></header>
{sections}
<section class="lg-block"><h2>{e(t("people.how_title"))}</h2><p>{e(t("people.how"))}</p>
<p><a href="/who-names-whom/">{e(t("people.see_names"))}</a></p></section>
</article>"""
    return B.page(lib, t("people.heading"), body, "/people/", current="/explore/", description=t("people.dek"),
                  ld=(B.breadcrumbs((t("people.heading"), "/people/")),))


# ---- Answers ------------------------------------------------------------

def answers_data(lib):
    """The questions whose every excerpt is in the library, in file order."""
    held = {c["id"]: c for c in lib.comments}
    out = []
    for q in load("answers.json")["answers"]:
        cs = [held[i] for i in q["excerpts"] if i in held]
        if len(cs) == len(q["excerpts"]):
            out.append((q, cs))
    return out


def answer_page(lib, q, cs):
    question = t(f"answers.q.{q['id']}")
    items = ""
    for c in cs:
        au = lib.authors[lib.works[c["work"]]["author"]]
        items += (f'<section class="lg-answer-one" id="{e(c["id"])}"><h2><a href="/commentators/{au["id"]}/">{e(au["name"])}</a> '
                  f'<span class="lg-quiet">{e(au["dates"])} · {e(au["tradition"])}</span></h2>'
                  f'<p class="lg-quiet">{e(t("answers.on", ref=B.scripture.label(c["start"], c["end"]), work=lib.works[c["work"]]["title"]))}</p>'
                  f'<div class="lg-text">{B.verse_html(lib, c["text"], c["cites"])}</div>'
                  f'<p class="lg-quiet"><a href="{B.excerpt_href(lib, c)}">{e(t("answers.in_context"))}</a></p></section>')
    traditions = len({lib.authors[lib.works[c["work"]]["author"]]["tradition"] for c in cs})
    dek = t("answers.page_dek", n=len(cs), m=traditions)
    path = f"/answers/{q['id']}/"
    ld = {"@context": "https://schema.org", "@type": "QAPage", "mainEntity": {
        "@type": "Question", "name": question, "answerCount": len(cs),
        "suggestedAnswer": [{"@type": "Answer", "text": B.snippet(c["text"], 60),
                             "url": B.SITE_URL + B.excerpt_href(lib, c),
                             "author": {"@type": "Person", "name": lib.authors[lib.works[c["work"]]["author"]]["name"]}} for c in cs]}}
    body = f"""
<article class="lg-answers">
<header class="page-head"><p class="eyebrow"><a href="/answers/">{e(t("answers.heading"))}</a></p>
<h1>{e(question)}</h1><p class="dek">{e(dek)}</p></header>
{items}
<section class="lg-block"><h2>{e(t("answers.how_title"))}</h2><p>{e(t("answers.how"))}</p></section>
</article>"""
    return B.page(lib, question, body, path, current="/explore/", description=f"{question} {dek}",
                  ld=(B.breadcrumbs((t("answers.heading"), "/answers/"), (question, path)), ld))


def answers_index(lib, data):
    items = "".join(f'<li><a href="/answers/{q["id"]}/">{e(t(f"answers.q.{q["id"]}"))}</a> '
                    f'<span class="lg-quiet">{e(t("answers.voices", n=len(cs)))}</span></li>' for q, cs in data)
    body = f"""
<article class="lg-answers">
<header class="page-head"><p class="eyebrow"><a href="/explore/">{e(t("explore.title"))}</a></p>
<h1>{e(t("answers.heading"))}</h1><p class="dek">{e(t("answers.dek"))}</p></header>
<section class="lg-block"><ul class="lg-people-index">{items}</ul></section>
<section class="lg-block"><h2>{e(t("answers.how_title"))}</h2><p>{e(t("answers.how"))}</p></section>
</article>"""
    return B.page(lib, t("answers.heading"), body, "/answers/", current="/explore/", description=t("answers.dek"),
                  ld=(B.breadcrumbs((t("answers.heading"), "/answers/")),))


def build(lib, page_at):
    found = people_found(lib)
    page_at("/people/", people_index(lib, found))
    for pid, rows in found.items():
        if rows:
            page_at(f"/people/{pid}/", person_page(lib, pid, rows))
    data = answers_data(lib)
    if data:
        page_at("/answers/", answers_index(lib, data))
        for q, cs in data:
            page_at(f"/answers/{q['id']}/", answer_page(lib, q, cs))
