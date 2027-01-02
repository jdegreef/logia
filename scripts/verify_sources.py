"""Check that every commentary excerpt is really in its source.

Excerpts are copied, never written: library/comments/<work>/<BOOK>.json holds
each passage exactly as its source reads, and sources/ keeps the source text
the passage was copied from (listed in sources/manifest.json). This script
compares the two.

- A digital source (a transcription such as CCEL's) must contain the excerpt
  word for word. Footnotes, footnote markers (a superscript linked to a
  note, or a single superscript letter standing apart from a word) and page
  numbers are ignored,
  since the brief for copying drops them, and a passage cut with "..." is
  checked piece by piece.
- A whole homily or tractate (library/texts/, from scripts/extract_texts.py)
  is checked like a digital excerpt, paragraph by paragraph.
- What lies between a commentary's excerpts (library/rest/, from
  scripts/extract_rest.py) is checked like a digital excerpt, item by item.
- A section of a creed or confession (library/creeds/, from
  scripts/extract_creeds.py) is checked like a digital excerpt against one
  column of its page: Schaff prints the English beside the Latin or German
  in a table, so each column is read as a text of its own.
- A paragraph of an edition's preface (library/prefaces/) is checked
  against its scan like an excerpt, before the preface's corrections.
- A scan source (archive.org OCR) mixes margin notes, running heads and page
  numbers into its lines, so it is checked in runs of six words: at least
  MIN_SCAN_SHARE of an excerpt's words must lie in a run found in the scan.
- The checks above compare Latin letters, so every Greek or Hebrew word in an
  excerpt or a whole text is also looked for, as it is written, in its source:
  original-language text is copied, never typed.

Exit status 1 if any excerpt fails.

    python3 scripts/verify_sources.py           # every work
    python3 scripts/verify_sources.py calvin    # one work
    python3 scripts/verify_sources.py creeds    # the creeds and confessions (or one: westminster)
    python3 scripts/verify_sources.py prefaces  # the prefaces of editions
"""
import glob
import html
import json
import os
import re
import sys
import unicodedata
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIN_SCAN_SHARE = 0.9
CHUNK = 80          # letters per piece checked in a digital source
SKIP = {"Note", "NoteRef", "mnote", "Footnote", "footer_note", "pb", "page"}
ORIGINAL = re.compile(r"[\u0370-\u03ff\u1f00-\u1fff\u0590-\u05ff]+")    # Greek and Hebrew
VOID = {"br", "img", "hr", "meta", "link", "input", "wbr", "col", "area", "base", "source"}


class _Text(HTMLParser):
    """The text of an HTML extract, leaving out footnotes and page numbers."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.depth, self.note_link, self.sup = [], 0, False, None

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        # A superscript inside a link to a note is a footnote marker
        # ('<A HREF="#1"><SUP>1</SUP></A>' in tertullian.org pages), and so is
        # a lone letter after a space ('Battus <sup>i</sup>'); "CVI<sup>th</sup>" and
        # "LIII<sup>d</sup>" are part of a word.
        if tag == "a":
            self.note_link = (dict(attrs).get("href") or "").startswith("#")
        if tag == "sup" and not self.depth and not self.note_link:
            self.sup = []
            self.attached = bool(self.out) and self.out[-1][-1:].isalnum()
            return
        if self.depth or (tag == "sup" and self.note_link) or set((dict(attrs).get("class") or "").split()) & SKIP:
            self.depth += 1

    def handle_endtag(self, tag):
        if tag == "a":
            self.note_link = False
        if tag == "sup" and self.sup is not None:
            text, self.sup = "".join(self.sup), None
            if len(text.strip()) > 1 or self.attached:     # "LIII<sup>d</sup>": an ordinal, part of the word
                self.out.append(text)
            return
        if tag not in VOID and self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if not self.depth:
            (self.sup if self.sup is not None else self.out).append(data)


def letters(text):
    """Lower-case letters only: spacing, punctuation and quote styles differ
    between a transcription and its copy, the words do not."""
    return re.sub(r"[^a-z]", "", text.lower())


def source_letters(path):
    text = open(path, encoding="utf-8").read()
    if path.endswith((".html", ".htm")):
        p = _Text()
        p.feed(text)
        text = " ".join(p.out)
    else:
        # archive.org's text view is an HTML page: "&" is saved as "&amp;".
        text = html.unescape(text)
    text = re.sub(r"-\s*\n\s*", "", text)   # a word broken at a line end
    return letters(text)


def source_original(path):
    """The source as written, for finding Greek and Hebrew words in it. In
    an HTML page the tags are taken out: CCEL sometimes splits a Greek word
    with one ('ἀ<span class="Greek">πολυτρώσεως</span>')."""
    text = open(path, encoding="utf-8").read()
    if path.endswith((".html", ".htm")):
        text = re.sub(r"<[^>]*>", "", text)
    return unicodedata.normalize("NFC", html.unescape(text))


def check_original(excerpt, raw):
    for w in ORIGINAL.findall(unicodedata.normalize("NFC", excerpt)):
        if w not in raw:
            return f"Greek or Hebrew not in source: {w}"
    return None


def check_digital(excerpt, src):
    for piece in re.split(r"\s*\.\.\.\s*|\n\s*\n", excerpt):
        n = letters(piece)
        for i in range(0, len(n), CHUNK):
            chunk = n[i:i + CHUNK]
            if len(chunk) >= 20 and chunk not in src:
                return f"not in source: ...{piece.strip()[:70]}..."
            if len(n) < 20 and n and n not in src:
                return f"not in source: {piece.strip()[:70]}"
    return None


def check_scan(excerpt, src):
    """Share of the excerpt's words that sit in some six-word run found in
    the scan. A run that crosses a dropped margin note or page head is not
    found, but the words on either side are covered by the runs next to it."""
    words = []
    for piece in re.split(r"\s*\.\.\.\s*", excerpt):
        words.append([w for w in (letters(x) for x in piece.split()) if w])
    covered = total = 0
    for ws in words:
        total += len(ws)
        if len(ws) < 6:
            covered += len(ws) if "".join(ws) in src else 0
            continue
        hit = [False] * len(ws)
        at = -1  # where the last run was found: the next one most likely follows it
        for i in range(len(ws) - 5):
            run = "".join(ws[i:i + 6])
            if at >= 0 and src.startswith(run, at + len(ws[i - 1])):
                at += len(ws[i - 1])
            else:
                at = src.find(run)
            if at >= 0:
                hit[i:i + 6] = [True] * 6
        covered += sum(hit)
    share = covered / total if total else 1
    return None if share >= MIN_SCAN_SHARE else f"only {covered} of {total} words found in the scan ({share:.0%})"


class _Columns(_Text):
    """The text of an HTML extract column by column: a page that prints a
    Latin or German text beside the English, in a table, gives one stream
    of letters per column, so an English paragraph that a page break splits
    over two rows reads on in its column. Text outside any table is in
    every column's stream."""

    def __init__(self):
        super().__init__()
        self.cols, self.segments = [], []

    def handle_starttag(self, tag, attrs):
        if tag == "tr" and not self.depth:
            self.cols.append([0, None])
        if tag in ("td", "th") and not self.depth and self.cols:
            self.cols[-1][0] += 1
            self.cols[-1][1] = self.cols[-1][0]
        super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        before = len(self.out)
        super().handle_endtag(tag)              # a superscript's text is added at its end
        self._record(before)
        if tag == "tr" and not self.depth and self.cols:
            self.cols.pop()

    def handle_data(self, data):
        before = len(self.out)
        super().handle_data(data)
        self._record(before)

    def _record(self, before):
        for s in self.out[before:]:
            self.segments.append((self.cols[-1][1] if self.cols else None, s))


def column_letters(path):
    """{column: the letters of that column's stream} for an HTML source."""
    p = _Columns()
    p.feed(open(path, encoding="utf-8").read())
    cols = {c for c, _ in p.segments if c is not None} or {None}
    streams = {}
    for k in cols:
        text = " ".join(s for c, s in p.segments if c is None or c == k)
        streams[k] = letters(re.sub(r"-\s*\n\s*", "", text))
    return streams


def check_creeds(only, files):
    """Every section of library/creeds/ (scripts/extract_creeds.py) in its
    source, word for word, in one column of it. Returns (sections, failures)."""
    total = bad = 0
    read = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "library", "creeds", "*.json"))):
        doc = json.load(open(path, encoding="utf-8"))
        if only and "creeds" not in only and doc["id"] not in only:
            continue
        for s in doc["sections"]:
            total += 1
            meta = files.get("creeds", {}).get(s["source"])
            if not meta:
                bad += 1
                print(f"{os.path.relpath(path, ROOT)}: {s['id']}: source {s['source']} is not in sources/manifest.json")
                continue
            if s["source"] not in read:
                src = os.path.join(ROOT, meta["path"])
                read[s["source"]] = column_letters(src), source_original(src)
            streams, raw = read[s["source"]]
            problems = [check_digital(s["text"], stream) for stream in streams.values()]
            problem = None if None in problems else problems[0]
            problem = problem or check_original(s["text"], raw)
            if problem:
                bad += 1
                print(f"{os.path.relpath(path, ROOT)}: {s['id']}: {problem}")
    return total, bad


def scan_reading(path):
    """An originals source as the notes read it: (its letters, its text)."""
    return scan_reading_text(source_original(path))


def scan_reading_text(text):
    # The page's furniture is left out, as the notes leave it out: a
    # running head ("JOH. I, 4—7. 207"), a page number, a footnote
    # ("1) ..." to the end of its paragraph); then a word broken at a
    # line end, across the furniture, is joined.
    kept, note = [], False
    for line in text.split("\n"):
        if not line.strip():
            note = False
            continue
        if re.match(r"^\s*\S{0,4}\s*J[O0][HB][.,:;]?\s|^\s*[\dIVXL\W]{1,4}\s*$", line):
            continue
        note = note or bool(re.match(r"^\s*(?:\d{1,2}|\*)\)\s(?![vVΥνυγyY]\W)", line))
        if not note:
            kept.append(line)
    raw = re.sub(r"[-=][ \t]*\n[ \t]*", "", "\n".join(kept))
    return letters(raw), raw


def check_originals(only, files):
    """The original-language notes (library/originals/, from
    scripts/extract_originals.py) are checked like a scan excerpt, paragraph
    by paragraph, and their Greek against the scan with its line-end
    hyphens joined, as the notes join them."""
    paras = bad = 0
    for path in sorted(glob.glob(os.path.join(ROOT, "library", "originals", "*", "*.json"))):
        o = json.load(open(path, encoding="utf-8"))
        if only and o["work"] not in only:
            continue
        for key in o["sources"]:
            if key not in files.get(o["work"], {}):
                bad += 1
                print(f"{os.path.relpath(path, ROOT)}: source {key} is not in sources/manifest.json")
        metas = [files[o["work"]][k] for k in o["sources"] if k in files.get(o["work"], {})]
        read = [scan_reading(os.path.join(ROOT, m["path"])) for m in metas]
        for verse, texts in o["verses"].items():
            for text in texts:
                paras += 1
                problems = [check_scan(text, src) or check_original(text, raw) for src, raw in read]
                if not read or all(problems):
                    bad += 1
                    print(f"{os.path.relpath(path, ROOT)}: {verse}: {'; '.join(p for p in problems if p)}")
    return paras, bad


def check_prefaces(only, files):
    """Every paragraph of an edition's preface (library/prefaces/, from
    scripts/extract/catena/build_preface.py) in its scan, as it is before
    the preface's corrections; and no correction types Greek or Hebrew."""
    paras = bad = 0
    for path in sorted(glob.glob(os.path.join(ROOT, "library", "prefaces", "*.json"))):
        x = json.load(open(path, encoding="utf-8"))
        if only and "prefaces" not in only and not set(x["works"]) & only:
            continue
        name = os.path.relpath(path, ROOT)
        meta = next((files[w][x["source"]] for w in files if x["source"] in files[w]), None)
        if not meta:
            print(f"{name}: source {x['source']} is not in sources/manifest.json")
            bad += 1
            continue
        src = source_letters(os.path.join(ROOT, meta["path"]))
        raw = source_original(os.path.join(ROOT, meta["path"]))
        body = []
        for sec in x["sections"]:
            for n, p in enumerate(sec["paragraphs"]):
                paras += 1
                body.append(p)
                check = check_digital if meta["kind"] == "digital" else check_scan
                problem = check(p, src) or check_original(p, raw)
                if problem:
                    bad += 1
                    print(f"{name}: {sec['heading']} paragraph {n + 1}: {problem}")
        text = "\n".join(body)
        for c in x["corrections"]:
            if c["from"] not in text:
                bad += 1
                print(f"{name}: correction {c['from']!r} matches nothing any more; remove it")
            if ORIGINAL.search(c["to"]):
                bad += 1
                print(f"{name}: correction {c['from']!r} would type Greek or Hebrew; leave it out instead")
            text = text.replace(c["from"], c["to"])
    return paras, bad


def main(argv):
    manifest = json.load(open(os.path.join(ROOT, "sources", "manifest.json"), encoding="utf-8"))
    files = {}
    for f in manifest["files"]:
        files.setdefault(f["work"], {})[os.path.basename(f["path"])] = f
    only = set(argv)
    failures = total = 0
    for path in sorted(glob.glob(os.path.join(ROOT, "library", "comments", "*", "*.json"))):
        data = json.load(open(path, encoding="utf-8"))
        work = data["work"]
        if only and work not in only:
            continue
        cache = {}
        for e in data["entries"]:
            total += 1
            problems = []
            for key in e["sources"]:
                meta = files.get(work, {}).get(key)
                if not meta:
                    problems.append(f"source {key} is not in sources/manifest.json")
                    continue
                if key not in cache:
                    path = os.path.join(ROOT, meta["path"])
                    cache[key] = source_letters(path), source_original(path)
                check = check_digital if meta["kind"] == "digital" else check_scan
                problem = check(e["text"], cache[key][0]) or check_original(e["text"], cache[key][1])
                if problem is None:
                    problems = []
                    break           # one listed source holding it is enough
                problems.append(f"{key}: {problem}")
            if problems:
                failures += 1
                print(f"{e['id']}: " + "; ".join(problems))
    print(f"{total - failures} of {total} excerpts found in their sources")
    paras = bad = 0
    for path in sorted(glob.glob(os.path.join(ROOT, "library", "texts", "*", "*.json"))):
        t = json.load(open(path, encoding="utf-8"))
        if only and t["work"] not in only:
            continue
        meta = files.get(t["work"], {}).get(t["source"])
        if not meta:
            bad += 1
            print(f"{os.path.relpath(path, ROOT)}: source {t['source']} is not in sources/manifest.json")
            continue
        read = {}
        for para in t["paragraphs"]:
            paras += 1
            key = para.get("source", t["source"])     # a book's text runs over several pages
            meta = files.get(t["work"], {}).get(key)
            if not meta:
                bad += 1
                print(f"{os.path.relpath(path, ROOT)}: {para['id']}: source {key} is not in sources/manifest.json")
                continue
            if key not in read:
                read[key] = (source_letters(os.path.join(ROOT, meta["path"])),
                             source_original(os.path.join(ROOT, meta["path"])))
            src, raw = read[key]
            problem = check_digital(para["text"], src) or check_original(para["text"], raw)
            if problem:
                bad += 1
                print(f"{os.path.relpath(path, ROOT)}: {para['id']}: {problem}")
    if paras:
        print(f"{paras - bad} of {paras} paragraphs of whole texts found in their sources")
    # What lies between the excerpts (library/rest/, from scripts/extract_rest.py).
    rest = 0
    for path in sorted(glob.glob(os.path.join(ROOT, "library", "rest", "*.json"))):
        r = json.load(open(path, encoding="utf-8"))
        if only and r["work"] not in only:
            continue
        read = {}
        for item in r["items"]:
            rest += 1
            meta = files.get(r["work"], {}).get(item["source"])
            if not meta:
                bad += 1
                print(f"{os.path.relpath(path, ROOT)}: {item['id']}: source {item['source']} "
                      "is not in sources/manifest.json")
                continue
            if item["source"] not in read:
                read[item["source"]] = (source_letters(os.path.join(ROOT, meta["path"])),
                                        source_original(os.path.join(ROOT, meta["path"])))
            src, raw = read[item["source"]]
            problem = check_digital(item["text"], src) or check_original(item["text"], raw)
            if problem:
                bad += 1
                print(f"{os.path.relpath(path, ROOT)}: {item['id']}: {problem}")
    if rest:
        print(f"{rest} items between excerpts checked against their sources")
    lines, orig_bad = check_originals(only, files)
    if lines:
        print(f"{lines - orig_bad} of {lines} paragraphs of originals found in their sources")
    sections, creeds_bad = check_creeds(only, files)
    if sections:
        print(f"{sections - creeds_bad} of {sections} sections of creeds and confessions found in their sources")
    pref, pref_bad = check_prefaces(only, files)
    if pref:
        print(f"{pref - pref_bad} of {pref} paragraphs of prefaces found in their sources")
    return 1 if failures or bad or creeds_bad or orig_bad or pref_bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
