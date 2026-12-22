"""Work out, for every work, where its edition is in the public domain, from
the death years of everyone its edition names (library/audits/rights.json).

    python3 scripts/audit_rights.py

The people each edition names, and their Wikidata items, are listed by hand
in library/audits/rights-people.json; their death years are read here from
Wikidata (one query), never typed. The commentators' own death years come
from library/authors/. A work is:

- public domain in the US when it was published in 1930 or earlier (every
  Logia work is);
- public domain where copyright lasts the author's life + 70 years (the EU,
  the UK and most of the world) when everyone named died before 1 January
  of the year 70 years ago, and the same for life + 100 (Mexico, the
  longest term);
- "to confirm" while anyone named has no item or no death year, or the
  edition leaves a contributor unnamed; "likely" when the answer rests on a
  match by name and dates alone.

It changes no work's rights field: a person reads this and updates them.
"""
import datetime
import glob
import json
import os
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PEOPLE = os.path.join(ROOT, "library", "audits", "rights-people.json")
OUT = os.path.join(ROOT, "library", "audits", "rights.json")
SPARQL = "https://query.wikidata.org/sparql"
AGENT = "LogiaBuild/1.0 (https://logia.faith; https://github.com/jdegreef/logia)"
TERMS = (70, 100)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def death_years(items):
    """{Q-id: year or None} from Wikidata's P570 (date of death)."""
    query = ("SELECT ?item ?died WHERE { VALUES ?item { " + " ".join("wd:" + q for q in items) +
             " } OPTIONAL { ?item wdt:P570 ?died } }")
    url = SPARQL + "?" + urllib.parse.urlencode({"query": query})
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/sparql-results+json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        rows = json.load(r)["results"]["bindings"]
    out = {q: None for q in items}
    for row in rows:
        q = row["item"]["value"].rsplit("/", 1)[-1]
        if "died" in row:
            year = int(row["died"]["value"].lstrip("+")[:4])
            out[q] = max(out[q] or year, year)
    return out


def main():
    data = load(PEOPLE)
    people = data["people"]
    died = death_years(sorted({p["wikidata"] for p in people if p["wikidata"]}))
    authors = {os.path.basename(p)[:-5]: load(p) for p in glob.glob(os.path.join(ROOT, "library", "authors", "*.json"))}
    year = datetime.date.today().year
    works = []
    for path in sorted(glob.glob(os.path.join(ROOT, "library", "works", "*.json"))):
        w = load(path)
        named = [{"name": authors[w["author"]]["name"], "role": "author", "died": authors[w["author"]].get("died"),
                  "source": f"library/authors/{w['author']}.json", "match": "matched"}]
        for p in people:
            if w["id"] in p["works"]:
                named.append({"name": p["name"], "role": p["role"], "died": died.get(p["wikidata"]),
                              "source": f"https://www.wikidata.org/wiki/{p['wikidata']}" if p["wikidata"] else None,
                              "match": p["match"]})
        unknown = [n["name"] for n in named if n["died"] is None]
        unnamed = data["unnamed"].get(w["id"])
        last = max((n["died"] for n in named if n["died"]), default=None)
        status = {"us": "public domain" if w["published"] <= 1930 else "to confirm"}
        for term in TERMS:
            if unknown or unnamed:
                status[f"life+{term}"] = "to confirm"
            elif last < year - term:
                likely = any(n["match"] == "likely" for n in named)
                status[f"life+{term}"] = "likely public domain" if likely else "public domain"
            else:
                status[f"life+{term}"] = f"in copyright until {last + term + 1}"
        works.append({"work": w["id"], "published": w["published"], "status": status, "last_death": last,
                      "people": named, "to_find": unknown + ([unnamed] if unnamed else [])})
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps({
            "about": f"Where each work's edition is in the public domain, as of {year}, from the death years of "
                     "everyone it names (scripts/audit_rights.py). 'to_find' lists who is still unknown.",
            "works": works}, ensure_ascii=False, indent=1) + "\n")
    counts = {}
    for x in works:
        counts[x["status"]["life+70"]] = counts.get(x["status"]["life+70"], 0) + 1
    print(f"{len(works)} works; life + 70: " + ", ".join(f"{n} {k}" for k, n in sorted(counts.items())))


if __name__ == "__main__":
    main()
