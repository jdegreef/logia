"""Find the excerpts that are not commentary of their own, and say how the
site should fold them into the voices around them (library/folds.json).

Some sources print things the extractors copied as excerpts of their own:

- a section heading ("Lu 2:1-7. Birth of Christ.", "Almsgiving (Mt 6:2-4).")
  that belongs over the notes that follow it ("heading");
- a pointer to the commentator's note on a parallel passage ("13-16. (See on
  Mt 10:2-4.)"), which the site shows with that note folded under it ("see");
- in the Catena, a Father's name printed on a line of its own ("Bede:"), which
  opens the quotation in the next excerpt ("speaker");
- in Wesley's Notes, a verse that only lists parallel places ("13. Mark i, 9;
  Luke iii, 21"), and in JFB one that only lists them in brackets ("15-18.
  (Compare Ps 115:4-8)."), which the site lists with the cross-references
  ("refs").

The excerpts themselves are not changed: their words and ids stay as copied,
and this file only says how they are shown. It is read from the excerpts by
patterns, never typed:

    python3 scripts/find_folds.py           # write library/folds.json
    python3 scripts/find_folds.py --check   # fail if it is out of date
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import find_refs  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "library", "folds.json")

ABBR = r"(?:[1-3] ?)?[A-Z][a-z]{0,3}"
SPAN = ABBR + r" \d+:\d+(?:[-–]\d+)?"
# "Lu 2:1-7. Birth of Christ." / "Ec 4:1-16." / "Lu 15:8-10. II. The Lost Coin."
HEAD_REF = re.compile(r"^" + SPAN + r"\.(?: [A-Z][^\n]{0,80})?$")
# "Almsgiving (Mt 6:2-4)." / "Introduction (Mt 13:1-3)."
HEAD_TITLE = re.compile(r"^[A-Z][^\n()]{0,50} \(" + SPAN + r"[^)\n]*\)\.?$")
# "13-16. (See on Mt 10:2-4.)" / "10. (See on Ec 1:13)." / "Salt, &c.—(See on ...)"
SEE = re.compile(r"^(?:\d+(?:(?:, |-)\d+)*\. )?(?:(?:[^—\n.()]|&c\.){1,60}—)?\((?:Also )?[Ss]ee (?:on )?[^()\n]+\)\.?$")
# "Bede:" / "Gloss., non occ.:" / "Cyril"
SPEAKER = re.compile(r"^[A-Z][A-Za-z\-]*\.?(?:,? [A-Za-z][A-Za-z.]*){0,3}:?$")
# "13. Mark i, 9; Luke iii, 21" / "6. Prov. xxiv, 12": a verse number, then only references;
# in JFB they stand in brackets, "15-18. (Compare Ps 115:4-8)."
VERSE_NO = re.compile(r"^\d+(?:(?:, |-)\d+)*\. ")
REFS_WRAP = re.compile(r"^\((?:[Cc]ompare )?(.*)\)\.?$|^(?:[Cc]ompare )(.*)$", re.S)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def parse(ref):
    b, c, v = ref.split(".")
    return b, int(c), int(v)


def covers(entry, ref):
    """Whether an entry's range holds a verse reference."""
    b, c, v = parse(ref)
    sb, sc, sv = parse(entry["start"])
    eb, ec, ev = parse(entry["end"])
    return sb == b and (sc, sv) <= (c, v) <= (ec, ev)


def family(works, a, b):
    """Two works are one commentator's when they share an author, or are
    both parts of Jamieson-Fausset-Brown, which refer to each other."""
    return works[a]["author"] == works[b]["author"] or (a.startswith("jfb") and b.startswith("jfb"))


def find():
    works = {w["id"]: w for w in (load(p) for p in glob.glob(os.path.join(ROOT, "library", "works", "*.json")))}
    files = {}
    for p in sorted(glob.glob(os.path.join(ROOT, "library", "comments", "*", "*.json"))):
        d = load(p)
        files.setdefault(d["work"], []).extend(d["entries"])
    folds = {}
    for work, entries in sorted(files.items()):
        for i, en in enumerate(entries):
            text = en["text"].strip()
            if len(text) > 200:
                continue
            paras = [p.strip() for p in text.split("\n\n")]
            nxt = entries[i + 1] if i + 1 < len(entries) else None
            head = paras[0] if len(paras) <= 2 and (HEAD_REF.match(paras[0]) or HEAD_TITLE.match(paras[0])) else None
            if head and len(paras) == 1:
                # The heading goes over the next note, if that note is inside its range.
                if nxt and covers(en, nxt["start"]) and not nxt["heading"]:
                    folds[en["id"]] = {"kind": "heading", "into": nxt["id"], "heading": head}
                continue
            last = paras[-1]
            if SEE.match(last):
                targets = []
                for _at, _end, _text, a, b in find_refs.full_refs(last):
                    for w2, es2 in files.items():
                        if not family(works, work, w2):
                            continue
                        span = {"start": a, "end": b}
                        hits = [x["id"] for x in es2 if x["id"] != en["id"] and covers(span, x["start"])]
                        if not hits:
                            hits = [x["id"] for x in es2 if x["id"] != en["id"] and covers(x, a)][:1]
                        targets += [h for h in hits[:4] if h not in targets]
                if targets:
                    folds[en["id"]] = {"kind": "see", "notes": targets[:6]}
                continue
            name_only = work.startswith("catena") and len(text) < 25 and SPEAKER.match(text)
            if name_only and nxt and nxt["start"] == en["start"]:
                folds[en["id"]] = {"kind": "speaker", "into": nxt["id"]}
                continue
            if VERSE_NO.match(text) and (work.startswith("wesley") or work.startswith("jfb")):
                rest = text[VERSE_NO.match(text).end():]
                w = REFS_WRAP.match(rest) if work.startswith("jfb") else None
                if work.startswith("jfb"):
                    if not w:
                        continue
                    rest = w[1] if w[1] is not None else w[2]
                refs = find_refs.full_refs(rest)
                left = rest
                for at, end, *_ in reversed(refs):
                    left = left[:at] + left[end:]
                if refs and not left.replace("&c", "").strip(" ,;.\n"):
                    folds[en["id"]] = {"kind": "refs", "refs": [[a, b] for *_x, a, b in refs]}
    return folds


def render(folds):
    data = {"about": "How the site shows the excerpts that are not commentary of their own (scripts/find_folds.py): "
                     "a heading over the next note, a pointer with the notes it points to, a Catena Father's name "
                     "joined to his quotation, or a list of parallel places (Wesley's, or JFB's in brackets) "
                     "shown with the cross-references. "
                     "The excerpts are unchanged.",
            "folds": folds}
    return json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def main():
    text = render(find())
    if "--check" in sys.argv:
        try:
            with open(OUT, encoding="utf-8") as f:
                old = f.read()
        except FileNotFoundError:
            old = ""
        if old != text:
            sys.exit("library/folds.json is out of date: run python3 scripts/find_folds.py")
        return
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text)
    from collections import Counter
    print(Counter(f["kind"] for f in json.loads(text)["folds"].values()))


if __name__ == "__main__":
    main()
