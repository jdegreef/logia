"""Write tests/search/queries.json: realistic things people type into Logia's
search box, each with the page the first suggestion should lead to, for
scripts/search_eval.js to measure web/logia.js against.

    python3 scripts/search_queries.py

The queries are made from the library's own names, so the answer to each is
known: references typed the many ways people type them (abbreviations, no
spaces, dots for colons, a name misspelt), commentators by name and by a
slip of the keyboard, commentators on a verse ("Calvin John 3:16"), books by
name, topics by their everyday words and as questions. Seeded, so the same
library gives the same set.
"""
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_site as B  # noqa: E402
import scripture  # noqa: E402

OUT = os.path.join(B.ROOT, "tests", "search", "queries.json")
SLIPS = {"Matthew": "Mathew", "John": "Jhon", "Psalms": "Pslams", "Genesis": "Genisis", "Romans": "Romas",
         "Revelation": "Revelations", "Ecclesiastes": "Ecclesiates", "Philippians": "Phillipians",
         "Galatians": "Galations", "Hebrews": "Hebrew", "Isaiah": "Isiah", "Proverbs": "Proverb"}
PEOPLE_SLIPS = {"Augustine": "agustine", "Calvin": "calvn", "Chrysostom": "crysostom", "Spurgeon": "spurgon",
                "Wesley": "wesly", "Bengel": "bengal", "Aquinas": "aquinus", "Lapide": "lapid"}


def main():
    rnd = random.Random(2027)
    lib = B.Library()
    rows = []

    def add(q, href, kind):
        rows.append({"q": q, "href": href, "kind": kind})
    # Where English Bibles number a chapter's verses otherwise, the box
    # takes the English number ("Psalm 46:10" is Logia's 46:11): those
    # chapters are left out, since the answer would be the English verse.
    english = B.load(os.path.join(B.ROOT, "bible", "owb", "versification.json"))["english"]
    shifted = {tuple(k.split(".")[:2]) for k in english}
    verses = [x for x in sorted(lib.voices_on) if (x[0], str(x[1])) not in shifted]
    for b, c, v in rnd.sample(verses, 220):
        names = scripture.NAMES.get(b, "").split() or [lib.books[b]["en"]]
        full, short = lib.books[b]["en"], rnd.choice(names)
        form = rnd.randrange(7)
        q = [f"{full} {c}:{v}", f"{short} {c}:{v}", f"{short.lower()} {c}.{v}",
             f"{full.lower().replace(' ', '')}{c}:{v}",
             f"{short} {c} {v}", f"{full} {c},{v}", f"{SLIPS.get(full, full)} {c}:{v}"][form]
        add(q, f"/{b.lower()}/{c}/#v{v}", "verse")
    for b, c in rnd.sample(sorted(lib.coverage()), 60):
        name = lib.books[b]["en"]
        add(rnd.choice([f"{name} {c}", f"{name.lower()} {c}"]), f"/{b.lower()}/{c}/", "chapter")
    for b in lib.books:
        add(lib.books[b]["en"], f"/{b.lower()}/", "book")
        if lib.books[b]["en"] in SLIPS:
            add(SLIPS[lib.books[b]["en"]].lower(), f"/{b.lower()}/", "book_slip")
    for a in lib.ordered_authors():
        add(a["name"], f'/commentators/{a["id"]}/', "commentator")
        last = a["name"].split()[-1]
        if last in PEOPLE_SLIPS:
            add(PEOPLE_SLIPS[last], f'/commentators/{a["id"]}/', "commentator_slip")
    works_by = {}
    for c in lib.comments:
        works_by.setdefault((lib.works[c["work"]]["author"], B.ref_parts(c["start"])[0]), (c["work"], c["start"]))
    for (aid, b), (wid, start) in rnd.sample(sorted(works_by.items()), 40):
        _b, ch, v = B.ref_parts(start)
        last = lib.authors[aid]["name"].split()[-1]
        add(f"{last} {lib.books[b]['en']} {ch}:{v}", f"/{b.lower()}/{ch}/#v{v}-{wid}", "commentator_on")
    for x in B.topics(lib):
        heading = B.t(f'topics.{x["id"]}.heading')
        words = [w.strip() for w in B.t(f'topics.{x["id"]}.words').split(",") if w.strip()]
        add(heading.lower(), f'/topics/{x["id"]}/', "topic")
        if words:
            w = rnd.choice(words)
            add(w, f'/topics/{x["id"]}/', "topic_words")
            add(f"What does the Bible say about {w}?", f'/topics/{x["id"]}/', "question")
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps({"about": "Queries for scripts/search_eval.js, made by scripts/search_queries.py from the "
                                     "library: each with the page the first suggestion should lead to.",
                            "count": len(rows), "queries": rows}, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(rows)} queries")


if __name__ == "__main__":
    main()
