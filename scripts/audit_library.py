"""Read the whole library for mistakes a person should look at, and write
what is found to library/audits/ (docs/audits.md explains each list).

    python3 scripts/audit_library.py

It changes nothing in the library: each list is a set of places to check,
never a verdict, and nothing here marks a citation reviewed or rejected.

- citations.json: Scripture references printed right after a quotation
  whose words fit another verse much better than the one the reference
  points to ("Thou shalt love thy neighbour as thyself" (Lev. xix. 8)), so
  the likeliest misreadings are checked first. The verse words are the King
  James Version's (downloaded once, checked against its SHA-256, kept in
  ~/.cache/logia) and the Open Word Bible's, since commentators quote the KJV
  or the Douay and the OWB is newer English.
- boundaries.json: excerpts that stop in the middle of a sentence, and
  excerpts that carry the heading of a later verse ("Ver. 12" inside the
  excerpt on verse 10).
- verses.json: excerpts that open with a verse number outside the verses
  they are placed on, in works that number their notes by verse (at least
  nine in ten of the work's numbered notes match). The Old Testament is
  placed by the Hebrew numbering (bible/owb/versification.json), so an
  English number that maps to the excerpt's verse is a match.
- duplicates.json: excerpts whose words are the same as another's, apart
  from punctuation and case.

Each run reads the excerpts with their scan corrections applied, as the
site shows them.
"""
import collections
import glob
import hashlib
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "library", "audits")

KJV_URL = "https://raw.githubusercontent.com/thiagobodruk/bible/master/json/en_kjv.json"
KJV_SHA256 = "f627b3c24a617013a4514ab24b6dd1bb305b09af237994c018f74cb9c7e71f41"
KJV_CACHE = os.path.join(os.path.expanduser("~"), ".cache", "logia", "en_kjv.json")

# Words too common to say which verse is meant.
STOP = set("""the and of to in that is was for he his it with as be by not this but they are shall him
which unto from have all on or we will you thou thee thy my me them their there so if at what who when
then were an our us your ye hath had do did no nor one upon into may also said saith even these those
things thing man men god lord""".split())
# A quotation that ends just before the reference: “...” (Ref.
QUOTE = re.compile(r"[“\"‘']\s*([^“”\"]{15,300}?)[”\"’']\W{0,12}$")
# "Ver. 12" opening a paragraph: the heading of the note on verse 12.
VER_HEAD = re.compile(r"(?:^|\n)\s*Ver(?:se)?s?\.\s*(\d{1,3})\b")
LEADING = re.compile(r"\s*(?:Ver(?:se)?s?\.?\s*)?(\d{1,3})\s*[.:,]")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write(name, data):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=1) + "\n")


def words(s):
    return {w[:6] for w in re.findall(r"[a-z]+", s.lower()) if len(w) > 2 and w not in STOP}


def parts(ref):
    b, c, v = ref.split(".")
    return b, int(c), int(v)


def excerpts():
    """[(work, entry, text with corrections applied)] in file order."""
    fixes = {}
    for p in glob.glob(os.path.join(ROOT, "library", "corrections", "*.json")):
        c = load(p)
        fixes[c["work"]] = [(x["from"], x["to"]) for x in c["corrections"]]
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "library", "comments", "*", "*.json"))):
        d = load(p)
        for e in d["entries"]:
            t = e["text"]
            for a, b in fixes.get(d["work"], []):
                t = t.replace(a, b)
            out.append((d["work"], e, t))
    return out


def kjv():
    """{(BOOK, chapter, verse): words} from the King James Version."""
    if not os.path.exists(KJV_CACHE):
        os.makedirs(os.path.dirname(KJV_CACHE), exist_ok=True)
        req = urllib.request.Request(KJV_URL, headers={"User-Agent": "LogiaAudit/1.0 (https://github.com/jdegreef/logia)"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        with open(KJV_CACHE, "wb") as f:
            f.write(data)
    with open(KJV_CACHE, "rb") as f:
        data = f.read()
    if hashlib.sha256(data).hexdigest() != KJV_SHA256:
        sys.exit(f"{KJV_CACHE}: not the expected file; delete it and run again")
    books = list(load(os.path.join(ROOT, "bible", "owb", "books.json")))[:66]
    english = {}
    for code, book in zip(books, json.loads(data.decode("utf-8-sig"))):
        for c, verses in enumerate(book["chapters"], 1):
            for v, s in enumerate(verses, 1):
                english[f"{code}.{c}.{v}"] = words(re.sub(r"\{[^}]*\}", "", s))
    # The KJV numbers the Old Testament as English Bibles do; Logia places
    # verses by the Hebrew numbering, so renumber it the same way.
    to_english = load(os.path.join(ROOT, "bible", "owb", "versification.json"))["english"]
    mapped = {e for refs in to_english.values() for e in refs}
    out = {}
    for ref, ws in english.items():
        if ref not in mapped and ref not in to_english:
            out[parts(ref)] = ws
    for hebrew, refs in to_english.items():
        out[parts(hebrew)] = set().union(*(english.get(r, set()) for r in refs))
    return out


class Bible:
    def __init__(self):
        self.kjv = kjv()
        self.owb = {}
        self.last = collections.Counter()
        for (b, c, v) in self.kjv:
            self.last[(b, c)] = max(self.last[(b, c)], v)

    def chapter(self, b, c):
        if (b, c) not in self.owb:
            m = collections.defaultdict(str)
            p = os.path.join(ROOT, "bible", "owb", "en", f"{b}.{c}.json")
            if os.path.exists(p):
                for r in load(p)["records"]:
                    for layer in ("L", "R"):
                        for v, s in r.get(layer, {}).items():
                            if v.isdigit():
                                m[int(v)] += " " + s
            self.owb[(b, c)] = {v: words(s) for v, s in m.items()}
        return self.owb[(b, c)]

    def verse(self, b, c, v):
        return self.kjv.get((b, c, v), set()) | self.chapter(b, c).get(v, set())

    def verses(self, b, c):
        return range(1, max([self.last[(b, c)]] + list(self.chapter(b, c))) + 1)


def audit_citations(texts):
    bible = Bible()
    flags, tested = [], 0
    for p in sorted(glob.glob(os.path.join(ROOT, "library", "citations", "*", "*.json"))):
        cites = load(p)["citations"]
        by_excerpt = collections.defaultdict(set)
        for x in cites:
            by_excerpt[x["in"]].add(x["start"])
        for x in cites:
            t = texts.get(x["in"])
            if t is None or x["status"] != "detected":
                continue
            m = QUOTE.search(t[max(0, x["at"] - 320):x["at"]])
            if not m:
                continue
            q = words(m.group(1))
            if len(q) < 4:
                continue
            b, c, v = parts(x["start"])
            _b, c2, v2 = parts(x["end"])
            meant = set()
            for i in range(v, (v2 if c2 == c else v) + 1):
                meant |= bible.verse(b, c, i)
            if not meant:
                continue
            tested += 1
            fit = len(q & meant) / len(q)
            best, best_fit = None, 0
            for cc in range(max(1, c - 2), c + 3):
                for vv in bible.verses(b, cc):
                    if cc == c and v <= vv <= (v2 if c2 == c else v):
                        continue
                    f = len(q & bible.verse(b, cc, vv)) / len(q)
                    if f > best_fit:
                        best, best_fit = f"{b}.{cc}.{vv}", f
            # A list such as "c. xiv. 3, 16" cites the better verse itself.
            if fit <= 0.25 and best_fit >= 0.6 and best not in by_excerpt[x["in"]]:
                flags.append({"in": x["in"], "at": x["at"], "text": x["text"], "start": x["start"], "end": x["end"],
                              "fits": best, "fit": round(best_fit, 2), "fit_cited": round(fit, 2),
                              "quoted": m.group(1).strip()})
    write("citations.json", {
        "about": "Scripture references printed after a quotation whose words fit another verse much better "
                 "(scripts/audit_library.py). Each is a place to check first, not a verdict; only a person "
                 "sets a citation's status. 'fit' is the share of the quotation's words found in the verse "
                 "'fits', 'fit_cited' in the verse cited.",
        "tested": tested,
        "flags": flags})
    return len(flags), tested


def audit_boundaries(rows):
    scans = {w["id"] for w in map(load, glob.glob(os.path.join(ROOT, "library", "works", "*.json")))
             if w["source_kind"] == "scan"}
    cut, runs = [], []
    for k, (work, e, t) in enumerate(rows):
        s = t.rstrip()
        after = rows[k + 1][1] if k + 1 < len(rows) and rows[k + 1][0] == work else None
        # A transcription's excerpt ends where its paragraph does, and a
        # sentence that goes on in the next excerpt on the same verse is
        # shown whole; only a scan's excerpt can stop at a page break.
        if (s and s[-1].isalpha() and work in scans
                and not (after and (after["start"], after["end"]) == (e["start"], e["end"]))):
            cut.append({"id": e["id"], "ends": s[-80:].split("\n")[-1]})
        _b, c1, v1 = parts(e["start"])
        _b, c2, v2 = parts(e["end"])
        for m in VER_HEAD.finditer(t):
            if m.start() == 0:
                continue
            n = int(m.group(1))
            if c1 == c2 and not v1 <= n <= v2:
                runs.append({"id": e["id"], "heading": t[m.start():m.start() + 70].strip().split("\n")[0]})
            break
    write("boundaries.json", {
        "about": "Excerpts of scanned works that end on a letter, in the middle of a sentence ('cut'), and "
                 "excerpts that hold the heading of a verse outside their own ('runs_on'), so the next verse's "
                 "note may have been copied into them (scripts/audit_library.py).",
        "cut": cut, "runs_on": runs})
    return len(cut), len(runs)


def audit_verses(rows):
    english = load(os.path.join(ROOT, "bible", "owb", "versification.json"))["english"]

    def numbers(e):
        """The verse numbers an excerpt may print: its own, and the English ones they map to."""
        _b, c1, v1 = parts(e["start"])
        _b, c2, v2 = parts(e["end"])
        ok = set(range(v1, (v2 if c1 == c2 else v1 + 200) + 1))
        for ref in (e["start"], e["end"]):
            ok |= {parts(r)[2] for r in english.get(ref, [])}
        if len(ok) > 1:
            ok |= set(range(min(ok), max(ok) + 1))
        return ok

    seen, odd = collections.Counter(), collections.defaultdict(list)
    for work, e, t in rows:
        m = LEADING.match(t)
        if not m:
            continue
        seen[work] += 1
        if int(m.group(1)) not in numbers(e):
            odd[work].append({"id": e["id"], "opens": t[:80].split("\n")[0]})
    found = {w: odd[w] for w in sorted(odd) if seen[w] >= 10 and 1 - len(odd[w]) / seen[w] >= 0.9}
    write("verses.json", {
        "about": "Excerpts that open with a verse number outside the verses they are placed on, in works whose "
                 "numbered notes otherwise match their verses at least nine times in ten "
                 "(scripts/audit_library.py). An off-by-one run usually means a psalm title was counted, or not.",
        "works": found})
    return sum(len(v) for v in found.values())


def audit_duplicates(rows):
    groups = collections.defaultdict(list)
    for _work, e, t in rows:
        n = re.sub(r"\W+", " ", t.lower()).strip()
        if len(n) >= 60:
            groups[n].append(e["id"])
    same_work, across = [], []
    for ids in groups.values():
        if len(ids) > 1:
            (same_work if len({i.split(".")[0] for i in ids}) < len(ids) else across).append(ids)
    write("duplicates.json", {
        "about": "Excerpts with the same words apart from punctuation and case (scripts/audit_library.py). "
                 "'same_work' are copied twice within one work; 'across_works' are usually one note a "
                 "commentator printed for parallel passages (Calvin's Harmony of the Gospels under Matthew, "
                 "Mark and Luke) and may be meant.",
        "same_work": sorted(same_work), "across_works": sorted(across)})
    return len(same_work), len(across)


def main():
    rows = excerpts()
    texts = {e["id"]: t for _w, e, t in rows}
    cut, runs = audit_boundaries(rows)
    odd = audit_verses(rows)
    same, across = audit_duplicates(rows)
    flagged, tested = audit_citations(texts)
    print(f"{len(rows):,} excerpts read: {flagged:,} of {tested:,} quoted references fit another verse better; "
          f"{cut:,} excerpts stop mid-sentence and {runs:,} run on into another verse; "
          f"{odd:,} open with another verse's number; {same:,} copied twice in one work, "
          f"{across:,} shared across works")


if __name__ == "__main__":
    main()
