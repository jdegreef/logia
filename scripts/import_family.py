#!/usr/bin/env python3
"""library/family.json: what Logia's sister sites have on the same verses,
people and questions, so that Logia's pages can link to it.

    python3 scripts/import_family.py <ochorus> <evangelia> <open-word-bible>

Each argument is a clone of the repository. Only names, titles, addresses and
references are read, never a sermon's or an article's text:

- Ochorus: each published English sermon with the Scripture it is preached
  on, and the books and author page of the commentators Logia also has
  (library/family_links.json says who is who);
- Evangelia: the title of each question library/family_links.json gives a topic;
- the Open Word Bible: the languages each chapter is wholly translated into.

The commits read are recorded in the file. Run it again to pick up new ones.
"""
import glob
import json
import os
import re
import subprocess
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import build_site as B  # noqa: E402

OUT = os.path.join(ROOT, "library", "family.json")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def curly(title):
    """A title with the apostrophes and quotation marks the site prints."""
    return B.typeset(title)


def commit(repo):
    got = subprocess.run(["git", "-C", repo, "log", "-1", "--format=%H"], check=True, capture_output=True, text=True)
    return got.stdout.strip()


def fixtures(repo, kind):
    for path in sorted(glob.glob(os.path.join(repo, "backend/library/fixtures/content", kind, "*.en.json"))):
        for row in load(path):
            x = row["fields"]
            if x.get("is_published"):
                yield x


def spans(text):
    """'Luke 24:49; Acts 1:8' -> [['LUK.24.49', 'LUK.24.49'], ['ACT.1.8', 'ACT.1.8']], in
    the Open Word Bible's numbering; a reference that does not read is left out."""
    out = []
    for part in (text or "").split(";"):
        part = part.strip().replace("Psalms ", "Psalm ").replace("Song of Songs", "Song of Solomon").replace("–", "-")
        got = B.parse_reading(part) if re.search(r"\d", part) else None
        if got:
            b, (c, v), (ec, ev) = got
            out.append([f"{b}.{c}.{v}", f"{b}.{ec}.{ev}"])
    return out


def sermons(repo, names):
    out, missed = [], []
    for x in fixtures(repo, "sermons"):
        on = spans(x.get("scripture_ref"))
        if on:
            slug = x["author"][0]
            out.append({"slug": x["slug"],
                        "title": curly(x["title"]), "author": slug, "by": names.get(slug, slug),
                        "ref": x["scripture_ref"], "on": on})
        elif x.get("scripture_ref"):
            missed.append(x["scripture_ref"])
    if missed:
        print("references left out:", ", ".join(missed))
    return out


def languages(repo):
    """The languages every sentence of a chapter has: {"all": [those most
    chapters have], "chapters": {"JHN.3": [...]} for those that differ}."""
    held = {}
    for path in glob.glob(os.path.join(repo, "content", "*", "*.json")):
        for r in load(path)["records"]:
            b, c = r["refs"][0].split(".")[:2]
            have = set(r["renderings"])
            key = f"{b}.{c}"
            held[key] = held[key] & have if key in held else have
    order = [x["code"] for x in load(os.path.join(repo, "data", "languages.json"))["reading"] if x["code"] != "en"]
    lists = {k: [c for c in order if c in v] for k, v in held.items()}
    common = list(Counter(tuple(v) for v in lists.values()).most_common(1)[0][0])
    names = {x["code"]: x["native"] for x in load(os.path.join(repo, "data", "languages.json"))["reading"]}
    return {"names": {c: names[c] for c in order if any(c in v for v in lists.values())}, "all": common,
            "chapters": {k: v for k, v in sorted(lists.items()) if v != common}}


def main(ochorus, evangelia, owb):
    links = load(os.path.join(ROOT, "library", "family_links.json"))
    names = {}
    for path in ("authors.json",):
        for row in load(os.path.join(ochorus, "backend/library/fixtures/content", path)):
            names[row["fields"]["slug"]] = row["fields"]["name"]
    books = {}
    ours = {slug: aid for aid, slug in links["authors"].items()}
    for x in fixtures(ochorus, "books"):
        aid = ours.get(x["author"][0])
        # The simplified editions for children and teens are Ochorus's own.
        if aid and not re.search(r"-(?:teens|children)$", x["slug"]):
            mine = books.setdefault(aid, [])
            if x["title"] not in [b["title"] for b in mine]:      # a second volume under one title
                mine.append({"slug": x["slug"], "title": curly(x["title"])})
    missing = [s for s in links["authors"].values() if s not in names]
    questions = {}
    for slug in sorted({s for ss in links["topics"].values() for s in ss}):
        path = os.path.join(evangelia, "backend/apologetics/library/en/questions", f"{slug}.md")
        with open(path, encoding="utf-8") as f:
            questions[slug] = curly(re.search(r"^title: *(.+)$", f.read(), re.M)[1].strip().strip('"'))
    if missing:
        sys.exit("family_links.json names authors Ochorus does not have: " + ", ".join(missing))
    data = {"about": "Written by scripts/import_family.py; never edited by hand.",
            "commits": {"ochorus": commit(ochorus), "evangelia": commit(evangelia), "open-word-bible": commit(owb)},
            "sermons": sermons(ochorus, names), "books": dict(sorted(books.items())), "questions": questions,
            "languages": languages(owb)}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f'{len(data["sermons"])} sermons, {sum(map(len, books.values()))} books, {len(questions)} questions, '
          f'{len(data["languages"]["names"])} languages')


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
