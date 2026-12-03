"""Copy what lies between the excerpts of Calvin's and Henry's commentaries.

    python3 scripts/extract_rest.py           # write library/rest/
    python3 scripts/extract_rest.py --check   # exit 1 if library/rest/ is out of date

Calvin and Henry comment verse by verse, and Logia's excerpts of them are
cut from their CCEL pages a verse or two at a time. What is not in any
excerpt (Henry's opening to each chapter and to each section, a lead-in
such as "II. What he saith of him", a sentence left out with "...") is
the rest of the work, and a work's chapter page sets it between the
excerpts so the chapter can be read straight through (roadmap, item 5).

For each work, each source page its excerpts were copied from is read
paragraph by paragraph (scripts/extract/romans/ccelparas.py: footnotes
and page numbers left out, as for excerpts). The Bible text the page
prints (Henry's "passage" paragraphs, Calvin's tables) and the book's and
chapter's titles are left out: the chapter page has the Bible text. Of each
other paragraph, every sentence that no excerpt holds is kept, a run of
them as one item, copied as the page reads; Henry's section headings ("The
Divinity of Christ.") are kept as headings. Each item names its chapter
and the excerpt it follows on the page (`after`, None at the chapter's
top), the last excerpt before it in the source in the same chapter.

A page shared by several works (Calvin's Harmony of the Gospels, from
which the Matthew, Mark and Luke works are each cut) is left out: what one
work leaves out another may hold. scripts/verify_sources.py checks every
item against its source, as it does an excerpt.
"""
import argparse
import bisect
import glob
import json
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "extract", "romans"))
import ccelparas  # noqa: E402
import scripture  # noqa: E402
from verify_sources import letters  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKS = ("calvin", "henry")         # each work whose id is one of these or starts "<one>-"
DIV = re.compile(r"Bible:(\w+)\.(\d+)\.\d+")
# A sentence ends at a stop after a small letter or a closing mark, not
# after a number ("2.", "II.") that starts a point.
SENTENCE = re.compile(r"(?<=[a-z)\]'’”\"][.!?])\s+(?=[A-Z(\[‘“'\"])"
                      # and a new point after a comma or a colon: "deny Christ, [2.] He disowns"
                      r"|(?<=[,;:—])\s*(?=(?:\[\d+\.\]|\(\d+\.\)|\d+\.|[IVX]+\.)\s)")
# The paragraphs of commentary on a page, by their class: Henry's opening to
# a chapter ("intro") and his points ("indent"); Calvin's plain paragraphs
# and the ones set in the middle. Others are the Bible's words (Henry's
# "passage", a psalm's title, Calvin's "SCRIPTURE"), verse Calvin quotes
# ("Poetry..."), and the book's and chapter's titles.
KEEP = {"henry": ("intro", "indent"), "calvin": ("", "Center")}
SHORT = 25      # letters: a sentence shorter than this ("Note,") goes with the one before it
HEADING_ONLY = {"start": "", "id": None}   # held by an excerpt's heading, not its text


def works():
    out = set()
    for path in glob.glob(os.path.join(ROOT, "library", "comments", "*", "*.json")):
        w = os.path.basename(os.path.dirname(path))
        if any(w == x or w.startswith(x + "-") for x in WORKS):
            out.add(w)
    return sorted(out)


def entries(work):
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "library", "comments", work, "*.json"))):
        with open(path, encoding="utf-8") as f:
            out += json.load(f)["entries"]
    return out


def shared_sources():
    """Source pages that more than one work's excerpts come from."""
    use = defaultdict(set)
    for path in glob.glob(os.path.join(ROOT, "library", "comments", "*", "*.json")):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for e in data["entries"]:
            for s in e["sources"]:
                use[s].add(data["work"])
    return {s for s, ws in use.items() if len(ws) > 1}


def chapter_of(ref):
    return ref.rsplit(".", 1)[0]


def page_items(work, key, path, ents):
    """The items of one source page, in its order."""
    # The excerpts' letters run together in order, so a sentence an excerpt
    # ends and the next begins is held too; and their headings (Calvin's
    # words of the verse, "In that day shall he swear").
    joined, starts = "", []
    for e in ents:
        starts.append(len(joined))
        joined += letters(e["text"])
    headings = "|".join(letters(e.get("heading") or "") for e in ents)
    paras = [q for q in ccelparas.paras(path) if q["text"]]
    # The chapter of a paragraph outside any verse's division (Henry's opening
    # to a chapter) is that of the next one inside one, else the page's first excerpt's.
    chapters, nxt = [], chapter_of(min(ents, key=lambda e: scripture.parse(e["start"]))["start"])
    for q in reversed(paras):
        m = DIV.match(q["div"] or "")
        if m and m[1] in scripture.CCEL_BOOKS:
            nxt = f"{scripture.CCEL_BOOKS[m[1]]}.{int(m[2])}"
        chapters.append(nxt)
    chapters.reverse()
    items, last = [], {}
    family = work.split("-")[0]

    def holder(n):
        """The excerpt that holds letters n (where they start), or None."""
        at = joined.find(n)
        if at >= 0:
            return ents[bisect.bisect_right(starts, at) - 1]
        return HEADING_ONLY if n in headings else None

    for q, chapter in zip(paras, chapters):
        if q["table"] or not letters(q["text"]) or q["cls"] not in KEEP[family] + ("h4", "h5"):
            continue
        if q["cls"] in ("h4", "h5"):
            if not holder(letters(q["text"])):
                items.append({"id": q["id"], "source": key, "chapter": chapter, "after": last.get(chapter),
                              "kind": "heading", "text": q["text"]})
            continue
        sentences = SENTENCE.split(q["text"])
        runs, run, prev_held = [], [], None
        for s in sentences:
            n = letters(s)
            e = holder(n) if len(n) >= SHORT else None
            is_held = bool(e) if len(n) >= SHORT else (prev_held if prev_held is not None else False)
            if e and chapter_of(e["start"]) == chapter:
                if run:
                    runs.append((run, last.get(chapter)))
                    run = []
                last[chapter] = e["id"]
            elif is_held:
                if run:
                    runs.append((run, last.get(chapter)))
                    run = []
            else:
                run.append(s)
            prev_held = is_held
        if run:
            runs.append((run, last.get(chapter)))
        # A run too short to read on its own ("Observe, 1.", a point's number) is a seam, not text.
        # So is a few words out of the middle of a sentence ("the soul which hath
        # sinned shall itself die, (Ezekiel 18:20,"), and a line in capitals ("END OF THE COMMENTARIES").
        runs = [(run, after) for run, after in runs if len(letters(" ".join(run))) >= SHORT
                and not (run[0][:1].islower() and len(" ".join(run).split()) < 12) and not " ".join(run).isupper()
                and (family != "calvin" or len(" ".join(run).split()) >= 12)]   # Calvin's words of a verse, cut off
        for k, (run, after) in enumerate(runs):
            items.append({"id": f'{q["id"]}.{k + 1}' if len(runs) > 1 else q["id"], "source": key, "chapter": chapter,
                          "after": after, "kind": "text", "text": " ".join(run)})
    return items


def derive():
    with open(os.path.join(ROOT, "sources", "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    paths = {(m["work"], os.path.basename(m["path"])): os.path.join(ROOT, m["path"]) for m in manifest["files"]}
    shared = shared_sources()
    out = {}
    for work in works():
        ents = sorted(entries(work), key=lambda e: (scripture.parse(e["start"]), scripture.parse(e["end"])))
        pages = list(dict.fromkeys(s for e in ents for s in e["sources"]))
        items = []
        for key in pages:
            if key in shared or (work, key) not in paths or not paths[(work, key)].endswith(".html"):
                continue
            items += page_items(work, key, paths[(work, key)], [e for e in ents if key in e["sources"]])
        if items:
            out[work] = items
    return out


def text_of(work, items):
    rows = ",\n".join("  " + json.dumps(x, ensure_ascii=False) for x in items)
    return f'{{"work": {json.dumps(work)}, "items": [\n{rows}\n]}}\n'


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if library/rest/ is out of date")
    args = ap.parse_args(argv)
    folder = os.path.join(ROOT, "library", "rest")
    want = {f"{w}.json": text_of(w, items) for w, items in derive().items()}
    have = {os.path.basename(p) for p in glob.glob(os.path.join(folder, "*.json"))}
    changed = []
    for name, text in want.items():
        path = os.path.join(folder, name)
        old = None
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                old = f.read()
        if old != text:
            changed.append(name)
            if not args.check:
                os.makedirs(folder, exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
    for name in sorted(have - set(want)):
        changed.append(name)
        if not args.check:
            os.remove(os.path.join(folder, name))
    verb = "out of date" if args.check else "updated"
    for name in changed:
        print(f"library/rest/{name}: {verb}")
    if args.check and changed:
        print("Run python3 scripts/extract_rest.py and commit library/rest/.")
    return 1 if args.check and changed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
