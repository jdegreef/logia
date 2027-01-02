"""What to add to the library next, worked out from what it holds, and
written to library/audits/ (docs/audits.md explains each list).

    python3 scripts/plan_library.py              # gaps.json and sundays.json
    python3 scripts/plan_library.py acquisitions # also search archive.org

- gaps.json: for each work, the chapters inside the span it covers that it
  has nothing on, and the runs of three or more verses it skips inside a
  chapter it does cover. A work whose source covers them is half extracted;
  a work that skips by design (a selection of sermons, the Catena's headings)
  shows up too, so each entry says how much of its span it covers.
- sundays.json: every Sunday and feast of the Revised Common Lectionary in
  the next 52 weeks, each reading with how many works Logia holds on it, and
  the readings with none or one, so the books that would fill the most
  readings this year can be added first.
- acquisitions.json (needs the network): for each book of the Bible with no
  work in Logia, or few, the commentaries on it that archive.org lists,
  published in 1930 or earlier (CCEL's search cannot be read by a script),
  ranked by how many of the lectionary's readings and verses with no voice
  each could fill. A lead for
  a person: each still has to be checked for its edition, its rights and its
  scan before it is added (docs/adding-a-work.md).

Nothing here writes commentary or changes the library outside audits/.
"""
import collections
import datetime
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_site as B  # noqa: E402
import coverage  # noqa: E402

OUT = os.path.join(B.ROOT, "library", "audits")
UA = {"User-Agent": "LogiaPlanner/1.0 (https://github.com/jdegreef/logia)"}


def write(name, data):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=1) + "\n")


def gaps(lib):
    held = collections.defaultdict(set)              # (work, book) -> {(ch, v)}
    for c in lib.comments:
        b, c1, v1 = B.ref_parts(c["start"])
        _b, c2, v2 = B.ref_parts(c["end"])
        for ch in range(c1, c2 + 1):
            for v in B.chapter_verses(b, ch):
                if (c1, v1) <= (ch, v) <= (c2, v2):
                    held[(c["work"], b)].add((ch, v))
    rows = []
    for (work, book), have in sorted(held.items()):
        chs = sorted({ch for ch, _v in have})
        first, last = chs[0], chs[-1]
        span = [(ch, v) for ch in range(first, last + 1) for v in B.chapter_verses(book, ch)]
        missing_chapters = [ch for ch in range(first, last + 1) if ch not in chs]
        skips = []
        for ch in chs:
            vs = B.chapter_verses(book, ch)
            run = []
            for v in list(vs) + [None]:
                if v is not None and (ch, v) not in have:
                    run.append(v)
                    continue
                if len(run) >= 3:
                    skips.append(f"{book}.{ch}.{run[0]}-{run[-1]}")
                run = []
        share = len(have) / len(span) if span else 1
        divisions = lib.works[work].get("divisions")
        if missing_chapters or skips:
            rows.append({"work": work, "book": book, "chapters": f"{first}-{last}",
                         "covers": round(share, 3), "missing_chapters": missing_chapters,
                         "skipped_verses": skips,
                         "divisions": divisions if isinstance(divisions, str) else "divisions"})
    rows.sort(key=lambda r: (r["covers"], r["work"]))
    write("gaps.json", {
        "about": "For each work and book, the chapters inside its span with nothing from it, and the runs of three "
                 "or more verses it skips inside a chapter it covers (scripts/plan_library.py). 'covers' is the share "
                 "of the verses in its span it has something on. Lowest first. A lead: check the source before "
                 "extracting more, since some works skip by design.",
        "count": len(rows), "works": rows})
    return rows


def sundays(lib, today=None):
    today = today or datetime.date.today()
    end = today + datetime.timedelta(weeks=52)
    days = [d for d in B.sundays()["days"] if today <= datetime.date.fromisoformat(d["date"]) < end]
    out, lacking = [], collections.Counter()
    for d in days:
        readings = []
        for kind, texts in d["readings"].items():
            for text in texts:
                n = len(coverage.works_on(lib, text))
                readings.append({"kind": kind, "reading": text, "works": n})
                if n <= 1:
                    name = coverage.book_of(text)
                    lacking[lib.books[name]["en"] if name in lib.books else name] += 1
        when = datetime.date.fromisoformat(d["date"])
        out.append({"date": d["date"], "day": d["name"], "year": B.lectionary_year(when),
                    "page": B.reading_url(d["date"]),
                    "thin": [r["reading"] for r in readings if r["works"] <= 1], "readings": readings})
    write("sundays.json", {
        "about": "The Revised Common Lectionary's days in the 52 weeks from the date below, each reading with how "
                 "many works Logia holds on it, and the readings with none or one ('thin'); 'books' counts the thin "
                 "readings by book, so the books that would fill the most this year come first "
                 "(scripts/plan_library.py).",
        "from": today.isoformat(), "days": len(out),
        "thin_readings": sum(len(d["thin"]) for d in out),
        "books": [{"book": b, "thin_readings": n} for b, n in lacking.most_common()],
        "sundays": out})
    return out, lacking


# ---- Acquisitions --------------------------------------------------------

def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001 - a lead list tolerates a failed search
            time.sleep(2 * (i + 1))
    return ""


def archive_search(book_name):
    q = (f'title:(commentary OR exposition OR notes OR homilies OR lectures) AND title:("{book_name}") '
         f'AND mediatype:texts AND date:[1500-01-01 TO 1930-12-31] AND language:(English OR eng)')
    url = ("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
        {"q": q, "fl[]": ["identifier", "title", "creator", "date", "downloads"], "rows": 50, "output": "json",
         "sort[]": "downloads desc"}, doseq=True))
    try:
        docs = json.loads(get(url) or "{}").get("response", {}).get("docs", [])
    except ValueError:
        docs = []
    out = []
    for d in docs:
        year = str(d.get("date", ""))[:4]
        out.append({"source": "archive.org", "id": d["identifier"], "url": f"https://archive.org/details/{d['identifier']}",
                    "title": d.get("title"), "creator": d.get("creator"), "year": int(year) if year.isdigit() else None,
                    "downloads": d.get("downloads", 0)})
    return out


def acquisitions(lib, lacking):
    report = coverage.report(lib)
    have = report["books"]
    wanted = collections.Counter({b["book"]: b["readings"] for b in report["lectionary"]["books_to_add"]})
    for b, n in lacking.items():
        wanted[b] += n
    codes = {v["en"]: k for k, v in lib.books.items()}
    rows = []
    for name, readings in wanted.most_common(30):
        code = codes.get(name)
        if code in have:
            empty = have[code]["no_voice"]
        elif code:
            empty = sum(len(B.chapter_verses(code, ch)) for ch in range(1, lib.books[code]["chapters"] + 1))
        else:
            empty = None
        base = re.sub(r"^[1-3] ", "", name)
        found, seen = [], set()
        for f in archive_search(base):
            key = (str(f["title"]).lower()[:60], str(f["creator"]))
            if base.lower() in str(f["title"]).lower() and (f["year"] is None or f["year"] <= 1930) and key not in seen:
                seen.add(key)
                found.append(f)
        rows.append({"book": name, "readings_to_fill": readings, "verses_with_no_voice": empty,
                     "works_in_logia": len({c["work"] for c in lib.comments if B.ref_parts(c["start"])[0] == code}),
                     "candidates": found[:15]})
        time.sleep(1)
    rows.sort(key=lambda r: (-(r["readings_to_fill"] * 20 + (r["verses_with_no_voice"] or 0)), r["book"]))
    write("acquisitions.json", {
        "about": "For the books the lectionary needs most and Logia holds least, the commentaries archive.org "
                 "lists for them, dated 1930 or earlier, most downloaded first (scripts/plan_library.py acquisitions). "
                 "Ranked by readings to fill, then verses with no voice. Leads only: each must be checked for its "
                 "edition, rights and scan before it is added (docs/adding-a-work.md).",
        "searched": datetime.date.today().isoformat(), "books": rows})
    return rows


def main(argv):
    lib = B.Library()
    g = gaps(lib)
    print(f"gaps.json: {len(g)} work-books with gaps")
    days, lacking = sundays(lib)
    print(f"sundays.json: {len(days)} days, {sum(len(d['thin']) for d in days)} thin readings")
    if argv[:1] == ["acquisitions"]:
        a = acquisitions(lib, lacking)
        print(f"acquisitions.json: {len(a)} books, {sum(len(r['candidates']) for r in a)} candidates")


if __name__ == "__main__":
    main(sys.argv[1:])
