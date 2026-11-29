"""Where the library is thin: docs/coverage.json, worked out from the excerpts.

It lists, for each book with commentary, the verses no one comments on and
the verses with one voice only; for the Sunday readings (library/lectionary/
rcl.json), how many fall in a book Logia has, which Gospel readings have
fewer than four voices, and the books Logia lacks, by how many readings they
would bring in. It guides what to add next, as docs/scores.json guides the
reference finders. Nothing in it is typed.

    python3 scripts/coverage.py           # write docs/coverage.json
    python3 scripts/coverage.py --check   # fail if it is out of date
"""
import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_site as B  # noqa: E402

OUT = os.path.join(B.ROOT, "docs", "coverage.json")
VOICES = 4            # a Sunday's Gospel should have at least this many works on it


def runs(refs):
    """['MRK.1.1', 'MRK.1.2', 'MRK.1.3', 'MRK.1.7'] -> ['MRK.1.1-3', 'MRK.1.7']."""
    out = []
    for b, c, v in refs:
        if out and out[-1][0] == (b, c) and out[-1][2] == v - 1:
            out[-1][2] = v
        else:
            out.append([(b, c), v, v])
    return [f"{b}.{c}.{lo}" + (f"-{hi}" if hi != lo else "") for (b, c), lo, hi in out]


def works_on(lib, text):
    """The works with an excerpt on any part of a reading."""
    works = set()
    for book, start, end in B.parse_reading_parts(text):
        if (book, start[0]) in lib.coverage():
            works.update(w for w, _cs in B.in_passage(lib, book, start, end))
    return works


def book_of(text):
    m = re.match(r"^((?:[1-3] )?[A-Z][a-z]+(?: of [A-Z][a-z]+)*)", text)
    name = m[1] if m else text
    return B.reading_books().get(name, name)


def report(lib):
    books = {}
    have = sorted({B.ref_parts(c["start"])[0] for c in lib.comments}, key=list(lib.books).index)
    for book in have:
        none, one, total = [], [], 0
        for ch in range(1, lib.books[book]["chapters"] + 1):
            for v in B.chapter_verses(book, ch):
                total += 1
                n = len(lib.voices_on.get((book, ch, v), []))
                if n == 0:
                    none.append((book, ch, v))
                elif n == 1:
                    one.append((book, ch, v))
        books[book] = {"verses": total, "no_voice": len(none), "one_voice": len(one),
                       "no_voice_at": runs(none), "one_voice_at": runs(one)}
    days = B.sundays()["days"]
    readings, inside, missing, thin = 0, 0, Counter(), []
    for d in days:
        for kind, texts in d["readings"].items():
            for text in texts:
                readings += 1
                book = book_of(text)
                if book in books:
                    inside += 1
                else:
                    missing[lib.books[book]["en"] if book in lib.books else book] += 1
                if kind == "gospel":
                    n = len(works_on(lib, text))
                    if n < VOICES:
                        thin.append({"date": d["date"], "day": d["name"], "reading": text, "works": n})
    return {"about": "Where the library is thin (scripts/coverage.py): verses with no voice or one, by book; "
                     "the share of the Revised Common Lectionary's readings in a book Logia has; the Gospel "
                     f"readings with fewer than {VOICES} works on them; and the books Logia lacks, by how many "
                     "readings they would bring in.",
            "books": books,
            "lectionary": {"readings": readings, "in_logia": inside,
                           "share": round(inside / readings, 3) if readings else 0,
                           "books_to_add": [{"book": b, "readings": n} for b, n in missing.most_common()],
                           "thin_gospels": thin}}


def main():
    text = json.dumps(report(B.Library()), ensure_ascii=False, indent=1) + "\n"
    if "--check" in sys.argv:
        old = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if old != text:
            sys.exit("docs/coverage.json is out of date: run python3 scripts/coverage.py")
        return
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text)
    d = json.loads(text)
    print({b: (x["no_voice"], x["one_voice"]) for b, x in d["books"].items()})
    lec = d["lectionary"]
    print(lec["share"], lec["books_to_add"][:8], len(lec["thin_gospels"]))


if __name__ == "__main__":
    main()
