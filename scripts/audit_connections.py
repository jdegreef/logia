"""Read the whole library for links between texts that no one has marked, and
write them to library/audits/ (docs/audits.md explains each list).

    python3 scripts/audit_connections.py             # both lists
    python3 scripts/audit_connections.py scripture   # scripture.json only
    python3 scripts/audit_connections.py disagreements

Like scripts/audit_library.py it changes nothing in the library: each entry
is a lead for a person to check, with the words that make the link copied
from the excerpt as it reads.

- quotations.json: one commentator quoting another without saying so, found
  as a run of at least 11 words that two authors share and that is not
  Scripture in any of the English Bibles in scripts/bibles.py. Henry quoting
  a sentence of Chrysostom's, Ryle quoting Henry. The Catena's quotations are
  left out: scripts/find_refs.py traces those (library/quotations/). The
  quoted side may be an excerpt or a paragraph of a whole text
  (library/texts/), so a quotation of a homily Logia does not excerpt is
  found too. Whoever died later is taken to be quoting.
- scripture.json: Scripture an excerpt quotes, at least 8 words of one verse
  in the KJV, the Revised (American Standard) Version, the Douay-Rheims or
  the Open Word Bible, where the excerpt neither sits on that verse nor cites
  it (library/citations/). Each could become a citation once a person has
  checked it.
- disagreements.json: passages where commentators of different families of
  tradition (library/families.json) argue against another church's reading
  in so many words ("the Papists", "the Calvinists", "transubstantiation",
  "justified by faith alone"), ranked by how many families take part, as
  candidates for new /differ/ pages. Passages that already have a page are
  left out. A person decides whether the churches really read it
  differently, and writes nothing on the page but its framing note.
"""
import collections
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_library as A  # noqa: E402
import bibles  # noqa: E402

ROOT = A.ROOT
WORD = re.compile(r"[A-Za-z]+")
SHINGLE = 8          # words in a shingle for quotations
MIN_SHARED = 4       # shared shingles: a run of 11 words or more
MAX_AUTHORS = 3      # a run in more authors than this is a proverb or a text they all quote
MAX_DOCS = 8
VERSE_GRAM = 6       # words in a gram for Scripture
VERSE_RUN = 8        # words of one verse in a row
CATENAS = {"catena", "catena-matthew", "catena-mark", "catena-luke"}


def write(name, data, rows):
    """Like audit_library.write, with one row to a line so the list diffs well."""
    head = json.dumps({k: v for k, v in data.items() if k != rows}, ensure_ascii=False, indent=1)[:-2]
    body = ",\n".join(" " + json.dumps(r, ensure_ascii=False) for r in data[rows])
    os.makedirs(A.OUT, exist_ok=True)
    with open(os.path.join(A.OUT, name), "w", encoding="utf-8") as f:
        f.write(f'{head},\n "{rows}": [\n{body}\n ]\n}}\n')


def tokens(text):
    """[(word, start, end)] lower-cased, with where each word is in the text."""
    return [(m.group(0).lower(), m.start(), m.end()) for m in WORD.finditer(text)]


def grams(ws, n):
    return [hash(" ".join(ws[i:i + n])) for i in range(len(ws) - n + 1)]


def meta():
    works = {w["id"]: w for w in map(A.load, glob.glob(os.path.join(ROOT, "library", "works", "*.json")))}
    authors = {a["id"]: a for a in map(A.load, glob.glob(os.path.join(ROOT, "library", "authors", "*.json")))}
    return works, authors


def scripture_fives():
    """Hashes of every five words in a row in any of the Bibles."""
    out = set()
    rows = [t for name in bibles.VERSIONS for _r, t in bibles.verses(name)] + [t for _r, t in bibles.owb()]
    for text in rows:
        ws = [w for w, _s, _e in tokens(text)]
        out.update(grams(ws, 5))
    return out


def documents():
    """[(id, work, text)]: every excerpt (corrections applied) and every
    paragraph of the whole texts, whose ids are '<work>/<locus>#<paragraph>'."""
    docs = [(e["id"], w, t) for w, e, t in A.excerpts() if w not in CATENAS]
    for p in sorted(glob.glob(os.path.join(ROOT, "library", "texts", "*", "*.json"))):
        d = A.load(p)
        for para in d["paragraphs"]:
            if para.get("excerpts"):
                continue  # the excerpt itself is already in the list
            docs.append((f"{d['work']}/{d['locus']}#{para['id']}", d["work"], para["text"]))
    return docs


def longest_run(toks, other):
    """The longest run of the words in toks that is also in other (a string of
    words with a space either side): (start, end) into toks."""
    best = (0, 0)
    i = 0
    while i < len(toks) - SHINGLE + 1:
        j = i + SHINGLE
        if " " + " ".join(w for w, _s, _e in toks[i:j]) + " " in other:
            while j < len(toks) and " " + " ".join(w for w, _s, _e in toks[i:j + 1]) + " " in other:
                j += 1
            if j - i > best[1] - best[0]:
                best = (i, j)
            i = j
        else:
            i += 1
    return best


def quotations(docs, fives, works):
    author = {}
    for w in works.values():
        author[w["id"]] = w["author"]
    toks = [tokens(t) for _i, _w, t in docs]
    kept = []
    owners = collections.defaultdict(set)
    for n, (_i, w, _t) in enumerate(docs):
        ws = [x for x, _s, _e in toks[n]]
        # A word is Scripture's when five words in a row round it are in a
        # Bible; a shingle half of whose words are is left out, so a verse
        # quoted with a word changed ("our sakes" for "your sakes") is too.
        bib = [False] * len(ws)
        for k, h in enumerate(grams(ws, 5)):
            if h in fives:
                bib[k:k + 5] = [True] * 5
        gs = [h for k, h in enumerate(grams(ws, SHINGLE)) if sum(bib[k:k + SHINGLE]) * 2 < SHINGLE]
        kept.append(gs)
        a = author.get(w, w)
        for h in set(gs):
            owners[h].add(a)
    shared = {h for h, s in owners.items() if 2 <= len(s) <= MAX_AUTHORS}
    del owners
    where = collections.defaultdict(list)
    for n, gs in enumerate(kept):
        for h in set(gs):
            if h in shared:
                where[h].append(n)
    pairs = collections.Counter()
    for ns in where.values():
        if len(ns) > MAX_DOCS:
            continue
        for a in ns:
            for b in ns:
                if a < b and author.get(docs[a][1]) != author.get(docs[b][1]):
                    pairs[(a, b)] += 1
    return toks, pairs


def write_quotations(docs, toks, pairs, works, authors):
    def died(n):
        a = authors.get(works.get(docs[n][1], {}).get("author"), {})
        return a.get("died") or 0

    out = []
    for (a, b), shared in pairs.items():
        if shared < MIN_SHARED:
            continue
        # The later writer quotes; an excerpt quotes rather than a whole-text paragraph.
        q, s = (a, b) if (died(a), "/" not in docs[a][0]) >= (died(b), "/" not in docs[b][0]) else (b, a)
        if "/" in docs[q][0]:
            continue
        other = " " + " ".join(w for w, _s, _e in toks[s]) + " "
        i, j = longest_run(toks[q], other)
        if j - i < SHINGLE + MIN_SHARED - 1:
            continue
        text = docs[q][2]
        out.append({
            "in": docs[q][0], "at": toks[q][i][1],
            "words": j - i,
            "text": text[toks[q][i][1]:toks[q][j - 1][2]],
            "quotes": docs[s][0],
            "author": works[docs[s][1]]["author"],
            "status": "detected",
        })
    out.sort(key=lambda r: (r["in"], r["at"]))
    # One row per run: a sentence quoted in three homilies is one lead.
    seen, rows = set(), []
    for r in out:
        key = (r["in"], r["at"])
        if key not in seen:
            seen.add(key)
            rows.append(r)
    by = collections.Counter((works[r["in"].split(".")[0]]["author"], r["author"]) for r in rows)
    write("quotations.json", {
        "about": "Runs of 11 words or more that an excerpt shares with another author's excerpt or whole text, "
                 "and that are not Scripture in the KJV, ASV, Douay-Rheims or Open Word Bible "
                 "(scripts/audit_connections.py). Each is a lead: a person decides whether it is a quotation.",
        "count": len(rows),
        "by_authors": [{"quoting": q, "quoted": s, "runs": n} for (q, s), n in by.most_common()],
        "quotations": rows,
    }, "quotations")
    return rows


def scripture_index():
    """{hash of six words: {ref}} over the Bibles, placed by the Hebrew
    numbering as Logia is; grams in more than three verses are dropped."""
    to_hebrew = {}
    for hebrew, refs in A.load(os.path.join(ROOT, "bible", "owb", "versification.json"))["english"].items():
        for r in refs:
            to_hebrew[r] = hebrew
    idx = collections.defaultdict(set)
    rows = [(name, r, t) for name in bibles.VERSIONS for r, t in bibles.verses(name)]
    rows += [("owb", r, t) for r, t in bibles.owb()]
    for name, ref, text in rows:
        if not ref:
            continue
        if name != "owb":
            ref = to_hebrew.get(ref, ref)
        ws = [w for w, _s, _e in tokens(text)]
        for h in grams(ws, VERSE_GRAM):
            s = idx[h]
            if len(s) <= 3:
                s.add(ref)
    return {h: s for h, s in idx.items() if len(s) <= 3}


def expand(start, end):
    """'JHN.3.16', 'JHN.3.18' -> {(JHN, 3, 16..18)}; a range over chapters
    keeps the whole of each chapter it touches."""
    b, c1, v1 = start.split(".")
    _b, c2, v2 = end.split(".")
    c1, v1, c2, v2 = int(c1), int(v1), int(c2), int(v2)
    if c1 == c2:
        return {(b, c1, v) for v in range(v1, v2 + 1)}
    return {(b, c, v) for c in range(c1, c2 + 1) for v in range(1, 200)}


def cited():
    """{excerpt id: set of (book, chapter, verse) it cites}, by a printed
    reference: not the links find_refs.py made from this list (found: words),
    or a second run would drop them."""
    out = collections.defaultdict(set)
    for p in glob.glob(os.path.join(ROOT, "library", "citations", "*", "*.json")):
        for c in A.load(p)["citations"]:
            if c.get("start") and c.get("end") and c.get("found") != "words":
                out[c["in"]] |= expand(c["start"], c["end"])
    return out


def scripture(idx):
    cites = cited()
    rows = []
    for work, e, text in A.excerpts():
        if work in CATENAS:
            continue
        toks = tokens(text)
        ws = [w for w, _s, _e in toks]
        own = expand(e["start"], e["end"]) | cites.get(e["id"], set())
        hits = collections.defaultdict(list)
        for k, h in enumerate(grams(ws, VERSE_GRAM)):
            for ref in idx.get(h, ()):
                hits[ref].append(k)
        runs = []
        for ref, ks in hits.items():
            b, c, v = ref.split(".")
            if (b, int(c), int(v)) in own:
                continue
            lo = prev = ks[0]
            for k in ks[1:] + [None]:
                if k is not None and k <= prev + 1:
                    prev = k
                    continue
                if prev - lo + VERSE_GRAM >= VERSE_RUN:
                    runs.append((lo, prev + VERSE_GRAM, ref))
                if k is not None:
                    lo = prev = k
        # Keep the longest run at each place; a verse that is in two books
        # (a Psalm in Samuel) keeps both.
        runs.sort(key=lambda r: (r[0], -(r[1] - r[0])))
        taken = []
        for lo, hi, ref in runs:
            if any(lo < t_hi and hi > t_lo and (hi - lo) < (t_hi - t_lo) for t_lo, t_hi, _r in taken):
                continue
            taken.append((lo, hi, ref))
        grouped = collections.OrderedDict()
        for lo, hi, ref in taken:
            grouped.setdefault((lo, hi), []).append(ref)
        for (lo, hi), refs in grouped.items():
            rows.append({
                "in": e["id"], "at": toks[lo][1], "words": hi - lo,
                "text": text[toks[lo][1]:toks[hi - 1][2]],
                "refs": sorted(refs), "status": "detected",
            })
    per_work = collections.Counter(r["in"].split(".")[0] for r in rows)
    write("scripture.json", {
        "about": "Scripture an excerpt quotes, 8 words or more of one verse in the KJV, ASV, Douay-Rheims or Open "
                 "Word Bible, where the excerpt neither sits on that verse nor cites it "
                 "(scripts/audit_connections.py). "
                 "Verses are placed by the Hebrew numbering, as Logia's are. Each is a lead for a person to check.",
        "count": len(rows),
        "by_work": dict(per_work.most_common()),
        "quotations": rows,
    }, "quotations")
    return rows


# Words by which a commentator argues with another church, and the side
# they come from. They are signs of an argument, not of who is right.
POLEMIC = {
    "against_rome": r"\b(?:Papists?|Popish|Popery|Romanists?|Church of Rome|Council of Trent|Tridentine|"
                    r"the Pope|transubstantiation|purgatory|works of supererogation|Mass(?:es)?\b(?! of)|"
                    r"worship(?:ping)? of (?:the )?(?:saints|images|Mary)|invocation of saints|Sophists|schoolmen)",
    "against_reform": r"\b(?:Calvinists?|Lutherans?|Protestants?|the Reformers|heretics of (?:our|this|the present) "
                      r"(?:day|time|age)|modern heretics|innovators|sectaries|Beza|Zuinglius|Zwingli|"
                      r"faith alone|justified by faith only|private interpretation|Bible only)",
    "doctrine": r"\b(?:real presence|figurative(?:ly)?|sacrament(?:al)?|baptismal regeneration|free[- ]will|"
                r"predestinat\w+|reprobat\w+|election|perseverance|merit(?:s|orious)?|infused|imputed|"
                r"perpetual virginity|ever[- ]virgin|primacy|keys|succession|tradition)",
}


def disagreements(works, authors):
    import differ
    fam = differ.families()
    pats = {k: re.compile(v, re.I) for k, v in POLEMIC.items()}
    held = []
    for d in differ.pages():
        if "start" in d:
            held.append((d["start"], d["end"]))

    def ref(r):
        b, c, v = r.split(".")
        return b, int(c), int(v)

    def covered(b, c, v):
        return any(ref(s)[0] == b and ref(s)[1:] <= (c, v) <= ref(e)[1:] for s, e in held)

    verses = collections.defaultdict(lambda: {"families": set(), "hits": []})
    for work, e, text in A.excerpts():
        if work in CATENAS:
            continue
        a = authors.get(works[work]["author"], {})
        f = differ.family(a.get("tradition", ""), fam)
        b, c, v = ref(e["start"])
        key = (b, c, v)
        verses[key]["families"].add(f)
        for kind, pat in pats.items():
            for m in pat.finditer(text):
                verses[key]["hits"].append((kind, f, e["id"], m.start(), text[max(0, m.start() - 80):m.end() + 80]))
    rows = []
    for (b, c, v), d in verses.items():
        if covered(b, c, v):
            continue
        sides = {k for k, _f, *_r in d["hits"]}
        arguing = {f for k, f, *_r in d["hits"] if k != "doctrine"}
        if not (sides & {"against_rome", "against_reform"}) or "doctrine" not in sides:
            continue
        kinds = {x["kind"] for x in fam["families"] if x["id"] in d["families"]}
        score = len(d["families"]) + 2 * len(arguing) + (2 if {"against_rome", "against_reform"} <= sides else 0)
        rows.append({
            "verse": f"{b}.{c}.{v}", "score": score,
            "families": sorted(x for x in d["families"] if x),
            "has_all_three": {"catholic", "protestant"} <= kinds and "early" in d["families"],
            "signs": [{"kind": k, "family": f, "in": i, "at": at, "context": ctx}
                      for k, f, i, at, ctx in d["hits"][:12]],
        })
    rows.sort(key=lambda r: (-r["score"], r["verse"]))
    write("disagreements.json", {
        "about": "Verses where a commentator argues against another church's reading in so many words (a sign of "
                 "an argument, such as 'the Papists' or 'the Calvinists', and a word of doctrine), ranked by how "
                 "many families of tradition comment on the verse and take part; verses a /differ/ page already "
                 "covers are left out (scripts/audit_connections.py). Candidates for a person to judge, not findings.",
        "count": len(rows),
        "verses": rows,
    }, "verses")
    return rows


def main(argv):
    only = argv[0] if argv else None
    works, authors = meta()
    if only == "disagreements":
        d = disagreements(works, authors)
        print(f"disagreements.json: {len(d)} verses")
        return
    if only == "scripture":
        s = scripture(scripture_index())
        print(f"scripture.json: {len(s)} unmarked quotations")
        return
    fives = scripture_fives()
    docs = documents()
    toks, pairs = quotations(docs, fives, works)
    q = write_quotations(docs, toks, pairs, works, authors)
    print(f"quotations.json: {len(q)} runs")
    if only == "quotations":
        return
    del toks, pairs, fives
    s = scripture(scripture_index())
    print(f"scripture.json: {len(s)} unmarked quotations")
    d = disagreements(works, authors)
    print(f"disagreements.json: {len(d)} verses")


if __name__ == "__main__":
    main(sys.argv[1:])
