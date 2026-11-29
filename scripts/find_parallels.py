"""find_parallels.py: the Gospel parallels, as Calvin's Harmony of the Evangelists prints
them, into library/parallels.json. Run from the repository root.

Each section of the Harmony (the CCEL pages saved in sources/calvin-matthew and
sources/calvin-luke) is headed by the passages it expounds together, such as
'Matthew 19:13-15; Mark 10:13-16; Luke 18:15-17'. Every heading that names two or
more Gospels is one set of parallels. Nothing is typed: the passages are read from
the headings as printed (a range running into the next chapter, '17:22-23, 18:1-5',
is kept as two ranges), and the pages they came from are listed with them.

    python3 scripts/find_parallels.py           # write library/parallels.json
    python3 scripts/find_parallels.py --check   # fail if it is out of date
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "extract", "romans"))
import ccelparas  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
OUT = os.path.join(ROOT, "library", "parallels.json")
BOOKS = {"MATTHEW": "MAT", "MARK": "MRK", "LUKE": "LUK", "JOHN": "JHN"}
NAMED = re.compile(r"\b(MATTHEW|MARK|LUKE|JOHN)\b\s*([0-9:;,\-–\s]+)", re.I)


def ranges(text):
    """'17:22-23, 18:1-5' -> [(17, 22, 17, 23), (18, 1, 18, 5)]; '6: 1-4' -> [(6, 1, 6, 4)];
    '21:20-24; 17:22-25' (more of the same Gospel after a semicolon) -> two ranges."""
    out, chapter = [], None
    for piece in re.split(r"[,;]", re.sub(r"\s+", "", text.replace("–", "-"))):
        if not piece:
            continue
        lo, _, hi = piece.partition("-")
        if ":" in lo:
            chapter, lo = lo.split(":", 1)
        if chapter is None or not lo.isdigit():
            continue
        c1, v1 = int(chapter), int(lo)
        c2, v2 = c1, v1
        if hi:
            if ":" in hi:
                c2, hi = hi.split(":", 1)
                c2 = int(c2)
                chapter = str(c2)
            if not hi.isdigit():
                continue
            v2 = int(hi)
        out.append((c1, v1, c2, v2))
    return out


def find():
    seen = {}
    for d in ("calvin-matthew", "calvin-luke"):
        for f in sorted(glob.glob(os.path.join(ROOT, "sources", d, "*.html"))):
            seen.setdefault(os.path.basename(f), os.path.relpath(f, ROOT))
    sets = []
    for _name, path in sorted(seen.items()):
        head = next((p["text"] for p in ccelparas.paras(os.path.join(ROOT, path)) if p["cls"].startswith("HDG")), "")
        passages = []
        for m in NAMED.finditer(head):
            book = BOOKS[m[1].upper()]
            passages += [[book, *r] for r in ranges(m[2])]
        if len({p[0] for p in passages}) >= 2:
            sets.append({"heading": head, "source": path, "passages": passages})
    return {"about": "Gospel parallels read from the section headings of Calvin's Harmony of the Evangelists "
                     "(scripts/find_parallels.py): each set lists [book, chapter, verse, end chapter, end verse].",
            "sets": sets}


def main():
    text = json.dumps(find(), ensure_ascii=False, indent=1) + "\n"
    if "--check" in sys.argv:
        old = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if old != text:
            sys.exit("library/parallels.json is out of date: run python3 scripts/find_parallels.py")
        print(f"parallels: {len(json.loads(text)['sets'])} sets, up to date")
        return
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"parallels: {len(json.loads(text)['sets'])} sets written")


if __name__ == "__main__":
    main()
